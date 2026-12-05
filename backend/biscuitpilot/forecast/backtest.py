"""
Frozen backtest on the untouched final holdout: decision config.HOLDOUT_DECISION, config.HORIZON periods
(2026-03..2026-08: the last 6 months observed for every target), final Timestral model.

    bp backtest [--target T] [--model M] [--decision YYYY-MM] [--force] [--no-report]

`--decision` (default: the holdout) must pass `folds.assert_backtest_allowed`: the holdout, or a window
overlapping no validation fold and no holdout window; in every case at least SEASON_LENGTH periods of
published context per target.

Run counter: each (target, window, context start) is backtested ONCE. A second run of the same window with
the same context (`history_start`) is refused unless --force (re-tuning does not unlock it); the number of
runs of each window is printed and shown in reports/variables.md.

Methods compared (per target, requires a frozen config from `bp freeze` / `bp tune`):
- seasonal_naive          : same month last year (point forecast, P10 = P50 = P90)
- timestral_history_only  : Timestral without covariates
- timestral_vibe          : Timestral with the variables frozen by the tuner
- timestral_enriched      : frozen variables + external signals (e.g. found by the H agent)
                            usable at the decision: verified, announced (and source page
                            published) on or before it (discover/signals.py)

Writes `forecasts` (kind='backtest', one `method` per series) and `backtests` (one row per method, with
`history_start` and the Langfuse trace id). The variables report is regenerated at the end.
"""

from __future__ import annotations

import argparse
import json
import os
import uuid
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .. import config, db, tracing
from . import features, folds, metrics, runner
from .folds import as_date

METHODS = ["seasonal_naive", "timestral_history_only", "timestral_vibe", "timestral_enriched"]


def seasonal_naive(inputs: dict, target: str) -> dict[str, np.ndarray]:
    """Same period last year (SEASON_LENGTH periods back), read from the published history only."""
    cut = inputs["future_index"][0].date()  # = decision - publication lag
    y = features.target_frame(target, config.HISTORY_START, cut)
    ids = inputs["series_ids"]
    lagged = [pd.Timestamp(config.add_periods(p, -config.SEASON_LENGTH)) for p in inputs["scored_index"]]
    vals = (
        (y.reindex(index=lagged, columns=ids) if not y.empty else pd.DataFrame(np.nan, index=lagged, columns=ids))
        .to_numpy(dtype=float)
        .T
    )
    return {"p10": vals, "p50": vals, "p90": vals}


def enriched_variables(target: str, frozen: list[str], decision) -> list[str]:
    extra = [
        v["name"]
        for v in features.available_variables(target, decision)
        if v["source"] == "external_signals" and v["name"] not in frozen
    ]
    return list(frozen) + extra


def window_runs(target: str, decision, history_start=None) -> int:
    """Number of backtest runs of `target` on the window starting `decision` (one context start, or all)."""
    where = "" if history_start is None else " AND history_start = {hs:Date}"
    df = db.query_df(
        "SELECT uniqExact(run_id) AS n FROM {db}.backtests WHERE target = {t:String} "
        "AND decision_period = {d:Date}" + where,
        {"t": target, "d": as_date(decision), "hs": history_start and as_date(history_start)},
    )
    return 0 if df.empty else int(df.iloc[0]["n"])


def run_target(target: str, cfg: dict, model: str, run_id: str, lf, decision=None) -> dict:
    d = folds.assert_backtest_allowed(decision or config.HOLDOUT_DECISION, config.HORIZON, [target])
    H = config.HORIZON
    frozen = cfg["vars"]
    plans = {
        "seasonal_naive": [],
        "timestral_history_only": [],
        "timestral_vibe": frozen,
        "timestral_enriched": enriched_variables(target, frozen, d),
    }
    results, frames = [], []
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for method, vars_ in plans.items():
        with lf.start_as_current_observation(
            as_type="span", name=f"{target}:{method}", input={"vars": vars_, "decision_period": str(d)}
        ) as span:
            inputs = features.build_inputs(target, vars_, d, H)
            if inputs["actuals"] is None:
                raise RuntimeError(f"no actuals over the backtest window from {d} for {target}")
            if method == "seasonal_naive":
                preds, used_model = seasonal_naive(inputs, target), "seasonal_naive"
            else:
                preds, used_model = runner.predict(inputs, model), model
            m = metrics.summarize(
                inputs["actuals"], preds["p10"], preds["p50"], preds["p90"], history=metrics.context_history(inputs)
            )
            res = {
                "method": method,
                "wape": m["wape"],
                "bias": m["bias"],
                "coverage": m["coverage"],
                "wql": m["wql"],
                "mase": m["mase"],
                "vars": vars_,
            }
            span.update(output=res)
            results.append(res)
            df = runner.to_frame(inputs, preds)
            frames.append(
                runner.forecast_rows(
                    df,
                    run_id=run_id,
                    kind="backtest",
                    target=target,
                    decision=d,
                    model=used_model,
                    vars_=vars_,
                    method=method,
                )
            )
    db.insert_df("forecasts", pd.concat(frames, ignore_index=True))
    db.insert_df(
        "backtests",
        pd.DataFrame(
            [
                {
                    "run_id": run_id,
                    "target": target,
                    "method": r["method"],
                    "decision_period": d,
                    "wape": float(r["wape"]),
                    "bias": float(r["bias"]),
                    "coverage": float(r["coverage"]),
                    "wql": float(r["wql"]),
                    "mase": float(r["mase"]),
                    "vars": list(r["vars"]),
                    "created_at": now,
                    "langfuse_trace_id": lf.get_current_trace_id() or "",
                    "history_start": config.HISTORY_START,
                }
                for r in results
            ]
        ),
    )
    return {"target": target, "decision_period": str(d), "frozen_vars": frozen, "methods": results}


def print_table(out: list[dict], decision=None) -> None:
    d = as_date(decision or config.HOLDOUT_DECISION)
    kind = "final holdout" if d in config.TEST_DECISIONS else "extra backtest window"
    print(f"\nBacktest — decision {d}, horizon {config.HORIZON} {config.PERIOD_NAME}s ({kind})")
    print(f"{'target':<8} {'method':<24} {'WAPE':>7} {'WQL':>7} {'MASE':>6} {'bias':>7} {'cov80':>6}  vars")
    for t in out:
        for r in t["methods"]:
            print(
                f"{t['target']:<8} {r['method']:<24} {r['wape']:>7.3f} {r['wql']:>7.3f} {r['mase']:>6.2f} "
                f"{r['bias']:>+7.3f} {r['coverage']:>6.2f}  "
                f"{','.join(r['vars']) or '-'}"
            )


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "backtest":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp backtest", description=__doc__.split("\n\n")[0])
    p.add_argument("--target", choices=list(config.TARGETS), action="append")
    p.add_argument("--model", default=config.TIMESTRAL_FINAL_MODEL)
    p.add_argument(
        "--decision",
        default=None,
        help="first month of the backtest window, YYYY-MM (default: the holdout, config.HOLDOUT_DECISION)",
    )
    p.add_argument("--force", action="store_true", help="re-run although this frozen config was already backtested")
    p.add_argument("--no-report", action="store_true", help="do not regenerate reports/variables.md")
    args = p.parse_args(argv)
    try:
        decision = folds.assert_backtest_allowed(
            as_date(f"{args.decision}-01" if args.decision and len(args.decision) == 7 else args.decision)
            if args.decision
            else config.HOLDOUT_DECISION
        )
    except ValueError as e:
        print(json.dumps({"error": str(e)}))
        return 1

    db.init_schema()  # idempotent migrations (e.g. backtests.langfuse_trace_id)
    targets = args.target or list(config.TARGETS)
    cfgs = {t: runner.frozen_config(t) for t in targets}
    missing = [t for t, c in cfgs.items() if c is None]
    if args.target and missing:
        print(json.dumps({"error": f"no frozen config for {missing}: run `bp tune --target T` (or bp freeze) first"}))
        return 1
    cfgs = {t: c for t, c in cfgs.items() if c is not None}
    if not cfgs:
        print(json.dumps({"error": "no frozen config for any target: run `bp tune` first"}))
        return 1
    for t in cfgs:
        n = window_runs(t, decision, config.HISTORY_START)
        if n and not args.force:
            print(
                json.dumps(
                    {
                        "error": f"{t}: window {decision} was already backtested {n} time(s) with the context "
                        f"from {config.HISTORY_START}. A test window is run once; pass --force to "
                        "re-run (the report counts every run)."
                    }
                )
            )
            return 1

    run_id = f"bt-{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:6]}"
    lf = tracing.langfuse()
    out = []
    window = "final-holdout" if decision in config.TEST_DECISIONS else "extra-window"
    with tracing.session(
        os.environ.get("BP_SESSION_ID") or tracing.new_session_id("backtest"),
        "bp-backtest",
        tags=["backtest", window, str(decision)],
        metadata={"run_id": run_id},
    ):
        with lf.start_as_current_observation(
            as_type="span",
            name=f"bp backtest {decision}",
            input={"targets": list(cfgs), "model": args.model, "decision_period": str(decision), "window": window},
        ) as root:
            trace_id = lf.get_current_trace_id()
            for t, c in cfgs.items():
                out.append(run_target(t, c, args.model, run_id, lf, decision))
            root.update(output=out)
    lf.flush()
    print_table(out, decision)
    res = {
        "run_id": run_id,
        "decision_period": str(decision),
        "window": window,
        "window_runs": {t: window_runs(t, decision) for t in cfgs},
        "skipped_no_frozen_config": missing,
        "langfuse_url": tracing.trace_url(trace_id),
    }
    if not args.no_report:
        from . import report

        res["variables_report"] = str(report.write())
    print(json.dumps(res))
    return 0
