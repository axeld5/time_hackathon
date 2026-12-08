"""
Tools of the forecast tuner (used by Mistral Vibe through the `bp` wrapper and `bp worker`, or by a human).

    bp vars       --target T                          # variables available at the earliest validation fold
    bp experiment --target T --vars a,b --note "why"  # mean metrics over ALL validation folds (Timestral-28M)
    bp ablate     --target T --vars a,b,c             # the set, then each drop-one subset: one table
    bp history    --target T                          # past experiments + frozen config
    bp freeze     --target T --vars a,b --why "..."   # freeze the config used by the holdout eval / live
                  [--override "reason"]               # ... even if the margin rule fails (recorded)

`experiment`, `ablate`, `history` and `freeze` take `--metric {wape,wql,mase}`: the tuning criterion that
`score`, `delta_vs_baseline` and "best" refer to. Default: BP_METRIC (set by `bp tune --metric`), else
config.tuning_metric(target) (`mase` for volume, `wape` otherwise; see config.TUNING_METRICS). The margin
(`--min-gain`) defaults to BP_MIN_GAIN, else config.MIN_GAIN[metric].

The margin rule, enforced by `freeze` (`margin_check`), against experiments with the same history start:
- the frozen set beats the history-only baseline by at least the margin on EVERY validation fold;
- with 2+ variables, each kept variable has a drop-one experiment (`bp ablate`) passing config.DROP_ONE_RULE:
  POSITIVE (default) = dropping it worsens the mean at all and no fold improves by the margin without it,
  so related variables that help together stay;
  MARGIN = dropping it costs at least the margin on the mean and loses on every fold.
There is no limit on the number of variables.

Output: JSON lines (tuner/output.py), the last one `{"event": "result", ...}` or `{"event": "error", ...}`.
These commands can only ever evaluate on config.VALIDATION_DECISIONS: there is no option to choose a
decision period, and every fold goes through `folds.assert_tuning_allowed` (the holdout is unreachable here).
"""

from __future__ import annotations

import argparse
import sys
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import StrEnum

import numpy as np
import pandas as pd

from .. import config, db, tracing
from ..forecast import features, folds, memo, metrics, runner
from . import output

AUTO_BASELINE = "auto-baseline"
COMMANDS = ("vars", "experiment", "ablate", "history", "freeze")


DROP_ONE_HELP = {
    config.DropOneRule.POSITIVE: "gain > 0 (dropping it worsens the mean at all) AND no per-fold gain <= -min_gain",
    config.DropOneRule.MARGIN: "gain >= min_gain AND positive on every fold",
}


class MarginError(ValueError):
    """`bp freeze` refused: the set breaks the margin rule (pass --override "<reason>" to freeze anyway)."""


class Violation(StrEnum):
    FOLD_GAIN = "fold_gain_below_margin"  # set vs history-only baseline on one fold
    NO_ABLATION = "no_drop_one_experiment"  # a kept variable was never dropped
    NO_GAIN = "drop_one_no_gain"  # dropping the variable does not worsen the mean (DropOneRule.POSITIVE)
    FOLD_LOSS = "drop_one_hurts_a_fold"  # one fold is better by the margin without it (DropOneRule.POSITIVE)
    BELOW_MARGIN = "drop_one_gain_below_margin"  # dropping it costs less than the margin (DropOneRule.MARGIN)
    INCONSISTENT = "drop_one_not_every_fold"  # it does not help on every fold (DropOneRule.MARGIN)


@dataclass(frozen=True)
class MarginIssue:
    kind: Violation
    detail: str
    variable: str = ""
    fold: str = ""
    gain: float | None = None

    def as_dict(self) -> dict:
        return {k: (v.value if isinstance(v, StrEnum) else v) for k, v in asdict(self).items() if v not in ("", None)}


def _r(x, n=4):
    return None if x is None or not np.isfinite(x) else round(float(x), n)


def _parse_vars(s: str | None) -> list[str]:
    if not s:
        return []
    return list(dict.fromkeys(v.strip() for v in s.split(",") if v.strip() and v.strip().lower() != "none"))


def _agent() -> str:
    return tracing.env("BP_AGENT") or ("vibe" if tracing.env("BP_SESSION_ID") else "human")


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def resolve_metric(target: str, metric: str | None = None) -> str:
    m = (metric or tracing.env("BP_METRIC") or config.tuning_metric(target)).strip().lower()
    if m not in config.TUNING_METRICS:
        raise ValueError(f"unknown metric {m!r}; expected one of {list(config.TUNING_METRICS)}")
    return m


def resolve_min_gain(metric: str, min_gain: float | None = None) -> float:
    if min_gain is not None:
        return float(min_gain)
    env = tracing.env("BP_MIN_GAIN")
    return float(env) if env else config.MIN_GAIN[metric]


def _score(run: dict, metric: str) -> float:
    v = run.get(f"mean_{metric}")
    return float("inf") if v is None or not np.isfinite(v) else float(v)


# --------------------------------------------------------------------------- core
def list_variables(target: str) -> list[dict]:
    """Base variables and signals available at the earliest fold, then the derived variables (`bp derive`)."""
    from ..forecast import derived

    out = features.available_variables(target, folds.earliest_fold())
    for e in derived.entries(target).to_dict("records"):
        out.append({"name": e["name"], "kind": "past", "source": "derived", "description": e["description"]})
    return out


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


def _fold_plans(target: str, variables: list[str], horizon: int) -> list[tuple]:
    """(fold, variables used, inputs) per validation fold: a variable not yet published at a fold is absent."""
    plans = []
    for fold in folds.validation_folds(horizon):
        folds.assert_tuning_allowed(fold, horizon)
        used = [v for v in variables if features.is_available(target, v, fold)]
        plans.append((fold, used, features.build_inputs(target, used, fold, horizon)))
    return plans


def _summarize(variables: list[str], plans: list[tuple], all_preds: list[dict], model: str, lf=None) -> dict:
    per_fold = []
    for (fold, used, inputs), preds in zip(plans, all_preds):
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


def evaluate_many(
    target: str, var_sets: list[list[str]], model: str | None = None, horizon: int = config.HORIZON, lf=None
) -> list[dict]:
    """`evaluate` for several variable sets in one go: every fold of every set is predicted in as few
    batched Timestral calls as possible (runner.predict_many), the database reads shared (memo)."""
    model = model or config.TIMESTRAL_TUNING_MODEL
    with memo.active():
        unknown = unknown_variables(target, list(dict.fromkeys(v for vs in var_sets for v in vs)))
        if unknown:
            raise ValueError(
                f"unknown variables for {target}: {unknown}. Run `bp vars --target {target}` or "
                f"`bp search-vars --target {target}`."
            )
        plans = [_fold_plans(target, vs, horizon) for vs in var_sets]
        flat = runner.predict_many([inputs for p in plans for _, _, inputs in p], model)
    out, k = [], 0
    for vs, p in zip(var_sets, plans):
        out.append(_summarize(vs, p, flat[k : k + len(p)], model, lf))
        k += len(p)
    return out


def evaluate(
    target: str, variables: list[str], model: str | None = None, horizon: int = config.HORIZON, lf=None
) -> dict:
    """Forecast every validation fold with `variables`; per-fold and mean metrics. The folds share their
    database reads (memo) and, when their covariates match, one batched Timestral call."""
    return evaluate_many(target, [variables], model, horizon, lf)[0]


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


def find_run(target: str, variables: list[str], history_start=None) -> dict | None:
    """The latest complete experiment run with exactly `variables` (any order) for one context start:
    {run_id, vars, mean_<m>, per_fold: {fold: {wape, wql, mase}}}, or None."""
    df = experiments_df(target, history_start)
    if df.empty:
        return None
    want = sorted(variables)
    n_folds = len(config.VALIDATION_DECISIONS)
    for run_id, g in reversed(list(df.groupby("run_id", sort=False))):
        if sorted(g["vars"].iloc[0]) != want or len(g) < n_folds:
            continue
        per_fold = {
            str(pd.Timestamp(r.fold).date()): {m: float(getattr(r, m)) for m in config.TUNING_METRICS}
            for r in g.itertuples()
        }
        return {
            "run_id": run_id,
            "vars": list(g["vars"].iloc[0]),
            **{f"mean_{m}": _r(g[m].mean(), 4) for m in config.TUNING_METRICS},
            "per_fold": per_fold,
        }
    return None


def _run_entry(run_id: str, g: pd.DataFrame) -> dict:
    per_fold = {
        str(pd.Timestamp(r.fold).date()): {m: float(getattr(r, m)) for m in config.TUNING_METRICS}
        for r in g.itertuples()
    }
    return {
        "run_id": run_id,
        "vars": list(g["vars"].iloc[0]),
        **{f"mean_{m}": _r(g[m].mean(), 4) for m in config.TUNING_METRICS},
        "per_fold": per_fold,
    }


class RunIndex:
    """The complete experiment runs of a target by variable set (the latest per set), read once: `bp search`
    and the freeze suggestions look up hundreds of sets without a query each."""

    def __init__(self, target: str, history_start=None):
        self.target = target
        self.runs: dict[frozenset[str], dict] = {}
        df = experiments_df(target, history_start)
        n_folds = len(config.VALIDATION_DECISIONS)
        for run_id, g in df.groupby("run_id", sort=False) if len(df) else ():
            if len(g) >= n_folds:
                self.runs[frozenset(g["vars"].iloc[0])] = _run_entry(run_id, g)  # later runs overwrite

    def get(self, variables) -> dict | None:
        return self.runs.get(frozenset(variables))

    def add(self, run_id: str, variables: list[str], res: dict) -> dict:
        """Record an evaluation (`evaluate` output) written as `run_id`; returns its find_run-style entry."""
        entry = {
            "run_id": run_id,
            "vars": list(variables),
            **{f"mean_{m}": res[f"mean_{m}"] for m in config.TUNING_METRICS},
            "per_fold": {f["fold"]: {m: float(f[m]) for m in config.TUNING_METRICS} for f in res["per_fold"]},
        }
        self.runs[frozenset(variables)] = entry
        return entry


def run_experiment(target: str, variables: list[str], note: str = "", metric: str | None = None) -> dict:
    metric = resolve_metric(target, metric)
    lf = tracing.langfuse()
    run_id = f"exp-{uuid.uuid4().hex[:10]}"
    agent = _agent()
    sid = tracing.env("BP_SESSION_ID") or tracing.new_session_id("exp")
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


def _fold_gains(worse: dict, better: dict, metric: str) -> dict[str, float]:
    """Per fold: score of `worse` minus score of `better` (positive = `better` wins)."""
    return {f: worse["per_fold"][f][metric] - better["per_fold"][f][metric] for f in better["per_fold"]}


def drop_one_issue(
    variable: str,
    gain: float,
    per_fold: dict[str, float],
    metric: str,
    min_gain: float,
    rule: config.DropOneRule | None = None,
) -> MarginIssue | None:
    """Why `variable` fails its drop-one test under `rule` (default config.DROP_ONE_RULE; None = it passes).
    `gain` = the mean score without it minus the set's mean score (positive = it helps), `per_fold` the same
    per fold."""
    match rule or config.DROP_ONE_RULE:
        case config.DropOneRule.POSITIVE:
            if gain <= 0:
                return MarginIssue(
                    Violation.NO_GAIN,
                    f"{variable}: dropping it does not worsen the mean ({gain:+.4f} {metric})",
                    variable,
                    gain=_r(gain),
                )
            if hurt := {f: _r(g) for f, g in per_fold.items() if g <= -min_gain}:
                return MarginIssue(
                    Violation.FOLD_LOSS,
                    f"{variable}: the set is better without it by the margin or more on fold(s) {hurt}",
                    variable,
                    gain=_r(gain),
                )
        case config.DropOneRule.MARGIN:
            if gain < min_gain:
                return MarginIssue(
                    Violation.BELOW_MARGIN,
                    f"{variable}: dropping it costs only {gain:+.4f} {metric} on the mean (< {min_gain})",
                    variable,
                    gain=_r(gain),
                )
            if any(g <= 0 for g in per_fold.values()):
                lost = {f: _r(g) for f, g in per_fold.items() if g <= 0}
                return MarginIssue(
                    Violation.INCONSISTENT,
                    f"{variable}: does not help on fold(s) {lost} (gain <= 0)",
                    variable,
                    gain=_r(gain),
                )
    return None


def ablate(
    target: str, variables: list[str], note: str = "", metric: str | None = None, min_gain: float | None = None
) -> dict:
    """The set and each drop-one subset (experiments reused when already run with the same history start).
    Per variable: `gain` = score without it minus score with the full set (positive = it helps), its per-fold
    gains and the margin-rule verdict."""
    metric = resolve_metric(target, metric)
    min_gain = resolve_min_gain(metric, min_gain)
    if len(variables) < 2:
        raise ValueError("ablate needs at least 2 variables (a single variable is compared with the baseline)")

    def ensure(vs: list[str], why: str) -> tuple[dict, bool]:
        found = find_run(target, vs)
        if found is not None:
            return found, True
        run_experiment(target, vs, why, metric)
        return find_run(target, vs), False

    full, reused = ensure(variables, f"ablation: full set ({note})" if note else "ablation: full set")
    output.emit(
        {"step": "full set", "vars": variables, "score": full[f"mean_{metric}"], "reused": reused},
        output.Event.PROGRESS,
    )
    rows = []
    for v in variables:
        rest = [x for x in variables if x != v]
        without, reused = ensure(rest, f"ablation: drop {v}" + (f" ({note})" if note else ""))
        gains = _fold_gains(without, full, metric)
        gain = without[f"mean_{metric}"] - full[f"mean_{metric}"]
        keep = drop_one_issue(v, gain, gains, metric, min_gain) is None
        row = {
            "drop": v,
            "score_without": without[f"mean_{metric}"],
            "gain": _r(gain),
            "per_fold_gain": {f: _r(g) for f, g in gains.items()},
            "verdict": "keep" if keep else "drop",
            "run_id": without["run_id"],
            "reused": reused,
        }
        rows.append(row)
        output.emit({"step": f"drop {v}", **row}, output.Event.PROGRESS)
    keep = [r["drop"] for r in rows if r["verdict"] == "keep"]
    return {
        "target": target,
        "metric": metric,
        "min_gain": min_gain,
        "full": {"vars": variables, "score": full[f"mean_{metric}"], "run_id": full["run_id"]},
        "ablation": rows,
        "keep": keep,
        "drop": [r["drop"] for r in rows if r["verdict"] == "drop"],
        "rule": config.DROP_ONE_RULE.value,
        "note": "gain = score without the variable minus score with the full set; keep = "
        + DROP_ONE_HELP[config.DROP_ONE_RULE]
        + ". If you drop variables, run an experiment (or ablate) on the smaller set before freezing it.",
    }


def margin_check(
    target: str,
    variables: list[str],
    metric: str | None = None,
    min_gain: float | None = None,
    index: RunIndex | None = None,
) -> list[MarginIssue]:
    """The margin-rule violations of a candidate frozen set (empty = the rule holds). See the module doc.
    `index` looks the runs up in memory (else one query per set)."""
    metric = resolve_metric(target, metric)
    min_gain = resolve_min_gain(metric, min_gain)
    if not variables:
        return []
    lookup = index.get if index is not None else (lambda vs: find_run(target, list(vs)))
    found = lookup(variables)
    if found is None:
        raise ValueError("no experiment was run with exactly these variables; run `bp experiment` with them first")
    base = lookup([])
    if base is None:
        baseline(target)  # makes sure the history-only rows exist (auto baseline)
        base = find_run(target, [])
        if index is not None and base is not None:
            index.runs[frozenset()] = base
    issues = [
        MarginIssue(
            Violation.FOLD_GAIN,
            f"fold {f}: the set beats history only by {g:+.4f} {metric} "
            f"({found['per_fold'][f][metric]:.4f} vs {base['per_fold'][f][metric]:.4f}), below the margin {min_gain}",
            fold=f,
            gain=_r(g),
        )
        for f, g in _fold_gains(base, found, metric).items()
        if g < min_gain
    ]
    if len(variables) < 2:
        return issues
    for v in variables:
        without = lookup([x for x in variables if x != v])
        if without is None:
            issues.append(
                MarginIssue(Violation.NO_ABLATION, f"{v}: no experiment of the set without it (run `bp ablate`)", v)
            )
            continue
        gain = without[f"mean_{metric}"] - found[f"mean_{metric}"]
        if (issue := drop_one_issue(v, gain, _fold_gains(without, found, metric), metric, min_gain)) is not None:
            issues.append(issue)
    return issues


def compliant_subset(
    target: str, variables: list[str], metric: str, min_gain: float, index: RunIndex | None = None
) -> dict | None:
    """The best already-evaluated non-empty subset of `variables` that passes the margin rule (no new
    experiment), or None."""
    index = index or RunIndex(target)
    want = set(variables)
    best = None
    for vs, run in index.runs.items():
        if not vs or not vs <= want or vs == want:
            continue
        if best is not None and _score(run, metric) >= _score(best, metric):
            continue
        if not margin_check(target, list(vs), metric, min_gain, index):
            best = run
    return best


def refusal(
    target: str, variables: list[str], issues: list[MarginIssue], metric: str, min_gain: float, human: bool = False
) -> str:
    """Why `freeze` refuses, variable by variable and fold by fold, and what to freeze instead."""
    failing = list(dict.fromkeys(i.variable for i in issues if i.variable))
    folds_ = list(dict.fromkeys(i.fold for i in issues if i.fold))
    lines = [f"margin rule ({metric}, min gain {min_gain}) fails for {','.join(variables)}:"]
    lines += [f"- {i.detail}" for i in issues]
    if failing:
        lines.append(f"Failing variables: {','.join(failing)}.")
    if folds_:
        lines.append(f"Failing folds (set vs history only): {', '.join(folds_)}.")
    sub = compliant_subset(target, variables, metric, min_gain)
    if sub is not None:
        lines.append(
            f"Compliant subset already evaluated: {','.join(sub['vars'])} ({metric} {sub[f'mean_{metric}']:.4f}): "
            f'`./bp freeze --target {target} --vars {",".join(sub["vars"])} --why "..."`.'
        )
    else:
        lines.append(
            f"No evaluated subset passes yet: `./bp search --target {target} --prune --vars {','.join(variables)}` "
            'drops the failing variables one by one and returns a set that passes (or freeze "").'
        )
    if human:
        lines.append('Or freeze anyway with --override "<reason>" (recorded in the rationale).')
    return "\n".join(lines)


def freeze(
    target: str,
    variables: list[str],
    why: str,
    metric: str | None = None,
    min_gain: float | None = None,
    override: str = "",
) -> dict:
    agent = _agent() == "vibe"
    if agent and (override.strip() or min_gain is not None):
        raise ValueError("--override and --min-gain are for human reviewers: freeze a set that passes the margin rule")
    metric = resolve_metric(target, metric)
    min_gain = resolve_min_gain(metric, min_gain)
    if not why.strip():
        raise ValueError(f"--why is required: list the variables kept AND dropped, with their {metric} effect")
    unknown = unknown_variables(target, variables)
    if unknown:
        raise ValueError(f"unknown variables for {target}: {unknown}")
    match = [r for r in runs(target) if sorted(r["vars"]) == sorted(variables)]
    if not match:
        raise ValueError("no experiment was run with exactly these variables; run `bp experiment` with them first")
    issues = margin_check(target, variables, metric, min_gain)
    if issues and not override.strip():
        raise MarginError(refusal(target, variables, issues, metric, min_gain, human=not agent))
    rationale = why
    if issues:
        rationale += f" [margin override: {override.strip()}; " + "; ".join(i.detail for i in issues) + "]"
    best = min(match, key=lambda r: _score(r, metric))
    lf = tracing.langfuse()
    sid = tracing.env("BP_SESSION_ID") or tracing.new_session_id("freeze")
    with tracing.session(sid, f"bp-freeze:{target}", tags=["freeze", target, _agent()]):
        with lf.start_as_current_observation(
            as_type="span", name=f"freeze:{target}", input={"vars": variables, "why": why, "override": override}
        ) as span:
            trace_id = lf.get_current_trace_id()
            db.insert_df(
                "frozen_configs",
                pd.DataFrame(
                    [
                        {
                            "target": target,
                            "vars": list(variables),
                            "rationale": rationale,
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
                "margin": {
                    "min_gain": min_gain,
                    "violations": [i.as_dict() for i in issues],
                    "override": override.strip() or None,
                },
            }
            span.update(output=out)
    lf.flush()
    out["langfuse_url"] = tracing.trace_url(trace_id)
    return out


# --------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    cmd = argv[0] if argv and argv[0] in COMMANDS else None
    if cmd is None:
        output.error(f"usage: bp {'|'.join(COMMANDS)} --target T ...")
        return 2
    p = argparse.ArgumentParser(prog=f"bp {cmd}")
    p.add_argument("--target", required=True, choices=list(config.TARGETS))
    if cmd != "vars":
        p.add_argument(
            "--metric",
            choices=list(config.TUNING_METRICS),
            default=None,
            help="tuning criterion (default: $BP_METRIC, else the target's default in config)",
        )
    if cmd in ("experiment", "ablate", "freeze"):
        p.add_argument("--vars", default="", help="comma-separated variable names ('' = history only)")
    if cmd in ("experiment", "ablate"):
        p.add_argument("--note", default="", help="hypothesis being tested")
    if cmd in ("ablate", "freeze"):
        p.add_argument("--min-gain", type=float, default=None, help="margin (default: $BP_MIN_GAIN, else config)")
    if cmd == "freeze":
        p.add_argument("--why", required=True, help="rationale: kept and dropped variables")
        p.add_argument("--override", default="", help="freeze although the margin rule fails: the reason")
    if cmd == "history":
        p.add_argument("--limit", type=int, default=60)
    args = p.parse_args(argv[1:])
    try:
        match cmd:
            case "vars":
                output.emit({"target": args.target, "variables": list_variables(args.target)})
            case "experiment":
                output.emit(run_experiment(args.target, _parse_vars(args.vars), args.note, args.metric))
            case "ablate":
                output.emit(ablate(args.target, _parse_vars(args.vars), args.note, args.metric, args.min_gain))
            case "history":
                output.emit(history(args.target, args.limit, args.metric))
            case "freeze":
                output.emit(
                    freeze(args.target, _parse_vars(args.vars), args.why, args.metric, args.min_gain, args.override)
                )
    except (ValueError, folds.HoldoutAccessError) as e:
        output.error(str(e), type(e).__name__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
