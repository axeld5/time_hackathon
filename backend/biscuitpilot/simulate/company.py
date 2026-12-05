"""
`bp generate [--database NAME]`: the SYNTHETIC company layer, built on top of the real data loaded by
`bp load-eurostat` (run that first). Deterministic given config.SEED.

- `sales`: the company's monthly production need, in tonnes of finished biscuit:

      qty_t(m) = scale x I(m) x exp(e(m)),   e(m) = 0.3 e(m-1) + N(0, COMPANY_NOISE_SD)

  where I is the REAL Eurostat production index of French rusks and biscuits (config.DEMAND_INDEX_ID)
  and `scale` sets the index's best month of the last five years (up to HISTORY_END) to
  config.COMPANY_PEAK_MONTH_T. Assumption: the company follows the French biscuit industry (its
  seasonality, working-day effects, trend) plus a few percent of company-specific noise. One channel.
- `material_stock`: snapshot at HISTORY_END, 0.8 to 2.2 months of average need per material.
- `open_orders`: about half of the materials have one order on its way (0.5 to 1 month of need) from
  one of their suppliers, due in LIVE_DECISION or the month after.

Supplier commercial terms (lead time, minimum order) are synthetic too; they are set by the loader.
"""

from __future__ import annotations

import argparse
import zlib

import numpy as np
import pandas as pd

from .. import config, db, refdata
from ..prescribe import bom

OWNED_TABLES = ["sales", "material_stock", "open_orders"]


def rng_for(name: str, seed: int = config.SEED) -> np.random.Generator:
    """Independent, stable random stream per component (adding one does not shift the others)."""
    return np.random.default_rng([seed, zlib.crc32(name.encode())])


def demand_index() -> pd.Series:
    df = db.query_df(
        "SELECT period, value FROM {db}.real_indices FINAL WHERE index_id = {i:String} ORDER BY period",
        {"i": config.DEMAND_INDEX_ID},
    )
    if df.empty:
        raise RuntimeError(f"no {config.DEMAND_INDEX_ID} in real_indices: run `bp load-eurostat` first")
    return pd.Series(df["value"].astype(float).values, index=pd.to_datetime(df["period"]).dt.date)


def company_demand(index: pd.Series) -> pd.Series:
    """Tonnes per period up to HISTORY_END (see module docstring)."""
    hist = index[index.index <= config.HISTORY_END].sort_index()
    recent = hist[hist.index > config.add_periods(config.HISTORY_END, -5 * config.PERIODS_PER_YEAR)]
    scale = config.COMPANY_PEAK_MONTH_T / float(recent.max())
    rng = rng_for("company_demand")
    e, noise = 0.0, []
    for _ in range(len(hist)):
        e = 0.3 * e + rng.normal(0, config.COMPANY_NOISE_SD)
        noise.append(e)
    return (scale * hist * np.exp(np.array(noise))).round(2)


def list_price(period) -> float:
    return round(config.PRODUCT_LIST_PRICE_EUR_PER_KG * 1.03 ** max(0, period.year - 2023), 2)


def sales_frame(demand: pd.Series) -> pd.DataFrame:
    price = [list_price(p) for p in demand.index]
    return pd.DataFrame(
        {
            "period": list(demand.index),
            "site_id": config.MAIN_SITE,
            "channel_id": next(iter(config.CHANNELS)),
            "product_id": config.PRODUCT_ID,
            "qty_t": demand.values,
            "list_price_eur_kg": price,
            "revenue_eur": (demand.values * 1000 * np.array(price)).round(2),
        }
    )


def average_need(demand: pd.Series) -> dict[str, float]:
    """Mean monthly need per material over the last 12 periods, in material unit."""
    per_t = bom.unit_requirements(config.PRODUCT_ID, bom.edges_from_csv())
    mean_t = float(demand.iloc[-config.PERIODS_PER_YEAR :].mean())
    mats = refdata.materials_by_id()
    return {m: refdata.convert(mean_t * r, config.PRODUCT_UNIT, mats[m].unit) for m, r in per_t.items()}


def stock_and_orders(need: dict[str, float], suppliers: list[refdata.Supplier]) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = rng_for("stock_and_orders")
    stock, orders = [], []
    for m in refdata.materials():
        avg = need.get(m.material_id, 0.0)
        stock.append(
            {
                "period": config.HISTORY_END,
                "site_id": config.MAIN_SITE,
                "material_id": m.material_id,
                "qty": round(avg * rng.uniform(0.8, 2.2), 1),
            }
        )
        sups = [s for s in suppliers if s.material_id == m.material_id]
        if sups and rng.random() < 0.5:
            s = sups[int(rng.integers(len(sups)))]
            due = config.add_periods(config.LIVE_DECISION, int(rng.integers(2)))
            orders.append(
                {
                    "order_id": f"OO-{config.HISTORY_END:%Y%m}-{m.material_id}",
                    "supplier_id": s.supplier_id,
                    "material_id": m.material_id,
                    "qty": float(max(s.min_order, round(avg * rng.uniform(0.5, 1.0), -1))),
                    "expected_period": due,
                }
            )
    return pd.DataFrame(stock), pd.DataFrame(
        orders, columns=["order_id", "supplier_id", "material_id", "qty", "expected_period"]
    )


def build() -> dict[str, pd.DataFrame]:
    suppliers = refdata.suppliers()
    if not suppliers:
        raise RuntimeError("no suppliers in the database: run `bp load-eurostat` first")
    demand = company_demand(demand_index())
    stock, orders = stock_and_orders(average_need(demand), suppliers)
    return {"sales": sales_frame(demand), "material_stock": stock, "open_orders": orders}


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "generate":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp generate", description="Generate the synthetic company layer")
    p.add_argument("--database", default=None, help="database name (default: BP_DATABASE)")
    a = p.parse_args(argv)
    if a.database:
        config.DATABASE = a.database
    tables = build()
    c = db.client()
    for t in OWNED_TABLES:
        c.command(f"TRUNCATE TABLE IF EXISTS {config.DATABASE}.{t}")
        db.insert_df(t, tables[t])
    s = tables["sales"]
    print(f"Database '{config.DATABASE}': SYNTHETIC company layer on the real {config.DEMAND_INDEX_ID} index")
    print(
        f"  sales           {len(s):>5} periods  {min(s['period'])} -> {max(s['period'])}, "
        f"last 12 months {s['qty_t'].tail(12).sum():,.0f} t, max month {s['qty_t'].max():,.0f} t"
    )
    print(f"  material_stock  {len(tables['material_stock']):>5} rows (snapshot {config.HISTORY_END})")
    print(f"  open_orders     {len(tables['open_orders']):>5} rows")
    return 0
