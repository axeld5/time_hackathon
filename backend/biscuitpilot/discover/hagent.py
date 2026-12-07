"""
Shared runner of the H Company web agent (`h/web-surfer-flash`) and the log of agent calls.

`run(task, schema, root, ...)` streams one H session under the current Langfuse observation `root` (one span
per page visited / reasoning step) and returns (result, steps). `log_call(...)` records every call of an H
tool (`bp discover`, `bp fetch-series`) in `agent_calls`, keyed by the Langfuse session (BP_SESSION_ID), so
a tuning run can report how many web-agent calls its tuner made.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pandas as pd

from .. import tracing

AGENT = "h/web-surfer-flash"
VIBE_MAX_TIME_S = 200  # Vibe's shell tool times out after 300 s: keep an H call (+ download) under it


def max_time(requested: float) -> float:
    """Seconds allowed for one H session (capped at 300; at VIBE_MAX_TIME_S when the tuner calls it)."""
    cap = VIBE_MAX_TIME_S if tracing.env("BP_AGENT") == "vibe" else 300
    return max(30.0, min(float(requested), cap))


def describe_event(event) -> tuple[str, str] | None:
    data = getattr(event, "data", None)
    kind = getattr(data, "kind", None) if data is not None else None
    d = data.model_dump() if hasattr(data, "model_dump") else {}
    if kind == "observation_event":
        meta = d.get("metadata") or {}
        return "page", f"{meta.get('title') or ''} {meta.get('url') or ''}".strip()
    if kind == "policy_event":
        text = d.get("content") or d.get("reasoning_content") or ""
        return ("thinking", str(text).strip()[:500]) if text else None
    if event.type == "AgentErrorEvent":
        return "error", str(d.get("error"))
    return None


def run(task: str, schema, root, log=lambda *a: None, max_time_s: float = 300, max_steps: int = 40):
    """One H session answering `task` with the Pydantic `schema`; spans under `root`. -> (result, steps)."""
    from hai_agents import Client

    client = Client()  # HAI_API_KEY from .env
    session = client.start_session(
        agent=AGENT,
        messages=task,
        answer_schema=schema,
        max_steps=max_steps,
        max_time_s=max_time(max_time_s),
        idle_timeout_s=None,
    )
    log(f"H session {session.id} started with {AGENT}")
    root.update(metadata={"h_session_id": session.id})
    steps = 0
    try:
        for event in session.stream(until="terminal"):
            line = describe_event(event)
            if line:
                steps += 1
                log(f"  [{line[0]}] {line[1][:160]}")
                root.start_observation(
                    name=line[0], output=line[1], level="ERROR" if line[0] == "error" else "DEFAULT"
                ).end()
        result = session.wait_for_completion()
    finally:
        status = str(getattr(session.status(), "status", ""))
        if status and not any(s in status for s in ("completed", "failed", "timed_out", "interrupted")):
            session.cancel()
            log(f"(H session cancelled, was {status})")
    return result, steps


def agent_name() -> str:
    return tracing.env("BP_AGENT") or ("vibe" if tracing.env("BP_SESSION_ID") else "human")


def log_call(tool: str, query: str, status: str, result: str, trace_id: str | None, session_id: str) -> None:
    """One row in `agent_calls` (never fails the caller)."""
    try:
        from .. import db

        db.insert_df(
            "agent_calls",
            pd.DataFrame(
                [
                    {
                        "call_id": f"h-{uuid.uuid4().hex[:10]}",
                        "ts": datetime.now(timezone.utc).replace(tzinfo=None),
                        "session_id": session_id,
                        "agent": agent_name(),
                        "tool": tool,
                        "query": query[:1000],
                        "status": status,
                        "result": result[:1000],
                        "trace_id": trace_id or "",
                    }
                ]
            ),
        )
    except Exception:  # noqa: BLE001
        pass
