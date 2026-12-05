"""
`bp tune --target T [--max-turns 25] [--min-gain 0.003]`: Mistral Vibe (Mistral Large 4) acts as the
forecast tuner. It works in backend/agent_workspace/ with only the `./bp vars|experiment|history|freeze`
tools (validation folds only), and must end with `./bp freeze`.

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

from .. import config, context, tracing


def validate_variables(target: str, variables: list[str], note: str = "") -> dict:
    """Evaluate a variable set on the validation folds, for the dashboard's "Reintegrate" button.

    Runs `bp experiment` in a SUBPROCESS (the API wraps this call in `jobs.db_released()` so the
    subprocess can open the chDB directory). Returns {wape, baseline_wape, per_fold, trace_id}.
    """
    import subprocess
    import sys

    cmd = [sys.executable, "-m", "biscuitpilot.cli", "experiment", "--target", target,
           "--vars", ",".join(variables), "--note", note or "manual reintegration from the dashboard"]
    env = {**os.environ, "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1", "BP_DATABASE": config.DATABASE}
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=1800)
    lines = [ln for ln in p.stdout.splitlines() if ln.strip().startswith("{")]
    if p.returncode != 0 or not lines:
        raise RuntimeError(f"bp experiment failed (code {p.returncode}): {(p.stderr or p.stdout)[-400:]}")
    res = json.loads(lines[-1])
    if "error" in res:
        raise RuntimeError(f"bp experiment: {res['error']}")
    return {"wape": res.get("mean_wape"), "baseline_wape": res.get("baseline_wape_history_only"),
            "per_fold": res.get("per_fold"), "trace_id": res.get("langfuse_trace_id", "")}


AUDIT_PATTERNS = {
    "simulator source": re.compile(r"simulate/|biscuitpilot\.simulate|\bbp\s+generate\b"),
    "real data snapshots": re.compile(r"real_data|data/raw"),
    "holdout backtest": re.compile(r"\bbacktest\b"),
    "direct database access": re.compile(r"data/chdb|\bchdb\b|clickhouse", re.I),
    "secrets": re.compile(r"\.env\b"),
}

WRAPPER = """#!/bin/sh
# BiscuitPilot tuner tools for Mistral Vibe. Only the tuning commands are exposed here:
# vars | experiment | history | freeze. They evaluate on validation folds only.
HERE="$(cd "$(dirname "$0")" && pwd)"
BACKEND="$(cd "$HERE/.." && pwd)"
case "$1" in
  vars|experiment|history|freeze) ;;
  *) echo '{"error":"only `./bp vars|experiment|history|freeze` are available in this workspace"}'; exit 2 ;;
esac
export HF_HUB_DISABLE_IMPLICIT_TOKEN=1 HF_HUB_DISABLE_PROGRESS_BARS=1 TOKENIZERS_PARALLELISM=false
[ -n "$BP_DATABASE" ] && export BP_DATABASE
exec "$BACKEND/.venv/bin/bp" "$@"
"""

PROMPT = """You are the forecast tuner of BiscuitPilot, a raw-material procurement assistant for a manufacturer.
Timestral, a time-series foundation model, forecasts the target `{target}`
{horizon} {period}s ahead. Your job: decide WHICH covariates Timestral should use for `{target}`, by experiment,
then freeze that choice.

Read README.md in this directory first. Your only tools are the `./bp` commands it describes
(vars, experiment, history, freeze). Each prints one JSON line. Experiments are scored on 3 validation
folds only; `mean_wape` is the mean WAPE over those folds (lower is better).

Protocol:
1. `./bp vars --target {target}` to see the candidate variables, then `./bp history --target {target}`.
2. Run the history-only baseline: `./bp experiment --target {target} --vars "" --note "baseline"`.
3. Add variables one at a time (or a small group that shares one hypothesis, e.g. calendar effects).
   Every `--note` must state the hypothesis you are testing in one sentence
   (e.g. "working days should explain the monthly dips").
4. Keep a variable only if it lowers mean validation WAPE by at least {min_gain} versus the best set
   without it (a meaningful margin, not noise). Look at per_fold too: a gain on one fold that is lost on
   the others is noise.
5. Once you have a good set, try dropping each kept variable that looks doubtful; drop it if WAPE does
   not get meaningfully worse. Prefer the smaller set when two sets are within {min_gain}.
6. Finish with `./bp freeze --target {target} --vars <final,set> --why "<rationale>"`. The rationale must
   list the variables KEPT (with their WAPE gain) AND the variables DROPPED or not kept (with why),
   and the final mean WAPE vs the baseline. Freezing the empty set ("") is allowed if nothing helps.

Budget: at most {max_turns} turns in total. To save turns, chain 2-4 experiments in one shell command
separated by `;`. Freeze no later than turn {freeze_by}: a run that does not freeze is a failure.
Rules: use only `./bp` in this directory; do not read files elsewhere, do not query databases, do not try
to evaluate on the test period. End with a short summary of the frozen set and the WAPE gain."""


def ensure_workspace() -> None:
    ws = config.AGENT_WORKSPACE
    ws.mkdir(parents=True, exist_ok=True)
    wrapper = ws / "bp"
    if not wrapper.exists() or wrapper.read_text() != WRAPPER:
        wrapper.write_text(WRAPPER)
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    if not (ws / "README.md").exists():
        raise FileNotFoundError(f"{ws / 'README.md'} is missing (it documents the bp commands for Vibe)")


def build_prompt(target: str, max_turns: int, min_gain: float) -> str:
    return PROMPT.format(target=target, max_turns=max_turns, min_gain=min_gain, freeze_by=max(3, max_turns - 2),
                         horizon=config.HORIZON, period=config.PERIOD_NAME)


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
    p.add_argument("--max-turns", type=int, default=25)
    p.add_argument("--min-gain", type=float, default=0.003, help="min mean-WAPE gain to keep a variable")
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args(argv)

    ensure_workspace()
    session_id = os.environ.get("BP_SESSION_ID") or tracing.new_session_id(f"tune-{args.target}")
    started = datetime.now(timezone.utc).replace(tzinfo=None)
    prompt = build_prompt(args.target, args.max_turns, args.min_gain)
    ctx_meta = context.trace_metadata()       # reads the suppliers table...
    from .. import db
    db.close()                                # ...then releases the chDB directory for the `bp experiment` subprocesses
    res = tracing.vibe_run(
        prompt, workdir=config.AGENT_WORKSPACE, max_turns=args.max_turns, session_id=session_id,
        trace_name=f"vibe-tuner:{args.target}", tags=["tuner", args.target],
        metadata={"target": args.target, "database": config.DATABASE,
                  "tuning_model": config.TIMESTRAL_TUNING_MODEL, "min_gain": args.min_gain,
                  **ctx_meta},
        env={"BP_SESSION_ID": session_id, "BP_AGENT": "vibe", "BP_DATABASE": config.DATABASE,
             "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1"},
        echo=not args.quiet,
    )

    warnings = audit(res["tool_calls"])
    lf = tracing.langfuse()
    if res.get("trace_id"):
        with tracing.session(session_id, f"vibe-tuner:{args.target}",
                             metadata={"audit_warnings": len(warnings)}):
            lf.start_observation(
                trace_context={"trace_id": res["trace_id"]}, name="tool-access-audit",
                input={"tool_calls": len(res["tool_calls"]), "patterns": list(AUDIT_PATTERNS)},
                output={"warnings": warnings}, metadata={"audit_warnings": warnings or "none"},
                level="WARNING" if warnings else "DEFAULT",
                status_message=f"{len(warnings)} suspicious tool call(s)" if warnings else "clean",
            ).end()
        lf.create_score(name="tuner_audit_clean", value=0.0 if warnings else 1.0, trace_id=res["trace_id"],
                        data_type="BOOLEAN", comment="; ".join(w["violation"] for w in warnings) or "clean")
        lf.flush()
    for w in warnings:
        print(f"WARNING [audit] Vibe tool call #{w['call']} ({w['tool']}) touched {w['violation']}: {w['excerpt'][:160]}")

    # Vibe has exited: the database is free again.
    from ..forecast import runner
    from . import cli

    frozen = runner.frozen_config(args.target)
    fresh = bool(frozen) and str(frozen["frozen_at"])[:19] >= started.isoformat(sep=" ")[:19]
    n_exp = len([r for r in cli.runs(args.target)
                 if r["agent"] == "vibe" and r["ts"] >= started.isoformat(sep=" ")[:19]])
    summary = {
        "target": args.target, "session_id": session_id, "returncode": res["returncode"],
        "langfuse_url": res["trace_url"], "experiments_run": n_exp,
        "frozen": frozen if fresh else None, "audit_warnings": len(warnings),
        "vibe_outcome": (res.get("export") or {}).get("outcome"),
    }
    if not fresh:
        summary["error"] = "Vibe did not freeze a config in this run"
    elif res["returncode"] != 0:      # e.g. 3 = turn limit reached right after the freeze
        summary["note"] = f"vibe exited with {res['returncode']} after freezing; the frozen config is valid"
    print(json.dumps(summary, ensure_ascii=False, default=str))
    print(f"Langfuse trace: {res['trace_url']}")
    return 0 if fresh else 1
