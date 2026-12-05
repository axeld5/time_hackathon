"""
`bp load-eurostat [--refresh] [--offline] [--reset] [--database NAME]`: loads the REAL public data and
the master data into the active database.

- Production indices, Eurostat `sts_inpr_m` (2021 = 100, unadjusted) for config.PRODUCTION_SERIES
  -> `real_indices` (index_id '<geo>/<nace_r2>', e.g. 'FR/C1072' = French rusks and biscuits).
- Sector indices matched to the flows: for France and every supplier country, the production index of
  each material's NACE sector (master/materials.csv `nace`) and its parent codes (fallback when the
  specific code is not published) -> `real_indices` '<ISO2>/<nace>' (only what Eurostat publishes).
- Total French imports per HS6 code, all origins, tonnes -> `real_indices` 'COMEXT/<hs6>'.
- French imports by HS6 product and partner country, tonnes and euros, Eurostat Comext `DS-045409`,
  for the HS6 code of every purchased material (master/materials.csv) -> `supply_flows`.
  Unit value = euros / kg, used as the supplier price (NaN when the monthly flow is under
  config.MIN_QTY_FOR_PRICE_T, or more than 3x away from the flow's median unit value: mis-declared lots). A month with no reported trade counts as zero, up to the last month
  Comext has published for all partners (see `comext_cutoff`).
- Commodity price indices (FRED, IMF primary commodity prices) -> `real_indices` ('FRED/<id>').
- Calendar covariates (weekdays, French working days) -> `period_features`.
- CANDIDATE CATALOGUE (biscuitpilot/catalogue.py, table `catalogue`, values in `real_indices`): production
  indices of every Eurostat country for config.CATALOGUE_NACE + the materials' NACE codes, French imports
  (tonnes and unit value) of the materials' HS6 codes + config.CATALOGUE_EXTRA_HS6 from EVERY origin
  country, FRED series (FRED_SERIES + CATALOGUE_FRED_SERIES). Only series covering
  config.CATALOGUE_MIN_COVERAGE of their dataset's months are kept.
- Master data (site, channel, materials, items, BOM) and the SUPPLIERS derived from the flows: per
  material, the top config.MAX_SUPPLIERS_PER_MATERIAL origin countries by tonnes over the tuning window
  (REFERENCE_WINDOW_START .. HOLDOUT_DECISION, never the holdout). Supplier lead time (from the distance to the
  site) and minimum order are SYNTHETIC. So is the company name shown for a supplier
  (master/supplier_companies.csv): it labels the country's flow and changes no number. A material
  without an HS6 code gets one synthetic domestic supplier.

Raw API answers are cached in backend/data/raw/ (gitignored). Without network the cache is used;
without cache (or with --offline) the CSV snapshots in datasets/eurostat/ are read (quantities only: prices
then fall back to the materials' synthetic reference price).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
from datetime import date, timedelta
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from .. import config, db, refdata
from ..prescribe import bom

RAW_DIR = config.DATA_DIR / "raw"
EUROSTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/sts_inpr_m"
COMEXT = "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-045409"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={id}"
COMEXT_COMPLETE_SHARE = 0.7  # a month is "published" once total imports reach 70 % of their recent median

OWNED_TABLES = [
    "sites",
    "channels",
    "materials",
    "items",
    "bom",
    "suppliers",
    "real_indices",
    "supply_flows",
    "period_features",
    "catalogue",
]
NOTES: list[str] = []
LABELS: dict[str, str] = {}  # 'geo:<ISO2>' / 'nace:<code>' / 'hs6:<code>' -> label read from the APIs


# --------------------------------------------------------------------------- fetch helpers
def _get(url: str, params: list[tuple[str, str]] | None, path: Path, refresh: bool) -> str:
    """GET with an on-disk cache: cached text unless `refresh`; on failure the cache is used if any."""
    if path.exists() and not refresh:
        return path.read_text()
    try:
        r = httpx.get(
            url, params=params, timeout=180, follow_redirects=True, headers={"User-Agent": "biscuitpilot-loader/0.2"}
        )
        r.raise_for_status()
    except Exception as e:  # noqa: BLE001
        if path.exists():
            NOTES.append(f"download failed ({type(e).__name__}); using cache {path.name}")
            return path.read_text()
        raise
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(r.text)
    return r.text


def _month(s: str) -> date:
    return date(int(s[:4]), int(s[5:7]), 1)


def jsonstat_frame(d: dict) -> pd.DataFrame:
    """JSON-stat 2.0 dataset -> long DataFrame (one column per dimension + value)."""
    ids, sizes = d["id"], d["size"]
    cats = []
    for k in ids:
        index = d["dimension"][k]["category"]["index"]
        cats.append(
            list(index) if isinstance(index, list) else [c for c, _ in sorted(index.items(), key=lambda x: x[1])]
        )
    values = d.get("value") or {}
    items = values.items() if isinstance(values, dict) else enumerate(values)
    rows = []
    for flat, v in items:
        if v is None:
            continue
        i, coords = int(flat), []
        for s in reversed(sizes):
            coords.append(i % s)
            i //= s
        coords.reverse()
        rows.append([cats[j][c] for j, c in enumerate(coords)] + [float(v)])
    return pd.DataFrame(rows, columns=list(ids) + ["value"])


def jsonstat_labels(d: dict, dim: str) -> dict[str, str]:
    """Category code -> label of one JSON-stat dimension ({} if absent)."""
    return dict((d.get("dimension", {}).get(dim, {}).get("category", {}).get("label")) or {})


def _iso(geo: str) -> str | None:
    """Eurostat geo -> ISO2 (or the aggregate's short code); None for other aggregates."""
    if geo in config.EUROSTAT_AGGREGATES:
        return config.EUROSTAT_AGGREGATES[geo]
    to_iso = {v: k for k, v in config.EUROSTAT_GEO.items()}
    return to_iso.get(geo, geo) if len(geo) == 2 and geo.isalpha() else None


def _since() -> str:
    return f"{config.DATA_START:%Y-%m}"


# --------------------------------------------------------------------------- production indices
def production_indices(refresh: bool = False, offline: bool = False) -> pd.DataFrame:
    """Long frame: period, index_id ('FR/C1072'), value, source."""
    wanted = config.PRODUCTION_SERIES
    if not offline:
        geos = sorted({s.split("/")[0] for s in wanted})
        naces = sorted({s.split("/")[1] for s in wanted})
        params = (
            [("geo", g) for g in geos]
            + [("nace_r2", n) for n in naces]
            + [("unit", "I21"), ("s_adj", "NSA"), ("sinceTimePeriod", _since()), ("format", "JSON"), ("lang", "EN")]
        )
        try:
            key = hashlib.sha1(repr(params).encode()).hexdigest()[:8]
            text = _get(EUROSTAT, params, RAW_DIR / "eurostat" / f"sts_inpr_m_{_since()}_{key}.json", refresh)
            df = jsonstat_frame(json.loads(text))
            df["index_id"] = df["geo"] + "/" + df["nace_r2"]
            df = df[df["index_id"].isin(wanted)]
            out = pd.DataFrame(
                {
                    "period": df["time"].map(_month),
                    "index_id": df["index_id"],
                    "value": df["value"],
                    "source": "eurostat:sts_inpr_m",
                }
            )
            return out.sort_values(["index_id", "period"]).reset_index(drop=True)
        except Exception as e:  # noqa: BLE001
            NOTES.append(f"Eurostat production API unavailable ({type(e).__name__}: {e}); CSV snapshot used")
    csv = pd.read_csv(config.DATASETS_DIR / "observations_production.csv")
    csv = csv[csv["series_id"].isin(wanted)]
    out = pd.DataFrame(
        {
            "period": pd.to_datetime(csv["ts"]).dt.date,
            "index_id": csv["series_id"],
            "value": csv["value"].astype(float),
            "source": "eurostat:sts_inpr_m (datasets/eurostat CSV)",
        }
    )
    return out[out["period"] >= config.DATA_START].reset_index(drop=True)


def sector_indices(countries: list[str], refresh: bool = False, offline: bool = False) -> pd.DataFrame:
    """Production indices of the materials' NACE sectors (and parent codes) for France + `countries`.

    Long frame period, index_id ('<ISO2>/<nace>'), value, source. Pairs Eurostat does not publish are
    simply absent (the per-flow covariate is then masked for that series)."""
    cols = ["period", "index_id", "value", "source"]
    naces = sorted({c for m in refdata.materials() for c in refdata.nace_chain(m.nace)})
    isos = sorted({"FR", *countries})
    if offline or not naces:
        if naces:
            NOTES.append("sector indices per origin country need the Eurostat API (not in the CSV snapshot)")
        return pd.DataFrame(columns=cols)
    to_iso = {v: k for k, v in config.EUROSTAT_GEO.items()}
    geos = [config.EUROSTAT_GEO.get(i, i) for i in isos]
    params = (
        [("geo", g) for g in geos]
        + [("nace_r2", n) for n in naces]
        + [("unit", "I21"), ("s_adj", "NSA"), ("sinceTimePeriod", _since()), ("format", "JSON"), ("lang", "EN")]
    )
    try:
        key = hashlib.sha1(repr(params).encode()).hexdigest()[:8]
        text = _get(EUROSTAT, params, RAW_DIR / "eurostat" / f"sts_inpr_m_sectors_{_since()}_{key}.json", refresh)
        df = jsonstat_frame(json.loads(text))
    except Exception as e:  # noqa: BLE001
        NOTES.append(f"Eurostat sector indices unavailable ({type(e).__name__}: {e}); matched covariates absent")
        return pd.DataFrame(columns=cols)
    if df.empty:
        return pd.DataFrame(columns=cols)
    iso = df["geo"].map(lambda g: to_iso.get(g, g))
    out = pd.DataFrame(
        {
            "period": df["time"].map(_month),
            "index_id": iso + "/" + df["nace_r2"],
            "value": df["value"],
            "source": "eurostat:sts_inpr_m",
        }
    )
    return out.sort_values(["index_id", "period"]).reset_index(drop=True)


def catalogue_production(refresh: bool = False, offline: bool = False) -> pd.DataFrame:
    """Production indices of EVERY Eurostat country (+ config.EUROSTAT_AGGREGATES) for config.CATALOGUE_NACE,
    the materials' NACE codes and their parents, and the codes of PRODUCTION_SERIES -> '<ISO2>/<nace>'.
    Offline: every series of the real_data CSV snapshot."""
    cols = ["period", "index_id", "value", "source"]
    naces = sorted(
        set(config.CATALOGUE_NACE)
        | {s.split("/")[1] for s in config.PRODUCTION_SERIES}
        | {c for m in refdata.materials() for c in refdata.nace_chain(m.nace)}
    )
    if not offline:
        params = [("nace_r2", n) for n in naces] + [
            ("unit", "I21"),
            ("s_adj", "NSA"),
            ("sinceTimePeriod", _since()),
            ("format", "JSON"),
            ("lang", "EN"),
        ]
        try:
            key = hashlib.sha1(repr(params).encode()).hexdigest()[:8]
            d = json.loads(
                _get(EUROSTAT, params, RAW_DIR / "eurostat" / f"sts_inpr_m_all_{_since()}_{key}.json", refresh)
            )
            for geo, lab in jsonstat_labels(d, "geo").items():
                if _iso(geo):
                    LABELS.setdefault(f"geo:{_iso(geo)}", lab)
            for code, lab in jsonstat_labels(d, "nace_r2").items():
                LABELS.setdefault(f"nace:{code}", lab)
            df = jsonstat_frame(d)
            iso = df["geo"].map(_iso)
            df = df[iso.notna()]
            out = pd.DataFrame(
                {
                    "period": df["time"].map(_month),
                    "index_id": iso[iso.notna()] + "/" + df["nace_r2"],
                    "value": df["value"],
                    "source": "eurostat:sts_inpr_m",
                }
            )
            return out.sort_values(["index_id", "period"]).reset_index(drop=True)
        except Exception as e:  # noqa: BLE001
            NOTES.append(f"Eurostat catalogue API unavailable ({type(e).__name__}: {e}); CSV snapshot used")
    path = config.DATASETS_DIR / "observations_production.csv"
    if not path.exists():
        return pd.DataFrame(columns=cols)
    csv = pd.read_csv(path)
    geo = csv["series_id"].str.split("/").str[0].map(_iso)
    csv = csv[geo.notna()]
    out = pd.DataFrame(
        {
            "period": pd.to_datetime(csv["ts"]).dt.date,
            "index_id": geo[geo.notna()] + "/" + csv["series_id"].str.split("/").str[1],
            "value": csv["value"].astype(float),
            "source": "eurostat:sts_inpr_m (real_data CSV)",
        }
    )
    return out[out["period"] >= config.DATA_START].reset_index(drop=True)


def partner_series(flows: pd.DataFrame, cutoff: date | None) -> pd.DataFrame:
    """Catalogue import series from the raw Comext flows (every HS6 x origin country), up to `cutoff`:
    'COMEXT/<hs6>/<ISO2>' tonnes (a month without trade = 0), 'COMEXT_UV/<hs6>/<ISO2>' and 'COMEXT_UV/<hs6>'
    unit values EUR/kg (flow >= MIN_QTY_FOR_PRICE_T, within 3x the series median). Only series covering
    config.CATALOGUE_MIN_COVERAGE of the months are returned (the others would be dropped from the catalogue)."""
    cols = ["period", "index_id", "value", "source"]
    if flows.empty or cutoff is None:
        return pd.DataFrame(columns=cols)
    grid = config.periods(config.DATA_START, config.periods_between(config.DATA_START, config.add_periods(cutoff, 1)))
    need = config.CATALOGUE_MIN_COVERAGE * len(grid)
    f = flows[(flows["period"] >= config.DATA_START) & (flows["period"] <= cutoff)]
    out = []

    def unit_value(q: pd.Series, v: pd.Series) -> pd.Series:
        ok = q >= config.MIN_QTY_FOR_PRICE_T
        uv = (v / (q * 1000.0)).where(ok)
        med = uv.median()
        return uv.where((uv > 0) & (uv <= 3 * med) & (uv >= med / 3))

    for (hs6, partner), g in f.groupby(["hs6", "partner"]):
        g = g.groupby("period")[["qty_t", "value_eur"]].sum(min_count=1).reindex(grid)
        q = g["qty_t"].fillna(0.0)
        if (q > 0).sum() >= need:
            out.append(
                pd.DataFrame(
                    {
                        "period": grid,
                        "index_id": f"COMEXT/{hs6}/{partner}",
                        "value": q.values,
                        "source": "comext:DS-045409",
                    }
                )
            )
        if g["value_eur"].notna().any():
            uv = unit_value(q, g["value_eur"])
            if uv.notna().sum() >= need:
                out.append(
                    pd.DataFrame(
                        {
                            "period": grid,
                            "index_id": f"COMEXT_UV/{hs6}/{partner}",
                            "value": uv.values,
                            "source": "comext:DS-045409 (unit value)",
                        }
                    )
                )
    for hs6, g in f.groupby("hs6"):
        g = g.groupby("period")[["qty_t", "value_eur"]].sum(min_count=1).reindex(grid)
        if g["value_eur"].notna().any():
            uv = unit_value(g["qty_t"].fillna(0.0), g["value_eur"])
            if uv.notna().sum() >= need:
                out.append(
                    pd.DataFrame(
                        {
                            "period": grid,
                            "index_id": f"COMEXT_UV/{hs6}",
                            "value": uv.values,
                            "source": "comext:DS-045409 (unit value, all partners)",
                        }
                    )
                )
    if not out:
        return pd.DataFrame(columns=cols)
    df = pd.concat(out, ignore_index=True)
    return df[np.isfinite(df["value"].astype(float))].reset_index(drop=True)


def hs6_totals(flows: pd.DataFrame) -> pd.DataFrame:
    """Total French imports per HS6 code and month, all origin countries (tonnes): 'COMEXT/<hs6>'."""
    if flows.empty:
        return pd.DataFrame(columns=["period", "index_id", "value", "source"])
    tot = flows.groupby(["hs6", "period"], as_index=False)["qty_t"].sum()
    return pd.DataFrame(
        {
            "period": tot["period"],
            "index_id": "COMEXT/" + tot["hs6"].astype(str),
            "value": tot["qty_t"].astype(float),
            "source": "comext:DS-045409 (all partners)",
        }
    )


# --------------------------------------------------------------------------- trade flows
def trade_flows(hs6_codes: list[str], refresh: bool = False, offline: bool = False) -> pd.DataFrame:
    """Long frame: period, hs6, partner (ISO2), qty_t, value_eur (NaN if unknown)."""
    frames = []
    for hs6 in hs6_codes:
        df = None
        if not offline:
            params = [
                ("reporter", "FR"),
                ("product", hs6),
                ("flow", "1"),
                ("indicators", "QUANTITY_IN_100KG"),
                ("indicators", "VALUE_IN_EUROS"),
                ("freq", "M"),
                ("sinceTimePeriod", _since()),
                ("format", "JSON"),
            ]
            try:
                text = _get(COMEXT, params, RAW_DIR / "eurostat" / f"comext_FR_{hs6}_{_since()}.json", refresh)
                d = json.loads(text)
                for code, lab in jsonstat_labels(d, "partner").items():
                    LABELS.setdefault(f"geo:{code}", lab)
                for code, lab in jsonstat_labels(d, "product").items():
                    LABELS.setdefault(f"hs6:{code}", lab)
                raw = jsonstat_frame(d)
                wide = raw.pivot_table(
                    index=["time", "partner"], columns="indicators", values="value", aggfunc="sum"
                ).reset_index()
                df = pd.DataFrame(
                    {
                        "period": wide["time"].map(_month),
                        "hs6": hs6,
                        "partner": wide["partner"],
                        "qty_t": wide.get("QUANTITY_IN_100KG", np.nan) / 10.0,
                        "value_eur": wide.get("VALUE_IN_EUROS", np.nan),
                    }
                )
            except Exception as e:  # noqa: BLE001
                NOTES.append(f"Comext API unavailable for {hs6} ({type(e).__name__}); CSV snapshot used")
        if df is None:
            df = _trade_from_csv(hs6)
        frames.append(df)
    out = (
        pd.concat(frames, ignore_index=True)
        if frames
        else pd.DataFrame(columns=["period", "hs6", "partner", "qty_t", "value_eur"])
    )
    out = out[out["partner"].str.fullmatch(r"[A-Z]{2}") & (out["partner"] != "FR")]
    return out.reset_index(drop=True)


def _trade_from_csv(hs6: str) -> pd.DataFrame:
    csv = pd.read_csv(config.DATASETS_DIR / "observations_imports.csv")
    parts = csv["series_id"].str.split("/", expand=True)
    csv = csv[parts[1] == hs6]
    parts = parts[parts[1] == hs6]
    return pd.DataFrame(
        {
            "period": pd.to_datetime(csv["ts"]).dt.date,
            "hs6": hs6,
            "partner": parts[2],
            "qty_t": csv["value"].astype(float),
            "value_eur": np.nan,
        }
    )


def comext_cutoff(flows: pd.DataFrame) -> date | None:
    """Last month published for all partners: total tonnes >= COMEXT_COMPLETE_SHARE x the median of the
    12 previous months (recent months where only extra-EU trade is out yet fall below)."""
    if flows.empty:
        return None
    tot = flows.groupby("period")["qty_t"].sum().sort_index()
    ok = [
        p
        for i, p in enumerate(tot.index)
        if i < 12 or tot.iloc[i] >= COMEXT_COMPLETE_SHARE * float(np.median(tot.iloc[i - 12 : i]))
    ]
    return max(ok) if ok else None


# --------------------------------------------------------------------------- FRED
def fred_indices(refresh: bool = False, offline: bool = False) -> pd.DataFrame:
    frames = []
    for sid in dict.fromkeys(config.FRED_SERIES + config.CATALOGUE_FRED_SERIES):
        path = RAW_DIR / f"fred_{sid}.csv"
        try:
            if offline and not path.exists():
                raise FileNotFoundError(path)
            text = path.read_text() if offline else _get(FRED.format(id=sid), None, path, refresh)
            df = pd.read_csv(io.StringIO(text), na_values=["."])
            df.columns = ["period", "value"]
            df["period"] = pd.to_datetime(df["period"]).dt.date
            df = df.dropna()
            frames.append(df[df["period"] >= config.DATA_START].assign(index_id=f"FRED/{sid}", source=f"FRED:{sid}"))
        except Exception as e:  # noqa: BLE001
            NOTES.append(f"FRED {sid} unavailable ({type(e).__name__}); variable skipped")
    if not frames:
        return pd.DataFrame(columns=["period", "index_id", "value", "source"])
    return pd.concat(frames, ignore_index=True)[["period", "index_id", "value", "source"]]


# --------------------------------------------------------------------------- calendar
def easter_sunday(year: int) -> date:
    """Anonymous Gregorian algorithm."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month, day = divmod(h + l_ - 7 * m + 114, 31)
    return date(year, month, day + 1)


def french_holidays(year: int) -> set[date]:
    e = easter_sunday(year)
    fixed = [(1, 1), (5, 1), (5, 8), (7, 14), (8, 15), (11, 1), (11, 11), (12, 25)]
    return {date(year, m, d) for m, d in fixed} | {e + timedelta(days=n) for n in (1, 39, 50)}


def calendar_features(start: date, end: date) -> pd.DataFrame:
    """Long frame period, feature, value for every period in [start, end]: weekdays, working_days_fr."""
    rows = []
    for p in config.periods(start, config.periods_between(start, config.add_periods(end, 1))):
        nxt = config.add_periods(p, 1)
        days = [p + timedelta(days=i) for i in range((nxt - p).days)]
        wd = [d for d in days if d.weekday() < 5]
        hol = french_holidays(p.year) | french_holidays(nxt.year)
        rows.append({"period": p, "feature": "weekdays", "value": float(len(wd))})
        rows.append({"period": p, "feature": "working_days_fr", "value": float(sum(d not in hol for d in wd))})
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- suppliers
def _km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def synthetic_lead_days(lat: float, lon: float) -> int:
    """SYNTHETIC lead time from the distance to the site: road within ~3,500 km, sea freight beyond."""
    site = config.SITES[0]
    km = _km(site.lat, site.lon, lat, lon)
    return int(round(3 + km / 400 if km <= 3500 else 18 + km / 500))


def select_suppliers(flows: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Suppliers (one per material x top origin country) and the per-supplier flows.

    Ranking uses the recent reference window only (REFERENCE_WINDOW_START .. HOLDOUT_DECISION excluded)."""
    countries = refdata.countries()
    sup_rows, flow_frames = [], []
    win = flows[(flows["period"] >= config.REFERENCE_WINDOW_START) & (flows["period"] < config.HOLDOUT_DECISION)]
    for m in refdata.materials():
        if not m.hs6:
            sup_rows.append(
                {
                    "supplier_id": refdata.supplier_id(m.material_id, "FR"),
                    "name": f"{m.name} — France (synthetic supplier, no public flow)",
                    "material_id": m.material_id,
                    "country": "FR",
                    "city": "France",
                    "lat": config.SITES[0].lat,
                    "lon": config.SITES[0].lon,
                    "nominal_lead_days": 7,
                    "min_order": m.min_order,
                    "source": "synthetic",
                }
            )
            continue
        tot = win[win["hs6"] == m.hs6].groupby("partner")["qty_t"].sum()
        if tot.sum() <= 0:
            NOTES.append(f"{m.material_id}: no import flow for HS6 {m.hs6}")
            continue
        share = (tot / tot.sum()).sort_values(ascending=False)
        unknown = [p for p in share.index[: config.MAX_SUPPLIERS_PER_MATERIAL] if p not in countries]
        if unknown:
            NOTES.append(f"{m.material_id}: partners without centroid skipped {unknown} (add them to countries.csv)")
        top = [p for p in share.index if p in countries and share[p] >= config.MIN_SUPPLIER_SHARE]
        for iso in top[: config.MAX_SUPPLIERS_PER_MATERIAL]:
            c = countries[iso]
            lead = synthetic_lead_days(c["lat"], c["lon"])
            sid = refdata.supplier_id(m.material_id, iso)
            label = refdata.supplier_companies().get(sid)  # fictional company: a name only
            name = f"{label} — {c['name']} (fictional company)" if label else f"{m.name} — {c['name']} (import flow)"
            sup_rows.append(
                {
                    "supplier_id": sid,
                    "name": name,
                    "material_id": m.material_id,
                    "country": iso,
                    "city": c["name"],
                    "lat": c["lat"],
                    "lon": c["lon"],
                    "nominal_lead_days": lead,
                    "min_order": m.min_order * (2 if lead > 21 else 1),
                    "source": "comext",
                }
            )
            f = flows[(flows["hs6"] == m.hs6) & (flows["partner"] == iso)]
            flow_frames.append(f.assign(supplier_id=sid, material_id=m.material_id))
    sup = pd.DataFrame(sup_rows, columns=refdata.SUPPLIER_COLUMNS).astype({"nominal_lead_days": "uint16"})
    fl = (
        pd.concat(flow_frames, ignore_index=True)
        if flow_frames
        else pd.DataFrame(columns=["period", "hs6", "partner", "qty_t", "value_eur", "supplier_id", "material_id"])
    )
    return sup, fl


def complete_flows(flows: pd.DataFrame, cutoff: date | None) -> pd.DataFrame:
    """One row per supplier and period up to `cutoff` (missing month = no trade = 0 t), unit price."""
    if flows.empty or cutoff is None:
        return pd.DataFrame(
            columns=["period", "supplier_id", "material_id", "hs6", "partner", "qty_t", "value_eur", "unit_price"]
        )
    start = min(flows["period"])
    grid = config.periods(start, config.periods_between(start, config.add_periods(cutoff, 1)))
    out = []
    for sid, g in flows.groupby("supplier_id"):
        g = g.groupby("period").agg(
            qty_t=("qty_t", "sum"),
            value_eur=("value_eur", "sum"),
            hs6=("hs6", "first"),
            partner=("partner", "first"),
            material_id=("material_id", "first"),
        )
        has_value = flows.loc[flows["supplier_id"] == sid, "value_eur"].notna().any()
        g = g.reindex(grid)
        g["qty_t"] = g["qty_t"].fillna(0.0)
        g["value_eur"] = g["value_eur"].fillna(0.0) if has_value else np.nan
        g[["hs6", "partner", "material_id"]] = g[["hs6", "partner", "material_id"]].ffill().bfill()
        out.append(g.rename_axis("period").reset_index().assign(supplier_id=sid))
    df = pd.concat(out, ignore_index=True)
    ok = df["qty_t"] >= config.MIN_QTY_FOR_PRICE_T
    df["unit_price"] = np.where(ok, df["value_eur"] / (df["qty_t"] * 1000.0).where(ok, 1.0), np.nan)
    # outliers (mis-declared small shipments): more than 3x away from the supplier's median unit value
    med = df.groupby("supplier_id")["unit_price"].transform("median")
    df.loc[(df["unit_price"] > 3 * med) | (df["unit_price"] < med / 3) | (df["unit_price"] <= 0), "unit_price"] = np.nan
    return df[["period", "supplier_id", "material_id", "hs6", "partner", "qty_t", "value_eur", "unit_price"]]


# --------------------------------------------------------------------------- assemble + write
def dimension_frames() -> dict[str, pd.DataFrame]:
    from dataclasses import asdict

    return {
        "sites": pd.DataFrame([asdict(s) for s in config.SITES]),
        "channels": pd.DataFrame([{"channel_id": k, "name": v} for k, v in config.CHANNELS.items()]),
        "materials": refdata.materials_frame(),
        **bom.frames_for_db(),
    }


def build(refresh: bool = False, offline: bool = False) -> dict:
    from .. import catalogue

    NOTES.clear()
    LABELS.clear()
    prod = production_indices(refresh, offline)
    fred = fred_indices(refresh, offline)
    hs6 = sorted({m.hs6 for m in refdata.materials() if m.hs6})
    extra = sorted(set(config.CATALOGUE_EXTRA_HS6) - set(hs6))
    raw_all = trade_flows(hs6 + extra, refresh, offline)
    raw = raw_all[raw_all["hs6"].isin(hs6)]
    cutoff = comext_cutoff(raw)  # from the materials' flows, as the targets
    if cutoff:
        raw, raw_all = raw[raw["period"] <= cutoff], raw_all[raw_all["period"] <= cutoff]
    suppliers, sel = select_suppliers(raw)
    flows = complete_flows(sel, cutoff)
    sectors = sector_indices(sorted(set(suppliers["country"])), refresh, offline)
    cat_prod = catalogue_production(refresh, offline)
    cal_end = config.add_periods(config.LIVE_DECISION, config.HORIZON + 12)
    ri = pd.concat(
        [prod, fred, sectors, hs6_totals(raw_all), cat_prod, partner_series(raw_all, cutoff)], ignore_index=True
    )
    ri = ri.drop_duplicates(["index_id", "period"], keep="first").reset_index(drop=True)  # first source wins
    return {
        **dimension_frames(),
        "suppliers": suppliers,
        "supply_flows": flows,
        "real_indices": ri,
        "catalogue": catalogue.build(ri, LABELS),
        "period_features": calendar_features(config.DATA_START, cal_end),
        "_comext_cutoff": cutoff,
    }


def write(tables: dict, database: str, reset: bool = False) -> None:
    c = db.client()
    if reset:
        c.command(f"DROP DATABASE IF EXISTS {database}")
    db.init_schema(database)
    kept = {}  # series fetched by the web agent (`bp fetch-series`) survive a reload
    if not reset:
        kept["real_indices"] = c.query_df(
            f"SELECT period, index_id, value, source FROM {database}.real_indices WHERE startsWith(index_id, 'EXT/')"
        )
        kept["catalogue"] = c.query_df(f"SELECT * FROM {database}.catalogue FINAL WHERE dataset = 'external'")
    for t in OWNED_TABLES:  # agent outputs (forecasts, experiments, proposals...) are kept
        c.command(f"TRUNCATE TABLE IF EXISTS {database}.{t}")
        db.insert_df(t, tables[t], database)
        if t in kept and len(kept[t]):
            db.insert_df(t, kept[t], database)


def date_checks(tables: dict) -> list[str]:
    """Compare the config dates with the last month actually available."""
    out = []
    ri = tables["real_indices"]
    dem = ri[ri["index_id"] == config.DEMAND_INDEX_ID]
    if dem.empty:
        out.append(f"WARNING: no data for the demand anchor {config.DEMAND_INDEX_ID}")
    elif max(dem["period"]) != config.HISTORY_END:
        out.append(
            f"WARNING: {config.DEMAND_INDEX_ID} ends {max(dem['period'])} but config.HISTORY_END = "
            f"{config.HISTORY_END}: update HISTORY_END / LIVE_DECISION in config.py"
        )
    cut = tables["_comext_cutoff"]
    last_test = config.add_periods(max(config.TEST_DECISIONS), config.HORIZON - 1)
    if cut is None or cut < last_test:
        out.append(
            f"WARNING: imports end {cut}, the last test window ends {last_test}: move TEST_DECISIONS "
            "and VALIDATION_DECISIONS back in config.py"
        )
    expected = config.add_periods(config.LIVE_DECISION, -1 - config.PUBLICATION_LAG["comext"])
    if cut is not None and cut != expected:
        out.append(f"note: imports end {cut}; with the Comext publication lag the live run expects {expected}")
    return out


def summary(tables: dict, database: str) -> str:
    lines = [f"Database '{database}': REAL public data + master data (company layer: run `bp generate`)"]
    for t in OWNED_TABLES:
        df = tables[t]
        rng = f"  {min(df['period'])} -> {max(df['period'])}" if "period" in df and len(df) else ""
        lines.append(f"  {t:<16} {len(df):>7} rows{rng}")
    ri = tables["real_indices"]
    per_flow = ri["index_id"].str.startswith("COMEXT/") | ~ri["index_id"].isin(
        set(config.PRODUCTION_SERIES) | {f"FRED/{x}" for x in config.FRED_SERIES}
    )
    for idx, g in ri[~per_flow].groupby("index_id"):
        lines.append(f"  index {idx:<18} last {max(g['period'])}")
    sec = ri[per_flow & ~ri["index_id"].str.startswith(("COMEXT", "FRED/"))]
    hs = ri[ri["index_id"].str.startswith("COMEXT/")]
    lines.append(
        f"  sector indices (country x NACE): {sec['index_id'].nunique()} series for "
        f"{sec['index_id'].str.split('/').str[0].nunique()} countries; "
        f"HS6 import totals: {hs['index_id'].nunique()} series"
    )
    cat = tables["catalogue"]
    lines.append(
        f"  candidate catalogue: {len(cat)} series "
        f"({', '.join(f'{k} {n}' for k, n in cat['name'].str.split('_').str[0].value_counts().items())})"
    )
    sup = tables["suppliers"]
    lines.append(
        f"  suppliers: {len(sup)} for {sup['material_id'].nunique()} materials "
        f"(imports published through {tables['_comext_cutoff']})"
    )
    lines += [f"  {x}" for x in date_checks(tables)] + [f"  note: {n}" for n in NOTES]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "load-eurostat":
        argv = argv[1:]
    p = argparse.ArgumentParser(
        prog="bp load-eurostat", description="Load the real public data (Eurostat, FRED) and the master data"
    )
    p.add_argument("--refresh", action="store_true", help="re-download instead of using the cache")
    p.add_argument("--offline", action="store_true", help="read the CSV snapshots in datasets/eurostat/ only")
    p.add_argument("--reset", action="store_true", help="drop and recreate the database (agent outputs too)")
    p.add_argument("--database", default=None, help="database name (default: BP_DATABASE)")
    a = p.parse_args(argv)
    if a.database:
        config.DATABASE = a.database
    tables = build(a.refresh, a.offline)
    write(tables, config.DATABASE, reset=a.reset)
    print(summary(tables, config.DATABASE))
    return 0
