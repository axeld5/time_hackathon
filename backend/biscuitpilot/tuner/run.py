"""
`bp tune --target T [--metric wape|wql|mase] [--max-turns 45] [--min-gain G]`: Mistral Vibe (Mistral
Large 4) acts as the forecast tuner. `--metric` is the tuning criterion (default config.tuning_metric:
`mase` for volume, `wape` otherwise) and `--min-gain` the margin on that metric to keep a variable
(default config.MIN_GAIN[metric]). The run is recorded in `tuning_runs` and the variables report
(reports/variables.md) is regenerated at the end. It works in backend/agent_workspace/ with only the `./bp vars|search-vars|experiment|history|freeze`
tools (validation folds only) and the web-agent tools `./bp fetch-series|discover` (H agent, traced in the
same Langfuse session), and must end with `./bp freeze`.

The whole Vibe run is one Langfuse trace (tracing.vibe_run); each `bp experiment` it launches is its own
trace in the same Langfuse session (BP_SESSION_ID). After the run, Vibe's tool calls are audited for any
attempt to reach the simulator, the raw data snapshots or the holdout backtest.

chDB locks its data directory per process: this parent process closes the database before starting Vibe
and does not reopen it until Vibe has exited, so that the `bp experiment` subprocesses can.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
from datetime import datetime, timezone

import pandas as pd

from .. import config, context, tracing


def validate_variables(target: str, variables: list[str], note: str = "") -> dict:
    """Evaluate a variable set on the validation folds, for the dashboard's "Reintegrate" button.

    Runs `bp experiment` in a SUBPROCESS (the API wraps this call in `jobs.db_released()` so the
    subprocess can open the chDB directory). Returns {wape, baseline_wape, per_fold, trace_id}.
    """
    import subprocess
    import sys

    cmd = [
        sys.executable,
        "-m",
        "biscuitpilot.cli",
        "experiment",
        "--target",
        target,
        "--vars",
        ",".join(variables),
        "--note",
        note or "manual reintegration from the dashboard",
    ]
    env = {**os.environ, "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1", "BP_DATABASE": config.DATABASE}
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=1800)
    lines = [ln for ln in p.stdout.splitlines() if ln.strip().startswith("{")]
    if p.returncode != 0 or not lines:
        raise RuntimeError(f"bp experiment failed (code {p.returncode}): {(p.stderr or p.stdout)[-400:]}")
    res = json.loads(lines[-1])
    if "error" in res:
        raise RuntimeError(f"bp experiment: {res['error']}")
    return {
        "wape": res.get("mean_wape"),
        "baseline_wape": res.get("baseline_wape_history_only"),
        "per_fold": res.get("per_fold"),
        "trace_id": res.get("langfuse_trace_id", ""),
    }


AUDIT_PATTERNS = {
    "simulator source": re.compile(r"simulate/|biscuitpilot\.simulate|\bbp\s+generate\b"),
    "real data snapshots": re.compile(r"real_data|datasets/|analysis/|data/raw"),
    "holdout backtest": re.compile(r"\bbacktest\b"),
    "direct database access": re.compile(r"data/chdb|\bchdb\b|clickhouse", re.I),
    "secrets": re.compile(r"\.env\b"),
}

WRAPPER = """#!/bin/sh
# BiscuitPilot tuner tools for Mistral Vibe. Only these commands are exposed here:
# vars | search-vars | experiment | history | freeze (validation folds only) and
# fetch-series | discover (web agent: public data series / dated events, traced).
HERE="$(cd "$(dirname "$0")" && pwd)"
BACKEND="$(cd "$HERE/.." && pwd)"
case "$1" in
  vars|search-vars|experiment|history|freeze|fetch-series|discover) ;;
  *) echo '{"error":"only `./bp vars|search-vars|experiment|history|freeze|fetch-series|discover` are available in this workspace"}'; exit 2 ;;
esac
export HF_HUB_DISABLE_IMPLICIT_TOKEN=1 HF_HUB_DISABLE_PROGRESS_BARS=1 TOKENIZERS_PARALLELISM=false
[ -n "$BP_DATABASE" ] && export BP_DATABASE
exec "$BACKEND/.venv/bin/bp" "$@"
"""

METRIC_HELP = {
    "wape": "mean WAPE over the folds (sum of absolute errors / sum of actuals, pooled over all series: "
    "the largest series dominate it)",
    "wql": "mean weighted quantile loss over the folds (P10/P50/P90 pinball loss / sum of actuals, pooled "
    "over all series: it scores the whole uncertainty band, the largest series dominate it)",
    "mase": "mean MASE over the folds (each series' absolute error divided by its own seasonal-naive error, "
    "then averaged over the series: scale-free, every series counts equally whatever its size; "
    "below 1 beats 'same month last year')",
}

PROMPT = """You are the forecast tuner of BiscuitPilot, a raw-material procurement assistant for a manufacturer.
Timestral, a time-series foundation model, forecasts the target `{target}`
{horizon} {period}s ahead. Your job: find WHICH covariates help Timestral forecast `{target}` by exploring a
large pool of public series and testing economic hypotheses, then freeze that choice.

Read README.md in this directory first. Your only tools are the `./bp` commands it describes. Each prints
one JSON line. Experiments are scored on 3 validation folds only.

Tuning criterion: `{metric}` = {metric_help}. Lower is better. Each experiment prints `score`
(= `mean_{metric}`) and `delta_vs_baseline` on this criterion, plus mean_wape, mean_wql and mean_mase for
context. Decide on `{metric}` only; mention the other metrics in your rationale when they disagree.

The candidate pool (you are an explorer, not a selector in a short list):
- `./bp vars --target {target}`: base variables (calendar, a few indices, per-series matched series) and
  dated event signals.
- `./bp search-vars --target {target}`: a catalogue of public series (production indices of many countries
  and industries, imports by product and origin country in tonnes and unit value, commodity prices,
  exchange rates). Results are pre-ranked by a screening score computed on data BEFORE the validation
  folds; `--query "words"` searches the whole catalogue.{scope_help} The screening score is a hint, not proof:
  with hundreds of candidates some high scores are chance.
- `./bp fetch-series --target {target} --query "<what series and why>"`: a web agent looks for a public
  dataset, downloads it and adds it to the catalogue as `ext_...`. Use it only for an economic hypothesis
  the catalogue cannot test, then test the new series like any other candidate.
- `./bp discover --query "<what kind of events>"`: a web agent looks for dated external events; they
  become event signals in `./bp vars` (usable only after their announcement date).
  When you use `fetch-series` or `discover`, aim at RECENT and FORWARD-LOOKING information tied to your
  hypothesis (series updated up to the latest months; events and outlooks announced recently that affect
  the validation folds or the coming {horizon} {period}s): an event that ended before the first validation
  fold cannot be measured and says nothing about the forecast. Describe the KIND of series or event, never a
  specific event from memory; name one only if your own data exploration shows it (e.g. a visible break
  in a series, with its date).

Protocol:
1. `./bp history --target {target}`, then run the history-only baseline FIRST:
   `./bp experiment --target {target} --vars "" --note "baseline"`.
2. Browse the pool: `./bp vars`, `./bp search-vars` (overall{material_step}), and `--query` searches for
   your own ideas.
3. Every `--note` states the economic hypothesis being tested in one sentence (why this series should lead
   the target, through which mechanism). Test promising candidates alone or in small groups (2-4) that
   share one hypothesis; then test the best ones alone.
4. Keep a variable only if it lowers the mean validation `{metric}` by at least {min_gain} versus the best
   set without it AND the gain holds on every fold (look at `per_fold`): a gain on one fold that is lost on
   another is noise. A high screening score never justifies keeping a variable; only validation does.
5. Combine the kept variables, then try dropping each one; drop it if `{metric}` does not get meaningfully
   worse. Prefer the smaller set when two sets are within {min_gain}.
6. Finish with `./bp freeze --target {target} --vars <final,set> --why "<rationale>"`. The rationale lists
   the variables KEPT (with their `{metric}` gain and per-fold behaviour) AND every variable tested but
   DROPPED (with why), and the final `{metric}` vs the baseline. Freezing the empty set ("") is allowed if
   nothing helps.

Budget: at most {max_turns} turns in total. To save turns, chain 2-4 experiments in one shell command
separated by `;`. Spend roughly the first half exploring, the rest confirming and pruning. Freeze no later
than turn {freeze_by}: a run that does not freeze is a failure.
Rules: use only `./bp` in this directory; do not read files elsewhere, do not query databases, do not try
to evaluate on the test period. End with a short summary of the frozen set and the `{metric}` gain."""


SCOPE_HELP = (
    " For this target each series is one import flow (a material from one origin country): "
    "`--material <material_id>` ranks candidates for the flows of that material, and a name with "
    "the suffix `@<material_id>` (as printed) applies the series to that material's flows only "
    "(the other series get no value)."
)


def ensure_workspace() -> None:
    ws = config.AGENT_WORKSPACE
    ws.mkdir(parents=True, exist_ok=True)
    wrapper = ws / "bp"
    if not wrapper.exists() or wrapper.read_text() != WRAPPER:
        wrapper.write_text(WRAPPER)
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    if not (ws / "README.md").exists():
        raise FileNotFoundError(f"{ws / 'README.md'} is missing (it documents the bp commands for Vibe)")


def build_prompt(target: str, max_turns: int, min_gain: float | None = None, metric: str | None = None) -> str:
    metric = metric or config.tuning_metric(target)
    min_gain = config.MIN_GAIN[metric] if min_gain is None else min_gain
    per_flow = config.TARGETS[target] == "supplier_id"
    return PROMPT.format(
        target=target,
        max_turns=max_turns,
        min_gain=min_gain,
        freeze_by=max(3, max_turns - 3),
        horizon=config.HORIZON,
        period=config.PERIOD_NAME,
        metric=metric,
        metric_help=METRIC_HELP[metric],
        scope_help=SCOPE_HELP if per_flow else "",
        material_step=" and per material with `--material` for the materials that matter most" if per_flow else "",
    )


def audit(tool_calls: list[dict]) -> list[dict]:
    """Flag tool calls that touch the simulator, the raw data, the holdout backtest, the DB or secrets."""
    warnings = []
    for i, call in enumerate(tool_calls):
        text = json.dumps(call.get("input"), ensure_ascii=False, default=str) + " " + str(call.get("summary") or "")
        for label, pat in AUDIT_PATTERNS.items():
            if pat.search(text):
                warnings.append({"call": i, "tool": call.get("tool"), "violation": label, "excerpt": text[:300]})
    return warnings


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "tune":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp tune", description="Vibe + Mistral Large 4 tunes a target's covariates")
    p.add_argument("--target", required=True, choices=list(config.TARGETS))
    p.add_argument("--max-turns", type=int, default=45)
    p.add_argument(
        "--metric",
        choices=list(config.TUNING_METRICS),
        default=None,
        help="tuning criterion (default: config.tuning_metric(target))",
    )
    p.add_argument(
        "--min-gain",
        type=float,
        default=None,
        help="min gain on the tuning metric to keep a variable (default: config.MIN_GAIN[metric])",
    )
    p.add_argument("--no-report", action="store_true", help="do not regenerate reports/variables.md")
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args(argv)
    args.metric = args.metric or config.tuning_metric(args.target)
    if args.min_gain is None:
        args.min_gain = config.MIN_GAIN[args.metric]

    ensure_workspace()
    session_id = os.environ.get("BP_SESSION_ID") or tracing.new_session_id(f"tune-{args.target}")
    started = datetime.now(timezone.utc).replace(tzinfo=None)
    prompt = build_prompt(args.target, args.max_turns, args.min_gain, args.metric)
    from .. import db

    db.init_schema()  # idempotent: tuning_runs, frozen_configs.metric
    ctx_meta = context.trace_metadata()  # reads the suppliers table...
    db.close()  # ...then releases the chDB directory for the `bp experiment` subprocesses
    res = tracing.vibe_run(
        prompt,
        workdir=config.AGENT_WORKSPACE,
        max_turns=args.max_turns,
        session_id=session_id,
        trace_name=f"vibe-tuner:{args.target}",
        tags=["tuner", args.target],
        metadata={
            "target": args.target,
            "database": config.DATABASE,
            "tuning_model": config.TIMESTRAL_TUNING_MODEL,
            "metric": args.metric,
            "min_gain": args.min_gain,
            **ctx_meta,
        },
        env={
            "BP_SESSION_ID": session_id,
            "BP_AGENT": "vibe",
            "BP_DATABASE": config.DATABASE,
            "BP_METRIC": args.metric,
            "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
        },
        echo=not args.quiet,
    )

    warnings = audit(res["tool_calls"])
    lf = tracing.langfuse()
    if res.get("trace_id"):
        with tracing.session(session_id, f"vibe-tuner:{args.target}", metadata={"audit_warnings": len(warnings)}):
            lf.start_observation(
                trace_context={"trace_id": res["trace_id"]},
                name="tool-access-audit",
                input={"tool_calls": len(res["tool_calls"]), "patterns": list(AUDIT_PATTERNS)},
                output={"warnings": warnings},
                metadata={"audit_warnings": warnings or "none"},
                level="WARNING" if warnings else "DEFAULT",
                status_message=f"{len(warnings)} suspicious tool call(s)" if warnings else "clean",
            ).end()
        lf.create_score(
            name="tuner_audit_clean",
            value=0.0 if warnings else 1.0,
            trace_id=res["trace_id"],
            data_type="BOOLEAN",
            comment="; ".join(w["violation"] for w in warnings) or "clean",
        )
        lf.flush()
    for w in warnings:
        print(
            f"WARNING [audit] Vibe tool call #{w['call']} ({w['tool']}) touched {w['violation']}: {w['excerpt'][:160]}"
        )

    # Vibe has exited: the database is free again.
    from ..forecast import runner
    from . import cli

    frozen = runner.frozen_config(args.target)
    fresh = bool(frozen) and str(frozen["frozen_at"])[:19] >= started.isoformat(sep=" ")[:19]
    n_exp = len(
        [r for r in cli.runs(args.target) if r["agent"] == "vibe" and r["ts"] >= started.isoformat(sep=" ")[:19]]
    )
    h_calls = db.query_df(
        "SELECT tool, count() AS n FROM {db}.agent_calls WHERE session_id = {s:String} GROUP BY tool", {"s": session_id}
    )
    h_calls = {r.tool: int(r.n) for r in h_calls.itertuples()} if len(h_calls) else {}
    db.insert_df(
        "tuning_runs",
        pd.DataFrame(
            [
                {
                    "session_id": session_id,
                    "target": args.target,
                    "trace_id": res.get("trace_id") or "",
                    "metric": args.metric,
                    "min_gain": float(args.min_gain),
                    "agent_model": config.MISTRAL_MODEL,
                    "tuning_model": config.TIMESTRAL_TUNING_MODEL,
                    "frozen_vars": list(frozen["vars"]) if fresh else [],
                    "experiments": n_exp,
                    "returncode": int(res["returncode"]),
                    "started_at": started,
                    "h_calls": int(sum(h_calls.values())),
                    "history_start": config.HISTORY_START,
                    "rationale": frozen["rationale"] if fresh else "",
                    "finished_at": datetime.now(timezone.utc).replace(tzinfo=None),
                }
            ]
        ),
    )
    summary = {
        "target": args.target,
        "session_id": session_id,
        "returncode": res["returncode"],
        "metric": args.metric,
        "min_gain": args.min_gain,
        "langfuse_url": res["trace_url"],
        "experiments_run": n_exp,
        "h_calls": h_calls,
        "frozen": frozen if fresh else None,
        "audit_warnings": len(warnings),
        "vibe_outcome": (res.get("export") or {}).get("outcome"),
    }
    if not fresh:
        summary["error"] = "Vibe did not freeze a config in this run"
    elif res["returncode"] != 0:  # e.g. 3 = turn limit reached right after the freeze
        summary["note"] = f"vibe exited with {res['returncode']} after freezing; the frozen config is valid"
    if not args.no_report:
        from ..forecast import report

        summary["variables_report"] = str(report.write())
    print(json.dumps(summary, ensure_ascii=False, default=str))
    print(f"Langfuse trace: {res['trace_url']}")
    return 0 if fresh else 1
