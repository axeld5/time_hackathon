"""
Small but realistic synthetic dataset following the schema exactly, used to develop and test the
forecast / tuner / backtest branch before the real simulator lands.

    BP_DATABASE=bp_test_forecast uv run python tests/fixtures.py      # (re)load into $BP_DATABASE

What it contains (all SYNTHETIC):
- weekly_sales for the 5 channels, HISTORY_START..HISTORY_END, with Christmas ramp, summer tourism
  (boutiques), Easter bump, GMS promos, a temperature effect, the Festival de Cornouaille (boutiques),
  trend and noise;
- weekly_features for every BASE_VARIABLE stored there (known-future ones up to LIVE_DECISION + 26
  weeks, past ones up to HISTORY_END); `social_mentions` / `wind_quimper` are pure noise;
- real_indices (monthly cocoa/sugar/wheat), material_prices and supplier_weekly for config.SUPPLIERS
  (cocoa-driven chocolate prices, a 2025 hazelnut frost in Turkey, winter delays);
- external_signals: Festival de Cornouaille 2023-2025 (announced months ahead, before the holdout),
  a hazelnut frost (announced 2025-04-14) and a port strike announced AFTER the holdout decision
  (used by leakage tests).
"""

from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("BP_DATABASE", "bp_test_forecast")

from biscuitpilot import config, db  # noqa: E402

TABLES = ["sites", "channels", "materials", "bom", "suppliers", "weekly_sales", "weekly_features",
          "real_indices", "material_prices", "supplier_weekly", "external_signals",
          "forecast_experiments", "frozen_configs", "forecasts", "backtests"]

CHANNEL_BASE = {"gms_ouest": 2400.0, "epiceries_fines": 750.0, "boutiques": 520.0,
                "ecommerce": 380.0, "export": 450.0}
MATERIAL_BASE_PRICE = {"farine": 0.55, "beurre": 7.2, "sucre": 0.95, "chocolat": 6.5, "noisettes": 9.0,
                       "oeufs": 3.2, "sachets": 0.045, "cartons": 0.6}

FESTIVALS = [  # Festival de Cornouaille (Quimper), ~4th week of July
    (date(2023, 7, 17), date(2023, 7, 24), date(2023, 2, 1)),
    (date(2024, 7, 22), date(2024, 7, 29), date(2024, 2, 5)),
    (date(2025, 7, 21), date(2025, 7, 28), date(2025, 2, 3)),
]
FROST = (date(2025, 4, 14), date(2025, 10, 27), date(2025, 4, 14))           # Turkish hazelnut frost
PORT_STRIKE = (date(2025, 11, 3), date(2025, 11, 17), date(2025, 10, 1))      # announced after holdout


def _weeks(start: date, end: date) -> list[date]:
    n = (end - start).days // 7 + 1
    return [start + timedelta(weeks=i) for i in range(n)]


def _calendar(ws: list[date], rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    easter = {2023: date(2023, 4, 9), 2024: date(2024, 3, 31), 2025: date(2025, 4, 20),
              2026: date(2026, 4, 5), 2027: date(2027, 3, 28)}
    promo_weeks = set()
    for w in ws:                                   # planned GMS promos: 2 weeks every ~9 weeks
        k = (w - ws[0]).days // 7
        if k % 9 in (3, 4):
            promo_weeks.add(w)
    for w in ws:
        doy = w.timetuple().tm_yday
        xmas = 0.0
        if w.month == 11 and w.day >= 10:
            xmas = 0.25 + 0.25 * (w.day - 10) / 20
        elif w.month == 12:
            xmas = 0.5 + 0.5 * min(w.day, 21) / 21 if w.day <= 24 else 0.3
        e = easter[w.year]
        summer = float(np.clip(np.sin((doy - 150) / 92 * np.pi), 0, 1)) if 150 <= doy <= 242 else 0.0
        school = 1.0 if (w.month in (7, 8) or (w.month == 12 and w.day >= 20) or (w.month == 1 and w.day <= 3)
                         or (w.month == 2 and 10 <= w.day <= 24) or (w.month == 4 and 8 <= w.day <= 22)
                         or (w.month == 10 and w.day >= 20) or (w.month == 11 and w.day <= 2)) else 0.0
        rows.append({
            "week": w, "christmas_season": round(xmas, 3), "easter": 1.0 if abs((w - monday(e)).days) <= 7 else 0.0,
            "school_holidays_b": school, "summer_tourism": round(summer, 3),
            "gms_promo": 1.0 if w in promo_weeks else 0.0,
            "list_price": 13.2 + 0.6 * (w.year - 2023) + (0.4 if w >= date(2025, 3, 3) else 0.0),
            "winter": 1.0 if w.month in (12, 1, 2) else 0.0,
            "temperature_quimper": 11.5 + 6.0 * np.sin((doy - 110) / 365 * 2 * np.pi) + rng.normal(0, 1.8),
            "rain_quimper": max(0.0, 25 + 12 * np.cos((doy - 15) / 365 * 2 * np.pi) + rng.normal(0, 9)),
            "wind_quimper": max(0.0, 18 + rng.normal(0, 5)),
            "social_mentions": max(0.0, 120 + rng.normal(0, 30)),
        })
    return pd.DataFrame(rows)


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def build(seed: int = config.SEED) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    hist = config.history_weeks()
    future_end = config.LIVE_DECISION + timedelta(weeks=config.HORIZON_WEEKS + 1)
    allw = _weeks(config.HISTORY_START, future_end)
    cal = _calendar(allw, rng).set_index("week")
    festival = pd.Series(0.0, index=cal.index)
    for s, e, _ in FESTIVALS:
        festival[(festival.index >= s) & (festival.index <= e)] = 1.0

    # ---------------------------------------------------------------- weekly_features
    known = [v.name for v in config.BASE_VARIABLES if v.source == "weekly_features" and v.kind != "past"]
    past = [v.name for v in config.BASE_VARIABLES if v.source == "weekly_features" and v.kind == "past"]
    feats = []
    for f in known:
        feats.append(pd.DataFrame({"week": allw, "feature": f, "value": cal[f].values.astype(float)}))
    for f in past:
        feats.append(pd.DataFrame({"week": hist, "feature": f, "value": cal.loc[hist, f].values.astype(float)}))
    weekly_features = pd.concat(feats, ignore_index=True)

    # ---------------------------------------------------------------- weekly_sales
    sales = []
    h = cal.loc[hist]
    t = np.arange(len(hist)) / 52.0
    temp_anom = h["temperature_quimper"] - (11.5 + 6.0 * np.sin(
        (np.array([w.timetuple().tm_yday for w in hist]) - 110) / 365 * 2 * np.pi))
    for ch, base in CHANNEL_BASE.items():
        level = base * (1 + 0.05 * t)
        xmas_amp = {"gms_ouest": 1.2, "epiceries_fines": 1.8, "boutiques": 1.0, "ecommerce": 2.2, "export": 0.8}[ch]
        summer_amp = {"gms_ouest": 0.10, "epiceries_fines": 0.05, "boutiques": 1.1, "ecommerce": 0.0, "export": 0.0}[ch]
        mult = (1 + xmas_amp * h["christmas_season"].values + summer_amp * h["summer_tourism"].values
                + 0.15 * h["easter"].values - 0.012 * temp_anom.values)
        if ch == "gms_ouest":
            mult = mult + 0.45 * h["gms_promo"].values
        if ch == "boutiques":
            mult = mult + 0.6 * festival.loc[hist].values
        noise = rng.lognormal(0, 0.07, len(hist))
        units = np.maximum(level * mult * noise, 0)
        price = h["list_price"].values * (0.85 if ch == "gms_ouest" else 1.0)
        promo = h["gms_promo"].values.astype(int) if ch == "gms_ouest" else np.zeros(len(hist), dtype=int)
        sales.append(pd.DataFrame({
            "week": hist, "site_id": config.MAIN_SITE, "channel_id": ch, "product_id": config.PRODUCT_ID,
            "units_kg": units.round(1), "list_price": price, "promo": promo.astype("uint8"),
            "revenue": (units * price).round(2)}))
    weekly_sales = pd.concat(sales, ignore_index=True)

    # ---------------------------------------------------------------- real_indices (monthly)
    months = pd.date_range(config.HISTORY_START.replace(day=1), config.HISTORY_END.replace(day=1), freq="MS")
    m = np.arange(len(months))
    cocoa = 2600 + np.where(m < 11, 0, np.minimum((m - 11) * 650, 7400)) - np.where(m > 26, (m - 26) * 220, 0)
    cocoa = np.maximum(cocoa + rng.normal(0, 150, len(m)), 1800)
    sugar = 0.24 + 0.03 * np.sin(m / 6) + rng.normal(0, 0.008, len(m))
    wheat = 290 - 2.0 * m + rng.normal(0, 8, len(m))
    ri = []
    for name, vals in (("cocoa_index", cocoa), ("sugar_index", sugar), ("wheat_index", wheat)):
        ri.append(pd.DataFrame({"month": months.date, "index_id": name, "value": vals, "source": "fixture"}))
    real_indices = pd.concat(ri, ignore_index=True)
    idx_weekly = {}
    for name, vals in (("cocoa_index", cocoa), ("sugar_index", sugar), ("wheat_index", wheat)):
        s = pd.Series(vals / vals[0], index=months)
        idx_weekly[name] = s.reindex(s.index.union(pd.DatetimeIndex(hist))).ffill().reindex(pd.DatetimeIndex(hist)).values

    # ---------------------------------------------------------------- suppliers
    driver = {"chocolat": "cocoa_index", "sucre": "sugar_index", "farine": "wheat_index"}
    hw = pd.DatetimeIndex(hist)
    winter = cal.loc[hist, "winter"].values
    frost = ((hw >= pd.Timestamp(FROST[0])) & (hw <= pd.Timestamp(FROST[1]))).astype(float)
    strike = ((hw >= pd.Timestamp(PORT_STRIKE[0])) & (hw <= pd.Timestamp(PORT_STRIKE[1]))).astype(float)
    prices, sw = [], []
    for k, s in enumerate(config.SUPPLIERS):
        base = MATERIAL_BASE_PRICE[s.material_id] * (1 + 0.04 * (k % 2))
        if s.material_id in driver:
            lagged = np.concatenate([np.full(8, idx_weekly[driver[s.material_id]][0]),
                                     idx_weekly[driver[s.material_id]][:-8]])
            pass_through = 0.6 if s.material_id == "chocolat" else 0.4
            p = base * (1 + pass_through * (lagged - 1))
        else:
            p = base * np.exp(np.cumsum(rng.normal(0.0005, 0.006, len(hist))))
        if s.material_id == "noisettes":
            p = p * (1 + 0.35 * np.convolve(frost, np.ones(12) / 12, mode="full")[:len(hist)])
        p = p * rng.lognormal(0, 0.01, len(hist))
        prices.append(pd.DataFrame({"week": hist, "supplier_id": s.supplier_id, "material_id": s.material_id,
                                    "price": p.round(4)}))
        far = s.nominal_lead_weeks >= 4
        delay = np.maximum(0, rng.gamma(1.5, 0.6 + 0.5 * far, len(hist)) + (1.5 + 2 * far) * winter
                           + (4.0 if far else 1.0) * strike)
        fill = np.clip(0.97 - 0.04 * winter - (0.35 if s.supplier_id == "noisettes_turquie" else 0.05) * frost
                       - 0.1 * strike * far + rng.normal(0, 0.02, len(hist)), 0.3, 1.0)
        sw.append(pd.DataFrame({"week": hist, "supplier_id": s.supplier_id, "avg_delay_days": delay.round(2),
                                "fill_rate": fill.round(3), "available_qty": (fill * s.min_order * 20).round(1)}))
    material_prices = pd.concat(prices, ignore_index=True)
    supplier_weekly = pd.concat(sw, ignore_index=True)

    # ---------------------------------------------------------------- external signals
    sig = []
    for i, (s, e, ann) in enumerate(FESTIVALS):
        sig.append({"signal_id": f"festival_cornouaille_{s.year}", "name": "festival_cornouaille",
                    "kind": "event", "start_week": s, "end_week": e, "value": 1.0, "scope": "boutiques",
                    "announced_on": ann, "source_url": "https://www.festival-cornouaille.bzh/",
                    "discovered_by": "fixture", "description": f"Festival de Cornouaille {s.year} à Quimper"})
    sig.append({"signal_id": "turkey_hazelnut_frost_2025", "name": "turkey_hazelnut_frost", "kind": "supply_shock",
                "start_week": FROST[0], "end_week": FROST[1], "value": 1.0, "scope": "noisettes",
                "announced_on": FROST[2], "source_url": "https://example.org/frost", "discovered_by": "fixture",
                "description": "Gel printanier sur les noisetiers de la mer Noire (Turquie) 2025"})
    sig.append({"signal_id": "port_strike_2025", "name": "port_strike_france", "kind": "logistics",
                "start_week": PORT_STRIKE[0], "end_week": PORT_STRIKE[1], "value": 1.0, "scope": "all",
                "announced_on": PORT_STRIKE[2], "source_url": "https://example.org/strike",
                "discovered_by": "fixture", "description": "Grève des ports français (annoncée après le holdout)"})
    external_signals = pd.DataFrame(sig)

    dims = {
        "sites": pd.DataFrame([vars(s) for s in config.SITES]),
        "channels": pd.DataFrame([{"channel_id": k, "name": v} for k, v in config.CHANNELS.items()]),
        "materials": pd.DataFrame([vars(m) for m in config.MATERIALS]).astype({"shelf_life_weeks": "uint16"}),
        "bom": pd.DataFrame([{"product_id": config.PRODUCT_ID, "material_id": k, "qty_per_kg": v}
                             for k, v in config.BOM.items()]),
        "suppliers": pd.DataFrame([vars(s) for s in config.SUPPLIERS]).astype({"nominal_lead_weeks": "uint8"}),
    }
    return {**dims, "weekly_sales": weekly_sales, "weekly_features": weekly_features,
            "real_indices": real_indices, "material_prices": material_prices,
            "supplier_weekly": supplier_weekly, "external_signals": external_signals}


def load(database: str | None = None, reset_outputs: bool = True) -> dict[str, int]:
    """(Re)create the schema in `database` (default config.DATABASE) and load the fixture tables."""
    database = database or config.DATABASE
    db.init_schema(database)
    data = build()
    for t in TABLES:
        if t in data or reset_outputs:
            db.client().command(f"TRUNCATE TABLE IF EXISTS {database}.{t}")
    counts = {}
    for name, df in data.items():
        df = df.copy()
        for c in df.columns:
            if c in ("week", "month", "start_week", "end_week", "announced_on"):
                df[c] = pd.to_datetime(df[c]).dt.date
        db.insert_df(name, df, database)
        counts[name] = len(df)
    return counts


if __name__ == "__main__":
    print(load())
