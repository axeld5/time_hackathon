"""
What round k+1 of `bp loop --rounds N` learns from round k: a compact, VALIDATION-ONLY summary per target.

Built from the tables the agent's own tools already show (forecast_experiments, frozen_configs,
derived_variables, fetched_series, agent_calls) and from the worker's record of the session's failed
commands. It never reads `holdout_evals` or the `bp tune` summary (which carries the holdout scores): its
only inputs are the session id, its time window, the exit reason and the failures, passed one by one
(`RoundInfo`); `last_run` (for `bp loop --resume`) reads those same fields, and no score, from `tuning_runs`. tests/test_explore.py checks that no holdout number reaches a round-2 prompt.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .. import db
from . import cli

MAX_SETS = 5
MAX_DROPPED = 30
MAX_FAILURES = 8


@dataclass(frozen=True)
class RoundInfo:
    """The validation-side facts of one `bp tune` run (never its holdout scores)."""

    round: int
    target: str
    session_id: str
    started_at: str  # 'YYYY-MM-DD HH:MM:SS' UTC
    finished_at: str
    metric: str
    exit_reason: str
    freeze_source: str | None  # agent | auto | None (no freeze)
    failures: list[dict] = field(default_factory=list)

    @classmethod
    def of(cls, summary: dict) -> RoundInfo:
        """Only the allowed keys of a `run.tune` summary."""
        return cls(
            round=int(summary.get("round") or 1),
            target=summary["target"],
            session_id=summary.get("session_id", ""),
            started_at=summary.get("started_at", ""),
            finished_at=summary.get("finished_at", ""),
            metric=summary.get("metric", ""),
            exit_reason=str(summary.get("exit_reason", "")),
            freeze_source=summary.get("freeze_source"),
            failures=list(summary.get("failures") or []),
        )


def _fmt(x) -> str:
    return "n/a" if x is None or not np.isfinite(x) else f"{x:.4f}"


def _session_rows(table: str, columns: str, session_id: str) -> list[dict]:
    try:
        df = db.query_df(f"SELECT {columns} FROM {{db}}.{table} WHERE session_id = {{s:String}}", {"s": session_id})
    except Exception:  # noqa: BLE001 - a table missing in an old database
        return []
    return df.to_dict("records") if len(df) else []


def summary(info: RoundInfo) -> str:
    """Markdown lines summarising one round of one target, validation folds only."""
    metric = info.metric or cli.resolve_metric(info.target)
    runs = [
        r
        for r in cli.runs(info.target)
        if info.started_at <= r["ts"] <= (info.finished_at or "9999") and r["agent"] in ("vibe", "auto")
    ]
    base = cli.find_run(info.target, [])
    base_score = base and base[f"mean_{metric}"]
    label = f"Round {info.round}" if info.round else f"Previous run ({info.started_at[:16]} UTC)"
    lines = [f"{label} ({info.exit_reason}, {len(runs)} experiments):"]

    frozen = cli.runner.frozen_config(info.target)
    if frozen and str(frozen["frozen_at"])[:19] >= info.started_at:
        found = cli.find_run(info.target, list(frozen["vars"]))
        how = "frozen automatically (the agent did not freeze)" if info.freeze_source == "auto" else "frozen"
        lines.append(
            f"- {how}: {','.join(frozen['vars']) or 'history only'} "
            f"(validation {metric} {_fmt(found and found[f'mean_{metric}'])} vs history only {_fmt(base_score)})"
        )
    else:
        lines.append("- no freeze")

    ranked = sorted((r for r in runs if r["vars"]), key=lambda r: cli._score(r, metric))
    if ranked:
        lines.append(f"- best validation sets ({metric}, history only {_fmt(base_score)}):")
        for r in ranked[:MAX_SETS]:
            lines.append(f"  - {_fmt(r[f'mean_{metric}'])}: {','.join(r['vars'])}")
    kept = set(frozen["vars"]) if frozen else set()
    singles = {r["vars"][0]: r[f"mean_{metric}"] for r in runs if len(r["vars"]) == 1}
    tried = sorted({v for r in runs for v in r["vars"]} - kept)
    if tried:
        shown = sorted(tried, key=lambda v: singles.get(v, np.inf))[:MAX_DROPPED]
        parts = [f"{v} ({_fmt(singles[v])} alone)" if v in singles else v for v in shown]
        more = f" and {len(tried) - len(shown)} more" if len(tried) > len(shown) else ""
        lines.append(f"- tried, not kept: {', '.join(parts)}{more}")

    derived = _session_rows("derived_variables", "name, expr", info.session_id)
    if derived:
        lines.append("- derived: " + "; ".join(f"{d['name']} = {d['expr']}" for d in derived))
    fetched = _session_rows("fetched_series", "name, first_period, last_period", info.session_id)
    if fetched:
        lines.append("- fetched: " + "; ".join(f"{f['name']} ({str(f['first_period'])[:7]}..)" for f in fetched))
    calls = _session_rows("agent_calls", "tool, status, query", info.session_id)
    events = [c for c in calls if c["tool"] == "discover"]
    if events:
        lines.append("- discover: " + "; ".join(f"{c['status']}: {str(c['query'])[:80]}" for c in events[:3]))
    if info.failures:
        lines.append(f"- failed commands ({len(info.failures)}):")
        for f in info.failures[:MAX_FAILURES]:
            lines.append(f"  - {f['command']}: {' '.join(str(f.get('error', '')).split())[:200]}")
    return "\n".join(lines)


def last_run(target: str) -> RoundInfo | None:
    """The latest live `bp tune` run of `target` as round 0 (`bp loop --resume`): only its id, time window,
    metric, exit reason and whether its freeze was automatic are read (no score column)."""
    df = db.query_df(
        "SELECT session_id, started_at, finished_at, metric, exit_reason, rationale FROM {db}.tuning_runs "
        "WHERE target = {t:String} AND source = 'live' ORDER BY started_at DESC LIMIT 1",
        {"t": target},
    )
    if df.empty:
        return None
    r = df.iloc[0]
    from . import run

    return RoundInfo(
        round=0,
        target=target,
        session_id=str(r["session_id"]),
        started_at=str(r["started_at"])[:19],
        finished_at=str(r["finished_at"])[:19],
        metric=str(r["metric"]),
        exit_reason=str(r["exit_reason"]),
        freeze_source=run.freeze_source(str(r["rationale"])) if str(r["rationale"]) else None,
    )
