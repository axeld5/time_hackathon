"""
`bp loop`: the whole tuning loop in one command, for several targets and one or more rounds.

    bp loop --targets demand,price,volume [--parallel] [--rounds 2] [--max-turns 45] [--time-limit 1500]
            [--max-price 1]

Per round:
1. `screen-vars` for every target whose screening is stale (none for the current history start, an older
   cutoff, or a catalogue series fetched / a variable derived since the last screening). Deterministic, no LLM.
2. `tune` each target (Vibe + Mistral Large 4), one after the other or, with `--parallel`, all at once: the
   Vibe sessions share ONE `bp worker` (one model, one database client, one cache) in this process. If Vibe
   stops without freezing, `tune` freezes the best margin-compliant set itself (source=auto).
3. After each freeze, the holdout eval of the frozen set (inside `tune`, Timestral-209M by default).
4. Round k+1's prompt ends with a validation-only summary of rounds 1..k per target (tuner/memory.py: best
   sets, what was tried and dropped, derived and fetched series, failed commands); with `--resume`, round 1's
   prompt starts from the latest recorded run of each target the same way. The holdout scores of
   step 3 never enter it: memory.RoundInfo carries no holdout field and the summary reads no holdout table.
After the last round: `variables-report` (reports/variables.md) and `leaderboard` (reports/leaderboard.md,
.csv) once.

Prints one JSON summary line; exit code 0 when every target of the last round froze a set and got its holdout
eval.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pandas as pd

from .. import config, db, screening
from . import leaderboard, memory, run, worker


def screening_stale(target: str) -> str | None:
    """Why `target`'s screening must be re-run, or None when it is current."""
    latest = screening.latest(target)
    if latest.empty:
        return f"no screening with the history from {config.HISTORY_START}"
    if latest["cutoff"].iloc[0] != screening.screening_cutoff():
        return f"screening cutoff {latest['cutoff'].iloc[0]} != {screening.screening_cutoff()}"
    screened_at = pd.Timestamp(latest["screened_at"].max()).tz_localize(None)
    for what, sql in (
        ("series fetched", "SELECT max(ts) AS ts FROM {db}.fetched_series"),
        ("variable derived", "SELECT max(created_at) AS ts FROM {db}.derived_variables"),
    ):
        df = db.query_df(sql)
        if len(df) and pd.notna(df["ts"].iloc[0]):
            last = pd.Timestamp(df["ts"].iloc[0]).tz_localize(None)
            if last > screened_at:
                return f"{what} at {last} after the screening of {screened_at}"
    return None


RUN_KEYS = (
    "target",
    "session_id",
    "exit_reason",
    "freeze_source",
    "turns",
    "duration_s",
    "cost_usd",
    "val_score",
    "val_baseline",
    "holdout",
    "margin_flags",
    "audit",
    "langfuse_url",
    "error",
    "holdout_error",
    "auto_freeze_error",
)


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "loop":
        argv = argv[1:]
    p = run.options_parser("bp loop")
    p.add_argument("--targets", default=",".join(config.TARGETS), help="comma-separated (default: all)")
    p.add_argument("--parallel", action="store_true", help="tune the targets at the same time (one worker)")
    p.add_argument("--rounds", type=int, default=1, help="tuning rounds; each round sees the previous ones")
    p.add_argument("--skip-screen", action="store_true", help="never re-run screen-vars")
    p.add_argument(
        "--resume",
        action="store_true",
        help="start from the latest recorded run of each target: its validation-only summary opens the prompt",
    )
    args = p.parse_args(argv)
    targets = [t.strip() for t in args.targets.split(",") if t.strip()]
    unknown = [t for t in targets if t not in config.TARGETS]
    if unknown or not targets or args.rounds < 1:
        print(json.dumps({"event": "error", "error": f"unknown target(s) {unknown} or --rounds < 1"}))
        return 2

    db.init_schema()
    notes: dict[str, list[str]] = {t: [] for t in targets}  # per target: the summaries of the past rounds
    if args.resume:
        for t in targets:
            if (prev := memory.last_run(t)) is not None:
                notes[t].append(memory.summary(prev))
    rounds, screened = [], {}
    with worker.serving() as w:
        for k in range(1, args.rounds + 1):
            for t in targets:
                reason = None if args.skip_screen else screening_stale(t)
                if reason:
                    print(f"[loop] round {k}: screen-vars {t}: {reason}", flush=True)
                    screened[f"{k}:{t}"] = screening.run(t)["run_id"]
            opts = [
                replace(
                    run.options(args, t), write_report=False, memory="\n\n".join(notes[t]), round=k, rounds=args.rounds
                )
                for t in targets
            ]
            print(
                f"[loop] round {k}/{args.rounds}: worker {w.url}; tuning {', '.join(targets)}"
                f"{' in parallel' if args.parallel else ''}",
                flush=True,
            )
            if args.parallel:
                with ThreadPoolExecutor(max_workers=len(opts)) as pool:
                    results = list(pool.map(lambda o: _safe_tune(o, w), opts))
            else:
                results = [_safe_tune(o, w) for o in opts]
            rounds.append(results)
            for r in results:  # validation-only memory for the next round (never r["holdout"])
                if r.get("session_id"):
                    notes[r["target"]].append(memory.summary(memory.RoundInfo.of(r)))

    from ..forecast import report

    report_path = report.write()
    board = leaderboard.write()
    summary = {
        "event": "result",
        "targets": targets,
        "screened": screened,
        "rounds": [
            [{k: r.get(k) for k in RUN_KEYS} | {"frozen_vars": (r.get("frozen") or {}).get("vars")} for r in results]
            for results in rounds
        ],
        "variables_report": str(report_path),
        "leaderboard": {k: str(v) for k, v in board.items()},
    }
    summary["runs"] = summary["rounds"][-1]
    print(json.dumps(summary, ensure_ascii=False, default=str))
    return 0 if all(r.get("frozen") and not r.get("holdout_error") for r in rounds[-1]) else 1


def _safe_tune(opts: run.TuneOptions, w: worker.Worker) -> dict:
    """`run.tune`, with a crash turned into a summary (the other targets go on)."""
    try:
        return run.tune(opts, w)
    except Exception as e:  # noqa: BLE001 - one target failing must not lose the others' results
        return {"target": opts.target, "error": f"{type(e).__name__}: {e}"}
