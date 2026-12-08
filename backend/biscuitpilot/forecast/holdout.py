"""
`bp eval`: score a variable set on the holdout (config.TEST_DECISIONS: one 6-month window, or the same 6 months
tiled by a shorter BP_HORIZON, the scores then averaged over the windows like the validation folds), for
humans and for the tuning loop, never for the tuning agent.

    bp eval [--target T] [--vars a,b | --frozen] [--model 28M|209M] [--history-start YYYY-MM]
                                    # default: the frozen set of T (every target with one if no --target)
    bp eval --backfill reports/tuning_runs_2026-12-05.csv [--model 209M]

The hackathon is over, so the holdout is an evaluation set for the tuning loop itself: `bp tune` runs
`eval --frozen` with Timestral-209M after each freeze and posts the score to Langfuse; `bp leaderboard`
ranks the tuning runs on it. There is no run counter (unlike the former `bp backtest` rule).

The tuning agent stays blind to it: `eval` is not a `./bp` command of the agent workspace, `bp worker`
refuses it, the post-run audit flags any attempt, and the agent's tools (`history`, `experiment`, ...)
never read `holdout_evals`.

Each call scores three methods on the window (table `holdout_evals`, one row per method):
- seasonal_naive         : same month last year (backtest.seasonal_naive);
- timestral_history_only : Timestral without covariates;
- timestral_config       : Timestral with the evaluated set.
The window goes through `folds.assert_backtest_allowed` (published-context and overlap guards).

`--backfill FILE` re-scores past tuning runs (a CSV rebuilt from their Langfuse traces, one row per run) and
records them in `tuning_runs` (source = backfill) so the leaderboard starts with real numbers. Runs on another
database than the active one cannot be scored (their variables do not exist here): recorded, not evaluated.
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from enum import StrEnum
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config, db, tracing
from ..tuner import output
from . import backtest, features, folds, memo, metrics, runner
from .folds import as_date


class Method(StrEnum):
    SEASONAL_NAIVE = "seasonal_naive"
    HISTORY_ONLY = "timestral_history_only"
    CONFIG = "timestral_config"


class Source(StrEnum):
    AUTO = "auto"  # after a `bp tune` freeze
    MANUAL = "manual"  # `bp eval` by a human
    BACKFILL = "backfill"  # `bp eval --backfill`


MODELS = config.TIMESTRAL_MODELS


def model_id(name: str) -> str:
    """'28M' / '209M' or a full model id -> the model id."""
    return MODELS.get(name, name)


@dataclass(frozen=True)
class Scores:
    wape: float
    wql: float
    mase: float
    bias: float
    coverage: float

    def get(self, metric: str) -> float:
        return float(getattr(self, metric))


def _score(inputs: dict, preds: dict) -> Scores:
    m = metrics.summarize(
        inputs["actuals"], preds["p10"], preds["p50"], preds["p90"], history=metrics.context_history(inputs)
    )
    return Scores(**{k: float(m[k]) for k in ("wape", "wql", "mase", "bias", "coverage")})


def score(
    target: str, variables: list[str], model: str = config.TIMESTRAL_FINAL_MODEL, history_start: date | None = None
) -> dict[Method, Scores]:
    """Holdout scores of the three methods, averaged over the holdout windows (nothing written)."""
    hs = as_date(history_start or config.HISTORY_START)
    per_window: list[dict[Method, Scores]] = []
    with memo.active():
        for decision in config.TEST_DECISIONS:
            d = folds.assert_backtest_allowed(decision, config.HORIZON, [target])
            base = features.build_inputs(target, [], d, config.HORIZON, history_start=hs)
            if base["actuals"] is None:
                raise RuntimeError(f"no actuals over the holdout window from {d} for {target}")
            out = {
                Method.SEASONAL_NAIVE: _score(base, backtest.seasonal_naive(base, target)),
                Method.HISTORY_ONLY: _score(base, runner.predict(base, model)),
            }
            if variables:
                inputs = features.build_inputs(target, list(variables), d, config.HORIZON, history_start=hs)
                out[Method.CONFIG] = _score(inputs, runner.predict(inputs, model))
            else:
                out[Method.CONFIG] = out[Method.HISTORY_ONLY]
            per_window.append(out)
    return {m: _mean_scores([w[m] for w in per_window]) for m in Method}


def _mean_scores(scores: list[Scores]) -> Scores:
    if len(scores) == 1:
        return scores[0]
    return Scores(**{k: float(np.nanmean([getattr(s, k) for s in scores])) for k in Scores.__dataclass_fields__})


def run(
    target: str,
    variables: list[str],
    model: str = config.TIMESTRAL_FINAL_MODEL,
    source: Source = Source.MANUAL,
    tuning_session_id: str = "",
    history_start: date | None = None,
) -> dict:
    """Score and record (table `holdout_evals`); returns the eval summary (also a Langfuse trace)."""
    model = model_id(model)
    hs = as_date(history_start or config.HISTORY_START)
    eval_id = f"ev-{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:6]}"
    lf = tracing.langfuse()
    sid = tuning_session_id or tracing.env("BP_SESSION_ID") or tracing.new_session_id("eval")
    with tracing.session(sid, f"bp-eval:{target}", tags=["eval", "holdout", target, source.value]):
        with lf.start_as_current_observation(
            as_type="span",
            name=f"eval:{target}",
            input={"vars": variables, "model": model, "history_start": str(hs), "source": source.value},
        ) as span:
            trace_id = lf.get_current_trace_id() or ""
            scores = score(target, variables, model, hs)
            summary = {
                "eval_id": eval_id,
                "target": target,
                "vars": list(variables),
                "model": model,
                "decision_period": str(config.HOLDOUT_DECISION),
                "windows": [str(d) for d in config.TEST_DECISIONS],
                "history_start": str(hs),
                "source": source.value,
                "tuning_session_id": tuning_session_id,
                "methods": {m.value: {k: _round(v) for k, v in s.__dict__.items()} for m, s in scores.items()},
            }
            span.update(output=summary)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db.insert_df(
        "holdout_evals",
        pd.DataFrame(
            [
                {
                    "eval_id": eval_id,
                    "target": target,
                    "method": m.value,
                    "decision_period": config.HOLDOUT_DECISION,
                    "history_start": hs,
                    "model": model,
                    "vars": list(variables) if m == Method.CONFIG else [],
                    **s.__dict__,
                    "source": source.value,
                    "tuning_session_id": tuning_session_id,
                    "langfuse_trace_id": trace_id,
                    "created_at": now,
                }
                for m, s in scores.items()
            ]
        ),
    )
    lf.flush()
    summary["langfuse_trace_id"] = trace_id
    return summary


def _round(x: float) -> float | None:
    return None if x is None or not np.isfinite(x) else round(float(x), 4)


# --------------------------------------------------------------------------- backfill
BACKFILL_COLUMNS = (
    "session_id",
    "target",
    "database",
    "started_at",
    "finished_at",
    "history_start",
    "metric",
    "min_gain",
    "frozen_vars",
    "experiments",
    "h_calls",
    "turns",
    "exit_reason",
    "returncode",
    "val_score",
    "val_baseline",
    "margin_flags",
    "cost_usd",
    "trace_id",
)


def read_backfill(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in BACKFILL_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: missing column(s) {missing}")
    return df


def _float(x: str) -> float:
    return float(x) if str(x).strip() else float("nan")


def backfill(path: Path, model: str = config.TIMESTRAL_FINAL_MODEL) -> list[dict]:
    """Record the runs of `path` in `tuning_runs` (once per session) and score their frozen set on the
    holdout (once per session and model). Returns one line per run."""
    db.init_schema()
    model = model_id(model)
    rationale = {  # the freeze rationale of runs already recorded live (pulled from Cloud)
        r.session_id: r.rationale
        for r in db.query_df("SELECT session_id, rationale FROM {db}.tuning_runs WHERE rationale != ''").itertuples()
    }
    have_runs = set(
        db.query_df("SELECT DISTINCT session_id FROM {db}.tuning_runs WHERE source = 'backfill'")
        .get("session_id", pd.Series(dtype=str))
        .astype(str)
    )
    have_evals = set(
        db.query_df("SELECT DISTINCT tuning_session_id FROM {db}.holdout_evals WHERE model = {m:String}", {"m": model})
        .get("tuning_session_id", pd.Series(dtype=str))
        .astype(str)
    )
    out = []
    for r in read_backfill(path).itertuples(index=False):
        frozen = [v for v in str(r.frozen_vars).split(",") if v]
        started = pd.Timestamp(r.started_at).tz_localize(None).to_pydatetime()
        finished = pd.Timestamp(r.finished_at).tz_localize(None).to_pydatetime()
        if r.session_id not in have_runs:
            db.insert_df(
                "tuning_runs",
                pd.DataFrame(
                    [
                        {
                            "session_id": r.session_id,
                            "target": r.target,
                            "trace_id": r.trace_id,
                            "metric": r.metric,
                            "min_gain": float(r.min_gain),
                            "agent_model": config.MISTRAL_MODEL,
                            "tuning_model": config.TIMESTRAL_TUNING_MODEL,
                            "frozen_vars": frozen,
                            "experiments": int(r.experiments),
                            "returncode": int(r.returncode),
                            "started_at": started,
                            "finished_at": finished,
                            "history_start": as_date(r.history_start),
                            "rationale": rationale.get(r.session_id)
                            or f"backfilled from {Path(path).name} (database {r.database})",
                            "h_calls": int(r.h_calls),
                            "duration_s": (finished - started).total_seconds(),
                            "cost_usd": _float(r.cost_usd),
                            "turns": int(r.turns),
                            "exit_reason": r.exit_reason,
                            "val_score": _float(r.val_score),
                            "val_baseline": _float(r.val_baseline),
                            "margin_flags": int(r.margin_flags),
                            "source": "backfill",
                        }
                    ]
                ),
            )
        line = {"session_id": r.session_id, "target": r.target, "vars": frozen}
        if r.database != config.DATABASE:
            line["skipped"] = f"tuned on database {r.database}: its variables do not exist in {config.DATABASE}"
        elif r.session_id in have_evals:
            line["skipped"] = f"already scored with {model}"
        else:
            res = run(r.target, frozen, model, Source.BACKFILL, r.session_id, as_date(r.history_start))
            line["holdout"] = {m: v[r.metric] for m, v in res["methods"].items()}
        output.emit(line, output.Event.PROGRESS)
        out.append(line)
    return out


# --------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "eval":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp eval", description=__doc__.split("\n\n")[0].strip())
    p.add_argument("--target", choices=list(config.TARGETS))
    g = p.add_mutually_exclusive_group()
    g.add_argument("--vars", default=None, help="comma-separated variable set ('' = history only)")
    g.add_argument("--frozen", action="store_true", help="the target's frozen set (default)")
    g.add_argument("--backfill", type=Path, default=None, help="CSV of past tuning runs to record and score")
    p.add_argument("--model", default="209M", help="28M | 209M | a model id (default 209M)")
    p.add_argument("--history-start", default=None, help="first context month YYYY-MM (default: config)")
    a = p.parse_args(argv)
    os.environ.setdefault("BP_AGENT", "human")
    try:
        if a.backfill:
            rows = backfill(a.backfill, a.model)
            output.emit({"backfilled": len(rows), "scored": sum("holdout" in r for r in rows)})
            return 0
        db.init_schema()
        hs = as_date(a.history_start[:7] + "-01") if a.history_start else None
        if a.vars is not None:
            if not a.target:
                raise ValueError("--vars needs --target")
            variables = [v.strip() for v in a.vars.split(",") if v.strip()]
            output.emit(run(a.target, variables, a.model, Source.MANUAL, history_start=hs))
            return 0
        frozen = {t: runner.frozen_config(t) for t in ([a.target] if a.target else config.TARGETS)}
        missing = [t for t, cfg in frozen.items() if cfg is None]
        if len(missing) == len(frozen):
            raise ValueError(f"no frozen config for {', '.join(missing)}: pass --vars or run `bp tune` first")
        results = [run(t, cfg["vars"], a.model, Source.MANUAL, history_start=hs) for t, cfg in frozen.items() if cfg]
        for res in results[:-1]:
            output.emit(res, output.Event.PROGRESS)
        output.emit(results[-1] if len(results) == 1 else {"evals": results, "no_frozen_config": missing})
    except (ValueError, folds.BacktestWindowError) as e:
        output.error(str(e), type(e).__name__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
