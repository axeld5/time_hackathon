"""
Fixture database for the prescription / approvals / API tests: the offline dataset of fixtures.py plus
plausible agent outputs written directly (no Timestral, no LLM):

- forecasts kind='live' for LIVE_DECISION (HORIZON months): demand, price and volume per supplier.
  `hazelnuts__TR` volume is forecast at ~45 % of its normal level and its price rises 30 %;
- forecasts kind='backtest' (HOLDOUT_DECISION) for demand + price, 4 methods, and `backtests` rows;
- forecast_experiments, frozen_configs, one external_signal discovered by the H agent.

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
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402

from biscuitpilot import config, db, refdata  # noqa: E402

RNG_SEED = 7
NOW = datetime(2026, 11, 2, 8, 0, tzinfo=timezone.utc)
SHOCK = {"hazelnuts__TR": (0.45, 0.30)}  # supplier: (volume factor, price drift over the horizon)
FROZEN = {"demand": ["weekdays", "fr_bakery_index"], "price": ["cocoa_price"], "volume": ["weekdays"]}


def _fc_row(run_id, kind, target, sid, dp, p, p10, p50, p90, method, vars_):
    return (
        run_id,
        kind,
        target,
        sid,
        dp,
        p,
        float(p10),
        float(p50),
        float(p90),
        config.TIMESTRAL_FINAL_MODEL,
        vars_,
        method,
        NOW,
    )


def build() -> None:
    if not config.DATABASE.startswith("bp_test"):
        raise SystemExit(f"refused: BP_DATABASE={config.DATABASE!r} must start with 'bp_test'")
    rng = np.random.default_rng(RNG_SEED)
    db.command(f"DROP DATABASE IF EXISTS {config.DATABASE}")
    fixtures.load()
    H = config.HORIZON
    live = config.periods(config.LIVE_DECISION, H)
    year = config.PERIODS_PER_YEAR

    sales = db.query_df("SELECT period, qty_t FROM {db}.sales")
    sales["period"] = pd.to_datetime(sales["period"]).dt.date
    s_by_p = dict(zip(sales["period"], sales["qty_t"]))
    flows = db.query_df("SELECT supplier_id, period, qty_t, unit_price FROM {db}.supply_flows")
    flows["period"] = pd.to_datetime(flows["period"]).dt.date
    fc = []

    # ---------------------------------------------------------------- live forecasts
    for i, p in enumerate(live):
        p50 = 1.02 * s_by_p[config.add_periods(p, -year)]
        sp = 0.06 + 0.005 * i
        fc.append(
            _fc_row(
                "fx-live-demand",
                "live",
                "demand",
                "all_channels",
                config.LIVE_DECISION,
                p,
                p50 * (1 - sp),
                p50,
                p50 * (1 + sp),
                "timestral_vibe",
                FROZEN["demand"],
            )
        )
    for sid, g in flows.groupby("supplier_id"):
        base = float(g["qty_t"].median())
        price0 = float(g["unit_price"].dropna().iloc[-1])
        vf, drift = SHOCK.get(sid, (1.0, 0.01))
        for i, p in enumerate(live):
            pr = price0 * (1 + drift * i / (H - 1))
            fc.append(
                _fc_row(
                    "fx-live-price",
                    "live",
                    "price",
                    sid,
                    config.LIVE_DECISION,
                    p,
                    pr * 0.95,
                    pr,
                    pr * 1.06,
                    "timestral_vibe",
                    FROZEN["price"],
                )
            )
            v = base * vf
            fc.append(
                _fc_row(
                    "fx-live-volume",
                    "live",
                    "volume",
                    sid,
                    config.LIVE_DECISION,
                    p,
                    v * 0.8,
                    v,
                    v * 1.2,
                    "timestral_vibe",
                    FROZEN["volume"],
                )
            )

    # ---------------------------------------------------------------- backtest forecasts + metrics
    hd = config.HOLDOUT_DECISION
    bt = config.periods(hd, H)
    methods = {
        "seasonal_naive": (0.10, 0.04),
        "timestral_history_only": (0.06, 0.02),
        "timestral_vibe": (0.04, 0.01),
        "timestral_enriched": (0.035, 0.0),
    }
    bt_rows = []
    for meth, (err, bias) in methods.items():
        mvars = [] if meth in ("seasonal_naive", "timestral_history_only") else FROZEN["demand"]
        sp = 0.0 if meth == "seasonal_naive" else 0.07
        for p in bt:
            p50 = s_by_p[p] * (1 + bias) * rng.normal(1, err)
            fc.append(
                _fc_row(
                    f"fx-bt-demand-{meth}",
                    "backtest",
                    "demand",
                    "all_channels",
                    hd,
                    p,
                    p50 * (1 - sp),
                    p50,
                    p50 * (1 + sp),
                    meth,
                    mvars,
                )
            )
        bt_rows.append(
            (
                f"fx-bt-demand-{meth}",
                "demand",
                meth,
                hd,
                err * 0.8 + abs(bias),
                bias,
                0.0 if meth == "seasonal_naive" else 0.8,
                mvars,
                NOW,
                err,
                0.5 + 5 * err,
            )
        )
        pvars = FROZEN["price"] if meth in ("timestral_vibe", "timestral_enriched") else []
        for sid, g in flows.groupby("supplier_id"):
            act = dict(zip(g["period"], g["unit_price"]))
            for p in bt:
                a = act.get(p)
                if a is None or not np.isfinite(a):
                    continue
                p50 = a * (1 + bias / 2) * rng.normal(1, err / 3)
                fc.append(
                    _fc_row(
                        f"fx-bt-price-{meth}", "backtest", "price", sid, hd, p, p50 * 0.96, p50, p50 * 1.05, meth, pvars
                    )
                )
        bt_rows.append(
            (
                f"fx-bt-price-{meth}",
                "price",
                meth,
                hd,
                err / 3 + abs(bias) / 2,
                bias / 2,
                0.8,
                pvars,
                NOW,
                err / 3,
                0.6 + 3 * err,
            )
        )
    db.insert_df(
        "forecasts",
        pd.DataFrame(
            fc,
            columns=[
                "run_id",
                "kind",
                "target",
                "series_id",
                "decision_period",
                "period",
                "p10",
                "p50",
                "p90",
                "model",
                "config_vars",
                "method",
                "created_at",
            ],
        ),
    )
    db.insert_df(
        "backtests",
        pd.DataFrame(
            bt_rows,
            columns=[
                "run_id",
                "target",
                "method",
                "decision_period",
                "wape",
                "bias",
                "coverage",
                "vars",
                "created_at",
                "wql",
                "mase",
            ],
        ).assign(history_start=config.HISTORY_START),
    )

    # ---------------------------------------------------------------- experiments + frozen configs
    exps = []
    trials = {
        "demand": [
            ([], 0.061, "history only"),
            (["weekdays"], 0.048, "working days drive monthly output"),
            (["weekdays", "fr_bakery_index"], 0.044, "bakery index leads biscuits"),
            (["weekdays", "fr_bakery_index", "fr_food_index"], 0.046, "food index: noise, dropped"),
        ],
        "price": [([], 0.09, "history only"), (["cocoa_price"], 0.07, "cocoa drives cocoa powder")],
    }
    k = 0
    for target, tl in trials.items():
        for j, (vars_, wape, note) in enumerate(tl):
            for f_i, fold in enumerate(config.VALIDATION_DECISIONS):
                k += 1
                exps.append(
                    (
                        f"fx-exp-{target}-{j}",
                        NOW - timedelta(hours=10 - j, minutes=f_i),
                        target,
                        fold,
                        vars_,
                        wape * rng.normal(1, 0.04),
                        rng.normal(0, 0.02),
                        0.8,
                        note,
                        "vibe",
                        f"{k:032x}",
                        wape * 0.7,
                        0.8,
                    )
                )
    db.insert_df(
        "forecast_experiments",
        pd.DataFrame(
            exps,
            columns=[
                "run_id",
                "ts",
                "target",
                "fold",
                "vars",
                "wape",
                "bias",
                "coverage",
                "note",
                "agent",
                "langfuse_trace_id",
                "wql",
                "mase",
            ],
        ).assign(history_start=config.HISTORY_START),
    )
    db.insert_df(
        "frozen_configs",
        pd.DataFrame(
            [
                (
                    "demand",
                    FROZEN["demand"],
                    "Best mean WAPE over the 3 folds; fr_food_index dropped (noise).",
                    "fx-exp-demand-2",
                    "a1" * 16,
                    NOW,
                ),
                (
                    "price",
                    FROZEN["price"],
                    "Cocoa price lowers the price WAPE by 22 %.",
                    "fx-exp-price-1",
                    "b2" * 16,
                    NOW,
                ),
            ],
            columns=["target", "vars", "rationale", "run_id", "langfuse_trace_id", "frozen_at"],
        ).assign(history_start=config.HISTORY_START),
    )
    db.insert_df(
        "external_signals",
        pd.DataFrame(
            [
                {
                    "signal_id": "sig-hazelnut-tr-2026",
                    "name": "hazelnut_harvest_turkey",
                    "kind": "supply_shock",
                    "start_period": date(2026, 9, 1),
                    "end_period": date(2027, 6, 1),
                    "value": -0.25,
                    "scope": "hazelnuts__TR",
                    "announced_on": date(2026, 10, 12),
                    "source_url": "https://example.org/fixture",
                    "discovered_by": "h-agent (fixture)",
                    "description": "Lower 2026 hazelnut harvest in Turkey (fixture)",
                    "created_at": NOW,
                }
            ]
        ),
    )


def main() -> int:
    build()
    for t in ("forecasts", "sales", "material_stock", "open_orders", "forecast_experiments", "backtests"):
        print(f"{t:<22} {db.command('SELECT count() FROM {db}.' + t)}")
    print("suppliers", len(refdata.suppliers()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
