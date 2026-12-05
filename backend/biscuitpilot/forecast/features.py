"""
Model inputs for Timestral: target series + covariates, with strict leakage control.

Publication lag (ragged edge). At a decision on period d, a target published `lag` periods late
(config.PUBLICATION_LAG via config.target_lag) has context up to d - 1 - lag only. The model forecasts
lag + H steps from the cut; the first `lag` steps (a nowcast of months already past but not yet
published) are dropped and the H steps from d on are the forecast, the only ones scored. The live run,
the validation folds and the backtest all follow this rule (imports: lag 2, company sales: lag 0).

Leakage rules (the backtest is only honest if these hold):
- the target context stops strictly before cut = d - lag (SQL cutoff, not slicing);
- 'past' covariates from `real_indices` are read only for periods published at d (SQL cutoff at
  d - config.index_lag(index_id)), then forward-filled;
- calendar features in `period_features` are 'known' over the context and the horizon;
- `external_signals` rows are usable only if `announced_on <= d`; they become known-future covariates
  (start_period..end_period = value, else 0) scoped by `scope`;
- actuals over [d, d + H) are returned separately (for scoring) and never fed to the model.

Targets (series_id convention: config.TARGETS):
- demand: sales.qty_t per channel_id (tonnes of finished product)
- price : supply_flows.unit_price per supplier_id (EUR/kg; months with a tiny flow are missing)
- volume: supply_flows.qty_t per supplier_id (tonnes imported from that origin country)
"""

from __future__ import annotations

import re
from datetime import date

import numpy as np
import pandas as pd

from .. import config, db, refdata
from .folds import as_date

TARGET_SQL = {
    "demand": "SELECT period, channel_id AS series_id, sum(qty_t) AS y FROM {db}.sales "
              "WHERE period >= {start:Date} AND period < {end:Date} GROUP BY period, channel_id",
    "price": "SELECT period, supplier_id AS series_id, avg(unit_price) AS y FROM {db}.supply_flows "
             "WHERE period >= {start:Date} AND period < {end:Date} AND isFinite(unit_price) "
             "GROUP BY period, supplier_id",
    "volume": "SELECT period, supplier_id AS series_id, sum(qty_t) AS y FROM {db}.supply_flows "
              "WHERE period >= {start:Date} AND period < {end:Date} GROUP BY period, supplier_id",
}
SERIES_SQL = {
    "demand": "SELECT DISTINCT channel_id AS series_id FROM {db}.sales",
    "price": "SELECT DISTINCT supplier_id AS series_id FROM {db}.supply_flows WHERE isFinite(unit_price)",
    "volume": "SELECT DISTINCT supplier_id AS series_id FROM {db}.supply_flows",
}


def _check_target(target: str) -> None:
    if target not in config.TARGETS:
        raise ValueError(f"unknown target {target!r}; expected one of {list(config.TARGETS)}")


def default_series_ids(target: str) -> list[str]:
    _check_target(target)
    if config.TARGETS[target] == "channel_id":
        return list(config.CHANNELS)
    return [s.supplier_id for s in refdata.suppliers()]


def history_index(cut: date) -> pd.DatetimeIndex:
    """Context periods: HISTORY_START .. cut (excluded)."""
    n = config.periods_between(config.HISTORY_START, cut)
    if n <= 0:
        raise ValueError(f"cut {cut} leaves no history after {config.HISTORY_START}")
    return config.period_index(config.HISTORY_START, n)


def _to_ts(col: pd.Series) -> pd.Series:
    return pd.to_datetime(col).dt.tz_localize(None).dt.normalize() if len(col) else pd.to_datetime(col)


# --------------------------------------------------------------------------- target series
def target_frame(target: str, start: date, end: date) -> pd.DataFrame:
    """Wide frame (index period, columns series_id) of the target for start <= period < end."""
    _check_target(target)
    df = db.query_df(TARGET_SQL[target], {"start": start, "end": end})
    if df.empty:
        return pd.DataFrame()
    df["period"] = _to_ts(df["period"])
    df["series_id"] = df["series_id"].astype(str)
    return df.pivot_table(index="period", columns="series_id", values="y", aggfunc="mean")


def series_ids_for(target: str) -> list[str]:
    """Series present in the data, in reference order (falls back to the reference list if empty)."""
    known = default_series_ids(target)
    df = db.query_df(SERIES_SQL[target])
    present = set(df["series_id"].astype(str)) if not df.empty else set()
    ids = [s for s in known if s in present] + sorted(present - set(known))
    return ids or known


# --------------------------------------------------------------------------- variable registry
def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", str(name).strip().lower()).strip("_") or "signal"


def _scope_applies(scope: str, target: str, series_id: str, suppliers: dict | None = None) -> bool:
    scope = (scope or "all").strip()
    if scope in ("", "all"):
        return True
    if config.TARGETS[target] == "channel_id":
        return series_id == scope
    sup = (suppliers if suppliers is not None else refdata.suppliers_by_id()).get(series_id)
    return series_id == scope or (sup is not None and sup.material_id == scope)


def _scope_relevant(scope: str, target: str) -> bool:
    sups = refdata.suppliers_by_id()
    return any(_scope_applies(scope, target, s, sups) for s in default_series_ids(target))


def announced_signals(decision) -> pd.DataFrame:
    """external_signals rows announced on or before the decision (latest version of each row)."""
    df = db.query_df(
        "SELECT signal_id, name, kind, start_period, end_period, value, scope, announced_on, source_url, "
        "discovered_by, description FROM {db}.external_signals FINAL "
        "WHERE announced_on <= {d:Date} ORDER BY name, start_period",
        {"d": as_date(decision)})
    if df.empty:
        return df
    for c in ("start_period", "end_period", "announced_on"):
        df[c] = _to_ts(df[c])
    df["var"] = df["name"].map(_slug)
    return df


def _features_present() -> set[str]:
    df = db.query_df("SELECT DISTINCT feature FROM {db}.period_features")
    out = set(df["feature"].astype(str)) if not df.empty else set()
    idx = db.query_df("SELECT DISTINCT index_id FROM {db}.real_indices")
    ids = set(idx["index_id"].astype(str)) if not idx.empty else set()
    return out | {v.name for v in config.BASE_VARIABLES if v.index_id and v.index_id in ids}


def available_variables(target: str, decision) -> list[dict]:
    """Base variables applicable to `target` (with data) + external signals announced by the decision."""
    _check_target(target)
    d = as_date(decision)
    present = _features_present()
    out = [{"name": v.name, "kind": v.kind, "source": v.source, "description": v.description}
           for v in config.BASE_VARIABLES if target in v.targets and v.name in present]
    taken = {v["name"] for v in out} | set(config.BASE_VARIABLES_BY_NAME)
    sig = announced_signals(d)
    if not sig.empty:
        for var, rows in sig.groupby("var", sort=True):
            rows = rows[[_scope_relevant(s, target) for s in rows["scope"]]]
            if rows.empty or var in taken:
                continue
            first = rows.iloc[-1]
            scopes = sorted(set(rows["scope"].astype(str)))
            out.append({
                "name": var, "kind": "known", "source": "external_signals",
                "description": f"{first['description']} (external signal, {len(rows)} occurrence(s), "
                               f"scope={','.join(scopes)}, announced from {rows['announced_on'].min().date()}, "
                               f"source: {first['discovered_by'] or 'n/a'})",
            })
            taken.add(var)
    return out


# --------------------------------------------------------------------------- covariate values
def _period_feature(name: str, index: pd.DatetimeIndex, cutoff: date) -> np.ndarray:
    df = db.query_df(
        "SELECT period, value FROM {db}.period_features FINAL WHERE feature = {f:String} AND period < {cut:Date}",
        {"f": name, "cut": cutoff})
    if df.empty:
        return np.full(len(index), np.nan)
    s = pd.Series(df["value"].astype(float).values, index=_to_ts(df["period"])).groupby(level=0).mean()
    return s.reindex(index).to_numpy(dtype=float)


def _index_values(index_id: str, index: pd.DatetimeIndex, decision: date) -> np.ndarray:
    """A real index over `index`, using only the periods published at `decision` (forward-filled later)."""
    cut = config.add_periods(decision, -config.index_lag(index_id))
    df = db.query_df(
        "SELECT period, value FROM {db}.real_indices FINAL WHERE index_id = {i:String} AND period < {cut:Date}",
        {"i": index_id, "cut": cut})
    if df.empty:
        return np.full(len(index), np.nan)
    s = pd.Series(df["value"].astype(float).values, index=_to_ts(df["period"])).groupby(level=0).mean()
    return s.reindex(index).to_numpy(dtype=float)


def _signal_matrix(var: str, target: str, series_ids: list[str], index: pd.DatetimeIndex,
                   decision: date) -> np.ndarray:
    sig = announced_signals(decision)
    out = np.zeros((len(series_ids), len(index)))
    if sig.empty:
        return out
    sups = refdata.suppliers_by_id()
    for _, r in sig[sig["var"] == var].iterrows():
        val = float(r["value"]) if float(r["value"] or 0) != 0 else 1.0
        in_window = (index >= r["start_period"]) & (index <= r["end_period"])
        for b, sid in enumerate(series_ids):
            if _scope_applies(r["scope"], target, sid, sups):
                out[b, in_window] = np.where(np.abs(out[b, in_window]) >= abs(val), out[b, in_window], val)
    return out


def _fill(x: np.ndarray) -> np.ndarray:
    """(B, L): forward fill, then back fill, then 0."""
    df = pd.DataFrame(x.T)
    return df.ffill().bfill().fillna(0.0).to_numpy(dtype=float).T


def _standardize(x: np.ndarray, n_hist: int) -> np.ndarray:
    """Z-score each row on its history part; binary indicators are left untouched."""
    vals = np.unique(x[np.isfinite(x)])
    if len(vals) <= 2 and set(vals.tolist()) <= {0.0, 1.0}:
        return x
    h = x[:, :n_hist]
    mu = np.nanmean(h, axis=1, keepdims=True)
    sd = np.nanstd(h, axis=1, keepdims=True)
    sd = np.where(~np.isfinite(sd) | (sd < 1e-9), 1.0, sd)
    return (x - np.nan_to_num(mu)) / sd


def build_inputs(target: str, variables: list[str], decision, horizon: int = config.HORIZON,
                 series_ids: list[str] | None = None) -> dict:
    """Timestral inputs per CONTRACTS.md. Unknown variables (not available at the decision) raise."""
    _check_target(target)
    d = as_date(decision)
    if d != config.period_of(d):
        raise ValueError(f"decision {d} is not the first day of a {config.PERIOD_NAME}")
    lag = config.target_lag(target)
    cut = config.add_periods(d, -lag)
    hist = history_index(cut)
    fut = config.period_index(cut, lag + horizon)            # nowcast (lag) + forecast (horizon)
    scored = fut[lag:]
    full = hist.append(fut)
    T, F = len(hist), len(fut)

    ids = series_ids or series_ids_for(target)
    y = target_frame(target, config.HISTORY_START, cut)                    # strictly before the cut
    y = y.reindex(index=hist, columns=ids) if not y.empty else pd.DataFrame(np.nan, index=hist, columns=ids)
    context = y.to_numpy(dtype=float).T[:, None, :]                         # (B,1,T)

    act = target_frame(target, d, config.add_periods(d, horizon))
    actuals = None
    if not act.empty:
        a = act.reindex(index=scored, columns=ids).to_numpy(dtype=float).T   # (B,H)
        actuals = a if np.isfinite(a).any() else None

    registry = {v["name"]: v for v in available_variables(target, d)}
    unknown = [v for v in variables if v not in registry]
    if unknown:
        raise ValueError(f"variables not available for {target} at {d}: {unknown}; "
                         f"available: {sorted(registry)}")

    past, known, past_names, known_names = [], [], [], []
    B = len(ids)
    for name in dict.fromkeys(variables):                                    # dedupe, keep order
        meta = registry[name]
        base = config.BASE_VARIABLES_BY_NAME.get(name)
        if meta["source"] == "external_signals":
            x = _signal_matrix(name, target, ids, full, d)
        elif meta["source"] == "real_indices":
            x = np.tile(_index_values(base.index_id, hist, d), (B, 1))
        else:
            cutoff = cut if meta["kind"] == "past" else (fut[-1] + pd.Timedelta(days=1)).date()
            x = np.tile(_period_feature(name, hist if meta["kind"] == "past" else full, cutoff), (B, 1))
        if meta["kind"] == "past":
            x = _standardize(_fill(x[:, :T]), T)
            assert x.shape == (B, T)
            past.append(x)
            past_names.append(name)
        else:
            x = _standardize(_fill(x), T)
            assert x.shape == (B, T + F)
            known.append(x)
            known_names.append(name)

    return {
        "target": target,
        "decision": d,
        "series_ids": ids,
        "context": context.astype(np.float32),
        "past_covariates": np.stack(past, axis=1).astype(np.float32) if past else None,
        "known_covariates": np.stack(known, axis=1).astype(np.float32) if known else None,
        "past_names": past_names,
        "known_names": known_names,
        "history_index": hist,
        "future_index": fut,          # lag + horizon periods given to the model
        "scored_index": scored,       # the horizon periods from the decision on
        "n_nowcast": lag,
        "actuals": actuals,
    }
