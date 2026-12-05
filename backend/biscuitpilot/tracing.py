"""
Langfuse helpers. Every agent run (Vibe, H agent, Mistral Large 4 calls) must go through here.

- `langfuse()`            : shared client (reads LANGFUSE_* from .env).
- `session(name, ...)`    : context manager grouping traces of one planning run (session_id + tags).
- `trace_url(trace_id)`   : link shown in the dashboard.
- `vibe_run(prompt, ...)` : runs Mistral Vibe headless and records the run as a Langfuse trace
                            (Vibe 3.2.1's CLI does not export OTel itself, so we rebuild the trace
                            from `--output streaming` events + `export.json`).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import uuid
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from langfuse import Langfuse, propagate_attributes

from . import config


@lru_cache(maxsize=1)
def langfuse() -> Langfuse:
    return Langfuse()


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
) -> dict:
    """Run `vibe --prompt` with Mistral Large 4 and trace it in Langfuse.

    Returns {returncode, trace_id, trace_url, answer, tool_calls, export}.
    """
    if not shutil.which("vibe"):
        raise RuntimeError("`vibe` not found: uv tool install --python 3.14 mistral-vibe")
    lf = langfuse()
    out_dir = Path(tempfile.mkdtemp(prefix="vibe-run-"))
    cmd = [
        "vibe",
        "--prompt",
        prompt,
        "--model",
        config.VIBE_MODEL_ALIAS,
        "--workdir",
        str(workdir),
        "--auto-approve",
        "--max-turns",
        str(max_turns),
        "--output",
        "streaming",
        "--output-dir",
        str(out_dir),
    ]
    import os

    run_env = {**os.environ, **(env or {})}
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
                        print(line, end="")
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
                        print(f"  [vibe tool] {summary}")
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
                        print(f"\n{answer}\n")
                    answer_gen = root.start_observation(
                        as_type="generation", name=config.VIBE_MODEL_ALIAS, model=config.MISTRAL_MODEL, output=answer
                    )
            returncode = proc.wait()
            export_path = out_dir / "export.json"
            export = json.loads(export_path.read_text()) if export_path.exists() else {}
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
                    "vibe_session_id": export.get("session_id"),
                    "steps": export.get("steps"),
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
    }
