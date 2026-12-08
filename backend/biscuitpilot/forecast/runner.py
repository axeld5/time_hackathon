"""
Timestral forecasts.

- `forecast(target, variables, decision, horizon, model)` -> long DataFrame
  (series_id, period, p10, p50, p90, actual), only the periods from the decision on (the nowcast steps
  of a target published late are dropped, see features.py).
- `bp forecast [--target T] [--model M]`: live run from config.LIVE_DECISION for every target,
  using each target's frozen config (fallback: history only), written to `forecasts` (kind='live').
"""

from __future__ import annotations

import argparse
import json
import os
import uuid
from datetime import datetime, timezone
from functools import lru_cache

os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")  # an expired stored HF token causes 401s
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")  # plain HTTPS download (xet CAS can be blocked)
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

import numpy as np
import pandas as pd

from .. import config, db, tracing
from . import features
from .folds import as_date


@lru_cache(maxsize=2)
def load_model(name: str):
    from timestral import TimestralForecaster

    try:  # cached weights: no network round-trip
        return TimestralForecaster.from_pretrained(name, token=False, local_files_only=True)
    except Exception:
        return TimestralForecaster.from_pretrained(name, token=False)


def predict(inputs: dict, model: str | None = None) -> dict[str, np.ndarray]:
    """Run Timestral on `features.build_inputs` output -> {'p10','p50','p90'} arrays (B, H) over the
    scored periods (the first `n_nowcast` predicted steps are dropped)."""
    import torch

    f = load_model(model or config.TIMESTRAL_TUNING_MODEL)
    H = len(inputs["future_index"])
    kwargs = {}
    if inputs.get("past_covariates") is not None:
        kwargs["past_covariates"] = inputs["past_covariates"]
    if inputs.get("known_covariates") is not None:
        kwargs["known_covariates"] = inputs["known_covariates"]
    with torch.no_grad():
        fc = f.forecast(inputs["context"], prediction_length=H, **kwargs)
    skip = int(inputs.get("n_nowcast", 0))
    return {
        k: fc.quantile(q)[:, 0, skip:].cpu().numpy().astype(float)
        for k, q in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9))
    }


def _left_pad(x: np.ndarray | None, n: int) -> np.ndarray | None:
    """Prepend `n` missing (NaN, masked by Timestral) steps on the time axis."""
    if x is None or n == 0:
        return x
    return np.concatenate([np.full((*x.shape[:-1], n), np.nan, dtype=x.dtype), x], axis=-1)


def _stack_left_padded(parts: list[dict], key: str) -> np.ndarray | None:
    """Stack `key` of several inputs on the batch axis, left-padding to the longest context."""
    T = max(p["context"].shape[-1] for p in parts)
    arrays = [_left_pad(p[key], T - p["context"].shape[-1]) for p in parts]
    return None if arrays[0] is None else np.concatenate(arrays, axis=0)


MAX_BATCH_ROWS = 128  # series stacked in one model call: compute-bound on CPU, small batches are fastest


def _chunks(idx: list[int], inputs_list: list[dict]) -> list[list[int]]:
    """Split a group of inputs so that one model call stacks at most MAX_BATCH_ROWS series."""
    out, cur, rows = [], [], 0
    for i in idx:
        b = inputs_list[i]["context"].shape[0]
        if cur and rows + b > MAX_BATCH_ROWS:
            out.append(cur)
            cur, rows = [], 0
        cur.append(i)
        rows += b
    return out + ([cur] if cur else [])


def predict_many(inputs_list: list[dict], model: str | None = None) -> list[dict[str, np.ndarray]]:
    """`predict` for several `build_inputs` (the validation folds of one experiment, or of many variable sets
    in `bp search`) in as few model calls as possible: inputs with the same NUMBER of past and known covariates,
    horizon and nowcast steps are stacked on the batch axis (each row is forecast independently: which
    covariate sits in which channel does not matter across rows), shorter contexts left-padded with missing
    values (Timestral masks them: same forecasts to ~1e-7), at most MAX_BATCH_ROWS rows per call."""
    out: list[dict[str, np.ndarray] | None] = [None] * len(inputs_list)
    groups: dict[tuple, list[int]] = {}
    for i, x in enumerate(inputs_list):
        layout = (len(x["past_names"]), len(x["known_names"]), len(x["future_index"]), int(x["n_nowcast"]))
        groups.setdefault(layout, []).append(i)
    for idx in (chunk for group in groups.values() for chunk in _chunks(group, inputs_list)):
        if len(idx) == 1:
            out[idx[0]] = predict(inputs_list[idx[0]], model)
            continue
        parts = [inputs_list[i] for i in idx]
        merged = {
            **{key: _stack_left_padded(parts, key) for key in ("context", "past_covariates", "known_covariates")},
            "future_index": parts[0]["future_index"],
            "n_nowcast": parts[0]["n_nowcast"],
        }
        preds = predict(merged, model)
        start = 0
        for i, p in zip(idx, parts):
            b = p["context"].shape[0]
            out[i] = {k: v[start : start + b] for k, v in preds.items()}
            start += b
    return out  # type: ignore[return-value]


def to_frame(inputs: dict, preds: dict[str, np.ndarray]) -> pd.DataFrame:
    rows = []
    act = inputs.get("actuals")
    for b, sid in enumerate(inputs["series_ids"]):
        for h, p in enumerate(inputs["scored_index"]):
            rows.append(
                {
                    "series_id": sid,
                    "period": p.date(),
                    "p10": preds["p10"][b, h],
                    "p50": preds["p50"][b, h],
                    "p90": preds["p90"][b, h],
                    "actual": float(act[b, h]) if act is not None and np.isfinite(act[b, h]) else np.nan,
                }
            )
    return pd.DataFrame(rows)


def forecast(
    target: str, variables: list[str], decision, horizon: int = config.HORIZON, model: str | None = None
) -> pd.DataFrame:
    """Forecast `target` from `decision` with covariates `variables`."""
    inputs = features.build_inputs(target, list(variables), as_date(decision), horizon)
    return to_frame(inputs, predict(inputs, model))


def frozen_config(target: str) -> dict | None:
    df = db.query_df(
        "SELECT target, vars, rationale, run_id, langfuse_trace_id, frozen_at, metric, history_start "
        "FROM {db}.frozen_configs FINAL "
        "WHERE target = {t:String} ORDER BY frozen_at DESC LIMIT 1",
        {"t": target},
    )
    if df.empty:
        return None
    r = df.iloc[0]
    return {
        "target": target,
        "vars": [str(v) for v in r["vars"]],
        "rationale": r["rationale"],
        "run_id": r["run_id"],
        "langfuse_trace_id": r["langfuse_trace_id"],
        "frozen_at": str(r["frozen_at"]),
        "metric": r["metric"] or "wape",
        "history_start": pd.Timestamp(r["history_start"]).date(),
    }


def forecast_rows(
    df: pd.DataFrame, *, run_id: str, kind: str, target: str, decision, model: str, vars_: list[str], method: str
) -> pd.DataFrame:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return pd.DataFrame(
        {
            "run_id": run_id,
            "kind": kind,
            "target": target,
            "series_id": df["series_id"].astype(str),
            "decision_period": as_date(decision),
            "period": df["period"],
            "p10": df["p10"].astype(float),
            "p50": df["p50"].astype(float),
            "p90": df["p90"].astype(float),
            "model": model,
            "config_vars": [list(vars_)] * len(df),
            "method": method,
            "created_at": now,
        }
    )


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "forecast":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp forecast", description="Live Timestral forecast with frozen configs")
    p.add_argument(
        "--target", choices=list(config.TARGETS), action="append", help="target(s) to forecast (default: all)"
    )
    p.add_argument("--model", default=config.TIMESTRAL_FINAL_MODEL)
    p.add_argument("--horizon", type=int, default=config.HORIZON)
    args = p.parse_args(argv)

    targets = args.target or list(config.TARGETS)
    decision = config.LIVE_DECISION
    run_id = f"live-{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:6]}"
    lf = tracing.langfuse()
    summary = []
    with tracing.session(
        os.environ.get("BP_SESSION_ID") or tracing.new_session_id("forecast"),
        "bp-forecast-live",
        tags=["forecast", "live"],
        metadata={"run_id": run_id},
    ):
        with lf.start_as_current_observation(
            as_type="span",
            name="bp forecast (live)",
            input={"targets": targets, "decision_period": str(decision), "model": args.model, "horizon": args.horizon},
        ) as root:
            trace_id = lf.get_current_trace_id()
            for target in targets:
                cfg = frozen_config(target)
                vars_ = cfg["vars"] if cfg else []
                method = "timestral_frozen" if cfg else "timestral_history_only"
                with lf.start_as_current_observation(
                    as_type="span", name=f"forecast:{target}", input={"vars": vars_, "frozen": bool(cfg)}
                ) as span:
                    try:
                        df = forecast(target, vars_, decision, args.horizon, args.model)
                    except ValueError as e:  # e.g. a frozen var no longer available
                        span.update(level="WARNING", status_message=str(e))
                        vars_, method = [], "timestral_history_only"
                        df = forecast(target, vars_, decision, args.horizon, args.model)
                    db.insert_df(
                        "forecasts",
                        forecast_rows(
                            df,
                            run_id=run_id,
                            kind="live",
                            target=target,
                            decision=decision,
                            model=args.model,
                            vars_=vars_,
                            method=method,
                        ),
                    )
                    first = df[df["period"] == df["period"].min()]
                    info = {
                        "target": target,
                        "method": method,
                        "vars": vars_,
                        "series": int(df["series_id"].nunique()),
                        "rows": len(df),
                        "first_period_p50_total": round(float(first["p50"].sum()), 3),
                    }
                    span.update(output=info)
                    summary.append(info)
            root.update(output=summary)
    lf.flush()
    print(
        json.dumps(
            {
                "run_id": run_id,
                "decision_period": str(decision),
                "model": args.model,
                "targets": summary,
                "langfuse_url": tracing.trace_url(trace_id),
            },
            ensure_ascii=False,
        )
    )
    return 0
