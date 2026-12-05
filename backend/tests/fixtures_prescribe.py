"""
Synthetic fixture database for the prescription / approvals / API branch.

The real simulator (feat/data) and forecasts (feat/forecast) are built in parallel; this fills a
TEST database with plausible rows that follow the schema in db.py exactly:

- dimension tables from config (sites, channels, materials, bom, suppliers)
- weekly_sales history (5 channels, Christmas peak, Easter bump, summer tourism for boutiques)
- material_prices / supplier_weekly history, material_stock history up to HISTORY_END, open_orders
- forecasts kind='live' for LIVE_DECISION (26 weeks): demand per channel, price / delay / volume per
  supplier. `noisettes_turquie` has a low fill rate (~0.45), long delays and hazelnut prices rise.
- forecasts kind='backtest' (HOLDOUT_DECISION) for demand + price, 4 methods, and `backtests` rows
- forecast_experiments, frozen_configs, one external_signal (discovered by the H agent)

Usage (refuses to run on a database whose name does not start with `bp_test`):
    cd backend && BP_DATABASE=bp_test_api uv run python tests/fixtures_prescribe.py
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from biscuitpilot import config, db  # noqa: E402

RNG_SEED = 7
CHANNEL_BASE = {"gms_ouest": 2250.0, "epiceries_fines": 900.0, "boutiques": 850.0, "ecommerce": 500.0, "export": 500.0}
EASTER = {2023: date(2023, 4, 9), 2024: date(2024, 3, 31), 2025: date(2025, 4, 20), 2026: date(2026, 4, 5),
          2027: date(2027, 3, 28)}

# supplier: (price now, price drift over the 26-week horizon, delay p50 d, delay p90 d,
#            fill p10, p50, p90, weekly capacity)
SUPPLIER_FX = {
    "minoterie_finistere": (0.52, 0.01, 1.0, 3.0, 0.92, 0.98, 1.0, 12000),
    "moulin_beauce": (0.47, 0.02, 1.5, 4.0, 0.90, 0.97, 1.0, 20000),
    "beurrerie_bretonne": (7.90, 0.04, 0.5, 2.0, 0.92, 0.98, 1.0, 5000),
    "laiterie_normande": (7.40, 0.06, 2.0, 5.0, 0.85, 0.93, 0.99, 6000),
    "sucrerie_picardie": (0.84, 0.00, 1.0, 3.0, 0.93, 0.98, 1.0, 15000),
    "sucrerie_champagne": (0.81, 0.01, 1.0, 4.0, 0.92, 0.97, 1.0, 15000),
    "chocolatier_rhone": (10.60, 0.10, 1.0, 4.0, 0.92, 0.97, 1.0, 4000),
    "chocolatier_basque": (9.90, 0.12, 2.0, 6.0, 0.88, 0.95, 1.0, 3500),
    "noisettes_piemont": (11.20, 0.18, 3.0, 7.0, 0.88, 0.95, 1.0, 1800),
    "noisettes_turquie": (8.40, 0.30, 9.0, 21.0, 0.30, 0.45, 0.60, 4000),
    "oeufs_bretagne": (3.10, 0.03, 0.5, 2.0, 0.93, 0.98, 1.0, 1500),
    "emballages_rennes": (0.045, 0.00, 2.0, 6.0, 0.92, 0.97, 1.0, 400000),
    "cartonnerie_vannes": (0.52, 0.02, 1.0, 3.0, 0.93, 0.98, 1.0, 15000),
}

STOCK_END = {"farine": 9000, "beurre": 6500, "sucre": 14000, "chocolat": 6800, "noisettes": 3200,
             "oeufs": 1100, "sachets": 250000, "cartons": 15000}

OPEN_ORDERS = [
    ("OO-2026-1101", "minoterie_finistere", "farine", 6000, date(2026, 12, 7)),
    ("OO-2026-1102", "chocolatier_basque", "chocolat", 2000, date(2026, 12, 14)),
    ("OO-2026-1103", "noisettes_turquie", "noisettes", 1000, date(2026, 12, 21)),
    ("OO-2026-1104", "emballages_rennes", "sachets", 150000, date(2026, 12, 14)),
]

NOW = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)


def seasonal(week: date, channel: str) -> float:
    """Multiplicative seasonality of weekly demand."""
    m = 1.0
    md = (week.month, week.day)
    if week.month == 11 and week.day >= 15:
        m *= 1.35
    elif week.month == 12:
        m *= 1.9 if week.day <= 7 else 2.3 if week.day <= 14 else 2.6 if week.day <= 21 else 1.3
    elif week.month == 1:
        m *= 0.75
    easter = EASTER.get(week.year)
    if easter and -14 <= (week - easter).days <= 6:
        m *= 1.35
    if channel == "boutiques" and (7, 1) <= md <= (8, 31):
        m *= 1.6
    if channel == "gms_ouest" and week.month in (2, 10) and week.day <= 14:
        m *= 1.15          # planned GMS promotions
    return m


def growth(week: date) -> float:
    return 1.0 + 0.06 * (week - config.HISTORY_START).days / 365.0


def _wk(start: date, n: int) -> list[date]:
    return config.weeks(start, n)


def build() -> None:
    if not config.DATABASE.startswith("bp_test"):
        raise SystemExit(f"refus : BP_DATABASE={config.DATABASE!r} doit commencer par 'bp_test'")
    rng = np.random.default_rng(RNG_SEED)
    db.command(f"DROP DATABASE IF EXISTS {config.DATABASE}")
    db.command(f"DROP DATABASE IF EXISTS {config.TRUTH_DATABASE}")
    db.init_schema()

    # ---------------------------------------------------------------- dimensions
    db.insert_df("sites", pd.DataFrame([s.__dict__ for s in config.SITES]))
    db.insert_df("channels", pd.DataFrame({"channel_id": list(config.CHANNELS), "name": list(config.CHANNELS.values())}))
    db.insert_df("materials", pd.DataFrame([m.__dict__ for m in config.MATERIALS]))
    db.insert_df("bom", pd.DataFrame({"product_id": config.PRODUCT_ID, "material_id": list(config.BOM),
                                      "qty_per_kg": list(config.BOM.values())}))
    db.insert_df("suppliers", pd.DataFrame([s.__dict__ for s in config.SUPPLIERS]))

    hist = config.history_weeks()
    H = config.HORIZON_WEEKS
    live = _wk(config.LIVE_DECISION, H)

    # ---------------------------------------------------------------- sales history
    rows = []
    for ch, base in CHANNEL_BASE.items():
        for w in hist:
            kg = base * seasonal(w, ch) * growth(w) * rng.normal(1, 0.06)
            promo = int(ch == "gms_ouest" and w.month in (2, 10) and w.day <= 14)
            rows.append((w, config.MAIN_SITE, ch, config.PRODUCT_ID, kg, config.PRODUCT_LIST_PRICE_EUR_PER_KG, promo,
                         kg * config.PRODUCT_LIST_PRICE_EUR_PER_KG))
    db.insert_df("weekly_sales", pd.DataFrame(rows, columns=["week", "site_id", "channel_id", "product_id", "units_kg",
                                                             "list_price", "promo", "revenue"]))

    # ---------------------------------------------------------------- supplier history
    prices, sw = [], []
    n_hist = len(hist)
    for sid, (p0, drift, d50, d90, f10, f50, f90, cap) in SUPPLIER_FX.items():
        s = config.SUPPLIERS_BY_ID[sid]
        walk = np.cumsum(rng.normal(0, 0.008, n_hist))
        walk -= walk[-1]
        for i, w in enumerate(hist):
            back = (n_hist - 1 - i) / 52.0
            prices.append((w, sid, s.material_id, p0 * (1 - 0.5 * drift * back) * np.exp(walk[i])))
            winter = 1.4 if w.month in (12, 1, 2) else 1.0
            sw.append((w, sid, max(0.0, rng.normal(d50 * winter, (d90 - d50) / 2.5)),
                       float(np.clip(rng.normal(f50, (f50 - f10) / 1.5), 0.05, 1.0)), cap * rng.normal(1, 0.05)))
    db.insert_df("material_prices", pd.DataFrame(prices, columns=["week", "supplier_id", "material_id", "price"]))
    db.insert_df("supplier_weekly", pd.DataFrame(sw, columns=["week", "supplier_id", "avg_delay_days", "fill_rate",
                                                              "available_qty"]))

    # ---------------------------------------------------------------- stock + open orders
    st = []
    for mid, end in STOCK_END.items():
        for i, w in enumerate(hist[-52:]):
            st.append((w, config.MAIN_SITE, mid, end if i == 51 else end * rng.uniform(0.8, 1.6)))
    db.insert_df("material_stock", pd.DataFrame(st, columns=["week", "site_id", "material_id", "qty"]))
    db.insert_df("open_orders", pd.DataFrame(OPEN_ORDERS, columns=["order_id", "supplier_id", "material_id", "qty",
                                                                   "expected_week"]))

    # ---------------------------------------------------------------- live forecasts
    frozen_vars = {"demand": ["christmas_season", "easter", "gms_promo", "temperature_quimper"],
                   "price": ["cocoa_index", "wheat_index"], "delay": ["winter"], "volume": ["winter"]}
    fc = []

    def add(run_id, kind, target, sid, dw, w, p10, p50, p90, method):
        fc.append((run_id, kind, target, sid, dw, w, float(p10), float(p50), float(p90), config.TIMESTRAL_FINAL_MODEL,
                   frozen_vars[target], method, NOW))

    for ch, base in CHANNEL_BASE.items():
        for i, w in enumerate(live):
            p50 = base * seasonal(w, ch) * growth(w)
            spread = 0.10 + 0.004 * i + (0.08 if ch in ("ecommerce", "export") else 0.0)
            add("fx-live-demand", "live", "demand", ch, config.LIVE_DECISION, w,
                p50 * (1 - spread), p50, p50 * (1 + 1.2 * spread), "timestral_enriched")
    for sid, (p0, drift, d50, d90, f10, f50, f90, cap) in SUPPLIER_FX.items():
        for i, w in enumerate(live):
            frac = i / (H - 1)
            bump = 1.06 if sid == "oeufs_bretagne" and abs((w - EASTER[2027]).days) <= 14 else 1.0
            p = p0 * (1 + drift * frac) * bump
            add("fx-live-price", "live", "price", sid, config.LIVE_DECISION, w,
                p * (1 - 0.02 - 0.003 * i), p, p * (1 + 0.02 + 0.005 * i), "timestral_enriched")
            winter = 1.3 if w.month in (12, 1, 2) else 1.0
            add("fx-live-delay", "live", "delay", sid, config.LIVE_DECISION, w,
                max(0, d50 * winter - (d90 - d50) * 0.6), d50 * winter, d90 * winter, "timestral_enriched")
            add("fx-live-volume", "live", "volume", sid, config.LIVE_DECISION, w, f10, f50, f90, "timestral_enriched")

    # ---------------------------------------------------------------- backtest forecasts + metrics
    hd = config.HOLDOUT_DECISION
    bt_weeks = _wk(hd, H)
    sales = db.query_df("SELECT channel_id, week, units_kg FROM {db}.weekly_sales")
    sales["week"] = pd.to_datetime(sales["week"]).dt.date
    act = sales.set_index(["channel_id", "week"])["units_kg"]
    methods = {"seasonal_naive": (0.16, 0.05), "timestral_history_only": (0.11, 0.03),
               "timestral_vibe": (0.08, 0.01), "timestral_enriched": (0.065, 0.0)}
    bt_rows = []
    for meth, (err, bias) in methods.items():
        mvars = [] if meth in ("seasonal_naive", "timestral_history_only") else frozen_vars["demand"][: (2 if meth == "timestral_vibe" else 4)]
        for ch in CHANNEL_BASE:
            for w in bt_weeks:
                a = float(act.get((ch, w), 0.0))
                p50 = a * (1 + bias) * rng.normal(1, err)
                sp = 0.12 if meth != "seasonal_naive" else 0.0
                fc.append((f"fx-bt-demand-{meth}", "backtest", "demand", ch, hd, w, p50 * (1 - sp), p50,
                           p50 * (1 + sp), config.TIMESTRAL_FINAL_MODEL, mvars, meth, NOW))
        bt_rows.append((f"fx-bt-demand-{meth}", "demand", meth, hd, err * 0.8 + abs(bias), bias,
                        0.0 if meth == "seasonal_naive" else 0.78 + 0.03 * list(methods).index(meth), mvars, NOW))
    pr = db.query_df("SELECT supplier_id, week, price FROM {db}.material_prices")
    pr["week"] = pd.to_datetime(pr["week"]).dt.date
    pact = pr.set_index(["supplier_id", "week"])["price"]
    for meth, (err, bias) in methods.items():
        mvars = ["cocoa_index"] if meth in ("timestral_vibe", "timestral_enriched") else []
        for sid in SUPPLIER_FX:
            for w in bt_weeks:
                a = float(pact.get((sid, w), 0.0))
                p50 = a * (1 + bias / 2) * rng.normal(1, err / 3)
                fc.append((f"fx-bt-price-{meth}", "backtest", "price", sid, hd, w, p50 * 0.96, p50, p50 * 1.05,
                           config.TIMESTRAL_FINAL_MODEL, mvars, meth, NOW))
        bt_rows.append((f"fx-bt-price-{meth}", "price", meth, hd, err / 3 + abs(bias) / 2, bias / 2, 0.8, mvars, NOW))
    db.insert_df("forecasts", pd.DataFrame(fc, columns=["run_id", "kind", "target", "series_id", "decision_week",
                                                        "week", "p10", "p50", "p90", "model", "config_vars",
                                                        "method", "created_at"]))
    db.insert_df("backtests", pd.DataFrame(bt_rows, columns=["run_id", "target", "method", "decision_week", "wape",
                                                             "bias", "coverage", "vars", "created_at"]))

    # ---------------------------------------------------------------- experiments + frozen configs
    exps = []
    trials = {
        "demand": [([], 0.142, "historique seul"), (["christmas_season"], 0.101, "Noël indispensable"),
                   (["christmas_season", "easter"], 0.092, "Pâques aide sur mars-avril"),
                   (["christmas_season", "easter", "gms_promo"], 0.084, "promos GMS utiles"),
                   (["christmas_season", "easter", "gms_promo", "social_mentions"], 0.088, "bruit, retiré"),
                   (["christmas_season", "easter", "gms_promo", "temperature_quimper"], 0.081, "léger gain")],
        "price": [([], 0.061, "historique seul"), (["cocoa_index"], 0.043, "cacao explique le chocolat"),
                  (["cocoa_index", "sugar_index"], 0.045, "sucre sans effet"),
                  (["cocoa_index", "wheat_index"], 0.041, "blé utile pour la farine")],
    }
    k = 0
    for target, tl in trials.items():
        for j, (vars_, wape, note) in enumerate(tl):
            for f_i, fold in enumerate(config.VALIDATION_DECISIONS):
                k += 1
                exps.append((f"fx-exp-{target}-{j}", NOW - timedelta(hours=10 - j, minutes=f_i), target, fold, vars_,
                             wape * rng.normal(1, 0.04), rng.normal(0, 0.02), 0.8, note, "vibe",
                             f"{k:032x}"))
    db.insert_df("forecast_experiments", pd.DataFrame(exps, columns=["run_id", "ts", "target", "fold", "vars", "wape",
                                                                     "bias", "coverage", "note", "agent",
                                                                     "langfuse_trace_id"]))
    db.insert_df("frozen_configs", pd.DataFrame([
        ("demand", frozen_vars["demand"], "Meilleur WAPE moyen sur les 3 folds ; social_mentions retiré (bruit).",
         "fx-exp-demand-5", "a1" * 16, NOW),
        ("price", frozen_vars["price"], "Indices cacao + blé réduisent le WAPE prix de 33 %.",
         "fx-exp-price-3", "b2" * 16, NOW),
    ], columns=["target", "vars", "rationale", "run_id", "langfuse_trace_id", "frozen_at"]))
    db.insert_df("external_signals", pd.DataFrame([{
        "signal_id": "sig-hazelnut-tr-2026", "name": "recolte_noisettes_turquie", "kind": "supply_shock",
        "start_week": date(2026, 9, 7), "end_week": date(2027, 6, 28), "value": -0.25, "scope": "noisettes_turquie",
        "announced_on": date(2026, 10, 12), "source_url": "https://example.org/fixture",
        "discovered_by": "h-agent (fixture)", "description": "Récolte de noisettes turque 2026 en baisse (fixture)",
        "created_at": NOW,
    }]))


def main() -> int:
    build()
    for t in ("forecasts", "weekly_sales", "material_stock", "open_orders", "forecast_experiments", "backtests"):
        print(f"{t:<22} {db.command('SELECT count() FROM {db}.' + t)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
