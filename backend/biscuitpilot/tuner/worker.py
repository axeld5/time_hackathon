"""
`bp worker`: one process serves the tuner tools, so that a `./bp experiment` costs the forecast, not a
Python start, a torch import, a Timestral load and a database open.

    bp worker [--port 0]          # standalone (a human, a script); prints its URL, Ctrl-C stops it

`bp tune` and `bp loop` run the same server in a thread of their own process (`serving()`), so the process
that writes `tuning_runs` and the holdout evals and the server answering Vibe share ONE database client:
nothing fights over the chDB directory any more, and several Vibe sessions (one per target) share one model.

Protocol (localhost HTTP, JSON):
- `POST /s/<token>/run {"argv": ["experiment", "--target", ...]}` runs one command of a registered session
  in-process and answers `{"returncode", "stdout", "stderr", "elapsed_s"}`; stdout follows the JSON-lines
  contract of tuner/output.py. `bp tune` registers each Vibe session (`register()`) with its
  tracing.REQUEST_ENV_KEYS (session, agent, metric, margin) and gives Vibe the session URL as BP_WORKER_URL:
  those settings come from the worker, never from the agent's shell (which could set BP_MIN_GAIN=0 or
  BP_AGENT=human), and are applied to that request only.
- `POST /run {"argv": [...], "env": {"BP_SESSION_ID": ...}}`: the same with the caller's settings, served only
  by a standalone `bp worker` (a human); `bp tune` / `bp loop` workers refuse it.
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
import re
import sys
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, TextIO

from .. import config, tracing
from ..forecast import memo, runner
from . import output

ALLOWED = ("vars", "search-vars", "experiment", "ablate", "history", "freeze", "fetch-series", "discover")
WEB_AGENT = ("fetch-series", "discover")  # long network waits: not serialised; they write new inputs
SESSION_PATH = re.compile(r"^/s/([0-9a-f]{32})/run$")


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
    def __init__(self, port: int = 0, model: str = config.TIMESTRAL_TUNING_MODEL, open_access: bool = True):
        self.model = model
        self.open_access = open_access  # serve `POST /run` with the caller's own settings (standalone only)
        self.sessions: dict[str, dict[str, str]] = {}  # token -> the session's BP_* settings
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
                session = SESSION_PATH.match(self.path)
                if self.path != "/run" and session is None:
                    self._send(404, {"error": f"unknown path {self.path}"})
                    return
                try:
                    req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                    argv = [str(a) for a in req.get("argv") or []]
                    env = {str(k): str(v) for k, v in (req.get("env") or {}).items()}
                except (ValueError, TypeError) as e:
                    self._send(400, {"error": f"bad request: {e}"})
                    return
                if session is not None:  # the registered settings, whatever the caller sent
                    env = worker.sessions.get(session.group(1))
                    if env is None:
                        self._send(200, _refusal("unknown or finished tuning session"))
                        return
                elif not worker.open_access:
                    self._send(200, _refusal("this worker only serves its registered tuning sessions"))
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

    def register(self, env: dict[str, str]) -> str:
        """A session URL (BP_WORKER_URL of one Vibe run) whose requests run with these BP_* settings."""
        token = uuid.uuid4().hex
        self.sessions[token] = {k: str(v) for k, v in env.items() if k in tracing.REQUEST_ENV_KEYS and v}
        return f"{self.url}/s/{token}"

    def unregister(self, session_url: str) -> None:
        self.sessions.pop(session_url.rstrip("/").rsplit("/", 1)[-1], None)

    def run(self, argv: list[str], env: dict[str, str]) -> dict:
        """Run one allowed command with its own stdout/stderr and BP_* settings."""
        t0 = time.monotonic()
        self.requests += 1
        cmd = argv[0] if argv else ""
        if cmd not in ALLOWED:
            return _refusal(f"only `bp {'|'.join(ALLOWED)}` are served here")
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


def _refusal(message: str) -> dict:
    line = json.dumps({"event": "error", "error": message})
    return {"returncode": 2, "stdout": line + "\n", "stderr": "", "elapsed_s": 0.0}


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
    """A worker in a thread of this process for the duration of the block (`bp tune`, `bp loop`): it serves
    only the sessions registered with `register()`."""
    w = Worker(port, model, open_access=False).start(preload)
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
