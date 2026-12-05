"""
`bp discover [--query "..."] [--max-time 300] [--dry-run]`: the H Company web agent
(`h/web-surfer-flash`, a cloud browser agent) searches the web for dated external signals relevant to
the manufacturer's suppliers and demand (business profile injected by the harness), with source URLs and announcement dates, and inserts
them into `external_signals` (discovered_by='h-agent').

`announced_on` is the leakage control: a signal becomes a usable (known-future) covariate only for
decisions on or after that date. Signals without a parseable announcement date are dropped.
The run is traced in Langfuse (one span per page visited / reasoning step, plus the final answer).
"""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import date, datetime, timezone

import pandas as pd
from pydantic import BaseModel, Field

from .. import config, context, refdata, tracing

AGENT = "h/web-surfer-flash"

SCOPES = ["all", *sorted({m.material_id for m in refdata.materials()}), *config.CHANNELS]

# Generic template: the harness injects the business profile (context.render_profile). It must NOT name
# the company nor any specific event we hope the agent finds (prompt overfitting / circular discovery).
TASK_TEMPLATE = """Find dated, real-world external events from {start_year} to {end_year} that could affect the
raw-material supply, purchase prices, logistics or sales of the manufacturer described below.

{profile}

Consider any kind of event: supply shocks (harvests, weather, disease), commodity price movements,
logistics or transport disruptions, regulatory changes, and local or seasonal events near the production
site or in its sales channels. Search broadly; do not assume which events exist.
For EACH event give: a short snake_case `name` (same name for the same recurring event), when it starts
and ends (YYYY-MM-DD), the date it was first publicly announced or reported (`announced_on`, YYYY-MM-DD,
as stated on the source page), the scope (one of: {scopes}), a value (1 for an on/off event,
or the size of the effect, e.g. 0.3 for +30%), a one-sentence description and the URL of the source page
you read. Only report what you saw on the pages you opened, not from memory. 4 to 10 events."""


def build_task(query: str | None = None, ctx: dict | None = None) -> str:
    """Prompt for the H agent = generic template + injected profile (+ the user's optional focus)."""
    task = TASK_TEMPLATE.format(
        start_year=config.HISTORY_START.year,
        end_year=config.LIVE_DECISION.year,
        profile=context.render_profile(ctx),
        scopes=", ".join(SCOPES),
    )
    return task + (f"\nFocus requested by the user: {query}" if query else "")


class Signal(BaseModel):
    name: str = Field(description="short snake_case identifier, same for recurring events")
    kind: str = Field(description="supply_shock | price | logistics | event | demand")
    description: str = Field(description="one sentence")
    start_date: str = Field(description="YYYY-MM-DD, first day the event has an effect")
    end_date: str = Field(description="YYYY-MM-DD, last day the event has an effect")
    announced_on: str = Field(description="YYYY-MM-DD, date it was first publicly announced or reported")
    scope: str = Field(description=f"one of: {', '.join(SCOPES)}")
    value: float = Field(default=1.0, description="1 for an on/off event, or the relative effect size")
    source_url: str = Field(description="URL of the page that reports it")


class Signals(BaseModel):
    signals: list[Signal]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", s.strip().lower()).strip("_") or "signal"


def _date(s: str) -> date | None:
    try:
        return date.fromisoformat(str(s).strip()[:10])
    except ValueError:
        return None


def to_rows(signals: list[Signal]) -> tuple[pd.DataFrame, list[str]]:
    rows, skipped = [], []
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for s in signals:
        start, end, ann = _date(s.start_date), _date(s.end_date), _date(s.announced_on)
        if not (start and ann):
            skipped.append(f"{s.name}: missing start_date/announced_on")
            continue
        end = end or start
        if end < start:
            start, end = end, start
        scope = s.scope.strip().lower()
        name = _slug(s.name)
        rows.append(
            {
                "signal_id": f"h-{name}-{start.isoformat()}",
                "name": name,
                "kind": _slug(s.kind or "event"),
                "start_period": config.period_of(start),
                "end_period": config.period_of(end),
                "value": float(s.value or 1.0),
                "scope": scope if scope in SCOPES else "all",
                "announced_on": ann,
                "source_url": s.source_url,
                "discovered_by": "h-agent",
                "description": s.description,
                "created_at": now,
            }
        )
    return pd.DataFrame(rows), skipped


def _describe(event) -> tuple[str, str] | None:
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


def discover(
    query: str | None = None, max_time_s: float = 300, max_steps: int = 40, dry_run: bool = False, echo: bool = True
) -> dict:
    from hai_agents import Client

    ctx = context.business_context()
    task = build_task(query, ctx)
    log = (lambda *a: print(*a, flush=True)) if echo else (lambda *a: None)
    lf = tracing.langfuse()
    sid = os.environ.get("BP_SESSION_ID") or tracing.new_session_id("discover")
    with tracing.session(sid, "h-agent-discover", tags=["h-agent", AGENT, "discover"]):
        with lf.start_as_current_observation(
            as_type="agent",
            name="h-agent discover",
            input=task,
            metadata={"agent": AGENT, "max_time_s": max_time_s, **context.trace_metadata(ctx)},
        ) as root:
            trace_id = lf.get_current_trace_id()
            client = Client()  # HAI_API_KEY from .env
            session = client.start_session(
                agent=AGENT,
                messages=task,
                answer_schema=Signals,
                max_steps=max_steps,
                max_time_s=min(max_time_s, 300),
                idle_timeout_s=None,
            )
            log(f"H session {session.id} started with {AGENT}")
            root.update(metadata={"h_session_id": session.id})
            steps = 0
            try:
                for event in session.stream(until="terminal"):
                    line = _describe(event)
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
            answer = result.answer if isinstance(result.answer, Signals) else None
            if answer is None:
                out = {
                    "error": str(result.error_code or getattr(result, "error", "") or "no answer"),
                    "outcome": str(result.outcome),
                }
                root.update(output=out, level="ERROR")
            else:
                df, skipped = to_rows(answer.signals)
                if not dry_run and len(df):
                    from .. import db

                    db.insert_df("external_signals", df)
                out = {
                    "outcome": str(result.outcome),
                    "steps": steps,
                    "inserted": 0 if dry_run else len(df),
                    "skipped": skipped,
                    "signals": [
                        {
                            k: str(v)
                            for k, v in r.items()
                            if k in ("name", "scope", "start_period", "end_period", "announced_on", "source_url")
                        }
                        for r in df.to_dict("records")
                    ],
                }
                root.update(output={"answer": answer.model_dump(), **out})
    lf.flush()
    out["langfuse_url"] = tracing.trace_url(trace_id)
    return out


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "discover":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp discover", description="H agent: discover dated external signals")
    p.add_argument("--query", default=None, help="extra focus (short) or a full replacement task (long)")
    p.add_argument("--max-time", type=float, default=300, help="seconds, capped at 300")
    p.add_argument("--dry-run", action="store_true", help="do not insert into external_signals")
    args = p.parse_args(argv)
    out = discover(args.query, args.max_time, dry_run=args.dry_run)
    print(json.dumps(out, ensure_ascii=False, default=str))
    return 0 if "error" not in out else 1
