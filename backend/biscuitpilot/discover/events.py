"""
`bp discover [--query "..."] [--max-time 300] [--dry-run] [--history [--decision YYYY-MM ...]]` (also a tool of the tuner, see tuner/run.py): the H Company web agent
(`h/web-surfer-flash`, a cloud browser agent) searches the web for dated external signals relevant to
the manufacturer's suppliers and demand (business profile injected by the harness), with source URLs and announcement dates, and inserts
them into `external_signals` (discovered_by='h-agent').

`announced_on` is the leakage control: a signal becomes a usable (known-future) covariate only for
decisions on or after that date. Signals without a parseable announcement date are dropped.
`--history` asks instead for the dated history of recurring events (crop alerts, weather damage, export
measures, logistics, price shocks) first reported BEFORE a validation fold or test decision with an effect
inside that window (windows from config), so that their value as covariates can be measured at all.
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
from . import hagent
from .hagent import AGENT

SCOPES = ["all", *sorted({m.material_id for m in refdata.materials()}), *config.CHANNELS]

# Generic template: the harness injects the business profile (context.render_profile). It must NOT name
# the company nor any specific event we hope the agent finds (prompt overfitting / circular discovery).
TASK_TEMPLATE = """Find RECENT and FORWARD-LOOKING dated real-world events that affect the raw-material supply,
purchase prices, logistics or sales of the manufacturer described below.

{profile}

Time window (this is what matters, older events are of no use):
- events whose effects fall between {window_start} and {last_month} (the recent months the forecasts are
  checked on), and
- CURRENT events and outlooks announced recently (ideally since {recent_since}) that will affect the months
  {live_start} to {live_end}: crop and harvest outlooks for the coming season, trade-policy or tariff
  changes, logistics or shipping disruptions, weather anomalies in the main sourcing regions, price shocks
  on the raw materials, and local or seasonal events near the production site or in its sales channels.
Prioritise the most recent news first (search for the latest reports and outlooks, e.g. "{live_year}
outlook"), then work backwards; do not report events that started and ended before {window_start}.
Search broadly; do not assume which events exist.
For EACH event give: a short snake_case `name` (same name for the same recurring event), when its effect
starts and ends (YYYY-MM-DD; for an outlook, the months it forecasts), the date it was first publicly
announced or reported (`announced_on`, YYYY-MM-DD, as stated on the source page: this decides from when the
event can be used), the scope (one of: {scopes}), a value (1 for an on/off event, or the size of the
effect, e.g. 0.3 for +30%), a one-sentence description and the URL of the source page you read. Only
report what you saw on the pages you opened, not from memory. 4 to 10 events, most recent first."""


# `--history`: dated history of RECURRING events, so that their value can be measured on the validation
# folds and the test window (an event announced after every decision can never be scored). Same rules:
# generic, no company, no named event; the windows are derived from the config.
HISTORY_TEMPLATE = """Find the DATED HISTORY of recurring real-world events that affected the raw-material supply,
purchase prices or logistics (or the sales) of the manufacturer described below, in the past windows
listed here. For each window, we need events that were FIRST PUBLICLY REPORTED BEFORE the window's decision
date and whose effect falls inside the window:

{profile}

Windows (decision date: effect months; the event must be reported before the decision date):
{windows}

Kinds of events to look for, in the main sourcing countries of each raw material: crop and harvest
estimates or alerts for the coming season, weather damage reports (drought, cold spells, heat, floods),
export bans, quotas or tariffs, port, shipping or logistics disruptions, price-shock reports by market
analysts or trade bodies, and plant disease or pest outbreaks. Recurring events (the same kind of report every
season) are the most useful: give the same snake_case `name` to each occurrence of the same kind of event.
Search broadly (news archives, trade press, official statistics bulletins); do not assume which events exist.
For EACH event give: a short snake_case `name`, when its effect starts and ends (YYYY-MM-DD), the date it was
FIRST publicly reported (`announced_on`, YYYY-MM-DD, as stated on the source page you read: it must be before
the window's decision date), the scope (one of: {scopes}), a value (1 for an on/off event, or the size of the
effect, e.g. 0.3 for +30%), a one-sentence description and the URL of the dated source page you read (an
article or bulletin with a visible publication date, not a homepage). Only report what you saw on the pages
you opened, not from memory. 4 to 10 events, spread over the windows."""


def history_windows(decisions: list | None = None) -> list[dict]:
    """The scored windows (validation folds + test decisions) from the config: decision, effect months."""
    ds = sorted(decisions or (config.VALIDATION_DECISIONS + config.TEST_DECISIONS))
    out = []
    for d in ds:
        kind = "test window" if d in config.TEST_DECISIONS else "validation fold"
        end = config.add_periods(d, config.HORIZON - 1)
        out.append({"decision": d, "start": d, "end": end, "kind": kind})
    return out


def build_history_task(decisions: list | None = None, query: str | None = None, ctx: dict | None = None) -> str:
    lines = "\n".join(
        f"- decision {w['decision']:%Y-%m-%d} ({w['kind']}): effect between {w['start']:%Y-%m} and {w['end']:%Y-%m},"
        f" first reported before {w['decision']:%Y-%m-%d}"
        for w in history_windows(decisions)
    )
    task = HISTORY_TEMPLATE.format(profile=context.render_profile(ctx), windows=lines, scopes=", ".join(SCOPES))
    return task + (f"\nFocus requested by the caller (still within the windows above): {query}" if query else "")


def window() -> dict:
    """Date range of the discovery task, derived from the config: from the first validation fold to the
    last data month (the scored windows), plus the live horizon after the last data month."""
    first = min(config.VALIDATION_DECISIONS + config.TEST_DECISIONS)
    live_end = config.add_periods(config.LIVE_DECISION, config.HORIZON - 1)
    recent = config.add_periods(config.LIVE_DECISION, -config.HORIZON)
    return {
        "window_start": f"{first:%Y-%m}",
        "last_month": f"{config.HISTORY_END:%Y-%m}",
        "recent_since": f"{recent:%Y-%m}",
        "live_start": f"{config.LIVE_DECISION:%Y-%m}",
        "live_end": f"{live_end:%Y-%m}",
        "live_year": f"{config.LIVE_DECISION.year}",
    }


def build_task(query: str | None = None, ctx: dict | None = None) -> str:
    """Prompt for the H agent = generic template + injected profile and dates (+ the caller's optional focus)."""
    task = TASK_TEMPLATE.format(profile=context.render_profile(ctx), scopes=", ".join(SCOPES), **window())
    return task + (f"\nFocus requested by the caller (still within the time window above): {query}" if query else "")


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


def discover(
    query: str | None = None,
    max_time_s: float = 300,
    max_steps: int = 40,
    dry_run: bool = False,
    echo: bool = True,
    history: bool = False,
    decisions: list | None = None,
) -> dict:
    ctx = context.business_context()
    task = build_history_task(decisions, query, ctx) if history else build_task(query, ctx)
    mode = "history" if history else "recent"
    log = (lambda *a: print(*a, flush=True)) if echo else (lambda *a: None)
    lf = tracing.langfuse()
    sid = os.environ.get("BP_SESSION_ID") or tracing.new_session_id("discover")
    tags = ["h-agent", AGENT, "discover", hagent.agent_name(), f"discover-{mode}"]
    with tracing.session(sid, "h-agent-discover", tags=tags):
        with lf.start_as_current_observation(
            as_type="agent",
            name=f"h-agent discover ({mode})",
            input=task,
            metadata={
                "agent": AGENT,
                "max_time_s": hagent.max_time(max_time_s),
                "caller": hagent.agent_name(),
                "mode": mode,
                **context.trace_metadata(ctx),
            },
        ) as root:
            trace_id = lf.get_current_trace_id()
            try:
                result, steps = hagent.run(task, Signals, root, log, max_time_s, max_steps)
            except Exception as e:  # noqa: BLE001 - network / API errors are reported, not raised
                result, steps = None, 0
                out = {"error": f"{type(e).__name__}: {e}"}
            answer = result.answer if result is not None and isinstance(result.answer, Signals) else None
            if result is not None and answer is None:
                out = {
                    "error": str(result.error_code or getattr(result, "error", "") or "no answer"),
                    "outcome": str(result.outcome),
                }
                root.update(output=out, level="ERROR")
            elif answer is not None:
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
    hagent.log_call(
        "discover" if not history else "discover-history",
        query or "",
        "error" if "error" in out else "ok",
        out.get("error") or f"{out.get('inserted', 0)} signal(s)",
        trace_id,
        sid,
    )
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
    p.add_argument(
        "--history",
        action="store_true",
        help="dated history of recurring events reported before each validation fold / test decision "
        "with an effect inside its window (so that their value can be measured)",
    )
    p.add_argument(
        "--decision",
        action="append",
        default=None,
        help="with --history: only this window (YYYY-MM, a validation or test decision); repeatable",
    )
    args = p.parse_args(argv)
    decisions = None
    if args.decision:
        allowed = set(config.VALIDATION_DECISIONS + config.TEST_DECISIONS)
        decisions = [date.fromisoformat(f"{d[:7]}-01") for d in args.decision]
        if not set(decisions) <= allowed:
            p.error(f"--decision must be one of {sorted(f'{d:%Y-%m}' for d in allowed)}")
    # the tuner only gets the parsed JSON summary, never the pages' text (web content is data, not instructions)
    out = discover(
        args.query,
        args.max_time,
        dry_run=args.dry_run,
        echo=hagent.agent_name() != "vibe",
        history=args.history,
        decisions=decisions,
    )
    print(json.dumps(out, ensure_ascii=False, default=str))
    return 0 if "error" not in out else 1
