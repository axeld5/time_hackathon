"""
`bp loop`: the whole tuning loop in one command, for several targets.

    bp loop --targets demand,price,volume [--parallel] [--max-turns 45] [--time-limit 1500] [--max-price 2]

1. `screen-vars` for every target whose screening is stale (none for the current history start, an older
   cutoff, or a catalogue series fetched since the last screening). Deterministic, no LLM.
2. `tune` each target (Vibe + Mistral Large 4), one after the other or, with `--parallel`, all at once: the
   Vibe sessions share ONE `bp worker` (one model, one database client, one cache) in this process.
3. After each freeze, the holdout eval of the frozen set (inside `tune`, Timestral-209M by default).
4. `variables-report` (reports/variables.md) and `leaderboard` (reports/leaderboard.md, .csv) once.

Prints one JSON summary line; exit code 0 when every target froze a set and got its holdout eval.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pandas as pd

from .. import config, db, screening
from . import leaderboard, run, worker


def screening_stale(target: str) -> str | None:
    """Why `target`'s screening must be re-run, or None when it is current."""
    latest = screening.latest(target)
    if latest.empty:
        return f"no screening with the history from {config.HISTORY_START}"
    if latest["cutoff"].iloc[0] != screening.screening_cutoff():
        return f"screening cutoff {latest['cutoff'].iloc[0]} != {screening.screening_cutoff()}"
    screened_at = pd.Timestamp(latest["screened_at"].max()).tz_localize(None)
    fetched = db.query_df("SELECT max(ts) AS ts FROM {db}.fetched_series")
    if len(fetched) and pd.notna(fetched["ts"].iloc[0]):
        last_fetch = pd.Timestamp(fetched["ts"].iloc[0]).tz_localize(None)
        if last_fetch > screened_at:
            return f"series fetched at {last_fetch} after the screening of {screened_at}"
    return None


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "loop":
        argv = argv[1:]
    p = run.options_parser("bp loop")
    p.add_argument("--targets", default=",".join(config.TARGETS), help="comma-separated (default: all)")
    p.add_argument("--parallel", action="store_true", help="tune the targets at the same time (one worker)")
    p.add_argument("--skip-screen", action="store_true", help="never re-run screen-vars")
    args = p.parse_args(argv)
    targets = [t.strip() for t in args.targets.split(",") if t.strip()]
    unknown = [t for t in targets if t not in config.TARGETS]
    if unknown or not targets:
        print(json.dumps({"event": "error", "error": f"unknown target(s) {unknown}; one of {list(config.TARGETS)}"}))
        return 2

    db.init_schema()
    screened = {}
    for t in targets:
        reason = None if args.skip_screen else screening_stale(t)
        if reason:
            print(f"[loop] screen-vars {t}: {reason}", flush=True)
            screened[t] = screening.run(t)["run_id"]

    opts = [replace(run.options(args, t), write_report=False) for t in targets]
    with worker.serving() as w:
        print(
            f"[loop] worker {w.url}; tuning {', '.join(targets)}{' in parallel' if args.parallel else ''}", flush=True
        )
        if args.parallel:
            with ThreadPoolExecutor(max_workers=len(opts)) as pool:
                results = list(pool.map(lambda o: _safe_tune(o, w), opts))
        else:
            results = [_safe_tune(o, w) for o in opts]

    from ..forecast import report

    report_path = report.write()
    board = leaderboard.write()
    summary = {
        "event": "result",
        "targets": targets,
        "screened": screened,
        "runs": [
            {
                k: r.get(k)
                for k in (
                    "target",
                    "session_id",
                    "exit_reason",
                    "turns",
                    "duration_s",
                    "cost_usd",
                    "val_score",
                    "val_baseline",
                    "holdout",
                    "margin_flags",
                    "langfuse_url",
                    "error",
                    "holdout_error",
                )
            }
            | {"frozen_vars": (r.get("frozen") or {}).get("vars")}
            for r in results
        ],
        "variables_report": str(report_path),
        "leaderboard": {k: str(v) for k, v in board.items()},
    }
    print(json.dumps(summary, ensure_ascii=False, default=str))
    return 0 if all(r.get("frozen") and not r.get("holdout_error") for r in results) else 1


def _safe_tune(opts: run.TuneOptions, w: worker.Worker) -> dict:
    """`run.tune`, with a crash turned into a summary (the other targets go on)."""
    try:
        return run.tune(opts, w)
    except Exception as e:  # noqa: BLE001 - one target failing must not lose the others' results
        return {"target": opts.target, "error": f"{type(e).__name__}: {e}"}
