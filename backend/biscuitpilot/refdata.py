"""
Reference data: purchased materials and countries (master data in biscuitpilot/master/*.csv) and the
suppliers (built by `bp load-eurostat` from the real import flows, read from the `suppliers` table).

- A supplier is an ORIGIN COUNTRY of the French imports of a material's HS6 code:
  supplier_id = '<material_id>__<ISO2>' (e.g. 'hazelnuts__TR'). Its volume and price history are real
  (Comext); its commercial terms (lead time, minimum order) are synthetic.
- Units: materials are bought in kg, the finished product is planned in tonnes; `convert` handles it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

MASTER_DIR = Path(__file__).resolve().parent / "master"
MASS_IN_KG = {"kg": 1.0, "t": 1000.0}


def convert(qty, from_unit: str, to_unit: str):
    """Mass conversion between 'kg' and 't' (identity for equal units)."""
    if from_unit == to_unit:
        return qty
    return qty * MASS_IN_KG[from_unit] / MASS_IN_KG[to_unit]


# --------------------------------------------------------------------------- materials
@dataclass(frozen=True)
class Material:
    material_id: str
    name: str
    unit: str  # purchase unit ('kg')
    hs6: str  # HS6 product code of its import flows ('' = no public flow)
    hs6_label: str
    shelf_life_months: int  # caps forward buying
    holding_cost_pct_month: float  # storage + capital cost, % of value per month
    min_order: float  # default minimum order, in material unit (synthetic)
    ref_price_eur_kg: float  # synthetic reference price, used when no import unit value exists
    nace: str = ""  # NACE Rev. 2 industry producing it (Eurostat production index code)


@lru_cache(maxsize=1)
def materials() -> tuple[Material, ...]:
    df = pd.read_csv(MASTER_DIR / "materials.csv", dtype=str, keep_default_na=False)
    return tuple(
        Material(
            r.material_id,
            r.name,
            r.unit,
            r.hs6,
            r.hs6_label,
            int(r.shelf_life_months),
            float(r.holding_cost_pct_month),
            float(r.min_order),
            float(r.ref_price_eur_kg),
            getattr(r, "nace", ""),
        )
        for r in df.itertuples()
    )


def nace_chain(code: str) -> list[str]:
    """A NACE code and its parents by truncation, most specific first: 'C1061' -> C1061, C106, C10."""
    code = (code or "").strip()
    return [code[:n] for n in range(len(code), 2, -1)] if code else []


def materials_by_id() -> dict[str, Material]:
    return {m.material_id: m for m in materials()}


def materials_frame() -> pd.DataFrame:
    return pd.DataFrame([asdict(m) for m in materials()]).astype({"shelf_life_months": "uint16"})


# --------------------------------------------------------------------------- companies
def companies_frame() -> pd.DataFrame:
    """Seed companies (master/companies.csv): rows of the `companies` table."""
    return pd.read_csv(MASTER_DIR / "companies.csv", dtype=str, keep_default_na=False)


# --------------------------------------------------------------------------- countries
@lru_cache(maxsize=1)
def countries() -> dict[str, dict]:
    """ISO2 -> {name, lat, lon} (approximate country centroids, for the map)."""
    df = pd.read_csv(MASTER_DIR / "countries.csv", dtype={"iso2": str}, keep_default_na=False)
    return {r.iso2: {"name": r.name, "lat": float(r.lat), "lon": float(r.lon)} for r in df.itertuples()}


# --------------------------------------------------------------------------- suppliers
@dataclass(frozen=True)
class Supplier:
    supplier_id: str
    name: str
    material_id: str
    country: str  # ISO2
    city: str  # display location (country name: a flow has no city)
    lat: float
    lon: float
    nominal_lead_days: int  # synthetic
    min_order: float  # synthetic, in material unit
    source: str = "comext"  # 'comext' (real import flow) | 'synthetic'
    company_id: str = ""  # the buying company (companies table)


SUPPLIER_COLUMNS = [f for f in Supplier.__dataclass_fields__]


def supplier_id(material_id: str, iso2: str) -> str:
    return f"{material_id}__{iso2}"


@lru_cache(maxsize=1)
def supplier_companies() -> dict[str, str]:
    """supplier_id -> name of the FICTIONAL company shown for that import flow (a label, nothing else)."""
    df = pd.read_csv(MASTER_DIR / "supplier_companies.csv", dtype=str, keep_default_na=False)
    return dict(zip(df["supplier_id"], df["company"]))


def suppliers() -> list[Supplier]:
    """Suppliers of the active database, ordered by material (master-data order) then supplier id."""
    from . import db

    try:
        df = db.query_df(f"SELECT {', '.join(SUPPLIER_COLUMNS)} FROM {{db}}.suppliers FINAL")
    except Exception:  # noqa: BLE001 - table missing: no suppliers yet
        return []
    order = {m.material_id: i for i, m in enumerate(materials())}
    rows = sorted(df.to_dict("records"), key=lambda r: (order.get(r["material_id"], 99), r["supplier_id"]))
    return [
        Supplier(
            **{
                **r,
                "nominal_lead_days": int(r["nominal_lead_days"]),
                "min_order": float(r["min_order"]),
                "lat": float(r["lat"]),
                "lon": float(r["lon"]),
            }
        )
        for r in rows
    ]


def suppliers_by_id() -> dict[str, Supplier]:
    return {s.supplier_id: s for s in suppliers()}
