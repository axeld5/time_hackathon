"""
`bp leaderboard`: every tuning run, its validation score (what the agent optimised) next to its holdout score
(what it was blind to), so runs, prompts and loop settings can be compared.

    bp leaderboard [--out DIR]     # writes DIR/leaderboard.md and DIR/leaderboard.csv (default reports/)

One row per `bp tune` run (`tuning_runs`, the live row or its backfill), joined with the latest holdout eval of
its frozen set (`holdout_evals.tuning_session_id`), on the run's own metric:
- validation: frozen set vs the history-only baseline (the validation folds, the tuning model, the run's history start);
- holdout (config.HOLDOUT_DECISION, Timestral-209M when available): frozen set, history only, seasonal naive;
- cost: turns, wall time, USD; exit reason; margin-rule flags (-1 = not checked, + "override" when forced);
- the Langfuse trace of the run.
Ranked per target and metric by holdout score (lower is better). Served by GET /api/companies/{id}/tuning-runs.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config, db
from ..forecast import report
from ..forecast.holdout import Method
from ..prescribe import approvals
from . import cli, run

COLUMNS = (
    "session_id",
    "target",
    "started_at",
    "source",
    "history_start",
    "metric",
    "min_gain",
    "frozen_vars",
    "val_score",
    "val_baseline",
    "val_gain",
    "holdout_model",
    "holdout_score",
    "holdout_history_only",
    "holdout_naive",
    "holdout_gain",
    "holdout_wape",
    "experiments",
    "turns",
    "duration_s",
    "cost_usd",
    "exit_reason",
    "margin_flags",
    "margin_override",
    "freeze_source",
    "langfuse_url",
)


def _num(x) -> float | None:
    return None if x is None or not np.isfinite(float(x)) else float(x)


def _runs() -> pd.DataFrame:
    """One row per tuning session: the one with run metadata (duration) when several exist (backfill)."""
    return db.query_df(f"SELECT * FROM {report.TUNING_RUNS}")


def _evals() -> pd.DataFrame:
    """Latest holdout score per (tuning session, model, method)."""
    return db.query_df(
        "SELECT tuning_session_id, model, method, wape, wql, mase FROM {db}.holdout_evals "
        "WHERE tuning_session_id != '' ORDER BY created_at DESC LIMIT 1 BY tuning_session_id, model, method"
    )


def _holdout(evals: pd.DataFrame, session_id: str, metric: str) -> dict:
    """{model, config, history_only, naive, wape} of a session, Timestral-209M first."""
    mine = evals[evals["tuning_session_id"] == session_id] if len(evals) else evals
    if mine.empty:
        return {}
    models = list(mine["model"].unique())
    model = config.TIMESTRAL_FINAL_MODEL if config.TIMESTRAL_FINAL_MODEL in models else models[0]
    by_method = {r.method: r for r in mine[mine["model"] == model].itertuples()}

    def get(method: Method, m: str = metric) -> float | None:
        r = by_method.get(method.value)
        return None if r is None else _num(getattr(r, m))

    return {
        "model": model.rsplit("/", 1)[-1],
        "config": get(Method.CONFIG),
        "history_only": get(Method.HISTORY_ONLY),
        "naive": get(Method.SEASONAL_NAIVE),
        "wape": get(Method.CONFIG, "wape"),
    }


def _gain(score: float | None, baseline: float | None) -> float | None:
    """baseline - score (positive = the frozen set is better)."""
    return None if score is None or baseline is None else round(baseline - score, 4)


def _validation(r, metric: str) -> tuple[float | None, float | None]:
    """The run's frozen-set and baseline validation scores: recorded on the run, else from its experiments."""
    score, base = _num(r.val_score), _num(r.val_baseline)
    hs = pd.Timestamp(r.history_start).date()
    if score is None and (found := cli.find_run(r.target, list(r.frozen_vars), hs)):
        score = _num(found[f"mean_{metric}"])
    if base is None and (found := cli.find_run(r.target, [], hs)):
        base = _num(found[f"mean_{metric}"])
    return score, base


def rows(target: str | None = None, freeze_source: bool = False) -> list[dict]:
    """The leaderboard rows: newest run first (rank them with `ranked`). `freeze_source` adds who froze the set
    (`agent`, `auto` = `bp tune` froze it after Vibe stopped without freezing, `none`) for the reports
    (not in the API payload)."""
    runs = _runs()
    if runs.empty:
        return []
    if target:
        runs = runs[runs["target"] == target]
    evals = _evals()
    out = []
    for r in runs.itertuples():
        metric = r.metric or config.tuning_metric(r.target)
        val, base = _validation(r, metric)
        ho = _holdout(evals, r.session_id, metric)
        out.append(
            {
                "session_id": r.session_id,
                "target": r.target,
                "started_at": pd.Timestamp(r.started_at).tz_localize(None).isoformat(sep=" ", timespec="seconds"),
                "source": r.source or "live",
                "history_start": pd.Timestamp(r.history_start).date(),
                "metric": metric,
                "min_gain": float(r.min_gain),
                "frozen_vars": [str(v) for v in r.frozen_vars],
                "val_score": val,
                "val_baseline": base,
                "val_gain": _gain(val, base),
                "holdout_model": ho.get("model"),
                "holdout_score": ho.get("config"),
                "holdout_history_only": ho.get("history_only"),
                "holdout_naive": ho.get("naive"),
                "holdout_gain": _gain(ho.get("config"), ho.get("history_only")),
                "holdout_wape": ho.get("wape"),
                "experiments": int(r.experiments),
                "turns": int(r.turns) or None,
                "duration_s": _num(r.duration_s),
                "cost_usd": _num(r.cost_usd),
                "exit_reason": r.exit_reason or ("finished" if int(r.returncode) == 0 else "error"),
                "margin_flags": int(r.margin_flags),
                "margin_override": "[margin override" in (r.rationale or ""),
                "langfuse_url": approvals.safe_trace_url(r.trace_id or None),
            }
        )
        if freeze_source:
            out[-1]["freeze_source"] = run.freeze_source(r.rationale) if len(r.frozen_vars) or r.rationale else "none"
    out.sort(key=lambda x: x["started_at"], reverse=True)
    return out


def ranked(items: list[dict]) -> list[dict]:
    """Per target and metric (scores on different metrics do not compare), by holdout score (unscored runs
    last), then validation score."""
    inf = float("inf")
    return sorted(
        items,
        key=lambda x: (
            x["target"],
            x["metric"],
            x["holdout_score"] if x["holdout_score"] is not None else inf,
            x["val_score"] if x["val_score"] is not None else inf,
        ),
    )


def _f(x, nd: int = 4) -> str:
    return "–" if x is None else f"{x:.{nd}f}"


def _markdown(items: list[dict]) -> str:
    n_win = len(config.TEST_DECISIONS)
    windows = f" ({n_win} windows of {config.HORIZON} months, averaged)" if n_win > 1 else ""
    md = [
        "# Tuning leaderboard",
        "",
        f"Generated by `bp leaderboard` from database `{config.DATABASE}`. One row per `bp tune` run. "
        f"**Validation** = mean over the {len(config.VALIDATION_DECISIONS)} validation folds "
        f"({', '.join(str(d)[:7] for d in config.VALIDATION_DECISIONS)}, {config.HORIZON}-month horizon, "
        f"{config.TIMESTRAL_TUNING_MODEL.split('/')[-1]}"
        f"{f', context capped at {config.CONTEXT_MONTHS} months' if config.CONTEXT_MONTHS else ''}), the only score the "
        "tuning agent sees. **Holdout** = the window "
        f"{str(config.HOLDOUT_START)[:7]}..{str(config.add_periods(config.HOLDOUT_START, config.HOLDOUT_MONTHS - 1))[:7]}"
        f"{windows}, scored by `bp eval` after the freeze (Timestral-209M unless stated), never shown to the agent. "
        "Scores are on each run's own metric; lower is better. Gain = baseline minus the frozen set "
        "(positive = the covariates help). Runs are ranked per target and metric by holdout score; MASE "
        "depends on the history length, so compare MASE runs with the same history start.",
        "",
        "Margin flags: kept variables or folds breaking the margin rule at the freeze (-1 = not checked, "
        "`override` = frozen with `--override`). Source `backfill` = rebuilt from the Langfuse traces of the "
        "2026-12-05 hackathon runs (`bp eval --backfill`). Exit `(auto-freeze)` = Vibe stopped without freezing "
        "and `bp tune` froze the session's best margin-compliant set itself (`source=auto` in the rationale).",
        "",
    ]
    for target in config.TARGETS:
        mine = [x for x in items if x["target"] == target]
        if not mine:
            continue
        md += [
            f"## {target}",
            "",
            "| # | run (UTC) | history | metric | frozen set | validation (vs baseline) | holdout | history only "
            "| seasonal naive | holdout gain | turns | time | cost | exit | margin flags | trace |",
            "|---:|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---|",
        ]
        for i, x in enumerate(mine, 1):
            flags = "n/a" if x["margin_flags"] < 0 else str(x["margin_flags"])
            exit_ = x["exit_reason"] + (" (auto-freeze)" if x.get("freeze_source") == "auto" else "")
            if x["margin_override"]:
                flags += " override"
            model = f" ({x['holdout_model']})" if x["holdout_model"] and "209M" not in x["holdout_model"] else ""
            cost = "–" if x["cost_usd"] is None else f"${x['cost_usd']:.2f}"
            link = f"[↗]({x['langfuse_url']})" if x["langfuse_url"] else "–"
            minutes = None if x["duration_s"] is None else x["duration_s"] / 60
            md.append(
                f"| {i} | {x['started_at'][:16]}{' (backfill)' if x['source'] == 'backfill' else ''} "
                f"| {str(x['history_start'])[:7]} | {x['metric']} "
                f"| {', '.join(f'`{v}`' for v in x['frozen_vars']) or '∅ (history only)'} "
                f"| {_f(x['val_score'])} ({_f(x['val_baseline'])}) | {_f(x['holdout_score'])}{model} "
                f"| {_f(x['holdout_history_only'])} | {_f(x['holdout_naive'])} | {_f(x['holdout_gain'])} "
                f"| {x['turns'] or '–'} | {_f(minutes, 1)} min | {cost} | {exit_} | {flags} | {link} |"
            )
        md.append("")
    if not items:
        md.append("No tuning run recorded yet: run `bp loop` (or `bp eval --backfill FILE`).")
    return "\n".join(md) + "\n"


def write(out_dir: Path | None = None) -> dict[str, Path]:
    """Write leaderboard.md and leaderboard.csv; returns their paths."""
    db.init_schema()
    out_dir = Path(out_dir or report.reports_dir())
    out_dir.mkdir(parents=True, exist_ok=True)
    items = ranked(rows(freeze_source=True))
    md_path, csv_path = out_dir / "leaderboard.md", out_dir / "leaderboard.csv"
    md_path.write_text(_markdown(items))
    frame = pd.DataFrame(items, columns=list(COLUMNS))
    frame["frozen_vars"] = frame["frozen_vars"].map(lambda v: ",".join(v) if isinstance(v, list) else "")
    frame.to_csv(csv_path, index=False, float_format="%.4f")
    return {"markdown": md_path, "csv": csv_path}


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "leaderboard":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp leaderboard", description="Rank the tuning runs: validation vs holdout")
    p.add_argument("--out", type=Path, default=None, help="output directory (default: reports/)")
    a = p.parse_args(argv)
    paths = write(a.out)
    print(json.dumps({"event": "result", **{k: str(v) for k, v in paths.items()}, "runs": len(rows())}))
    return 0
