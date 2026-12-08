"""
Langfuse helpers. Every agent run (Vibe, H agent, Mistral Large 4 calls) must go through here.

- `langfuse()`            : shared client (reads LANGFUSE_* from .env).
- `session(name, ...)`    : context manager grouping traces of one planning run (session_id + tags).
- `trace_url(trace_id)`   : link shown in the dashboard.
- `env(key)`              : a BP_* setting of the current `bp worker` request, else of the process.
- `vibe_run(prompt, ...)` : runs Mistral Vibe headless and records the run as a Langfuse trace
                            (Vibe 3.2.1's CLI does not export OTel itself, so we rebuild the trace
                            from `--output streaming` events + `export.json`).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from langfuse import Langfuse, propagate_attributes

from . import config


@lru_cache(maxsize=1)
def langfuse() -> Langfuse:
    return Langfuse()


# Per-request settings of `bp worker`: one worker serves several Vibe sessions at once, each with its own
# BP_SESSION_ID / BP_AGENT / BP_METRIC / BP_MIN_GAIN. Tools read them through `env()`, never os.environ.
REQUEST_ENV_KEYS = ("BP_SESSION_ID", "BP_AGENT", "BP_METRIC", "BP_MIN_GAIN")
_REQUEST_ENV: ContextVar[dict[str, str] | None] = ContextVar("bp_request_env", default=None)


def env(key: str, default: str | None = None) -> str | None:
    """A BP_* setting: the current worker request's value, else the process environment, else `default`."""
    return (_REQUEST_ENV.get() or {}).get(key) or os.environ.get(key) or default


@contextmanager
def request_env(values: dict[str, str]) -> Iterator[None]:
    """Run the block with these BP_* settings (only REQUEST_ENV_KEYS are kept)."""
    token = _REQUEST_ENV.set({k: str(v) for k, v in values.items() if k in REQUEST_ENV_KEYS and v})
    try:
        yield
    finally:
        _REQUEST_ENV.reset(token)


def new_session_id(prefix: str = "bp") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


@contextmanager
def session(session_id: str, trace_name: str, tags: list[str] | None = None, metadata: dict | None = None):
    """All observations created inside share this session id / trace name / tags."""
    with propagate_attributes(
        session_id=session_id,
        trace_name=trace_name,
        tags=tags or [],
        metadata={k: str(v) for k, v in (metadata or {}).items()},
    ):
        yield


def trace_url(trace_id: str | None) -> str | None:
    if not trace_id:
        return None
    return langfuse().get_trace_url(trace_id=trace_id)


def current_trace_id() -> str | None:
    return langfuse().get_current_trace_id()


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") for p in content or [] if isinstance(p, dict))


def generation_cost(
    input_tokens: int | None,
    output_tokens: int | None,
    cached_input_tokens: int | None = None,
    *,
    input_price: float | None = config.MISTRAL_PRICE_INPUT_PER_MTOK,
    cached_input_price: float | None = config.MISTRAL_PRICE_CACHED_INPUT_PER_MTOK,
    output_price: float | None = config.MISTRAL_PRICE_OUTPUT_PER_MTOK,
) -> dict[str, float] | None:
    """Cost of a generation in USD, as Langfuse `cost_details`; None when a token count or a price is missing.

    Prices are per million tokens. `input_tokens` counts every prompt token, like Mistral's `prompt_tokens`:
    the cached ones among them are billed at the cached price, the others at the input price.
    """
    if None in (input_tokens, output_tokens, input_price, cached_input_price, output_price):
        return None
    cached = cached_input_tokens or 0
    cost_in = ((input_tokens - cached) * input_price + cached * cached_input_price) / 1e6
    cost_out = output_tokens * output_price / 1e6
    return {"input": cost_in, "output": cost_out, "total": cost_in + cost_out}


class ExitReason(StrEnum):
    """Why a Vibe run stopped (from its export.json `outcome`, else its exit code)."""

    FINISHED = "finished"
    TURN_LIMIT = "turn_limit"
    TIME_LIMIT = "time_limit"
    PRICE_LIMIT = "price_limit"
    TOKEN_LIMIT = "token_limit"
    ERROR = "error"


def exit_reason(export: dict, returncode: int, timed_out: bool = False) -> ExitReason:
    """`timed_out`: the run lasted its whole time limit (Vibe prints `Stopped: deadline` and exits non-zero
    without saying why in its export)."""
    text = " ".join(str(export.get(k) or "") for k in ("outcome", "stop_reason")).lower()
    for reason, words in (
        (ExitReason.TURN_LIMIT, ("turn",)),
        (ExitReason.TIME_LIMIT, ("time", "deadline")),
        (ExitReason.PRICE_LIMIT, ("price", "cost", "budget")),
        (ExitReason.TOKEN_LIMIT, ("token",)),
        (ExitReason.FINISHED, ("finish", "complete", "success", "done")),
    ):
        if any(w in text for w in words):
            return reason
    match returncode, timed_out:
        case 0, _:
            return ExitReason.FINISHED
        case _, True:
            return ExitReason.TIME_LIMIT
        case _:
            return ExitReason.ERROR


def run_cost(export: dict) -> float | None:
    """USD cost of a Vibe run: Vibe's own figure when its export has one, else tokens x list prices."""
    for value in (export.get("cost"), (export.get("usage") or {}).get("cost")):
        match value:
            case int() | float():
                return float(value)
            case {"total": int() | float() as total}:
                return float(total)
            case {"total_usd": int() | float() as total}:
                return float(total)
    usage = export.get("usage") or {}
    cost = generation_cost(usage.get("input_tokens"), usage.get("output_tokens"), usage.get("cached_input_tokens"))
    return cost and cost["total"]


# What Vibe's shell must not inherit: the tuner agent reads the holdout nowhere, so it gets no Langfuse keys (the
# holdout scores are posted on its traces), no ClickHouse Cloud credentials and no H key. Vibe itself only needs
# MISTRAL_API_KEY; the `./bp` tools run in the worker (tune / loop process), which keeps the full environment.
AGENT_ENV_DENY = re.compile(r"^(LANGFUSE_|CLICKHOUSE_|HAI_)|KEY|SECRET|PASSWORD|TOKEN|CREDENTIAL", re.I)
AGENT_ENV_ALLOW = frozenset({"MISTRAL_API_KEY"})


def agent_env(extra: dict | None = None) -> dict[str, str]:
    """The environment of an agent subprocess: os.environ without secrets (AGENT_ENV_DENY), plus `extra`."""
    base = {k: v for k, v in os.environ.items() if k in AGENT_ENV_ALLOW or not AGENT_ENV_DENY.search(k)}
    return {**base, **{k: str(v) for k, v in (extra or {}).items()}}


@dataclass(frozen=True)
class VibeLimits:
    """Run budget passed to `vibe` (None = no limit)."""

    max_turns: int = 30
    time_limit_s: int | None = None
    max_price_usd: float | None = None


def vibe_command(
    prompt_file: Path, system_prompt_file: Path | None, workdir: Path, out_dir: Path, limits: VibeLimits
) -> list[str]:
    """Headless Vibe: the prompt (and system prompt) from files, Mistral Large 4, the shell tool only."""
    cmd = ["vibe", "--prompt-file", str(prompt_file), "--model", config.VIBE_MODEL_ALIAS, "--workdir", str(workdir)]
    if system_prompt_file is not None:
        cmd += ["--system-prompt-file", str(system_prompt_file)]
    cmd += ["--auto-approve", "--enabled-tools", "bash", "--max-turns", str(limits.max_turns)]
    if limits.time_limit_s:
        cmd += ["--time-limit", str(int(limits.time_limit_s))]
    if limits.max_price_usd is not None:
        cmd += ["--max-price", str(limits.max_price_usd)]
    return cmd + ["--output", "streaming", "--output-dir", str(out_dir)]


def vibe_run(
    prompt: str,
    *,
    workdir: Path = config.AGENT_WORKSPACE,
    max_turns: int = 30,
    session_id: str | None = None,
    trace_name: str = "vibe-run",
    tags: list[str] | None = None,
    metadata: dict | None = None,
    env: dict | None = None,
    echo: bool = True,
    system_prompt: str | None = None,
    limits: VibeLimits | None = None,
    label: str = "",
) -> dict:
    """Run Vibe headless with Mistral Large 4 and trace it in Langfuse. The prompt and the system prompt go
    through files (`--prompt-file`, `--system-prompt-file`); `limits` caps turns, time and price; `label`
    prefixes the echoed lines (parallel runs).

    Returns {returncode, trace_id, trace_url, answer, tool_calls, export, duration_s, cost_usd, turns,
    exit_reason}.
    """
    if not shutil.which("vibe"):
        raise RuntimeError("`vibe` not found: uv tool install --python 3.14 mistral-vibe")
    lf = langfuse()
    limits = limits or VibeLimits(max_turns=max_turns)
    out_dir = Path(tempfile.mkdtemp(prefix="vibe-run-"))
    prompt_file = out_dir / "prompt.md"
    prompt_file.write_text(prompt)
    system_file = None
    if system_prompt:
        system_file = out_dir / "system_prompt.md"
        system_file.write_text(system_prompt)
    cmd = vibe_command(prompt_file, system_file, workdir, out_dir, limits)
    prefix = f"[{label}] " if label else ""
    started = time.monotonic()
    run_env = agent_env(env)
    tool_calls: list[dict] = []
    answer = ""
    with propagate_attributes(
        session_id=session_id, trace_name=trace_name, tags=["vibe", config.VIBE_MODEL_ALIAS, *(tags or [])]
    ):
        with lf.start_as_current_observation(
            as_type="agent", name=trace_name, input=prompt, metadata={"workdir": str(workdir), **(metadata or {})}
        ) as root:
            answer_gen = None
            proc = subprocess.Popen(cmd, cwd=workdir, stdout=subprocess.PIPE, text=True, env=run_env)
            for line in proc.stdout:
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    if echo:
                        print(f"{prefix}{line}", end="")
                    continue
                if ev.get("type") == "reasoning":
                    root.start_observation(name="reasoning", output=ev.get("text")).end()
                elif ev.get("type") == "effect":
                    detail, state = ev.get("detail") or {}, ev.get("state") or {}
                    summary = (detail.get("display") or {}).get("summary", ev.get("title"))
                    tool_calls.append(
                        {
                            "tool": ev.get("title"),
                            "input": detail.get("input"),
                            "status": state.get("status"),
                            "summary": summary,
                        }
                    )
                    if echo:
                        print(f"{prefix}  [vibe tool] {summary}")
                    root.start_observation(
                        as_type="tool",
                        name=ev.get("title") or "tool",
                        input=detail.get("input"),
                        output=state.get("outputText") or state.get("output"),
                        level="DEFAULT" if state.get("status") == "completed" else "ERROR",
                        status_message=state.get("status"),
                    ).end()
                elif ev.get("type") == "message" and ev.get("role") == "assistant":
                    if answer_gen:
                        answer_gen.end()
                    answer = _text_of(ev.get("content"))
                    if echo:
                        print(f"\n{prefix}{answer}\n")
                    answer_gen = root.start_observation(
                        as_type="generation", name=config.VIBE_MODEL_ALIAS, model=config.MISTRAL_MODEL, output=answer
                    )
            returncode = proc.wait()
            export_path = out_dir / "export.json"
            export = json.loads(export_path.read_text()) if export_path.exists() else {}
            duration_s = time.monotonic() - started
            cost_usd = run_cost(export)
            timed_out = limits.time_limit_s is not None and duration_s >= limits.time_limit_s
            reason = exit_reason(export, returncode, timed_out)
            usage = export.get("usage") or {}
            if answer_gen:
                answer_gen.update(
                    usage_details={
                        "input": usage.get("input_tokens", 0),
                        "output": usage.get("output_tokens", 0),
                        "cached_input": usage.get("cached_input_tokens", 0),
                    },
                    # Vibe's input_tokens include the cached ones. A Vibe version that reports no cached
                    # tokens makes this cost an upper bound.
                    cost_details=generation_cost(
                        usage.get("input_tokens"), usage.get("output_tokens"), usage.get("cached_input_tokens")
                    ),
                    metadata={"note": "token usage and cost are the totals for the whole Vibe run"},
                )
                answer_gen.end()
            root.update(
                output=answer,
                level="DEFAULT" if returncode == 0 else "ERROR",
                metadata={
                    "exit_code": returncode,
                    "outcome": export.get("outcome"),
                    "exit_reason": reason.value,
                    "vibe_session_id": export.get("session_id"),
                    "steps": export.get("steps"),
                    "duration_s": round(duration_s, 1),
                    "cost_usd": cost_usd,
                    "limits": asdict(limits),
                },
            )
            trace_id = lf.get_current_trace_id()
    lf.flush()
    return {
        "returncode": returncode,
        "trace_id": trace_id,
        "trace_url": trace_url(trace_id),
        "answer": answer,
        "tool_calls": tool_calls,
        "export": export,
        "duration_s": duration_s,
        "cost_usd": cost_usd,
        "turns": int(export.get("steps") or 0),
        "exit_reason": reason,
    }
