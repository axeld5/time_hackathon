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
and the model are used serially).

Async jobs. `fetch-series`, `discover` (minutes of web browsing) and `search` (hundreds of experiments) run in
a thread of the worker: the call answers at once `{"job_id", "status": "running", "poll": "./bp job <id>"}`
and `./bp job <id> [--wait S]` (served by the worker itself) blocks up to S seconds (default 120, at most
240, under the agent shell's 300 s command limit) and returns the status, the last progress lines and, once
done, the command's own result line. `./bp job --next [--wait S]` returns every job finished since its
result was last read, waiting for the first one if none is ready (instead of polling each id). A session only sees its own jobs. The web-agent jobs take the database
lock per query only and clear the input caches when done (they add signals and catalogue series); `search`
takes the model lock per batched step (`step()`), so the other sessions' commands interleave with it.
No call ever holds the HTTP connection for minutes any more (the agent's shell timed out on a foreground
`fetch-series`, the worker then wrote to a closed socket: BrokenPipe, now also caught).
The client side is tuner/client.py (stdlib only, fast start).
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
from contextvars import ContextVar
from dataclasses import dataclass, field
from enum import StrEnum
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, TextIO

from .. import config, tracing
from ..forecast import memo, runner
from . import output

ALLOWED = (
    "vars",
    "search-vars",
    "experiment",
    "ablate",
    "history",
    "freeze",
    "sql",
    "derive",
    "search",
    "job",
    "fetch-series",
    "discover",
)
WEB_AGENT = ("fetch-series", "discover")  # long network waits: not serialised; they write new inputs
ASYNC = (*WEB_AGENT, "search")  # answered with a job id at once; `./bp job <id>` gives the result
STEPPED = ("search",)  # take the model lock per step (worker `step()`), not for their whole run
WRITES_INPUTS = ("derive",)  # serialised, but the input caches are cleared after them
SESSION_PATH = re.compile(r"^/s/([0-9a-f]{32})/run$")
JOB_ID = re.compile(r"^job-[0-9a-f]{10}$")
DEFAULT_WAIT_S = 120
MAX_WAIT_S = 240  # below the agent shell's command timeout (300 s)
PROGRESS_TAIL = 3
NEXT_TICK_S = 0.5  # `job --next` re-checks every running job this often


class FairLock:
    """First come, first served: a command waiting behind a running `search` gets the lock before the
    search's next step (a `threading.Lock` lets the releasing thread take it straight back, which starved
    `freeze` past the agent shell's timeout when three 209M searches shared the worker)."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._next = self._serving = 0

    def __enter__(self) -> None:
        with self._cond:
            ticket, self._next = self._next, self._next + 1
            self._cond.wait_for(lambda: self._serving == ticket)

    def __exit__(self, *exc) -> None:
        with self._cond:
            self._serving += 1
            self._cond.notify_all()


_STEP_LOCK: ContextVar[FairLock | None] = ContextVar("bp_step_lock", default=None)


@contextmanager
def step() -> Iterator[None]:
    """One step of a long job (`search`): holds the worker's model / database lock for its duration only."""
    lock = _STEP_LOCK.get()
    if lock is None:
        yield
        return
    with lock:
        yield


class JobStatus(StrEnum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


@dataclass
class Job:
    job_id: str
    owner: str  # session token, or "" for a standalone worker's caller
    argv: list[str]
    started: float = field(default_factory=time.monotonic)
    status: JobStatus = JobStatus.RUNNING
    returncode: int | None = None
    stdout: io.StringIO = field(default_factory=io.StringIO)
    stderr: str = ""
    elapsed_s: float = 0.0
    done: threading.Event = field(default_factory=threading.Event)
    delivered: bool = False  # its result was shown once (`./bp job --next` skips it)

    def view(self) -> dict:
        lines = output.lines(self.stdout.getvalue())
        progress = [x for x in lines if x.get("event") == output.Event.PROGRESS]
        out: dict[str, Any] = {
            "job_id": self.job_id,
            "command": " ".join(self.argv[:1]),
            "status": self.status.value,
            "elapsed_s": round(self.elapsed_s or time.monotonic() - self.started, 1),
        }
        if self.status is JobStatus.RUNNING:
            out["progress"] = progress[-PROGRESS_TAIL:]
            out["poll"] = f"./bp job {self.job_id} --wait {DEFAULT_WAIT_S}"
        else:
            try:
                out["result"] = output.parse(self.stdout.getvalue())
            except ValueError:
                out["result"] = {"event": "error", "error": (self.stderr or "no output")[-400:]}
            out["returncode"] = self.returncode
        return out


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
        self.jobs: dict[str, Job] = {}
        self.calls: dict[str, list[dict]] = {}  # token -> [{command, returncode, error}] (failures for the loop)
        self.started = time.monotonic()
        self.requests = 0
        self.dropped_replies = 0
        self.serial = FairLock()
        self._stack = ExitStack()
        self._thread: threading.Thread | None = None
        worker = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:  # quiet: the tools' output is the log
                pass

            def _send(self, code: int, body: dict) -> None:
                data = json.dumps(body, ensure_ascii=False, default=str).encode()
                try:
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):  # the caller gave up (shell timeout): its loss
                    worker.dropped_replies += 1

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
                owner = ""
                if session is not None:  # the registered settings, whatever the caller sent
                    owner = session.group(1)
                    env = worker.sessions.get(owner)
                    if env is None:
                        self._send(200, _refusal("unknown or finished tuning session"))
                        return
                elif not worker.open_access:
                    self._send(200, _refusal("this worker only serves its registered tuning sessions"))
                    return
                self._send(200, worker.run(argv, env, owner))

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
            "jobs_running": sum(j.status is JobStatus.RUNNING for j in self.jobs.values()),
            "dropped_replies": self.dropped_replies,
            "memo": memo.stats(),
        }

    def register(self, env: dict[str, str]) -> str:
        """A session URL (BP_WORKER_URL of one Vibe run) whose requests run with these BP_* settings."""
        token = uuid.uuid4().hex
        self.sessions[token] = {k: str(v) for k, v in env.items() if k in tracing.REQUEST_ENV_KEYS and v}
        return f"{self.url}/s/{token}"

    @staticmethod
    def token(session_url: str) -> str:
        return session_url.rstrip("/").rsplit("/", 1)[-1]

    def unregister(self, session_url: str) -> None:
        self.sessions.pop(self.token(session_url), None)

    def session_calls(self, session_url: str) -> list[dict]:
        """The commands of a session that failed: {command, returncode, error} (validation-only messages)."""
        return list(self.calls.get(self.token(session_url), []))

    def drain(self, session_url: str, timeout_s: float) -> list[str]:
        """Wait up to `timeout_s` for the session's running jobs; returns the ids still running."""
        owner, deadline = self.token(session_url), time.monotonic() + timeout_s
        for job in [j for j in self.jobs.values() if j.owner == owner]:
            job.done.wait(max(0.0, deadline - time.monotonic()))
        return [j.job_id for j in self.jobs.values() if j.owner == owner and j.status is JobStatus.RUNNING]

    def run(self, argv: list[str], env: dict[str, str], owner: str = "") -> dict:
        """Run one allowed command with its own stdout/stderr and BP_* settings (`owner` = session token)."""
        t0 = time.monotonic()
        self.requests += 1
        cmd = argv[0] if argv else ""
        if cmd not in ALLOWED:
            return _refusal(f"only `bp {'|'.join(ALLOWED)}` are served here")
        if cmd == "job":
            return self._poll(argv[1:], owner)
        if cmd in ASYNC and not any(a in ("-h", "--help") for a in argv):
            return self._submit(argv, env, owner)
        out, err = _routed_streams()
        with out.capture() as o, err.capture() as e, tracing.request_env(env):
            with self.serial:
                code = _safe_dispatch(argv)
                if cmd in WRITES_INPUTS:
                    memo.clear()
            stdout, stderr = o.getvalue(), e.getvalue()
        self._record(owner, argv, code, stdout)
        return {"returncode": code, "stdout": stdout, "stderr": stderr, "elapsed_s": round(time.monotonic() - t0, 3)}

    def _record(self, owner: str, argv: list[str], code: int, stdout: str) -> None:
        if code == 0:
            return
        try:
            err = output.parse(stdout).get("error", "")
        except ValueError:
            err = ""
        self.calls.setdefault(owner, []).append(
            {"command": " ".join(argv[:3]), "returncode": code, "error": str(err)[:400]}
        )

    # --------------------------------------------------------------- async jobs
    def _submit(self, argv: list[str], env: dict[str, str], owner: str) -> dict:
        job = Job(f"job-{uuid.uuid4().hex[:10]}", owner, list(argv))
        self.jobs[job.job_id] = job
        threading.Thread(target=self._run_job, args=(job, dict(env)), name=job.job_id, daemon=True).start()
        return _answer(
            {
                "job_id": job.job_id,
                "command": argv[0],
                "status": job.status.value,
                "poll": f"./bp job {job.job_id} --wait {DEFAULT_WAIT_S}",
                "note": f"runs in the background; `./bp job {job.job_id}` waits up to {DEFAULT_WAIT_S} s for it "
                "(no sleep needed) and returns its result. Run other commands meanwhile.",
            }
        )

    def _run_job(self, job: Job, env: dict[str, str]) -> None:
        cmd = job.argv[0]
        out, err = _routed_streams()
        token = _STEP_LOCK.set(self.serial if cmd in STEPPED else None)
        try:
            with out.capture() as o, err.capture() as e, tracing.request_env(env):
                job.stdout = o  # readable while the job runs (progress lines)
                code = _safe_dispatch(job.argv)
                job.stderr = e.getvalue()
        finally:
            _STEP_LOCK.reset(token)
        if cmd in WEB_AGENT:
            memo.clear()
        job.returncode = code
        job.elapsed_s = time.monotonic() - job.started
        job.status = JobStatus.DONE if code == 0 else JobStatus.FAILED
        self._record(job.owner, job.argv, code, job.stdout.getvalue())
        job.done.set()

    def _poll(self, args: list[str], owner: str) -> dict:
        p = argparse.ArgumentParser(prog="bp job", add_help=False)
        p.add_argument("job_id", nargs="?", default="")
        p.add_argument("--wait", type=float, default=DEFAULT_WAIT_S)
        p.add_argument("--next", action="store_true")
        try:
            a, _ = p.parse_known_args(args)
        except SystemExit:
            a = argparse.Namespace(job_id="", wait=0, next=False)
        mine = {k: j for k, j in self.jobs.items() if j.owner == owner}
        if a.next:
            return _answer(self._next(list(mine.values()), min(float(a.wait), MAX_WAIT_S)))
        if not a.job_id:  # the session's jobs, without their results
            return _answer({"jobs": [{k: v for k, v in j.view().items() if k != "result"} for j in mine.values()]})
        job = mine.get(a.job_id) if JOB_ID.match(a.job_id) else None
        if job is None:
            return _refusal(f"unknown job {a.job_id!r} (this session's jobs: {sorted(mine) or 'none'})")
        job.done.wait(max(0.0, min(float(a.wait), MAX_WAIT_S)))
        if job.status is not JobStatus.RUNNING:
            job.delivered = True
        return _answer(job.view())

    @staticmethod
    def _next(mine: list[Job], wait_s: float) -> dict:
        """`./bp job --next`: the results of the jobs finished since they were last read, waiting up to
        `wait_s` for the first one if none is ready (one call instead of polling every job id)."""
        deadline = time.monotonic() + max(0.0, wait_s)
        while True:
            ready = [j for j in mine if j.status is not JobStatus.RUNNING and not j.delivered]
            running = [j for j in mine if j.status is JobStatus.RUNNING]
            if ready or not running or time.monotonic() >= deadline:
                break
            running[0].done.wait(min(NEXT_TICK_S, max(0.0, deadline - time.monotonic())))
        for j in ready:
            j.delivered = True
        return {
            "finished": [j.view() for j in ready],
            "still_running": [{k: v for k, v in j.view().items() if k != "poll"} for j in running if j not in ready],
            "next": "./bp job --next --wait 120" if running else "no job left running",
        }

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


def _answer(body: dict) -> dict:
    line = json.dumps({"event": output.Event.RESULT.value, **body}, ensure_ascii=False, default=str)
    return {"returncode": 0, "stdout": line + "\n", "stderr": "", "elapsed_s": 0.0}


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
    if argv and argv[0] == "job":  # jobs live in a worker: `./bp job` goes through it (tuner/client.py)
        output.error("`bp job` is served by `bp worker` only (inside `bp tune` / `bp loop`, or BP_WORKER_URL)")
        return 2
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
