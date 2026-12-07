"""
Deterministic pre-screening of the candidate catalogue (no LLM) and the tuner's search tool.

    bp screen-vars --target T [--top-k K]
    bp search-vars --target T [--material M] [--query TEXT] [--top N]

Screening (`screen`): for every catalogue series (and derived variable, `bp derive`) and the target, the rank correlation (Spearman-like:
Pearson on per-series ranks, pairwise complete) of YEAR-OVER-YEAR growth (log(x_t + c) - log(x_t-12 + c),
which removes the seasonality and the level) between the target series and the candidate LAGGED by k
months, for the lags a forecast can actually use: k from 1 + max(candidate publication lag, target
publication lag) (the last candidate value the model sees at a decision is for d - 1 - that) to that + HORIZON - 1.
- score of a scope = mean |r| over the scope's series at the best common lag ('all' = every series of the
  target; for price/volume also one scope per material = the import flows of that material). |r| because
  Timestral fits the sign per series (an origin can substitute another: negative correlation is useful);
  mean_r (signed) is stored too.
- a series' own flow (imp_/uv_ of the same HS6 and origin) is not a candidate for that series;
  config.CATALOGUE_EXCLUDE removes series a target may not use.
- ONLY data before the earliest validation fold decision is read (SQL cutoffs: target < fold - target lag,
  each candidate < fold - its publication lag), so the validation folds stay out-of-sample for the screening
  and the test window is never read (`screening_cutoff` goes through `folds.assert_tuning_allowed`).

Multiple comparisons: ~1,000 candidates x several lags x ~18 scopes are ranked; the top of such a list
contains chance correlations. The screening only orders what the tuner looks at first. A candidate is kept
only if it lowers the validation metric by the configured margin on the out-of-sample folds, consistently
across folds (`bp experiment`); that is the guard, not the screening score.
"""

from __future__ import annotations

import argparse
import sys
import uuid
import warnings
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd

from . import catalogue, config, db, refdata
from .forecast import features, folds
from .tuner import output

OWN_FLOW_PREFIXES = ("COMEXT", "COMEXT_UV")


def screening_cutoff() -> date:
    """First period NOT readable by the screening: the earliest validation fold decision (checked by the
    tuning guard; it must precede every test window)."""
    d = folds.assert_tuning_allowed(folds.earliest_fold())
    if any(d > t for t in config.TEST_DECISIONS):
        raise folds.HoldoutAccessError(f"earliest validation fold {d} is after a test window")
    return d


# --------------------------------------------------------------------------- data (before the cutoff)
def target_matrix(target: str, cutoff: date) -> pd.DataFrame:
    """Target series (columns) over periods < cutoff - target publication lag (SQL cutoff)."""
    return features.target_frame(target, config.HISTORY_START, config.add_periods(cutoff, -config.target_lag(target)))


def candidate_matrix(index_ids: list[str], cutoff: date) -> pd.DataFrame:
    """Candidate series (columns = index ids), each read only for periods < cutoff - its publication lag."""
    frames = []
    by_lag: dict[int, list[str]] = {}
    for i in index_ids:
        by_lag.setdefault(config.index_lag(i), []).append(i)
    for lag, ids in sorted(by_lag.items()):
        df = db.query_df(
            "SELECT period, index_id, value FROM {db}.real_indices FINAL "
            "WHERE has(splitByChar(',', {ids:String}), toString(index_id)) AND period < {cut:Date} "
            "AND period >= {start:Date}",
            {"ids": ",".join(ids), "cut": config.add_periods(cutoff, -lag), "start": config.HISTORY_START},
        )
        if not df.empty:
            frames.append(df)
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True)
    df["period"] = pd.to_datetime(df["period"])
    return df.pivot_table(index="period", columns="index_id", values="value", aggfunc="mean")


def yoy(df: pd.DataFrame, grid: pd.DatetimeIndex) -> pd.DataFrame:
    """Year-over-year log growth on a monthly grid (missing months stay missing)."""
    x = df.reindex(grid).astype(float)
    c = 0.01 * x.abs().median() + 1e-9
    lx = np.log(x.clip(lower=0) + c)
    return lx - lx.shift(config.SEASON_LENGTH)


def _corr(y: np.ndarray, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pairwise-complete Pearson correlation of y (T,) with every column of X (T, K): (r, n)."""
    m = np.isfinite(X) & np.isfinite(y)[:, None]
    n = m.sum(axis=0)
    xm, ym = np.where(m, X, 0.0), np.where(m, y[:, None], 0.0)
    with np.errstate(all="ignore"):
        mx, my = xm.sum(0) / n, ym.sum(0) / n
        cov = (xm * ym).sum(0) / n - mx * my
        vx, vy = (xm**2).sum(0) / n - mx**2, (ym**2).sum(0) / n - my**2
        r = cov / np.sqrt(vx * vy)
    r[(n < config.SCREEN_MIN_POINTS) | ~np.isfinite(r)] = np.nan
    return r, n


def _groups(target: str, series: list[str]) -> dict[str, list[str]]:
    groups = {"all": list(series)}
    if config.TARGETS[target] == "supplier_id":
        sups = refdata.suppliers_by_id()
        for sid in series:
            if sid in sups:
                groups.setdefault(sups[sid].material_id, []).append(sid)
    return groups


def own_ids(target: str, series: list[str]) -> dict[str, set[str]]:
    """series id -> the catalogue ids of its own import flow (tonnes and unit value), never its candidates."""
    if config.TARGETS[target] != "supplier_id":
        return {s: set() for s in series}
    sups, mats = refdata.suppliers_by_id(), refdata.materials_by_id()
    out = {}
    for sid in series:
        sup = sups.get(sid)
        m = mats.get(sup.material_id) if sup else None
        out[sid] = {f"{p}/{m.hs6}/{sup.country}" for p in OWN_FLOW_PREFIXES} if m and m.hs6 else set()
    return out


def candidates(target: str) -> pd.DataFrame:
    """The catalogue and the derived variables (`bp derive`) usable for `target`, as catalogue rows."""
    from .forecast import derived

    ent = catalogue.entries()
    ent = ent[[not catalogue.excluded(target, i) for i in ent["index_id"]]]
    dv = derived.entries(target)
    return pd.concat([ent, dv[ent.columns]], ignore_index=True) if len(dv) else ent


def _is_derived(index_id: str) -> bool:
    return index_id.startswith("DERIVED/")


def derived_matrices(
    names: dict[str, str], series: list[str], grid: pd.DatetimeIndex, cutoff: date, target: str
) -> dict[str, pd.DataFrame]:
    """index_id -> (grid x series) values of derived variables as known at `cutoff` (each input read with its
    own publication lag, like candidate_matrix)."""
    from .forecast import derived

    return {
        i: pd.DataFrame(derived.values(n, target, series, grid, cutoff).T, index=grid, columns=series)
        for i, n in names.items()
    }


def screen(
    target: str, top_k: int = config.SCREEN_TOP_K, entries: pd.DataFrame | None = None, cutoff: date | None = None
) -> pd.DataFrame:
    """Score every catalogue entry and derived variable (or `entries`) for `target`, per scope. One row per
    scope x entry with score, mean_r, best_lag, n_points, n_series, rank, top."""
    cutoff = cutoff or screening_cutoff()
    ent = candidates(target) if entries is None else entries
    ent = ent[[not catalogue.excluded(target, i) for i in ent["index_id"]]]
    cols = [
        "target",
        "scope",
        "name",
        "index_id",
        "score",
        "mean_r",
        "best_lag",
        "n_points",
        "n_series",
        "rank",
        "top",
        "cutoff",
    ]
    Y = target_matrix(target, cutoff)
    if ent.empty or Y.empty:
        return pd.DataFrame(columns=cols)
    grid = pd.date_range(
        pd.Timestamp(config.HISTORY_START), pd.Timestamp(cutoff), freq=config.PERIOD_FREQ, inclusive="left"
    )
    X = candidate_matrix([i for i in ent["index_id"] if not _is_derived(i)], cutoff)
    derived_ids = dict(zip(ent["index_id"], ent["name"]))
    derived_ids = {i: n for i, n in derived_ids.items() if _is_derived(i)}
    # derived variables: one column per series (a per-flow variable differs between flows)
    per_series_X = derived_matrices(derived_ids, list(Y.columns), grid, cutoff, target)
    for i, m in per_series_X.items():
        X = X.reindex(grid) if not X.empty else pd.DataFrame(index=grid)
        X[i] = m.iloc[:, 0]  # placeholder column, replaced per series below
    ids = [i for i in ent["index_id"] if i in X.columns]
    if not ids:
        return pd.DataFrame(columns=cols)
    Yg = yoy(Y, grid).rank(pct=True)
    Xg = yoy(X[ids], grid).rank(pct=True).to_numpy(dtype=float)
    per_series_cols = {ids.index(i): yoy(m, grid).rank(pct=True) for i, m in per_series_X.items() if i in ids}
    lag_t = config.target_lag(target)
    kmin = np.array([1 + max(config.index_lag(i), lag_t) for i in ids])
    ks = list(range(int(kmin.min()), int(kmin.max()) + config.HORIZON))
    series = list(Yg.columns)
    R = np.full((len(series), len(ks), len(ids)), np.nan)
    N = np.zeros_like(R)
    owns = own_ids(target, series)
    for s, sid in enumerate(series):
        y = Yg[sid].to_numpy(dtype=float)
        own = np.array([i in owns[sid] for i in ids])
        Xsid = Xg.copy()
        for c, ranks in per_series_cols.items():
            Xsid[:, c] = ranks[sid].to_numpy(dtype=float)
        for j, k in enumerate(ks):
            Xs = np.full_like(Xsid, np.nan)
            Xs[k:] = Xsid[:-k]
            R[s, j], N[s, j] = _corr(y, Xs)
            R[s, j, own] = np.nan
    usable = np.array([[kmin[c] <= k < kmin[c] + config.HORIZON for c in range(len(ids))] for k in ks])  # (L, K)
    rows = []
    name_of = dict(zip(ent["index_id"], ent["name"]))
    for scope, sids in _groups(target, series).items():
        idx = [series.index(s) for s in sids]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN slices
            absr = np.nanmean(np.abs(R[idx]), axis=0)  # (L, K)
        absr[~usable] = np.nan
        best = np.where(np.isfinite(absr).any(axis=0), np.argmax(np.nan_to_num(absr, nan=-1.0), axis=0), -1)
        for c, i in enumerate(ids):
            b = best[c]
            if b < 0 or not np.isfinite(absr[b, c]):
                continue
            r_b = R[idx, b, c]
            ok = np.isfinite(r_b)
            rows.append(
                {
                    "target": target,
                    "scope": scope,
                    "name": name_of[i],
                    "index_id": i,
                    "score": round(float(absr[b, c]), 4),
                    "mean_r": round(float(np.mean(r_b[ok])), 4),
                    "best_lag": int(ks[b]),
                    "n_points": int(np.median(N[idx, b, c][ok])),
                    "n_series": int(ok.sum()),
                    "cutoff": cutoff,
                }
            )
    df = pd.DataFrame(rows, columns=[c for c in cols if c not in ("rank", "top")])
    if df.empty:
        return pd.DataFrame(columns=cols)
    df = df.sort_values(["scope", "score", "name"], ascending=[True, False, True])
    df["rank"] = df.groupby("scope").cumcount() + 1
    df["top"] = (df["rank"] <= top_k).astype("uint8")
    return df[cols].reset_index(drop=True)


def run(target: str, top_k: int = config.SCREEN_TOP_K) -> dict:
    """Screen and store (table `screening`, one run_id)."""
    db.init_schema()
    df = screen(target, top_k)
    run_id = f"scr-{uuid.uuid4().hex[:10]}"
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if len(df):
        db.insert_df(
            "screening",
            df.drop(columns=["index_id"])
            .assign(run_id=run_id, screened_at=now, history_start=config.HISTORY_START)
            .astype({"best_lag": "uint8", "n_points": "uint32", "n_series": "uint32", "rank": "uint32"}),
        )
    top = df[(df["scope"] == "all") & (df["top"] == 1)] if len(df) else df
    return {
        "target": target,
        "run_id": run_id,
        "cutoff": str(screening_cutoff()),
        "catalogue_size": len(catalogue.entries()),
        "screened": int(df["name"].nunique()) if len(df) else 0,
        "scopes": int(df["scope"].nunique()) if len(df) else 0,
        "top_k": top_k,
        "top_all": [
            {"name": r.name, "score": r.score, "lag": r.best_lag, "mean_r": r.mean_r} for r in top.head(10).itertuples()
        ],
    }


def latest(target: str) -> pd.DataFrame:
    """Rows of the latest screening run of `target` (current context start)."""
    df = db.query_df(
        "SELECT * FROM {db}.screening WHERE target = {t:String} AND run_id = (SELECT argMax(run_id, screened_at) "
        "FROM {db}.screening WHERE target = {t:String} AND history_start = {hs:Date}) ORDER BY scope, rank",
        {"t": target, "hs": config.HISTORY_START},
    )
    if not df.empty:
        df["cutoff"] = pd.to_datetime(df["cutoff"]).dt.date
    return df


# --------------------------------------------------------------------------- search (the tuner's tool)
def _tried(target: str) -> set[str]:
    from .tuner import cli

    return {v for r in cli.runs(target) for v in r["vars"]}


def search(target: str, material: str | None = None, query: str | None = None, top: int = config.SCREEN_TOP_K) -> dict:
    scope = material or "all"
    if material and config.TARGETS[target] != "supplier_id":
        raise ValueError(f"--material only applies to import targets (price, volume), not {target}")
    if material and material not in refdata.materials_by_id():
        raise ValueError(f"unknown material {material!r}; one of {sorted(refdata.materials_by_id())}")
    ent = candidates(target).drop_duplicates("name").set_index("name")
    scr = latest(target)
    scr = scr[scr["scope"] == scope] if len(scr) else scr
    tokens = [t for t in (query or "").lower().split() if t]

    def match(name: str) -> bool:
        text = f"{name} {ent.loc[name, 'description'] if name in ent.index else ''}".lower()
        return all(t in text for t in tokens)

    rows = []
    if len(scr):
        pool = scr[[match(n) for n in scr["name"]]] if tokens else scr[scr["top"] == 1]
        for r in pool.head(top).itertuples():
            rows.append(
                {
                    "name": catalogue.scoped_name(r.name, scope),
                    "score": round(float(r.score), 3),
                    "r": round(float(r.mean_r), 3),
                    "lag": int(r.best_lag),
                    "n": int(r.n_points),
                    "rank": int(r.rank),
                    "description": ent.loc[r.name, "description"] if r.name in ent.index else "",
                }
            )
    if tokens and len(rows) < top:  # catalogue entries not (yet) screened, e.g. fetched
        seen = {catalogue.split_scope(r["name"])[0] for r in rows}
        screened = set(scr["name"]) if len(scr) else set()
        for name in ent.index:
            if len(rows) >= top:
                break
            if name not in seen and name not in screened and match(name):
                rows.append(
                    {
                        "name": catalogue.scoped_name(name, scope),
                        "score": None,
                        "r": None,
                        "lag": None,
                        "n": int(ent.loc[name, "n_points"]),
                        "rank": None,
                        "description": ent.loc[name, "description"],
                    }
                )
    tried = _tried(target)
    for r in rows:
        r["tried"] = r["name"] in tried
    last_fold = max(config.VALIDATION_DECISIONS)
    signals = [
        {"name": v["name"], "kind": "known", "description": v["description"][:200], "tried": v["name"] in tried}
        for v in features.available_variables(target, last_fold)
        if v["source"] == "external_signals"
    ]
    out = {
        "target": target,
        "scope": scope,
        "query": query or "",
        "catalogue_size": len(ent),
        "screened_before": str(scr["cutoff"].iloc[0]) if len(scr) else None,
        "score_help": "mean |rank correlation| of year-over-year growth with the target series at the best usable "
        "lag (months), on data before the first validation fold; r = signed mean; a hint, not proof",
        "candidates": rows,
    }
    if config.TARGETS[target] == "supplier_id" and not material:
        out["materials"] = sorted({s.material_id for s in refdata.suppliers() if s.source == "comext"})
    if signals:
        out["signals"] = signals
    if not len(scr):
        out["note"] = "no screening yet for this target: run `bp screen-vars` (outside the tuner)"
    return out


# --------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    cmd = argv[0] if argv and argv[0] in ("screen-vars", "search-vars") else None
    if cmd is None:
        output.error("usage: bp screen-vars|search-vars --target T ...")
        return 2
    p = argparse.ArgumentParser(prog=f"bp {cmd}")
    p.add_argument("--target", required=True, choices=list(config.TARGETS))
    if cmd == "screen-vars":
        p.add_argument("--top-k", type=int, default=config.SCREEN_TOP_K)
    else:
        p.add_argument("--material", default=None, help="rank for the flows of one material (price, volume)")
        p.add_argument("--query", default=None, help="words that must all appear in the name or description")
        p.add_argument("--top", type=int, default=config.SCREEN_TOP_K)
    a = p.parse_args(argv[1:])
    try:
        if cmd == "screen-vars":
            output.emit(run(a.target, a.top_k))
        else:
            output.emit(search(a.target, a.material, a.query, max(1, min(a.top, 60))))
    except (ValueError, folds.HoldoutAccessError) as e:
        output.error(str(e), type(e).__name__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
