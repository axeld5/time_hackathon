"""
`bp variables-report [--out DIR]`: the persistent list of the variables studied and retained, per target,
generated from the database (experiments, frozen configs, tuning runs, backtests).

Writes `reports/variables.md` (human-readable) and `reports/variables.csv` (one row per target x
variable), plus `reports/backtests.csv` (one row per backtest window x target x method). The directory is
committed: it is the audit trail of what the tuner tried, what it kept and why. `bp tune` and
`bp backtest` regenerate it at the end of their run.

Definitions
- status: `retained` (in the frozen config), `dropped` (tried in at least one experiment, not frozen),
  `discovered` (external signal found by the discovery agent, never tried), `not tried`.
- best delta on WAPE / WQL / MASE: over the experiments whose variable set CONTAINS the variable, the best
  (lowest) mean validation score minus the history-only baseline's (negative = better than history only).
  Each metric's best experiment is chosen separately. It is an optimistic, per-variable summary; the
  frozen rationale explains the actual decision.
- alone delta: the same, for the (latest) experiment with the variable as the only covariate.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config, db
from ..prescribe import approvals
from ..tuner import cli
from . import features

METRICS = config.TUNING_METRICS
STATUS_ORDER = {"retained": 0, "dropped": 1, "discovered": 2, "not tried": 3}


def reports_dir() -> Path:
    return Path(os.environ.get("BP_REPORTS_DIR") or config.REPO_ROOT / "reports")


def _url(trace_id: str | None) -> str:
    return approvals.safe_trace_url(trace_id) or ""


def _f(x, nd: int = 4) -> str:
    return "" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x:+.{nd}f}"


def _v(x, nd: int = 3) -> str:
    return "" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x:.{nd}f}"


EVALUATION_NOTE = (
    "Variables are selected by the tuner on validation folds only "
    f"({', '.join(str(d)[:7] for d in config.VALIDATION_DECISIONS)}). The tuner never scores on the "
    f"{str(config.HOLDOUT_DECISION)[:7]} window (enforced in code). The final backtest uses frozen "
    "configurations and is run once."
)


# --------------------------------------------------------------------------- data
def _catalog(target: str) -> dict[str, dict]:
    """Every candidate: base registry (even without data) + external signals announced by the live decision."""
    out = {
        v.name: {
            "name": v.name,
            "kind": v.kind,
            "source": v.source,
            "description": v.description,
            "per_series": v.per_series,
        }
        for v in config.BASE_VARIABLES
        if target in v.targets
    }
    for v in features.available_variables(target, config.LIVE_DECISION):
        if v["name"] not in out:
            out[v["name"]] = {**v, "per_series": False}
    return out


def _hs(d) -> date:
    return pd.Timestamp(d).date()


def contexts(target: str) -> list[date]:
    """Context starts (history_start) with tuning or backtest results for `target`: current first, then
    the previous ones, most recent first."""
    found = set()
    for table in ("forecast_experiments", "backtests", "tuning_runs"):
        df = db.query_df(
            f"SELECT DISTINCT history_start FROM {{db}}.{table} WHERE target = {{t:String}}", {"t": target}
        )
        found |= {_hs(x) for x in df["history_start"]} if len(df) else set()
    cur = config.HISTORY_START
    return [cur] + sorted(found - {cur}, reverse=True)


def _tuning_run(target: str, history_start: date) -> dict | None:
    df = db.query_df(
        "SELECT * FROM {db}.tuning_runs WHERE target = {t:String} AND history_start = {hs:Date} "
        "ORDER BY started_at DESC LIMIT 1",
        {"t": target, "hs": history_start},
    )
    return None if df.empty else df.iloc[0].to_dict()


def _frozen(target: str, history_start: date, tr: dict | None) -> dict | None:
    """The frozen config of that context: the live one if it was frozen with this context, else the one the
    context's last tuning run froze (frozen_configs keeps only the latest config per target)."""
    fz = cli.runner.frozen_config(target)
    if fz and fz.get("history_start") == history_start:
        return fz
    if tr is not None and int(tr.get("returncode", 1)) in (0, 3) and tr.get("rationale"):
        return {
            "vars": [str(v) for v in tr["frozen_vars"]],
            "metric": tr["metric"],
            "rationale": tr["rationale"],
            "frozen_at": tr["finished_at"],
            "langfuse_trace_id": "",
        }
    return None


def _backtests(target: str, history_start: date | None = None) -> pd.DataFrame:
    """Backtest rows of `target` (one context start, or all when None)."""
    where = "" if history_start is None else " AND history_start = {hs:Date}"
    df = db.query_df(
        "SELECT run_id, decision_period, method, wape, wql, mase, bias, coverage, vars, created_at, "
        "langfuse_trace_id, history_start FROM {db}.backtests WHERE target = {t:String}"
        + where
        + " ORDER BY created_at",
        {"t": target, "hs": history_start},
    )
    if not df.empty:
        df["history_start"] = df["history_start"].map(_hs)
        df["decision_period"] = pd.to_datetime(df["decision_period"]).dt.date
        df["vars"] = df["vars"].map(lambda v: [str(x) for x in v])
    return df


def variable_rows(target: str, history_start: date | None = None) -> tuple[list[dict], dict]:
    """(one dict per variable, target-level info) for one context start (default: the current one)."""
    hs = history_start or config.HISTORY_START
    runs = cli.runs(target, hs)
    tr = _tuning_run(target, hs)
    frozen = _frozen(target, hs, tr)
    kept = set(frozen["vars"]) if frozen else set()
    base_runs = [r for r in runs if not r["vars"]]
    base = base_runs[-1] if base_runs else None
    signals = features.announced_signals(config.LIVE_DECISION)
    discovered = set(signals["var"]) if len(signals) else set()
    catalog = _catalog(target)
    tried = {v for r in runs for v in r["vars"]}
    for name in sorted((tried | kept) - set(catalog)):
        catalog[name] = {
            "name": name,
            "kind": "",
            "source": "",
            "description": "(no longer in the registry)",
            "per_series": False,
        }
    rows = []
    for name, meta in catalog.items():
        with_var = [r for r in runs if name in r["vars"]]
        if name in kept:
            status = "retained"
        elif with_var:
            status = "dropped"
        elif name in discovered:
            status = "discovered"
        else:
            status = "not tried"
        row = {
            "target": target,
            "history_start": hs,
            "name": name,
            "kind": meta["kind"],
            "source": meta["source"],
            "per_series": bool(meta.get("per_series")),
            "status": status,
            "n_experiments": len(with_var),
            "description": meta["description"],
        }
        alone = [r for r in with_var if r["vars"] == [name]]
        for m in METRICS:
            b = base.get(f"mean_{m}") if base is not None else None
            vals = [r[f"mean_{m}"] for r in with_var if r.get(f"mean_{m}") is not None]
            row[f"best_delta_{m}"] = round(min(vals) - b, 4) if b is not None and vals else None
            solo = [r[f"mean_{m}"] for r in alone if r.get(f"mean_{m}") is not None]
            row[f"alone_delta_{m}"] = round(solo[-1] - b, 4) if b is not None and solo else None
        rows.append(row)
    metric = (frozen or {}).get("metric") or config.tuning_metric(target)

    def order(r):
        d = r[f"best_delta_{metric}"]
        return STATUS_ORDER[r["status"]], 9.0 if d is None else d, r["name"]

    rows.sort(key=order)
    info = {
        "target": target,
        "history_start": hs,
        "frozen": frozen,
        "baseline": base and {m: base[f"mean_{m}"] for m in METRICS},
        "n_experiments": len(runs),
        "tuning_run": tr,
        "frozen_url": _url(frozen and frozen.get("langfuse_trace_id")),
        "tuner_url": _url(tr and tr.get("trace_id")),
        "backtests": _backtests(target, hs),
    }
    return rows, info


# --------------------------------------------------------------------------- rendering
def _window_kind(dp: date) -> str:
    return "final holdout" if dp in config.TEST_DECISIONS else "extra window"


def _md_context(rows: list[dict], info: dict, title: str, current: bool = True) -> list[str]:
    t, fz, tr = info["target"], info["frozen"], info["tuning_run"]
    out = [f"### {title}", ""]
    metric = (fz or {}).get("metric") or "wape"
    if fz:
        out += [
            f"- **Retained variables**: {', '.join(f'`{v}`' for v in fz['vars']) or '(none: history only)'}",
            f"- **Tuning criterion**: `{metric}` (mean over the validation folds "
            f"{', '.join(str(d)[:7] for d in config.VALIDATION_DECISIONS)})"
            + (f", min gain {tr['min_gain']:g}" if tr is not None else ""),
            f"- **Frozen on**: {str(fz['frozen_at'])[:16]} UTC",
        ]
    else:
        out += ["- **No frozen config yet** (run `bp tune --target " + t + "`)."]
    model = (tr or {}).get("tuning_model") or config.TIMESTRAL_TUNING_MODEL
    agent = f"`{tr['agent_model']}`" if tr is not None and tr.get("agent_model") else "(model not recorded)"
    out += [
        f"- **Models**: tuner agent Mistral Vibe with {agent}; forecasts while tuning `{model}`, "
        f"backtests `{config.TIMESTRAL_FINAL_MODEL}`",
        f"- **Experiments**: {info['n_experiments']} complete runs on the validation folds",
    ]
    if info["baseline"]:
        b = info["baseline"]
        out.append(
            f"- **History-only baseline (validation)**: WAPE {_v(b['wape'], 4)}, WQL {_v(b['wql'], 4)}, "
            f"MASE {_v(b['mase'])}"
        )
    links = []
    if info["frozen_url"]:
        links.append(f"[frozen config]({info['frozen_url']})")
    if info["tuner_url"]:
        links.append(f"[tuner run (Vibe)]({info['tuner_url']})")
    elif fz:
        links.append("tuner run: not recorded (tuned before `tuning_runs` existed)")
    if links:
        out.append(f"- **Langfuse**: {' · '.join(links)}")
    if fz and fz.get("rationale"):
        out += ["", "**Rationale (frozen)**", "", "> " + fz["rationale"].replace("\n", "\n> ")]
    out += [
        "",
        f"#### Variables studied ({len(rows)})",
        "",
        f"Δ alone = the variable as the only covariate, on the tuning criterion `{metric}` "
        "(all three metrics in variables.csv).",
        "",
        f"| variable | status | kind | per series | Δ alone ({metric}) | best Δ WAPE | best Δ WQL | best Δ MASE "
        "| experiments | description |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for r in rows:
        out.append(
            f"| `{r['name']}` | {r['status']} | {r['kind']} | {'yes' if r['per_series'] else ''} | "
            f"{_f(r[f'alone_delta_{metric}'], 3 if metric == 'mase' else 4)} | "
            f"{_f(r['best_delta_wape'])} | {_f(r['best_delta_wql'])} | {_f(r['best_delta_mase'], 3)} | "
            f"{r['n_experiments']} | {r['description'].replace('|', '/')} |"
        )
    bt = info["backtests"]
    if not current and bt.empty:
        return out + [""]
    out += ["", "#### Backtest (final holdout, never scored while tuning)", ""]
    if bt.empty:
        out.append("Not run yet with this context.")
    for dp, g in bt.groupby("decision_period", sort=True):
        last_run = g[g["created_at"] == g["created_at"].max()]
        n_runs = g["run_id"].nunique()
        n_cfg = len({tuple(v) for v in g.loc[g["method"] == "timestral_vibe", "vars"]})
        end = config.add_periods(dp, config.HORIZON - 1)
        kind = _window_kind(dp)
        out += [
            f"**Decision {str(dp)[:7]}** (window {str(dp)[:7]}..{str(end)[:7]}, {kind}). "
            f"{n_runs} backtest run(s) in this context, {n_cfg} distinct frozen config(s); latest run "
            f"{str(last_run['created_at'].iloc[0])[:16]} UTC"
            + (
                f", [Langfuse]({_url(last_run['langfuse_trace_id'].iloc[0])})"
                if _url(last_run["langfuse_trace_id"].iloc[0])
                else ""
            )
            + ".",
            "",
        ]
        out += [
            "| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |",
            "|---|---:|---:|---:|---:|---:|---|",
        ]
        order = {"seasonal_naive": 0, "timestral_history_only": 1, "timestral_vibe": 2, "timestral_enriched": 3}
        for r in sorted(last_run.itertuples(), key=lambda r: order.get(r.method, 9)):
            out.append(
                f"| {r.method} | {_v(r.wape)} | {_v(r.wql)} | {_v(r.mase)} | {_f(r.bias, 3)} | "
                f"{_v(r.coverage, 2)} | {', '.join(r.vars) or '-'} |"
            )
        out.append("")
    return out + [""]


METHOD_ORDER = {"seasonal_naive": 0, "timestral_history_only": 1, "timestral_vibe": 2, "timestral_enriched": 3}


def _frozen_scores(target: str, hs: date, frozen: dict | None) -> dict | None:
    """Mean validation metrics of the experiment run with exactly the frozen variable set."""
    if not frozen:
        return None
    match = [r for r in cli.runs(target, hs) if sorted(r["vars"]) == sorted(frozen["vars"])]
    if not match:
        return None
    best = min(match, key=lambda r: cli._score(r, frozen.get("metric") or "wape"))
    return {m: best[f"mean_{m}"] for m in METRICS}


def _md_compare(target: str, ctxs: list[date], infos: list[dict]) -> list[str]:
    """Backtest run counter per window, and the validation results of each context (current first)."""
    allbt = _backtests(target)
    out = [
        "**Backtest run counter** (each window is backtested once per context; a re-run needs `--force`):",
        "",
        "| window | kind | runs |",
        "|---|---|---:|",
    ]
    windows = sorted(set(config.TEST_DECISIONS) | (set(allbt["decision_period"]) if len(allbt) else set()))
    for dp in windows:
        n = allbt.loc[allbt["decision_period"] == dp, "run_id"].nunique() if len(allbt) else 0
        out.append(
            f"| {str(dp)[:7]}..{str(config.add_periods(dp, config.HORIZON - 1))[:7]} | {_window_kind(dp)} | {n} |"
        )
    out.append("")
    rows = [(hs, info) for i, (hs, info) in enumerate(zip(ctxs, infos)) if i == 0 or info["frozen"] or info["baseline"]]
    if len(rows) < 2:  # no previous context with results
        return out
    out += [
        "**Validation folds, by context start** (mean over the folds; MASE is scaled by each series' "
        "in-context seasonal-naive error, so it is not strictly comparable across context lengths):",
        "",
        "| context from | criterion | retained | baseline WAPE | baseline WQL | baseline MASE | frozen WAPE | "
        "frozen WQL | frozen MASE |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for i, (hs, info) in enumerate(rows):
        fz, b = info["frozen"] or {}, info["baseline"] or {}
        f = _frozen_scores(target, hs, info["frozen"]) or {}
        label = f"{str(hs)[:7]}" + (" (current)" if i == 0 else " (previous)")
        out.append(
            f"| {label} | {fz.get('metric', '')} | {', '.join(fz.get('vars', [])) or '-'} | "
            f"{_v(b.get('wape'), 4)} | {_v(b.get('wql'), 4)} | {_v(b.get('mase'))} | {_v(f.get('wape'), 4)} | "
            f"{_v(f.get('wql'), 4)} | {_v(f.get('mase'))} |"
        )
    return out + [""]


def write(out_dir: Path | None = None, targets: list[str] | None = None) -> Path:
    """Generate the report from the active database; returns the markdown path."""
    db.init_schema()  # idempotent: adds the columns/tables of newer versions
    out_dir = Path(out_dir or reports_dir())
    out_dir.mkdir(parents=True, exist_ok=True)
    targets = targets or list(config.TARGETS)
    now = datetime.now(timezone.utc)
    md = [
        "# Forecast covariates: variables studied and retained",
        "",
        f"Generated {now:%Y-%m-%d %H:%M} UTC by `bp variables-report` from database `{config.DATABASE}`. "
        "Regenerated at the end of every `bp tune` and `bp backtest`.",
        "",
        f"**Evaluation.** {EVALUATION_NOTE}",
        "",
        "- **status**: `retained` = in the frozen config; `dropped` = tried, not kept; `discovered` = external "
        "signal found by the discovery agent, never tried; `not tried`.",
        "- **best Δ**: best mean validation score among the experiments containing the variable minus the "
        "history-only baseline (negative = better). Optimistic per-variable summary (a variable that appears in "
        "the best run inherits its score); **Δ alone** is the variable as the only covariate. The rationale "
        "explains the decision.",
        "- **metrics**: WAPE (pooled, dominated by the largest series), WQL (pooled quantile loss over "
        "P10/P50/P90), MASE (per series, scaled by its seasonal naive, averaged: every series counts equally).",
        "- **per series**: the covariate is matched to each series (its material's sector, its origin "
        "country, its product, its own flow) instead of one series for all.",
        f"- **windows**: the tuner scores only the validation folds "
        f"{', '.join(str(d)[:7] for d in config.VALIDATION_DECISIONS)}; the final holdout "
        f"{str(config.HOLDOUT_DECISION)[:7]}..{str(config.add_periods(config.HOLDOUT_DECISION, config.HORIZON - 1))[:7]} "
        "is never scored while tuning and is backtested once (run counter below).",
        f"- **context**: models read history from `config.HISTORY_START` = {str(config.HISTORY_START)[:7]}; "
        "validation results obtained with another context start, if any, are listed below as previous runs.",
        "",
    ]
    csv_rows, bt_rows = [], []
    for t in targets:
        ctxs = contexts(t)
        per_ctx = [variable_rows(t, hs) for hs in ctxs]
        md += [f"## {t}", ""] + _md_compare(t, ctxs, [info for _, info in per_ctx])
        for i, (hs, (rows, info)) in enumerate(zip(ctxs, per_ctx)):
            if i and not info["n_experiments"] and info["backtests"].empty:
                continue
            title = (
                f"Current context: history from {str(hs)[:7]}"
                if i == 0
                else f"Previous run: history from {str(hs)[:7]} (validation folds only)"
            )
            md += _md_context(rows, info, title, current=(i == 0))
            fz, tr = info["frozen"] or {}, info["tuning_run"] or {}
            for r in rows:
                if r["n_experiments"] == 0 and r["status"] != "retained" and i:
                    continue  # previous contexts: only what was actually studied
                csv_rows.append(
                    {
                        **r,
                        "context": "current" if i == 0 else "previous",
                        "frozen_metric": fz.get("metric", ""),
                        "frozen_at": str(fz.get("frozen_at", ""))[:19],
                        "tuning_model": tr.get("tuning_model") or config.TIMESTRAL_TUNING_MODEL,
                        "agent_model": tr.get("agent_model") or "",
                        "frozen_config_trace": info["frozen_url"],
                        "tuner_run_trace": info["tuner_url"],
                    }
                )
        for r in _backtests(t).itertuples():
            bt_rows.append(
                {
                    "target": t,
                    "history_start": r.history_start,
                    "decision_period": r.decision_period,
                    "run_id": r.run_id,
                    "method": r.method,
                    "wape": r.wape,
                    "wql": r.wql,
                    "mase": r.mase,
                    "bias": r.bias,
                    "coverage": r.coverage,
                    "vars": ",".join(r.vars),
                    "created_at": str(r.created_at)[:19],
                    "langfuse_trace": _url(r.langfuse_trace_id),
                }
            )
    path = out_dir / "variables.md"
    path.write_text("\n".join(md).rstrip() + "\n")
    pd.DataFrame(csv_rows).to_csv(out_dir / "variables.csv", index=False)
    pd.DataFrame(bt_rows).to_csv(out_dir / "backtests.csv", index=False)
    return path


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "variables-report":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp variables-report", description=__doc__.strip().split("\n\n")[0])
    p.add_argument("--out", default=None, help="output directory (default: <repo>/reports or $BP_REPORTS_DIR)")
    p.add_argument("--target", choices=list(config.TARGETS), action="append")
    a = p.parse_args(argv)
    path = write(Path(a.out) if a.out else None, a.target)
    print(json.dumps({"report": str(path), "csv": str(path.with_suffix(".csv"))}))
    return 0
