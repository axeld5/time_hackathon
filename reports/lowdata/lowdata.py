"""Low-data ablation: Timestral with only the last N months of context (rolling, per forecast date).

Run with BP_HORIZON / BP_CHDB_PATH set; writes one CSV row per (target, set, context, decision).
MASE is scaled by each series' FULL-history seasonal-naive error, so it compares across context lengths.
"""

import sys
import time

import numpy as np
import pandas as pd

from biscuitpilot import config
from biscuitpilot.forecast import backtest, features, folds, memo, metrics, runner

MODEL = config.TIMESTRAL_MODELS[sys.argv[1]]
OUT = sys.argv[2]
SETS = {  # name -> variables, per target (skipped where a variable is not defined in this database)
    "demand": {
        "history only": [],
        "h6-209M set": ["dv_mix8", "fr_food_index"],
        "h3-209M set": ["fr_bakery_index", "fr_chocolate_index", "imp_080222_all"],
        "28M set": ["dv_clag", "dv_eu5imp", "dv_eu_prod_comp", "imp_180310_es", "prod_de_c108", "prod_mk_c10", "working_days_fr"],
        "calendar": ["working_days_fr"],
    },
    "price": {
        "history only": [],
        "h6-209M set": ["dv_own_uv_rm3", "cocoa_price_record_surge", "dv_self_uv_lag", "palm_oil_supply_constraints_2025"],
        "h3-209M set": ["dv_own_uv", "uv_080222_ge@hazelnuts", "dv_mkt_uv@hazelnuts"],
        "own market UV": ["dv_own_uv"],
        "28M set": ["dv_own_uv", "imp_151110_all", "imp_170199_all", "uv_080222_ge@hazelnuts", "uv_151110_all@palm_oil",
                    "uv_180100_all@fat_reduced_cocoa", "uv_180310_all@fat_reduced_cocoa", "uv_180620_all@fat_reduced_cocoa"],
    },
    "volume": {
        "history only": [],
        "h6-209M set": ["eu_wheat_production_decline_2024", "prod_hu_c10", "prod_cz_b08", "uv_040221_pt"],
        "h3-209M best": ["matched_sector_fr", "prod_hu_c20"],
    },
}
CONTEXTS = [12, 24, 36, None]  # months; None = everything from config.HISTORY_START (2015-01)
DECISIONS = [("validation", d) for d in config.VALIDATION_DECISIONS] + [("holdout", d) for d in config.TEST_DECISIONS]


def scored(inputs, preds, scale_history):
    m = metrics.summarize(inputs["actuals"], preds["p10"], preds["p50"], preds["p90"], history=scale_history)
    return {k: float(m[k]) for k in ("wape", "mase", "wql", "bias", "coverage")}


rows = []
t0 = time.time()
with memo.active():
    for target, sets in SETS.items():
        lag = config.target_lag(target)
        for split, d in DECISIONS:
            if split == "holdout":
                folds.assert_backtest_allowed(d, config.HORIZON, [target])
            full = features.build_inputs(target, [], d, config.HORIZON)
            scale = metrics.context_history(full)  # full-history MASE scale, the same for every context
            rows.append({"target": target, "set": "seasonal naive", "context": "any", "split": split, "decision": d,
                         **scored(full, backtest.seasonal_naive(full, target), scale)})
            cut = config.add_periods(d, -lag)
            batch, keys = [], []
            for ctx in CONTEXTS:
                start = config.HISTORY_START if ctx is None else max(config.HISTORY_START, config.add_periods(cut, -ctx))
                for name, vs in sets.items():
                    try:
                        used = [v for v in vs if features.is_available(target, v, d)]  # as `bp experiment`
                        batch.append(features.build_inputs(target, used, d, config.HORIZON, history_start=start))
                    except ValueError as e:
                        if d == DECISIONS[0][1] and ctx == CONTEXTS[0]:
                            print(f"skip {target} {name}: {str(e)[:120]}", file=sys.stderr)
                        continue
                    keys.append((ctx, name))
            for (ctx, name), inp, pred in zip(keys, batch, runner.predict_many(batch, MODEL)):
                rows.append({"target": target, "set": name, "context": "all" if ctx is None else str(ctx),
                             "split": split, "decision": d, **scored(inp, pred, scale)})
            print(f"{target} {split} {d} done ({time.time() - t0:.0f}s)", file=sys.stderr, flush=True)

pd.DataFrame(rows).assign(horizon=config.HORIZON, model=sys.argv[1]).to_csv(OUT, index=False)
print(OUT)
