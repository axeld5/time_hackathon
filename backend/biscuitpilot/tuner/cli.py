"""
Tools of the forecast tuner (used by Mistral Vibe through the `bp` wrapper, or by a human).

    bp vars       --target T                          # variables available at the earliest validation fold
    bp experiment --target T --vars a,b --note "why"  # mean metrics over ALL validation folds (Timestral-28M)
    bp history    --target T                          # past experiments + frozen config
    bp freeze     --target T --vars a,b --why "..."   # freeze the config used by backtest / live

`experiment`, `history` and `freeze` take `--metric {wape,wql,mase}`: the tuning criterion that
`score`, `delta_vs_baseline` and "best" refer to. Default: $BP_METRIC (set by `bp tune --metric`), else
config.tuning_metric(target) (`mase` for volume, `wape` otherwise; see config.TUNING_METRICS).

Outputs are compact JSON on stdout. These commands can only ever evaluate on
config.VALIDATION_DECISIONS: there is no option to choose a decision period, and every fold goes through
`folds.assert_tuning_allowed` (the holdout is unreachable from here).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .. import config, db, tracing
from ..forecast import features, folds, metrics, runner

AUTO_BASELINE = "auto-baseline"


def _r(x, n=4):
    return None if x is None or not np.isfinite(x) else round(float(x), n)


def _out(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str))


def _parse_vars(s: str | None) -> list[str]:
    if not s:
        return []
    return list(dict.fromkeys(v.strip() for v in s.split(",") if v.strip() and v.strip().lower() != "none"))


def _agent() -> str:
    return os.environ.get("BP_AGENT") or ("vibe" if os.environ.get("BP_SESSION_ID") else "human")


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def resolve_metric(target: str, metric: str | None = None) -> str:
    m = (metric or os.environ.get("BP_METRIC") or config.tuning_metric(target)).strip().lower()
    if m not in config.TUNING_METRICS:
        raise ValueError(f"unknown metric {m!r}; expected one of {list(config.TUNING_METRICS)}")
    return m


def _score(run: dict, metric: str) -> float:
    v = run.get(f"mean_{metric}")
    return float("inf") if v is None or not np.isfinite(v) else float(v)


# --------------------------------------------------------------------------- core
def list_variables(target: str) -> list[dict]:
    return features.available_variables(target, folds.earliest_fold())


def tunable_variables(target: str) -> set[str]:
    """Registry variables available at any validation fold (never looks past the last fold)."""
    out = set()
    for d in folds.validation_folds():
        out |= {v["name"] for v in features.available_variables(target, d)}
    return out


def unknown_variables(target: str, variables: list[str]) -> list[str]:
    """Names that are neither registry variables available at a validation fold nor catalogue series
    (`bp search-vars`) published at a validation fold."""
    known = tunable_variables(target)
    return [
        v
        for v in variables
        if v not in known and not any(features.catalogue_variable(v, target, d) for d in folds.validation_folds())
    ]


def evaluate(
    target: str, variables: list[str], model: str | None = None, horizon: int = config.HORIZON, lf=None
) -> dict:
    """Forecast every validation fold with `variables`; per-fold and mean metrics."""
    model = model or config.TIMESTRAL_TUNING_MODEL
    unknown = unknown_variables(target, variables)
    if unknown:
        raise ValueError(
            f"unknown variables for {target}: {unknown}. Run `bp vars --target {target}` or "
            f"`bp search-vars --target {target}`."
        )
    per_fold = []
    for fold in folds.validation_folds(horizon):
        folds.assert_tuning_allowed(fold, horizon)
        used = [v for v in variables if features.is_available(target, v, fold)]  # not yet published = absent
        inputs = features.build_inputs(target, used, fold, horizon)
        preds = runner.predict(inputs, model)
        act = inputs["actuals"]
        if act is None:
            raise RuntimeError(f"no actuals for fold {fold}")
        m = metrics.summarize(act, preds["p10"], preds["p50"], preds["p90"], history=metrics.context_history(inputs))
        row = {
            "fold": str(fold),
            "wape": _r(m["wape"]),
            "bias": _r(m["bias"]),
            "coverage": _r(m["coverage"], 3),
            "wql": _r(m["wql"]),
            "mase": _r(m["mase"], 3),
        }
        if used != variables:
            row["vars_used"] = used
        per_fold.append(row)
        if lf is not None:
            lf.start_observation(name=f"fold {fold}", input={"vars": used, "model": model}, output=row).end()
    return {
        "mean_wape": _r(np.mean([f["wape"] for f in per_fold])),
        "bias": _r(np.mean([f["bias"] for f in per_fold])),
        "coverage": _r(np.mean([f["coverage"] for f in per_fold]), 3),
        "mean_wql": _r(np.nanmean([f["wql"] for f in per_fold])),
        "mean_mase": _r(np.nanmean([f["mase"] for f in per_fold]), 3),
        "per_fold": per_fold,
    }


def _write_rows(
    run_id: str, target: str, variables: list[str], res: dict, note: str, agent: str, trace_id: str | None
) -> None:
    ts = _now()
    db.insert_df(
        "forecast_experiments",
        pd.DataFrame(
            [
                {
                    "run_id": run_id,
                    "ts": ts,
                    "target": target,
                    "fold": folds.as_date(f["fold"]),
                    "vars": list(variables),
                    "wape": float(f["wape"]),
                    "bias": float(f["bias"]),
                    "coverage": float(f["coverage"]),
                    "note": note,
                    "agent": agent,
                    "langfuse_trace_id": trace_id or "",
                    "wql": float(f.get("wql", float("nan"))),
                    "mase": float(f.get("mase", float("nan"))),
                    "history_start": config.HISTORY_START,
                }
                for f in res["per_fold"]
            ]
        ),
    )


def experiments_df(target: str, history_start=None) -> pd.DataFrame:
    """Experiments of `target` run with the context starting at `history_start` (default: the current
    config.HISTORY_START; experiments of another context length are not comparable)."""
    df = db.query_df(
        "SELECT run_id, ts, fold, vars, wape, bias, coverage, wql, mase, note, agent, langfuse_trace_id "
        "FROM {db}.forecast_experiments WHERE target = {t:String} AND history_start = {hs:Date} ORDER BY ts",
        {"t": target, "hs": folds.as_date(history_start or config.HISTORY_START)},
    )
    if not df.empty:
        df["vars"] = df["vars"].map(lambda v: [str(x) for x in v])
    return df


def runs(target: str, history_start=None) -> list[dict]:
    """One entry per experiment run (mean over its folds), oldest first, for one context start."""
    df = experiments_df(target, history_start)
    if df.empty:
        return []
    n_folds = len(config.VALIDATION_DECISIONS)
    out = []
    for run_id, g in df.groupby("run_id", sort=False):
        if len(g) < n_folds:
            continue
        first = g.iloc[0]
        out.append(
            {
                "run_id": run_id,
                "ts": str(first["ts"])[:19],
                "vars": first["vars"],
                "mean_wape": _r(g["wape"].mean()),
                "mean_wql": _r(g["wql"].mean()),
                "mean_mase": _r(g["mase"].mean(), 3),
                "bias": _r(g["bias"].mean()),
                "coverage": _r(g["coverage"].mean(), 3),
                "note": first["note"],
                "agent": first["agent"],
                "langfuse_trace_id": first["langfuse_trace_id"],
            }
        )
    return sorted(out, key=lambda r: r["ts"])


def baseline(target: str, lf=None) -> dict:
    """Mean validation metrics of the history-only model (cached as experiment rows):
    {'wape', 'wql', 'mase'}."""
    base = [r for r in runs(target) if not r["vars"]]
    if base:
        r = base[-1]
    else:
        res = evaluate(target, [], lf=lf)
        _write_rows(
            f"exp-{uuid.uuid4().hex[:10]}",
            target,
            [],
            res,
            "baseline history-only (auto)",
            AUTO_BASELINE,
            lf.get_current_trace_id() if lf else None,
        )
        r = res
    return {m: r[f"mean_{m}"] for m in config.TUNING_METRICS}


def baseline_wape(target: str, lf=None) -> float:
    return baseline(target, lf)["wape"]


def run_experiment(target: str, variables: list[str], note: str = "", metric: str | None = None) -> dict:
    metric = resolve_metric(target, metric)
    lf = tracing.langfuse()
    run_id = f"exp-{uuid.uuid4().hex[:10]}"
    agent = _agent()
    sid = os.environ.get("BP_SESSION_ID") or tracing.new_session_id("exp")
    with tracing.session(
        sid,
        f"bp-experiment:{target}",
        tags=["experiment", target, agent],
        metadata={"run_id": run_id, "metric": metric},
    ):
        with lf.start_as_current_observation(
            as_type="span",
            name=f"experiment:{target}",
            input={
                "target": target,
                "vars": variables,
                "note": note,
                "metric": metric,
                "model": config.TIMESTRAL_TUNING_MODEL,
                "folds": [str(d) for d in config.VALIDATION_DECISIONS],
            },
        ) as span:
            trace_id = lf.get_current_trace_id()
            res = evaluate(target, variables, lf=lf)
            _write_rows(run_id, target, variables, res, note, agent, trace_id)
            base = {m: res[f"mean_{m}"] for m in config.TUNING_METRICS} if not variables else baseline(target, lf=lf)
            deltas = {
                m: _r(res[f"mean_{m}"] - base[m]) if None not in (res[f"mean_{m}"], base[m]) else None
                for m in config.TUNING_METRICS
            }
            out = {
                "run_id": run_id,
                "target": target,
                "vars": variables,
                "metric": metric,
                "score": res[f"mean_{metric}"],
                "baseline_history_only": base,
                "delta_vs_baseline": deltas[metric],
                "deltas_vs_baseline": deltas,
                "mean_wape": res["mean_wape"],
                "baseline_wape_history_only": base["wape"],
                "bias": res["bias"],
                "coverage": res["coverage"],
                "mean_wql": res["mean_wql"],
                "mean_mase": res["mean_mase"],
                "per_fold": res["per_fold"],
            }
            span.update(output=out)
    lf.flush()
    out["langfuse_trace_id"] = trace_id
    return out


def history(target: str, limit: int = 60, metric: str | None = None) -> dict:
    metric = resolve_metric(target, metric)
    rs = runs(target)
    cfg = runner.frozen_config(target)
    rs = [{k: v for k, v in r.items() if k != "langfuse_trace_id"} for r in rs]
    base = next((r for r in reversed(rs) if not r["vars"]), None)
    best = min(rs, key=lambda r: _score(r, metric), default=None)
    return {
        "target": target,
        "metric": metric,
        "baseline_history_only": base and {m: base[f"mean_{m}"] for m in config.TUNING_METRICS},
        "baseline_wape_history_only": base and base["mean_wape"],
        "best": best and {k: best[k] for k in ("run_id", "vars", f"mean_{metric}")},
        "experiments": rs[-limit:],
        "frozen": cfg and {k: cfg.get(k) for k in ("vars", "rationale", "frozen_at", "metric")},
    }


def freeze(target: str, variables: list[str], why: str, metric: str | None = None) -> dict:
    metric = resolve_metric(target, metric)
    if not why.strip():
        raise ValueError(f"--why is required: list the variables kept AND dropped, with their {metric} effect")
    unknown = unknown_variables(target, variables)
    if unknown:
        raise ValueError(f"unknown variables for {target}: {unknown}")
    match = [r for r in runs(target) if sorted(r["vars"]) == sorted(variables)]
    if not match:
        raise ValueError("no experiment was run with exactly these variables; run `bp experiment` with them first")
    best = min(match, key=lambda r: _score(r, metric))
    lf = tracing.langfuse()
    sid = os.environ.get("BP_SESSION_ID") or tracing.new_session_id("freeze")
    with tracing.session(sid, f"bp-freeze:{target}", tags=["freeze", target, _agent()]):
        with lf.start_as_current_observation(
            as_type="span", name=f"freeze:{target}", input={"vars": variables, "why": why}
        ) as span:
            trace_id = lf.get_current_trace_id()
            db.insert_df(
                "frozen_configs",
                pd.DataFrame(
                    [
                        {
                            "target": target,
                            "vars": list(variables),
                            "rationale": why,
                            "run_id": best["run_id"],
                            "langfuse_trace_id": trace_id or "",
                            "frozen_at": _now(),
                            "metric": metric,
                            "history_start": config.HISTORY_START,
                        }
                    ]
                ),
            )
            out = {
                "frozen": True,
                "target": target,
                "vars": variables,
                "metric": metric,
                f"mean_{metric}": best[f"mean_{metric}"],
                "mean_wape": best["mean_wape"],
                "experiment_run_id": best["run_id"],
            }
            span.update(output=out)
    lf.flush()
    out["langfuse_url"] = tracing.trace_url(trace_id)
    return out


# --------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    cmd = argv[0] if argv and argv[0] in ("vars", "experiment", "history", "freeze") else None
    if cmd is None:
        _out({"error": "usage: bp vars|experiment|history|freeze --target T ..."})
        return 2
    p = argparse.ArgumentParser(prog=f"bp {cmd}")
    p.add_argument("--target", required=True, choices=list(config.TARGETS))
    if cmd in ("experiment", "history", "freeze"):
        p.add_argument(
            "--metric",
            choices=list(config.TUNING_METRICS),
            default=None,
            help="tuning criterion (default: $BP_METRIC, else the target's default in config)",
        )
    if cmd in ("experiment", "freeze"):
        p.add_argument("--vars", default="", help="comma-separated variable names ('' = history only)")
    if cmd == "experiment":
        p.add_argument("--note", default="", help="hypothesis being tested")
    if cmd == "freeze":
        p.add_argument("--why", required=True, help="rationale: kept and dropped variables")
    if cmd == "history":
        p.add_argument("--limit", type=int, default=60)
    args = p.parse_args(argv[1:])
    try:
        if cmd == "vars":
            _out(list_variables(args.target))
        elif cmd == "experiment":
            _out(run_experiment(args.target, _parse_vars(args.vars), args.note, args.metric))
        elif cmd == "history":
            _out(history(args.target, args.limit, args.metric))
        else:
            _out(freeze(args.target, _parse_vars(args.vars), args.why, args.metric))
    except (ValueError, folds.HoldoutAccessError) as e:
        _out({"error": str(e), "type": type(e).__name__})
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
