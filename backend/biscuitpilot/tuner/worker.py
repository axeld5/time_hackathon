"""
`bp worker`: one process serves the tuner tools, so that a `./bp experiment` costs the forecast, not a
Python start, a torch import, a Timestral load and a database open.

    bp worker [--port 0]          # standalone (a human, a script); prints its URL, Ctrl-C stops it

`bp tune` and `bp loop` run the same server in a thread of their own process (`serving()`), so the process
that writes `tuning_runs` and the holdout evals and the server answering Vibe share ONE database client:
nothing fights over the chDB directory any more, and several Vibe sessions (one per target) share one model.

Protocol (localhost HTTP, JSON):
- `POST /run {"argv": ["experiment", "--target", ...], "env": {"BP_SESSION_ID": ...}}` runs one command
  in-process and answers `{"returncode", "stdout", "stderr", "elapsed_s"}`; stdout follows the JSON-lines
  contract of tuner/output.py. `env` carries the caller's tracing.REQUEST_ENV_KEYS (session, agent, metric,
  margin), applied to that request only.
- `GET /health` answers the pid, model, uptime, request count and cache statistics.

Only the agent workspace's commands are served (ALLOWED): never `eval` or `backtest`, so the holdout stays
out of the tuner's reach even through the socket. Commands run one at a time (one lock: the database session
and the model are used serially), except the web-agent tools (`discover`, `fetch-series`), which wait on the
network for minutes and only take the database lock per query; the input caches are cleared after them
(they add signals and catalogue series). The client side is tuner/client.py (stdlib only, fast start).
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, TextIO

from .. import config, tracing
from ..forecast import memo, runner
from . import output

ALLOWED = ("vars", "search-vars", "experiment", "ablate", "history", "freeze", "fetch-series", "discover")
WEB_AGENT = ("fetch-series", "discover")  # long network waits: not serialised; they write new inputs


class _ThreadStream(io.TextIOBase):
    """sys.stdout / sys.stderr replacement: a thread that called `capture()` writes to its own buffer,
    every other thread to the original stream."""

    def __init__(self, base: TextIO):
        self.base = base
        self.local = threading.local()

    @contextmanager
    def capture(self) -> Iterator[io.StringIO]:
        buf = io.StringIO()
        self.local.buf = buf
        try:
            yield buf
        finally:
            self.local.buf = None

    def write(self, s: str) -> int:
        buf = getattr(self.local, "buf", None)
        return (buf or self.base).write(s)

    def flush(self) -> None:
        if getattr(self.local, "buf", None) is None:
            self.base.flush()

    def isatty(self) -> bool:
        return False


def dispatch(argv: list[str]) -> int:
    """Run one bp command in this process (the `bp` entry point's own dispatch)."""
    from .. import cli

    try:
        return int(cli.main(argv) or 0)
    except SystemExit as e:  # argparse errors and --help
        return e.code if isinstance(e.code, int) else 2


class Worker:
    def __init__(self, port: int = 0, model: str = config.TIMESTRAL_TUNING_MODEL):
        self.model = model
        self.started = time.monotonic()
        self.requests = 0
        self.serial = threading.Lock()
        self._stack = ExitStack()
        self._thread: threading.Thread | None = None
        worker = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:  # quiet: the tools' output is the log
                pass

            def _send(self, code: int, body: dict) -> None:
                data = json.dumps(body, ensure_ascii=False, default=str).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:
                match self.path:
                    case "/health":
                        self._send(200, worker.health())
                    case _:
                        self._send(404, {"error": f"unknown path {self.path}"})

            def do_POST(self) -> None:
                if self.path != "/run":
                    self._send(404, {"error": f"unknown path {self.path}"})
                    return
                try:
                    req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                    argv = [str(a) for a in req.get("argv") or []]
                    env = {str(k): str(v) for k, v in (req.get("env") or {}).items()}
                except (ValueError, TypeError) as e:
                    self._send(400, {"error": f"bad request: {e}"})
                    return
                self._send(200, worker.run(argv, env))

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.server.daemon_threads = True

    @property
    def url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}"

    def health(self) -> dict:
        return {
            "ok": True,
            "pid": os.getpid(),
            "model": self.model,
            "database": config.DATABASE,
            "uptime_s": round(time.monotonic() - self.started, 1),
            "requests": self.requests,
            "memo": memo.stats(),
        }

    def run(self, argv: list[str], env: dict[str, str]) -> dict:
        """Run one allowed command with its own stdout/stderr and BP_* settings."""
        t0 = time.monotonic()
        self.requests += 1
        cmd = argv[0] if argv else ""
        if cmd not in ALLOWED:
            line = json.dumps({"event": "error", "error": f"only `bp {'|'.join(ALLOWED)}` are served here"})
            return {"returncode": 2, "stdout": line + "\n", "stderr": "", "elapsed_s": 0.0}
        out, err = _routed_streams()
        with out.capture() as o, err.capture() as e, tracing.request_env(env):
            if cmd in WEB_AGENT:
                code = _safe_dispatch(argv)
                memo.clear()
            else:
                with self.serial:
                    code = _safe_dispatch(argv)
            stdout, stderr = o.getvalue(), e.getvalue()
        return {"returncode": code, "stdout": stdout, "stderr": stderr, "elapsed_s": round(time.monotonic() - t0, 3)}

    def start(self, preload: bool = True) -> Worker:
        """Serve in a background thread; the input caches stay on until `stop()`."""
        self._stack.enter_context(memo.active())
        self._stack.callback(_unroute_streams)
        if preload:
            runner.load_model(self.model)
        self._thread = threading.Thread(target=self.server.serve_forever, name="bp-worker", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        if self._thread:
            self._thread.join(timeout=5)
        self._stack.close()


_STREAM_LOCK = threading.Lock()


def _routed_streams() -> tuple[_ThreadStream, _ThreadStream]:
    """sys.stdout / sys.stderr as per-thread routers (installed on first use, again if someone else, e.g.
    a test runner, swapped the streams since)."""
    with _STREAM_LOCK:
        if not isinstance(sys.stdout, _ThreadStream):
            sys.stdout = _ThreadStream(sys.stdout)
        if not isinstance(sys.stderr, _ThreadStream):
            sys.stderr = _ThreadStream(sys.stderr)
        return sys.stdout, sys.stderr


def _unroute_streams() -> None:
    with _STREAM_LOCK:
        if isinstance(sys.stdout, _ThreadStream):
            sys.stdout = sys.stdout.base
        if isinstance(sys.stderr, _ThreadStream):
            sys.stderr = sys.stderr.base


def _safe_dispatch(argv: list[str]) -> int:
    try:
        return dispatch(argv)
    except Exception as e:  # noqa: BLE001 - a tool crash is the caller's error line, not a dead worker
        output.error(f"{type(e).__name__}: {e}", type(e).__name__)
        return 1


@contextmanager
def serving(port: int = 0, model: str = config.TIMESTRAL_TUNING_MODEL, preload: bool = True) -> Iterator[Worker]:
    """A worker in a thread of this process for the duration of the block (`bp tune`, `bp loop`)."""
    w = Worker(port, model).start(preload)
    try:
        yield w
    finally:
        w.stop()


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "worker":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp worker", description="Serve the tuner tools from one process")
    p.add_argument("--port", type=int, default=0, help="localhost port (default: any free port)")
    a = p.parse_args(argv)
    from .. import db

    db.init_schema()
    w = Worker(a.port).start()
    print(json.dumps({"worker_url": w.url, "pid": os.getpid(), "hint": f"export BP_WORKER_URL={w.url}"}), flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        w.stop()
    return 0
