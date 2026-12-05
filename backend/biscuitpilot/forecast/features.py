"""
Model inputs for Timestral: target series + covariates, with strict leakage control.

Leakage rules (the backtest is only honest if these hold):
- the target context stops strictly before `decision_week`;
- `kind == 'past'` covariates are read only for weeks < decision_week (SQL cutoff, not slicing);
- monthly indices (FRED) are considered published one month after their month starts, then
  forward-filled weekly;
- `external_signals` rows are usable only if `announced_on <= decision_week`; they become
  known-future covariates (start_week..end_week = value, else 0) scoped by `scope`;
- actuals over the horizon are returned separately (for scoring) and never fed to the model.

Targets (series_id convention: config.TARGETS):
- demand: sum of weekly_sales.units_kg per channel_id
- price : material_prices.price per supplier_id
- delay : supplier_weekly.avg_delay_days per supplier_id
- volume: supplier_weekly.fill_rate per supplier_id
"""

from __future__ import annotations

import re
from datetime import date, timedelta

import numpy as np
import pandas as pd

from .. import config, db
from .folds import as_date

TARGET_SQL = {
    "demand": "SELECT week, channel_id AS series_id, sum(units_kg) AS y FROM {db}.weekly_sales "
              "WHERE week >= {start:Date} AND week < {end:Date} GROUP BY week, channel_id",
    "price": "SELECT week, supplier_id AS series_id, avg(price) AS y FROM {db}.material_prices "
             "WHERE week >= {start:Date} AND week < {end:Date} GROUP BY week, supplier_id",
    "delay": "SELECT week, supplier_id AS series_id, avg(avg_delay_days) AS y FROM {db}.supplier_weekly "
             "WHERE week >= {start:Date} AND week < {end:Date} GROUP BY week, supplier_id",
    "volume": "SELECT week, supplier_id AS series_id, avg(fill_rate) AS y FROM {db}.supplier_weekly "
              "WHERE week >= {start:Date} AND week < {end:Date} GROUP BY week, supplier_id",
}


def _check_target(target: str) -> None:
    if target not in config.TARGETS:
        raise ValueError(f"unknown target {target!r}; expected one of {list(config.TARGETS)}")


def default_series_ids(target: str) -> list[str]:
    _check_target(target)
    if config.TARGETS[target] == "channel_id":
        return list(config.CHANNELS)
    return [s.supplier_id for s in config.SUPPLIERS]


def week_index(start: date, n: int) -> pd.DatetimeIndex:
    return pd.DatetimeIndex([pd.Timestamp(start + timedelta(weeks=i)) for i in range(n)])


def history_index(decision_week: date) -> pd.DatetimeIndex:
    n = (decision_week - config.HISTORY_START).days // 7
    if n <= 0:
        raise ValueError(f"decision_week {decision_week} leaves no history")
    return week_index(config.HISTORY_START, n)


def _to_ts(col: pd.Series) -> pd.Series:
    return pd.to_datetime(col).dt.tz_localize(None).dt.normalize() if len(col) else pd.to_datetime(col)


# --------------------------------------------------------------------------- target series
def target_frame(target: str, start: date, end: date) -> pd.DataFrame:
    """Wide frame (index week, columns series_id) of the target for start <= week < end."""
    _check_target(target)
    df = db.query_df(TARGET_SQL[target], {"start": start, "end": end})
    if df.empty:
        return pd.DataFrame()
    df["week"] = _to_ts(df["week"])
    df["series_id"] = df["series_id"].astype(str)
    return df.pivot_table(index="week", columns="series_id", values="y", aggfunc="mean")


SERIES_TABLE = {"demand": ("weekly_sales", "channel_id"), "price": ("material_prices", "supplier_id"),
                "delay": ("supplier_weekly", "supplier_id"), "volume": ("supplier_weekly", "supplier_id")}


def series_ids_for(target: str) -> list[str]:
    """Series present in the data, in config order (falls back to config if the table is empty)."""
    known = default_series_ids(target)
    table, col = SERIES_TABLE[target]
    df = db.query_df(f"SELECT DISTINCT {col} AS series_id FROM {{db}}.{table}")
    present = set(df["series_id"].astype(str)) if not df.empty else set()
    ids = [s for s in known if s in present] + sorted(present - set(known))
    return ids or known


# --------------------------------------------------------------------------- variable registry
def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", str(name).strip().lower()).strip("_") or "signal"


def _scope_applies(scope: str, target: str, series_id: str) -> bool:
    scope = (scope or "all").strip()
    if scope in ("", "all"):
        return True
    if config.TARGETS[target] == "channel_id":
        return series_id == scope
    sup = config.SUPPLIERS_BY_ID.get(series_id)
    return series_id == scope or (sup is not None and sup.material_id == scope)


def _scope_relevant(scope: str, target: str) -> bool:
    return any(_scope_applies(scope, target, s) for s in default_series_ids(target))


def announced_signals(decision_week: date) -> pd.DataFrame:
    """external_signals rows announced on or before decision_week (latest version of each row)."""
    df = db.query_df(
        "SELECT signal_id, name, kind, start_week, end_week, value, scope, announced_on, source_url, "
        "discovered_by, description FROM {db}.external_signals FINAL "
        "WHERE announced_on <= {d:Date} ORDER BY name, start_week",
        {"d": as_date(decision_week)})
    if df.empty:
        return df
    for c in ("start_week", "end_week", "announced_on"):
        df[c] = _to_ts(df[c])
    df["var"] = df["name"].map(_slug)
    return df


def _features_present() -> set[str]:
    df = db.query_df("SELECT DISTINCT feature FROM {db}.weekly_features")
    out = set(df["feature"].astype(str)) if not df.empty else set()
    idx = db.query_df("SELECT DISTINCT index_id FROM {db}.real_indices")
    if not idx.empty:
        ids = set(idx["index_id"].astype(str))
        out |= {name for name, fred in config.FRED_SERIES.items() if name in ids or fred in ids}
    return out


def available_variables(target: str, decision_week) -> list[dict]:
    """Base variables applicable to `target` (with data) + external signals announced by decision_week."""
    _check_target(target)
    d = as_date(decision_week)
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
                "description": f"{first['description']} (signal externe, {len(rows)} occurrence(s), "
                               f"scope={','.join(scopes)}, annoncé dès le {rows['announced_on'].min().date()}, "
                               f"source: {first['discovered_by'] or 'n/a'})",
            })
            taken.add(var)
    return out


# --------------------------------------------------------------------------- covariate values
def _weekly_feature(name: str, index: pd.DatetimeIndex, cutoff: date) -> np.ndarray:
    df = db.query_df(
        "SELECT week, value FROM {db}.weekly_features FINAL WHERE feature = {f:String} AND week < {cut:Date}",
        {"f": name, "cut": cutoff})
    if df.empty:
        return np.full(len(index), np.nan)
    s = pd.Series(df["value"].astype(float).values, index=_to_ts(df["week"])).groupby(level=0).mean()
    return s.reindex(index).to_numpy(dtype=float)


def _monthly_index(name: str, index: pd.DatetimeIndex, decision_week: date) -> np.ndarray:
    df = db.query_df(
        "SELECT month, value FROM {db}.real_indices FINAL WHERE index_id IN ({a:String}, {b:String}) ORDER BY month",
        {"a": name, "b": config.FRED_SERIES.get(name, name)})
    if df.empty:
        return np.full(len(index), np.nan)
    month = _to_ts(df["month"])
    published = month + pd.DateOffset(months=1)          # monthly average known once the month is over
    s = pd.Series(df["value"].astype(float).values, index=published).groupby(level=0).mean()
    s = s[s.index <= pd.Timestamp(decision_week)]
    if s.empty:
        return np.full(len(index), np.nan)
    return s.reindex(s.index.union(index)).sort_index().ffill().reindex(index).to_numpy(dtype=float)


def _signal_matrix(var: str, target: str, series_ids: list[str], index: pd.DatetimeIndex,
                   decision_week: date) -> np.ndarray:
    sig = announced_signals(decision_week)
    out = np.zeros((len(series_ids), len(index)))
    if sig.empty:
        return out
    for _, r in sig[sig["var"] == var].iterrows():
        val = float(r["value"]) if float(r["value"] or 0) != 0 else 1.0
        in_window = (index >= r["start_week"]) & (index <= r["end_week"])
        for b, sid in enumerate(series_ids):
            if _scope_applies(r["scope"], target, sid):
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


def build_inputs(target: str, variables: list[str], decision_week, horizon: int = config.HORIZON_WEEKS,
                 series_ids: list[str] | None = None) -> dict:
    """Timestral inputs per CONTRACTS.md. Unknown variables (not available at decision_week) raise."""
    _check_target(target)
    d = as_date(decision_week)
    if d.weekday() != 0:
        raise ValueError(f"decision_week {d} is not a Monday")
    hist = history_index(d)
    fut = week_index(d, horizon)
    full = hist.append(fut)
    T, H = len(hist), len(fut)

    ids = series_ids or series_ids_for(target)
    y = target_frame(target, config.HISTORY_START, d)                       # strictly before d
    y = y.reindex(index=hist, columns=ids) if not y.empty else pd.DataFrame(np.nan, index=hist, columns=ids)
    context = y.to_numpy(dtype=float).T[:, None, :]                          # (B,1,T)

    act = target_frame(target, d, d + timedelta(weeks=horizon))
    actuals = None
    if not act.empty:
        a = act.reindex(index=fut, columns=ids).to_numpy(dtype=float).T     # (B,H)
        actuals = a if np.isfinite(a).any() else None

    registry = {v["name"]: v for v in available_variables(target, d)}
    unknown = [v for v in variables if v not in registry]
    if unknown:
        raise ValueError(f"variables not available for {target} at {d}: {unknown}; "
                         f"available: {sorted(registry)}")

    past, known, past_names, known_names = [], [], [], []
    B = len(ids)
    for name in dict.fromkeys(variables):                                     # dedupe, keep order
        meta = registry[name]
        if meta["source"] == "external_signals":
            x = _signal_matrix(name, target, ids, full, d)
        elif meta["source"] == "real_indices":
            x = np.tile(_monthly_index(name, hist, d), (B, 1))
        else:
            cutoff = d if meta["kind"] == "past" else (fut[-1] + pd.Timedelta(days=1)).date()
            x = np.tile(_weekly_feature(name, hist if meta["kind"] == "past" else full, cutoff), (B, 1))
        if meta["kind"] == "past":
            x = _standardize(_fill(x[:, :T]), T)
            assert x.shape == (B, T)
            past.append(x)
            past_names.append(name)
        else:
            x = _standardize(_fill(x), T)
            assert x.shape == (B, T + H)
            known.append(x)
            known_names.append(name)

    return {
        "target": target,
        "decision_week": d,
        "series_ids": ids,
        "context": context.astype(np.float32),
        "past_covariates": np.stack(past, axis=1).astype(np.float32) if past else None,
        "known_covariates": np.stack(known, axis=1).astype(np.float32) if known else None,
        "past_names": past_names,
        "known_names": known_names,
        "history_index": hist,
        "future_index": fut,
        "actuals": actuals,
    }
