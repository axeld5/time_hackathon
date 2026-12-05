"""
Catalogue of candidate covariate series: every public series loaded by `bp load-eurostat` that a forecast
could use as a covariate, with stable names and metadata (table `catalogue`, values in `real_indices`).

Names (lower case, derived from the `real_indices` id, see config "candidate catalogue"):
    prod_<iso2>_<nace>   Eurostat production index        '<ISO2>/<nace>'            lag eurostat (1)
    imp_<hs6>_<iso2>     French imports, tonnes            'COMEXT/<hs6>/<ISO2>'      lag comext (2)
    imp_<hs6>_all        ... from all origin countries     'COMEXT/<hs6>'
    uv_<hs6>_<iso2>      import unit value, EUR/kg         'COMEXT_UV/<hs6>/<ISO2>'   lag comext (2)
    uv_<hs6>_all         ... all origin countries           'COMEXT_UV/<hs6>'
    fred_<id>            FRED series                       'FRED/<ID>'                lag fred (1)
    ext_<slug>           series fetched by the web agent   'EXT/<slug>/lag<n>'        lag n (bp fetch-series)

Scope. A catalogue covariate applies to every series of the target (`imp_080222_it`) or, with a suffix
`@<material_id>` (`imp_080222_it@<material>`), only to the import flows of that material: the other series
get a masked (all-NaN) row. Scoping reuses the external-signal machinery (`features._scope_applies`).
Values are read exactly like the base indices: SQL cutoff at decision - config.index_lag(index_id).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config, refdata

SCOPE_SEP = "@"
PREFIX = {
    "prod": "eurostat:sts_inpr_m",
    "imp": "comext:DS-045409",
    "uv": "comext:DS-045409",
    "fred": "fred",
    "ext": "external",
}
UNITS = {"prod": "index 2021=100", "imp": "t", "uv": "EUR/kg"}
# NACE Rev. 2 labels used when the API labels are not available (offline load from a partial raw cache)
NACE_LABELS = {
    "B08": "Other mining and quarrying",
    "B089": "Mining and quarrying n.e.c.",
    "B0893": "Extraction of salt",
    "C10": "Food products",
    "C101": "Meat",
    "C102": "Fish",
    "C103": "Fruit and vegetables",
    "C1039": "Other fruit and vegetable processing",
    "C104": "Vegetable and animal oils and fats",
    "C1041": "Oils and fats",
    "C105": "Dairy products",
    "C1051": "Dairies and cheese making",
    "C106": "Grain mill and starch products",
    "C1061": "Grain mill products",
    "C1062": "Starches",
    "C107": "Bakery and farinaceous products",
    "C1071": "Bread and fresh pastry",
    "C1072": "Rusks and biscuits",
    "C1073": "Pasta",
    "C108": "Other food products",
    "C1081": "Sugar",
    "C1082": "Cocoa, chocolate and confectionery",
    "C1083": "Tea and coffee",
    "C1089": "Other food products n.e.c.",
    "C109": "Animal feeds",
    "C11": "Beverages",
    "C110": "Beverages",
    "C1106": "Malt",
    "C20": "Chemicals",
    "C201": "Basic chemicals",
    "C2013": "Other inorganic basic chemicals",
    "C2014": "Other organic basic chemicals",
}
COLUMNS = [
    "name",
    "index_id",
    "dataset",
    "country",
    "code",
    "label",
    "unit",
    "first_period",
    "last_period",
    "n_points",
    "publication_lag",
    "materials",
    "description",
]


# --------------------------------------------------------------------------- names
def kind_of(index_id: str) -> str:
    head = index_id.split("/")[0]
    return {"FRED": "fred", "COMEXT": "imp", "COMEXT_UV": "uv", "EXT": "ext"}.get(head, "prod")


def name_of(index_id: str) -> str:
    """Stable covariate name of a `real_indices` id ('COMEXT/080222/IT' -> 'imp_080222_it')."""
    parts = index_id.split("/")
    k = kind_of(index_id)
    if k in ("fred", "ext"):
        return f"{k}_{parts[1]}".lower()
    if k in ("imp", "uv"):
        return f"{k}_{parts[1]}_{parts[2] if len(parts) > 2 else 'all'}".lower()
    return f"prod_{parts[0]}_{parts[1]}".lower()


def split_scope(name: str) -> tuple[str, str]:
    """'imp_080222_it@hazelnuts' -> ('imp_080222_it', 'hazelnuts'); no suffix -> scope 'all'."""
    base, _, scope = str(name).partition(SCOPE_SEP)
    return base.strip(), (scope.strip() or "all")


def scoped_name(base: str, scope: str | None) -> str:
    return base if scope in (None, "", "all") else f"{base}{SCOPE_SEP}{scope}"


def materials_for(index_id: str) -> list[str]:
    """Materials a series relates to: same HS6 code (imports), NACE code in the material's chain (production)."""
    k, parts = kind_of(index_id), index_id.split("/")
    mats = refdata.materials()
    if k in ("imp", "uv"):
        return [m.material_id for m in mats if m.hs6 == parts[1]]
    if k == "prod":
        return [m.material_id for m in mats if parts[1] in refdata.nace_chain(m.nace)]
    return []


# --------------------------------------------------------------------------- metadata
def _country(code: str, labels: dict) -> str:
    if code in ("", "all"):
        return "all origin countries"
    return labels.get(f"geo:{code}") or refdata.countries().get(code, {}).get("name") or code


def _hs6_label(hs6: str, labels: dict) -> str:
    lab = (
        labels.get(f"hs6:{hs6}")
        or config.CATALOGUE_EXTRA_HS6.get(hs6)
        or next((m.hs6_label for m in refdata.materials() if m.hs6 == hs6), hs6)
    )
    return lab if len(lab) <= 70 else lab[:67].rstrip() + "..."


def describe(index_id: str, labels: dict | None = None) -> dict:
    """{country, code, label, unit, description} of a series id."""
    labels = labels or {}
    k, parts = kind_of(index_id), index_id.split("/")
    if k == "fred":
        lab = config.FRED_LABELS.get(parts[1], parts[1])
        return {"country": "", "code": parts[1], "label": lab, "unit": "", "description": f"{lab} (FRED {parts[1]})"}
    if k in ("imp", "uv"):
        iso = parts[2] if len(parts) > 2 else ""
        country, prod = _country(iso, labels), _hs6_label(parts[1], labels)
        what = "French imports" if k == "imp" else "Unit value of French imports"
        unit = UNITS[k]
        return {
            "country": iso or "all",
            "code": parts[1],
            "label": prod,
            "unit": unit,
            "description": f"{what} of {prod} (HS6 {parts[1]}) from {country}, {unit} (Comext)",
        }
    geo, nace = parts[0], parts[1]
    lab = labels.get(f"nace:{nace}") or NACE_LABELS.get(nace) or nace
    return {
        "country": geo,
        "code": nace,
        "label": lab,
        "unit": UNITS["prod"],
        "description": f"Eurostat production index, {_country(geo, labels)}, {lab} ({nace}); 2021 = 100",
    }


def _valid(index_id: str, v: pd.Series) -> pd.Series:
    ok = v.notna() & np.isfinite(v.astype(float))
    return ok & (v > 0) if kind_of(index_id) == "imp" else ok


def build(real_indices: pd.DataFrame, labels: dict | None = None) -> pd.DataFrame:
    """Catalogue rows for every `real_indices` series covering >= CATALOGUE_MIN_COVERAGE of the months from
    DATA_START to the last month of its dataset (production / Comext / FRED)."""
    if real_indices.empty:
        return pd.DataFrame(columns=COLUMNS)
    ri = real_indices[pd.to_datetime(real_indices["period"]).dt.date >= config.DATA_START].copy()
    ri["period"] = pd.to_datetime(ri["period"]).dt.date
    ri["kind"] = ri["index_id"].map(kind_of)
    ri = ri[ri["kind"] != "ext"]  # fetched series are registered by `bp fetch-series` itself
    last = {k: max(g["period"]) for k, g in ri.groupby(ri["kind"].replace({"uv": "imp"}))}
    rows = []
    for idx, g in ri.groupby("index_id", sort=True):
        k = kind_of(idx)
        span = config.periods_between(config.DATA_START, config.add_periods(last["imp" if k == "uv" else k], 1))
        ok = _valid(idx, g["value"])
        if not span or ok.sum() < config.CATALOGUE_MIN_COVERAGE * span:
            continue
        d = describe(idx, labels)
        rows.append(
            {
                "name": name_of(idx),
                "index_id": idx,
                "dataset": PREFIX[k],
                **{c: d[c] for c in ("country", "code", "label", "unit", "description")},
                "first_period": min(g.loc[ok, "period"]),
                "last_period": max(g.loc[ok, "period"]),
                "n_points": int(ok.sum()),
                "publication_lag": config.index_lag(idx),
                "materials": materials_for(idx),
            }
        )
    out = pd.DataFrame(rows, columns=COLUMNS)
    return out.drop_duplicates("name").astype({"n_points": "uint32", "publication_lag": "uint8"})


# --------------------------------------------------------------------------- database access
def entries() -> pd.DataFrame:
    """The whole catalogue of the active database (empty frame if not loaded)."""
    from . import db

    try:
        df = db.query_df(f"SELECT {', '.join(COLUMNS)} FROM {{db}}.catalogue FINAL ORDER BY name")
    except Exception:  # noqa: BLE001 - table missing in an old database
        return pd.DataFrame(columns=COLUMNS)
    if not df.empty:
        df["materials"] = df["materials"].map(lambda v: [str(x) for x in v])
        for c in ("first_period", "last_period"):
            df[c] = pd.to_datetime(df[c]).dt.date
    return df


def lookup(base_name: str) -> dict | None:
    """Catalogue entry by its base name (without scope), or None."""
    from . import db

    try:
        df = db.query_df(
            f"SELECT {', '.join(COLUMNS)} FROM {{db}}.catalogue FINAL WHERE name = {{n:String}}", {"n": base_name}
        )
    except Exception:  # noqa: BLE001
        return None
    if df.empty:
        return None
    r = df.iloc[0].to_dict()
    r["first_period"] = pd.Timestamp(r["first_period"]).date()
    r["last_period"] = pd.Timestamp(r["last_period"]).date()
    r["materials"] = [str(x) for x in r["materials"]]
    return r


def excluded(target: str, index_id: str) -> bool:
    return index_id in config.CATALOGUE_EXCLUDE.get(target, [])
