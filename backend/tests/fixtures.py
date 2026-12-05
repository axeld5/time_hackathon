"""
Small offline dataset following the schema exactly, built with the SAME code paths as the real loaders
(publicdata.select_suppliers / complete_flows / calendar_features, simulate.company) but from synthetic
"public" series, so the tests never need the network.

    BP_DATABASE=bp_test_forecast uv run python tests/fixtures.py      # (re)load into $BP_DATABASE

What it contains (all SYNTHETIC, monthly):
- real_indices: FR/C1072 (seasonal, August dip, trend), FR/C107, DE/C1072, FRED/PCOCOUSDM, a few
  sector indices matched to the flows (FR/C1051, FR/C1061, DE/C105, DE/C10, a stale DE/C1061) and the
  HS6 import totals 'COMEXT/<hs6>', every partner flow 'COMEXT/<hs6>/<ISO2>' and unit value
  'COMEXT_UV/...', and the candidate `catalogue` built from them;
- import flows for every material's HS6 from DE, IT and TR (TR hazelnuts collapse from 2025-09);
- period_features (weekdays, working days) from the real calendar code;
- company sales anchored on FR/C1072, stock snapshot, open orders (simulate.company);
- external_signals: a hazelnut frost announced 2025-04-14 (before the holdout) and a port strike
  announced 2026-04-01 (after the holdout decision, used by leakage tests), both verified; an unverified
  rumour and a verified alert whose source page is dated 2025-10-01 (signal-usability tests).
"""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("BP_DATABASE", "bp_test_forecast")

from biscuitpilot import catalogue, config, db, refdata  # noqa: E402
from biscuitpilot.ingest import eurostat as publicdata  # noqa: E402
from biscuitpilot.simulate import company  # noqa: E402

START = config.HISTORY_START  # the whole model context
FLOW_END = date(2026, 8, 1)  # last published import month (as in the real data)
PARTNERS = {"DE": 1.0, "IT": 0.6, "TR": 0.8}
FROST = (date(2025, 9, 1), date(2026, 6, 1), date(2025, 4, 14))
PORT_STRIKE = (date(2026, 4, 1), date(2026, 5, 1), date(2026, 4, 1))  # announced after the holdout
STALE_END = date(2023, 12, 1)  # DE/C1061 stops publishing here

TABLES = [
    "companies",
    "sites",
    "channels",
    "materials",
    "items",
    "bom",
    "suppliers",
    "real_indices",
    "supply_flows",
    "period_features",
    "sales",
    "material_stock",
    "open_orders",
    "external_signals",
    "forecast_experiments",
    "frozen_configs",
    "forecasts",
    "backtests",
    "procurement_proposals",
    "approvals",
    "decisions",
    "plans",
    "plan_requirements",
    "plan_inventory_projections",
    "plan_risks",
    "purchase_orders",
    "catalogue",
    "screening",
]


def _months(start: date, end: date) -> list[date]:
    return config.periods(start, config.periods_between(start, config.add_periods(end, 1)))


def indices(rng: np.random.Generator) -> pd.DataFrame:
    ms = _months(START, config.HISTORY_END)
    m = np.array([p.month for p in ms])
    t = np.arange(len(ms)) / 12
    season = 1 + 0.06 * np.sin((m - 3) / 12 * 2 * np.pi) - 0.12 * (m == 8) - 0.05 * (m == 12)
    biscuit = 95 * season * (1 + 0.01 * t) * rng.lognormal(0, 0.02, len(ms))
    series = {
        "FR/C1072": biscuit,
        "FR/C107": biscuit * 1.02 + rng.normal(0, 1.5, len(ms)),
        "DE/C1072": 100 * season * rng.lognormal(0, 0.03, len(ms)),
        "FRED/PCOCOUSDM": 2500 + np.minimum(np.maximum(t - 3.5, 0) * 6000, 7000) + rng.normal(0, 150, len(ms)),
    }
    # sector indices matched to the flows (materials.csv `nace`): dairy C1051 / grain milling C1061 in
    # France; Germany publishes only the dairy parent C105 and a grain-mill C1061 that stops in 2023 (the
    # forecaster must fall back to DE/C10); nothing for TR/IT (masked).
    series.update(
        {
            "FR/C1051": 100 * rng.lognormal(0, 0.03, len(ms)),
            "FR/C1061": 100 * season * rng.lognormal(0, 0.03, len(ms)),
            "DE/C105": 100 * rng.lognormal(0, 0.03, len(ms)),
            "DE/C10": 100 * season * rng.lognormal(0, 0.02, len(ms)),
        }
    )
    out = pd.concat(
        [
            pd.DataFrame({"period": ms, "index_id": k, "value": np.round(v, 2), "source": "fixture"})
            for k, v in series.items()
        ],
        ignore_index=True,
    )
    stale = [p for p in ms if p <= STALE_END]
    return pd.concat(
        [out, pd.DataFrame({"period": stale, "index_id": "DE/C1061", "value": 100.0, "source": "fixture"})],
        ignore_index=True,
    )


def flows(rng: np.random.Generator) -> pd.DataFrame:
    ms = _months(START, FLOW_END)
    frost = np.array([FROST[0] <= p <= FROST[1] for p in ms], dtype=float)
    rows = []
    for k, hs6 in enumerate(sorted({m.hs6 for m in refdata.materials() if m.hs6})):
        base_t, price = 200.0 * (k + 1), 0.5 + 0.7 * k
        for iso, share in PARTNERS.items():
            qty = base_t * share * rng.lognormal(0, 0.12, len(ms))
            p = price * (1 + 0.05 * (iso == "IT")) * np.exp(np.cumsum(rng.normal(0.002, 0.01, len(ms))))
            if hs6 == "080222" and iso == "TR":
                qty, p = qty * (1 - 0.55 * frost), p * (1 + 0.5 * frost)
            rows.append(
                pd.DataFrame(
                    {
                        "period": ms,
                        "hs6": hs6,
                        "partner": iso,
                        "qty_t": qty.round(3),
                        "value_eur": (qty * 1000 * p).round(0),
                    }
                )
            )
    return pd.concat(rows, ignore_index=True)


def signals() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "signal_id": "hazelnut_frost_2025",
                "name": "hazelnut_frost",
                "kind": "supply_shock",
                "start_period": FROST[0],
                "end_period": FROST[1],
                "value": 1.0,
                "scope": "hazelnuts",
                "announced_on": FROST[2],
                "source_url": "https://example.org/frost",
                "discovered_by": "fixture",
                "description": "Spring frost on hazelnut orchards (fixture)",
                "verification_status": "verified",
                "source_published": FROST[2],
            },
            {
                "signal_id": "port_strike_2026",
                "name": "port_strike",
                "kind": "logistics",
                "start_period": PORT_STRIKE[0],
                "end_period": PORT_STRIKE[1],
                "value": 1.0,
                "scope": "all",
                "announced_on": PORT_STRIKE[2],
                "source_url": "https://example.org/strike",
                "discovered_by": "fixture",
                "description": "Port strike (fixture, announced after the holdout decision)",
                "verification_status": "verified",
                "source_published": PORT_STRIKE[2],
            },
            {  # announced early but never verified: never a covariate
                "signal_id": "unverified_rumour_2025",
                "name": "unverified_rumour",
                "kind": "price",
                "start_period": FROST[0],
                "end_period": FROST[1],
                "value": 1.0,
                "scope": "hazelnuts",
                "announced_on": date(2024, 6, 1),
                "source_url": "https://example.org/rumour",
                "discovered_by": "fixture",
                "description": "Unverified price rumour (fixture)",
                "verification_status": "unverified",
                "source_published": None,
            },
            {  # verified, announced early, but the checked page is dated after the last fold
                "signal_id": "late_page_alert_2025",
                "name": "late_page_alert",
                "kind": "price",
                "start_period": FROST[0],
                "end_period": FROST[1],
                "value": 1.0,
                "scope": "hazelnuts",
                "announced_on": date(2024, 6, 1),
                "source_url": "https://example.org/late",
                "discovered_by": "fixture",
                "description": "Price alert whose source page is dated 2025-10-01 (fixture)",
                "verification_status": "verified",
                "source_published": date(2025, 10, 1),
            },
        ]
    )


def build(seed: int = config.SEED) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    ri = indices(rng)
    raw = flows(rng)
    ri = pd.concat([ri, publicdata.hs6_totals(raw), publicdata.partner_series(raw, FLOW_END)], ignore_index=True)
    sup, sel = publicdata.select_suppliers(raw)
    tables = {
        **publicdata.dimension_frames(),
        "suppliers": sup,
        "real_indices": ri,
        "supply_flows": publicdata.complete_flows(sel, FLOW_END),
        "period_features": publicdata.calendar_features(START, config.add_periods(config.LIVE_DECISION, 18)),
        "external_signals": signals(),
        "catalogue": catalogue.build(ri),
    }
    fr = ri[ri["index_id"] == config.DEMAND_INDEX_ID]
    demand = company.company_demand(pd.Series(fr["value"].values, index=fr["period"].values))
    suppliers = [
        refdata.Supplier(**{**r, "nominal_lead_days": int(r["nominal_lead_days"])}) for r in sup.to_dict("records")
    ]
    stock, orders = company.stock_and_orders(company.average_need(demand), suppliers)
    return {**tables, "sales": company.sales_frame(demand), "material_stock": stock, "open_orders": orders}


def load(database: str | None = None) -> dict[str, int]:
    """(Re)create the schema in `database` (default config.DATABASE) and load the fixture tables."""
    database = database or config.DATABASE
    db.init_schema(database)
    data = build()
    for t in TABLES:
        db.client().command(f"TRUNCATE TABLE IF EXISTS {database}.{t}")
    counts = {}
    for name, df in data.items():
        db.insert_df(name, df, database)
        counts[name] = len(df)
    return counts


if __name__ == "__main__":
    print(load())
