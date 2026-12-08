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
- `external_signals` rows are usable only if verified and `announced_on <= d` (and their source page
  published by d: discover/signals.py); they become known-future covariates
  (start_period..end_period = value, else 0) scoped by `scope`;
- catalogue covariates (biscuitpilot/catalogue.py: any public series loaded by `bp load-eurostat`, named
  prod_<iso2>_<nace>, imp_<hs6>_<iso2>, uv_<hs6>_<iso2>, fred_<id>, ext_<slug>) are 'past' covariates read with
  the same SQL cutoff as the base indices (d - config.index_lag(index_id)); with a scope suffix
  `@<material_id>` only the series of that material get the values, the others a masked (all-NaN) row;
- derived variables (dv_<name>, `bp derive`, forecast/derived.py) are catalogue-like 'past' covariates whose
  values are computed at d from their inputs, each read with its own SQL cutoff (d - its publication lag),
  with backward-looking operations only;
- per-series ('matched') past covariates give each supplier series the index of ITS material sector /
  origin country / HS6 code (config.Variable.index_id template, e.g. '{country}/{nace}') or its own flow's
  unit value; same SQL cutoffs as above (Eurostat lag 1, Comext lag 2). A series without any published
  value keeps an all-NaN row, which Timestral masks as unobserved;
- actuals over [d, d + H) are returned separately (for scoring) and never fed to the model.

Targets (series_id convention: config.TARGETS):
- demand: sales.qty_t per channel_id (tonnes of finished product)
- price : supply_flows.unit_price per supplier_id (EUR/kg; months with a tiny flow are missing)
- volume: supply_flows.qty_t per supplier_id (tonnes imported from that origin country)
"""

from __future__ import annotations

import re
import warnings
from datetime import date

import numpy as np
import pandas as pd

from .. import catalogue, config, db, refdata
from ..discover import signals
from .folds import as_date
from .memo import memoized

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


@memoized
def _suppliers() -> list:
    return refdata.suppliers()


@memoized
def _suppliers_by_id() -> dict:
    return refdata.suppliers_by_id()


def default_series_ids(target: str) -> list[str]:
    _check_target(target)
    if config.TARGETS[target] == "channel_id":
        return list(config.CHANNELS)
    return [s.supplier_id for s in _suppliers()]


def history_index(cut: date, history_start: date | None = None) -> pd.DatetimeIndex:
    """Context periods: history_start (default config.HISTORY_START) .. cut (excluded)."""
    start = history_start or config.HISTORY_START
    n = config.periods_between(start, cut)
    if n <= 0:
        raise ValueError(f"cut {cut} leaves no history after {start}")
    return config.period_index(start, n)


def _to_ts(col: pd.Series) -> pd.Series:
    return pd.to_datetime(col).dt.tz_localize(None).dt.normalize() if len(col) else pd.to_datetime(col)


# --------------------------------------------------------------------------- target series
@memoized
def target_frame(target: str, start: date, end: date) -> pd.DataFrame:
    """Wide frame (index period, columns series_id) of the target for start <= period < end."""
    _check_target(target)
    df = db.query_df(TARGET_SQL[target], {"start": start, "end": end})
    if df.empty:
        return pd.DataFrame()
    df["period"] = _to_ts(df["period"])
    df["series_id"] = df["series_id"].astype(str)
    return df.pivot_table(index="period", columns="series_id", values="y", aggfunc="mean")


@memoized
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
    sup = (suppliers if suppliers is not None else _suppliers_by_id()).get(series_id)
    return series_id == scope or (sup is not None and sup.material_id == scope)


@memoized
def _scope_relevant(scope: str, target: str) -> bool:
    sups = _suppliers_by_id()
    return any(_scope_applies(scope, target, s, sups) for s in default_series_ids(target))


@memoized
def announced_signals(decision) -> pd.DataFrame:
    """external_signals rows usable at the decision (latest version of each row): verified, announced on or
    before the decision and with a source page published by then (discover/signals.py, the rule shared
    with the live event overlay)."""
    df = db.query_df(
        "SELECT signal_id, name, kind, start_period, end_period, value, scope, announced_on, source_url, "
        "discovered_by, description, verification_status, source_published FROM {db}.external_signals FINAL "
        "WHERE announced_on <= {d:Date} ORDER BY name, start_period",
        {"d": as_date(decision)},
    )
    if df.empty:
        return df
    df = df[signals.usable_mask(df, decision)].reset_index(drop=True)
    if df.empty:
        return df
    for c in ("start_period", "end_period", "announced_on"):
        df[c] = _to_ts(df[c])
    df["var"] = df["name"].map(_slug)
    return df


@memoized
def _features_present() -> set[str]:
    df = db.query_df("SELECT DISTINCT feature FROM {db}.period_features")
    out = set(df["feature"].astype(str)) if not df.empty else set()
    idx = db.query_df("SELECT DISTINCT index_id FROM {db}.real_indices")
    ids = set(idx["index_id"].astype(str)) if not idx.empty else set()
    out |= {v.name for v in config.BASE_VARIABLES if v.index_id and not v.per_series and v.index_id in ids}
    per_series = [v for v in config.BASE_VARIABLES if v.per_series]
    if per_series:
        sups = [s for s in _suppliers() if s.source == "comext"]
        mats = refdata.materials_by_id()
        for v in per_series:
            if v.source == "supply_flows":
                n = db.query_df(f"SELECT count() AS n FROM {{db}}.supply_flows WHERE isFinite({v.index_id})")
                ok = not n.empty and int(n.iloc[0]["n"]) > 0
            else:
                ok = any(i in ids for s in sups for i in _series_index_ids(v.index_id, s, mats))
            if ok:
                out.add(v.name)
    return out


@memoized
def available_variables(target: str, decision) -> list[dict]:
    """Base variables applicable to `target` (with data) + external signals announced by the decision."""
    _check_target(target)
    d = as_date(decision)
    present = _features_present()
    out = [
        {"name": v.name, "kind": v.kind, "source": v.source, "description": v.description}
        for v in config.BASE_VARIABLES
        if target in v.targets and v.name in present
    ]
    taken = {v["name"] for v in out} | set(config.BASE_VARIABLES_BY_NAME)
    sig = announced_signals(d)
    if not sig.empty:
        for var, rows in sig.groupby("var", sort=True):
            rows = rows[[_scope_relevant(s, target) for s in rows["scope"]]]
            if rows.empty or var in taken:
                continue
            first = rows.iloc[-1]
            scopes = sorted(set(rows["scope"].astype(str)))
            out.append(
                {
                    "name": var,
                    "kind": "known",
                    "source": "external_signals",
                    "description": f"{first['description']} (external signal, {len(rows)} occurrence(s), "
                    f"scope={','.join(scopes)}, announced from {rows['announced_on'].min().date()}, "
                    f"source: {first['discovered_by'] or 'n/a'})",
                }
            )
            taken.add(var)
    return out


@memoized
def _catalogue_entry(base_name: str) -> dict | None:
    return catalogue.lookup(base_name)


def catalogue_variable(name: str, target: str, decision=None) -> dict | None:
    """Registry entry of a catalogue covariate `name` (`<base>` or `<base>@<scope>`) for `target`, or None
    when it is not in the catalogue, excluded for the target, wrongly scoped, or (given a decision) has no
    value published at that decision."""
    _check_target(target)
    base, scope = catalogue.split_scope(name)
    if base.startswith("dv_"):  # a derived variable (forecast/derived.py): catalogue-like, values computed
        from . import derived

        entry = derived.entry(base) if derived.usable(base, target) else None
        source = "derived"
    else:
        entry = _catalogue_entry(base)
        source = "catalogue"
    if entry is None or catalogue.excluded(target, entry["index_id"]):
        return None
    if scope != "all" and (config.TARGETS[target] == "channel_id" or not _scope_relevant(scope, target)):
        return None
    if decision is not None:
        cut = config.add_periods(as_date(decision), -config.index_lag(entry["index_id"]))
        if entry["first_period"] >= cut:
            return None
    desc = entry["description"] + ("" if scope == "all" else f" [only for the {scope} series]")
    return {
        "name": name,
        "kind": "past",
        "source": source,
        "description": desc,
        "index_id": entry["index_id"],
        "scope": scope,
        "per_series": bool(entry.get("per_series", False)),
    }


@memoized
def is_available(target: str, name: str, decision) -> bool:
    """`name` is usable for `target` at `decision`: base variable / announced signal, or catalogue series."""
    if name in {v["name"] for v in available_variables(target, decision)}:
        return True
    return catalogue_variable(name, target, decision) is not None


# --------------------------------------------------------------------------- covariate values
@memoized
def _period_feature(name: str, index: pd.DatetimeIndex, cutoff: date) -> np.ndarray:
    df = db.query_df(
        "SELECT period, value FROM {db}.period_features FINAL WHERE feature = {f:String} AND period < {cut:Date}",
        {"f": name, "cut": cutoff},
    )
    if df.empty:
        return np.full(len(index), np.nan)
    s = pd.Series(df["value"].astype(float).values, index=_to_ts(df["period"])).groupby(level=0).mean()
    return s.reindex(index).to_numpy(dtype=float)


@memoized
def _index_values(index_id: str, index: pd.DatetimeIndex, decision: date) -> np.ndarray:
    """A real index over `index`, using only the periods published at `decision` (forward-filled later)."""
    cut = config.add_periods(decision, -config.index_lag(index_id))
    df = db.query_df(
        "SELECT period, value FROM {db}.real_indices FINAL WHERE index_id = {i:String} AND period < {cut:Date}",
        {"i": index_id, "cut": cut},
    )
    if df.empty:
        return np.full(len(index), np.nan)
    s = pd.Series(df["value"].astype(float).values, index=_to_ts(df["period"])).groupby(level=0).mean()
    return s.reindex(index).to_numpy(dtype=float)


def _series_index_ids(template: str, sup, mats: dict) -> list[str]:
    """Candidate index ids of a per-series template for one supplier, most specific first.

    Placeholders: {country} (origin ISO2), {hs6} and {nace} of the supplier's material. {nace} expands to
    the material's NACE code then its parents (refdata.nace_chain): C1061 -> C106 -> C10."""
    m = mats.get(sup.material_id) if sup is not None else None
    if m is None:
        return []
    fields = {"country": sup.country, "hs6": m.hs6}
    if "{hs6}" in template and not m.hs6:
        return []
    if "{nace}" in template:
        return [template.format(nace=code, **fields) for code in refdata.nace_chain(m.nace)]
    return [template.format(**fields)]


MIN_COVERAGE = 0.8  # a candidate index must cover >= 80 % of the context ...
MAX_STALE = 3  # ... and have a value in its last 3 periods, else the next (parent) code is used


def _usable(v: np.ndarray) -> bool:
    """`v` = the candidate over the periods published at the decision."""
    ok = np.isfinite(v)
    return bool(ok.any()) and ok.mean() >= MIN_COVERAGE and bool(ok[-MAX_STALE:].any())


@memoized
def _per_series_matrix(
    var: config.Variable, series_ids: list[str], index: pd.DatetimeIndex, decision: date
) -> tuple[np.ndarray, list[str | None]]:
    """(B, len(index)) values of a per-series 'past' variable (NaN where nothing is published at
    `decision`) and, per series, the source actually used (None = nothing usable: masked row)."""
    out = np.full((len(series_ids), len(index)), np.nan)
    used: list[str | None] = [None] * len(series_ids)
    sups = _suppliers_by_id()
    if var.source == "supply_flows":  # the series' own flow (Comext), e.g. its unit value
        cut = config.add_periods(decision, -config.PUBLICATION_LAG["comext"])
        df = db.query_df(
            f"SELECT period, supplier_id, {var.index_id} AS value FROM {{db}}.supply_flows "
            "WHERE period < {cut:Date} AND has(splitByChar(',', {ids:String}), toString(supplier_id))",
            {"cut": cut, "ids": ",".join(series_ids)},
        )
        if df.empty:
            return out, used
        df["period"] = _to_ts(df["period"])
        wide = df.pivot_table(index="period", columns="supplier_id", values="value", aggfunc="mean")
        out = wide.reindex(index=index, columns=series_ids).to_numpy(dtype=float).T
        used = [f"supply_flows.{var.index_id}" if np.isfinite(r).any() else None for r in out]
        return out, used
    mats = refdata.materials_by_id()
    cands = [_series_index_ids(var.index_id, sups.get(sid), mats) for sid in series_ids]
    wanted = sorted({i for c in cands for i in c})
    if not wanted:
        return out, used
    cut = config.add_periods(decision, -config.index_lag(wanted[0]))
    df = db.query_df(
        "SELECT period, index_id, value FROM {db}.real_indices FINAL "
        "WHERE has(splitByChar(',', {ids:String}), toString(index_id)) AND period < {cut:Date}",
        {"ids": ",".join(wanted), "cut": cut},
    )
    if df.empty:
        return out, used
    df["period"] = _to_ts(df["period"])
    wide = df.pivot_table(index="period", columns="index_id", values="value", aggfunc="mean").reindex(index=index)
    published = np.asarray(index < pd.Timestamp(cut))
    for b, cand in enumerate(cands):
        for idx_id in cand:
            if idx_id in wide.columns and _usable((v := wide[idx_id].to_numpy(dtype=float))[published]):
                out[b], used[b] = v, idx_id
                break
    return out, used


def matched_sources(var_name: str, target: str, decision, series_ids: list[str] | None = None) -> dict:
    """series_id -> source series used by a per-series variable at `decision` (None = masked)."""
    var = config.BASE_VARIABLES_BY_NAME[var_name]
    d = as_date(decision)
    ids = series_ids or series_ids_for(target)
    hist = history_index(config.add_periods(d, -config.target_lag(target)))
    return dict(zip(ids, _per_series_matrix(var, ids, hist, d)[1]))


@memoized
def _signal_matrix(var: str, target: str, series_ids: list[str], index: pd.DatetimeIndex, decision: date) -> np.ndarray:
    sig = announced_signals(decision)
    out = np.zeros((len(series_ids), len(index)))
    if sig.empty:
        return out
    sups = _suppliers_by_id()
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


def _fill_keep_missing_rows(x: np.ndarray) -> np.ndarray:
    """Like `_fill`, but a row without any value stays all-NaN (masked by Timestral)."""
    out = np.array(_fill(x), dtype=float)
    out[~np.isfinite(x).any(axis=1)] = np.nan
    return out


def _standardize(x: np.ndarray, n_hist: int) -> np.ndarray:
    """Z-score each row on its history part; binary indicators are left untouched."""
    vals = np.unique(x[np.isfinite(x)])
    if len(vals) <= 2 and set(vals.tolist()) <= {0.0, 1.0}:
        return x
    h = x[:, :n_hist]
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN rows (masked series)
        mu = np.nanmean(h, axis=1, keepdims=True)
        sd = np.nanstd(h, axis=1, keepdims=True)
    sd = np.where(~np.isfinite(sd) | (sd < 1e-9), 1.0, sd)
    return (x - np.nan_to_num(mu)) / sd


def build_inputs(
    target: str,
    variables: list[str],
    decision,
    horizon: int = config.HORIZON,
    series_ids: list[str] | None = None,
    history_start: date | None = None,
) -> dict:
    """Timestral inputs per docs/contracts.md. Unknown variables (not available at the decision) raise.

    `history_start` (default config.HISTORY_START) is the first context period, e.g. to re-score a
    configuration tuned with a shorter history."""
    _check_target(target)
    start = as_date(history_start or config.HISTORY_START)
    d = as_date(decision)
    if d != config.period_of(d):
        raise ValueError(f"decision {d} is not the first day of a {config.PERIOD_NAME}")
    lag = config.target_lag(target)
    cut = config.add_periods(d, -lag)
    if config.CONTEXT_MONTHS:  # low-data protocol: at most the last CONTEXT_MONTHS before the cut
        start = max(start, config.add_periods(cut, -config.CONTEXT_MONTHS))
    hist = history_index(cut, start)
    fut = config.period_index(cut, lag + horizon)  # nowcast (lag) + forecast (horizon)
    scored = fut[lag:]
    full = hist.append(fut)
    T, F = len(hist), len(fut)

    ids = series_ids or series_ids_for(target)
    y = target_frame(target, start, cut)  # strictly before the cut
    y = y.reindex(index=hist, columns=ids) if not y.empty else pd.DataFrame(np.nan, index=hist, columns=ids)
    context = y.to_numpy(dtype=float).T[:, None, :]  # (B,1,T)
    scale_history = None  # MASE scale from the full published history when BP_CONTEXT cut the context
    if config.CONTEXT_MONTHS and start > as_date(config.HISTORY_START):
        y_all = target_frame(target, config.HISTORY_START, cut)
        if not y_all.empty:
            all_hist = history_index(cut, config.HISTORY_START)
            scale_history = y_all.reindex(index=all_hist, columns=ids).to_numpy(dtype=float).T

    act = target_frame(target, d, config.add_periods(d, horizon))
    actuals = None
    if not act.empty:
        a = act.reindex(index=scored, columns=ids).to_numpy(dtype=float).T  # (B,H)
        actuals = a if np.isfinite(a).any() else None

    registry = {v["name"]: v for v in available_variables(target, d)}
    for v in variables:
        if v not in registry and (cv := catalogue_variable(v, target, d)) is not None:
            registry[v] = cv
    unknown = [v for v in variables if v not in registry]
    if unknown:
        raise ValueError(f"variables not available for {target} at {d}: {unknown}; available: {sorted(registry)}")

    past, known, past_names, known_names = [], [], [], []
    B = len(ids)
    for name in dict.fromkeys(variables):  # dedupe, keep order
        meta = registry[name]
        base = config.BASE_VARIABLES_BY_NAME.get(name)
        per_series = base is not None and base.per_series
        if meta["source"] == "external_signals":
            x = _signal_matrix(name, target, ids, full, d)
        elif meta["source"] in ("catalogue", "derived"):
            if meta["source"] == "catalogue":
                x = np.tile(_index_values(meta["index_id"], hist, d), (B, 1))
            else:  # computed from its inputs as published at d (forecast/derived.py)
                from . import derived

                x = derived.values(catalogue.split_scope(name)[0], target, ids, hist, d)
                per_series = meta["per_series"]
            if meta["scope"] != "all":  # only the series of that material / supplier
                per_series = True
                sups = _suppliers_by_id()
                x[[not _scope_applies(meta["scope"], target, s, sups) for s in ids]] = np.nan
        elif per_series:
            if meta["kind"] != "past":
                raise ValueError(f"per-series variable {name} must be 'past'")
            x = _per_series_matrix(base, ids, hist, d)[0]
        elif meta["source"] == "real_indices":
            x = np.tile(_index_values(base.index_id, hist, d), (B, 1))
        else:
            cutoff = cut if meta["kind"] == "past" else (fut[-1] + pd.Timedelta(days=1)).date()
            x = np.tile(_period_feature(name, hist if meta["kind"] == "past" else full, cutoff), (B, 1))
        if meta["kind"] == "past":
            x = _standardize((_fill_keep_missing_rows if per_series else _fill)(x[:, :T]), T)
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
        "history_start": start,
        "history_index": hist,
        "future_index": fut,  # lag + horizon periods given to the model
        "scored_index": scored,  # the horizon periods from the decision on
        "n_nowcast": lag,
        "actuals": actuals,
        "scale_history": scale_history,
    }
