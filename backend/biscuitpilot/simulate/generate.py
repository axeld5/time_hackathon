"""
`bp generate [--reset] [--database NAME] [--refresh-real]`

Builds the simulated world (real covariates + hidden mechanisms + the company's naive historical
ordering) and loads it into the storage. Fully deterministic given config.SEED and the cached
real data in backend/data/raw/.
"""

from __future__ import annotations

import argparse
import math
from functools import lru_cache
from dataclasses import asdict
from datetime import date, timedelta

import numpy as np
import pandas as pd

from .. import bom, config, db
from . import _truth, realdata

SIM_TABLES = ["sites", "channels", "materials", "items", "bom", "suppliers", "weekly_sales", "weekly_features",
              "real_indices", "material_prices", "supplier_weekly", "deliveries", "material_stock",
              "open_orders"]
TRUTH_TABLES = ["true_demand", "true_events"]

SHORTAGE_RECOVERY = 0.6     # share of a production shortfall still served (finished-goods buffer, substitutions)
SAFETY_WEEKS = 1.5          # naive policy: order-up-to = avg4 × (lead + review + safety)
REVIEW_WEEKS = 1


@lru_cache(maxsize=1)
def _unit_requirements() -> dict[str, float]:
    return bom.unit_requirements(config.PRODUCT_ID, bom.edges_from_csv())


def _npk(material_id: str) -> float:
    """Material need per kg of finished biscuit (flattened BOM tree, from master data)."""
    return _unit_requirements().get(material_id, 0.0)


def _suppliers_of(material_id: str) -> list[config.Supplier]:
    return [s for s in config.SUPPLIERS if s.material_id == material_id]


def supplier_shares() -> dict[str, float]:
    """Naive split: 50/50 between the two suppliers of a material."""
    out = {}
    for m in config.MATERIALS:
        sups = _suppliers_of(m.material_id)
        for s in sups:
            out[s.supplier_id] = 1.0 / len(sups)
    return out


# --------------------------------------------------------------------------- dimensions
def dimension_frames() -> dict[str, pd.DataFrame]:
    return {
        "sites": pd.DataFrame([asdict(s) for s in config.SITES]),
        "channels": pd.DataFrame([{"channel_id": k, "name": v} for k, v in config.CHANNELS.items()]),
        "materials": pd.DataFrame([asdict(m) for m in config.MATERIALS]),
        **bom.frames_for_db(),
        "suppliers": pd.DataFrame([{**asdict(s), "min_order": float(s.min_order)} for s in config.SUPPLIERS]),
    }


# --------------------------------------------------------------------------- operations
def simulate_operations(hweeks: list[date], demand: pd.DataFrame, cal: pd.DataFrame,
                        prices: pd.DataFrame, reli: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Week-by-week: receive, produce/sell, then reorder with a naive order-up-to policy."""
    rng = _truth.rng_for("operations")
    dem = demand.pivot(index="week", columns="channel_id", values="demand_kg").reindex(hweeks)
    channels = list(config.CHANNELS)
    dem = dem[channels]
    price = prices.pivot(index="week", columns="supplier_id", values="price")
    fill = reli.pivot(index="week", columns="supplier_id", values="fill_rate")
    delay = reli.pivot(index="week", columns="supplier_id", values="avg_delay_days")
    last_hist = hweeks[-1]
    share = supplier_shares()
    mats = [m.material_id for m in config.MATERIALS]
    lead = {m: max(s.nominal_lead_weeks for s in _suppliers_of(m)) for m in mats}

    first_need = dem.iloc[:4].sum(axis=1).mean()
    on_hand = {m: first_need * _npk(m) * (lead[m] + 2) for m in mats}
    pipeline: list[dict] = []      # open orders (company view: qty_ordered, promised_week)
    sales_need_hist: dict[str, list[float]] = {m: [] for m in mats}
    sales_rows, stock_rows, deliveries = [], [], []

    for i, w in enumerate(hweeks):
        # 1. receipts
        still_open = []
        for o in pipeline:
            if o["received_week"] == w:
                on_hand[o["material_id"]] += o["qty_delivered"]
                deliveries.append(o)
            else:
                still_open.append(o)
        pipeline = still_open

        # 2. production & sales (mild lost sales if a material runs out)
        d_total = float(dem.iloc[i].sum())
        need = {m: d_total * _npk(m) for m in mats}
        r = min(1.0, min(on_hand[m] / need[m] for m in mats if need[m] > 0))
        sold_frac = r + (1 - r) * SHORTAGE_RECOVERY
        lp = float(cal.at[w, "list_price"])
        promo = int(cal.at[w, "gms_promo"] > 0)
        for ch in channels:
            kg = round(float(dem.at[w, ch]) * sold_frac, 2)
            p = promo if ch == "gms_ouest" else 0
            sales_rows.append({"week": w, "site_id": config.MAIN_SITE, "channel_id": ch,
                               "product_id": config.PRODUCT_ID, "units_kg": kg, "list_price": lp,
                               "promo": p, "revenue": round(kg * lp * (0.8 if p else 1.0), 2)})
        for m in mats:
            on_hand[m] = max(0.0, on_hand[m] - need[m] * sold_frac)
            sales_need_hist[m].append(need[m] * sold_frac)
            stock_rows.append({"week": w, "site_id": config.MAIN_SITE, "material_id": m,
                               "qty": round(on_hand[m], 1)})

        # 3. naive reorder: order-up-to on the last-4-weeks average, split between suppliers
        for m in mats:
            avg4 = float(np.mean(sales_need_hist[m][-4:]))
            target = avg4 * (lead[m] + REVIEW_WEEKS + SAFETY_WEEKS)
            position = on_hand[m] + sum(o["qty_ordered"] for o in pipeline if o["material_id"] == m)
            gap = target - position
            if gap <= 0:
                continue
            for s in _suppliers_of(m):
                part = gap * share[s.supplier_id]
                if part < 0.5 * s.min_order:
                    continue
                qty = float(max(math.ceil(part / 10) * 10, s.min_order))
                promised = w + timedelta(weeks=s.nominal_lead_weeks)
                ref = min(promised, last_hist)
                d_days = max(0.0, float(delay.at[ref, s.supplier_id]) + rng.normal(0, 0.3 + 0.2 * delay.at[ref, s.supplier_id]))
                f = float(np.clip(fill.at[ref, s.supplier_id] + rng.normal(0, 0.02), 0.0, 1.0))
                arrival = config.monday(promised + timedelta(days=2 + int(round(d_days))))
                pipeline.append({
                    "order_id": f"PO-{w:%Y%m%d}-{s.supplier_id}", "supplier_id": s.supplier_id,
                    "material_id": m, "order_week": w, "promised_week": promised,
                    "received_week": arrival, "qty_ordered": qty,
                    "qty_delivered": round(qty * f, 1), "unit_price": float(price.at[w, s.supplier_id]),
                })

    # orders not yet received at HISTORY_END: unknown outcome for the company
    for o in pipeline:
        deliveries.append({**o, "received_week": None, "qty_delivered": 0.0})
    deliv = pd.DataFrame(deliveries).sort_values(["supplier_id", "order_week"]).reset_index(drop=True)
    open_orders = pd.DataFrame([{
        "order_id": o["order_id"], "supplier_id": o["supplier_id"], "material_id": o["material_id"],
        "qty": o["qty_ordered"], "expected_week": max(o["promised_week"], config.LIVE_DECISION),
    } for o in pipeline], columns=["order_id", "supplier_id", "material_id", "qty", "expected_week"])
    return {"weekly_sales": pd.DataFrame(sales_rows), "material_stock": pd.DataFrame(stock_rows),
            "deliveries": deliv, "open_orders": open_orders}


# --------------------------------------------------------------------------- world
def build_world(refresh: bool = False) -> dict[str, pd.DataFrame]:
    """All tables as DataFrames. Keys: SIM_TABLES + 'truth.true_demand' + 'truth.true_events'."""
    realdata.NOTES.clear()
    fweeks = realdata.feature_weeks()
    hweeks = config.history_weeks()
    cal = realdata.calendar_frame(fweeks)
    indices = realdata.fred_indices(refresh)
    daily = realdata.daily_weather(refresh)
    wk = realdata.weekly_weather(daily)
    missing_hist = [w for w in hweeks if w not in wk.index]
    if missing_hist:
        raise RuntimeError(f"Météo hebdo manquante pour {len(missing_hist)} semaines d'historique")
    future = [w for w in fweeks if w not in wk.index]
    weather_all = pd.concat([wk, realdata.future_weather_climatology(daily, future)]).reindex(fweeks)

    # visible weekly features (long format)
    feats = [cal.reset_index().melt(id_vars="week", var_name="feature", value_name="value")]
    wh = wk.reindex(hweeks).round(3)
    feats.append(wh.reset_index().melt(id_vars="week", var_name="feature", value_name="value"))
    soc = realdata.social_mentions(hweeks, _truth.rng_for("social_mentions"))
    feats.append(soc.reset_index().rename(columns={"social_mentions": "value"}).assign(feature="social_mentions"))
    weekly_features = pd.concat(feats, ignore_index=True)[["week", "feature", "value"]]
    weekly_features["value"] = weekly_features["value"].astype(float)

    # hidden truth
    demand = _truth.true_demand(cal, weather_all)
    avg_total = demand[demand.week <= config.HISTORY_END].groupby("week").demand_kg.sum().mean()
    avg_need = {m.material_id: avg_total * _npk(m.material_id) for m in config.MATERIALS}
    prices, reli = _truth.supplier_truth(hweeks, cal, indices, avg_need, supplier_shares())

    ops = simulate_operations(hweeks, demand[demand.week <= config.HISTORY_END], cal, prices, reli)
    world = {**dimension_frames(), "weekly_features": weekly_features, "real_indices": indices,
             "material_prices": prices, "supplier_weekly": reli, **ops,
             "truth.true_demand": demand, "truth.true_events": _truth.events_frame()}
    return world


def write_world(world: dict[str, pd.DataFrame], database: str, reset: bool) -> None:
    c = db.client()
    truth_db = f"{database}_truth"
    if reset:
        c.command(f"DROP DATABASE IF EXISTS {database}")
        c.command(f"DROP DATABASE IF EXISTS {truth_db}")
    db.init_schema(database)
    # without --reset: replace only what the simulator owns, keep agent outputs
    for t in SIM_TABLES:
        c.command(f"TRUNCATE TABLE IF EXISTS {database}.{t}")
    for t in TRUTH_TABLES:
        c.command(f"TRUNCATE TABLE IF EXISTS {truth_db}.{t}")
    for t in SIM_TABLES:
        db.insert_df(t, world[t], database)
    for t in TRUTH_TABLES:
        db.insert_df(t, world[f"truth.{t}"], truth_db)


def summary(database: str) -> str:
    date_cols = {"weekly_sales": "week", "weekly_features": "week", "real_indices": "month",
                 "material_prices": "week", "supplier_weekly": "week", "deliveries": "order_week",
                 "material_stock": "week", "open_orders": "expected_week"}
    lines = [f"Base « {database} » (+ « {database}_truth ») — données SYNTHÉTIQUES, "
             "cas d'usage inspiré de la Biscuiterie de Quimper"]
    c = db.client()
    for t in SIM_TABLES + [f"truth.{t}" for t in TRUTH_TABLES]:
        full = f"{database}_truth.{t[6:]}" if t.startswith("truth.") else f"{database}.{t}"
        n = c.command(f"SELECT count() FROM {full}")
        col = date_cols.get(t, "week" if t == "truth.true_demand" else "start_week" if t == "truth.true_events" else None)
        rng_txt = ""
        if col and n:
            lo = c.command(f"SELECT toString(min({col})) FROM {full}")
            hi = c.command(f"SELECT toString(max({col})) FROM {full}")
            rng_txt = f"  {lo} → {hi}"
        lines.append(f"  {t:<22} {n:>7} lignes{rng_txt}")
    for note in realdata.NOTES:
        lines.append(f"  note : {note}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "generate":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp generate", description="Génère le monde simulé BiscuitPilot")
    p.add_argument("--reset", action="store_true", help="supprime et recrée les deux bases")
    p.add_argument("--database", default=None, help="nom de la base (défaut : BP_DATABASE)")
    p.add_argument("--refresh-real", action="store_true", help="re-télécharge FRED / Open-Meteo")
    args = p.parse_args(argv)
    if args.database:
        config.DATABASE = args.database
        config.TRUTH_DATABASE = f"{args.database}_truth"
    database = config.DATABASE
    world = build_world(refresh=args.refresh_real)
    write_world(world, database, reset=args.reset)
    print(summary(database))
    return 0
