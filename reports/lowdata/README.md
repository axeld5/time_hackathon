# Low-data ablation (2026-12-08)

How much history does Timestral-209M need, and do covariates make up for missing history?

**Setup**
- Each forecast sees only the last N months before its cut (N = 12, 24, 36), or the full history since 2015-01.
- Variable sets are the frozen and best sets of the tuning runs. They were tuned with the full history and are **not re-tuned** here.
- A variable is dropped at the folds where it is not yet published, as `bp experiment` does.
- MASE is scaled by each series' full-history seasonal-naive error, so it is comparable across contexts.
- Validation: 3 folds at 6 months, 6 at 3 months. Holdout: 1 or 2 windows, so it is noisy.

**Files**
- `lowdata_h6.csv`, `lowdata_h3.csv`: one row per (target, set, context, decision).
- `lowdata.py` produced them. It was run with `BP_HORIZON` and `BP_CHDB_PATH` pointing at the protocol database copy.
- `lowdata_table.py` prints the tables.

## Validation, 3-month horizon (lower is better; demand and price WAPE, volume MASE)

| target | context | history only | best fixed set | calendar only | seasonal naive |
|---|---|---|---|---|---|
| demand | 12 m | 0.0766 | 0.0725 | **0.0647** | **0.0530** |
| demand | full | 0.0641 | 0.0538 | 0.0644 | 0.0530 |
| price | 12 m | 0.2104 | 0.2024 | | 0.2761 |
| price | full | 0.1941 | 0.1857 | | 0.2761 |
| volume | 12 m | 1.0928 | 1.0697 | | 1.2816 |
| volume | full | 1.0420 | 1.0223 | | 1.2816 |

The 6-month horizon gives the same picture: 12 months of context vs full is demand +15 %, price +3 %, volume +6 %.

## Findings
1. **Losing history hurts demand most** (+15–20 % WAPE with 12 months), then volume (+5–6 %), then price (+3–8 %).
   - On the 1–2 holdout windows, 24–36 months sometimes beats the full history, but that is within noise.
2. **The tuned covariates do not make up for missing history.** Their gain at 12 months is about the same size as with the full history.
   - Timestral learns covariate effects in context, and 12 points are too few to learn them.
   - **Exception:** the known-in-advance calendar (`working_days_fr`) cuts demand validation error by 16–20 % at 12 months, while it does nothing with the full history. That gain does not show on the holdout (one or two windows).
3. **Seasonal naive wins demand at low data:** 0.053 vs 0.077 with 12 months.
   - For price and volume, Timestral beats seasonal naive by far even with 12 months (price 0.21 vs 0.28, volume 1.09 vs 1.28).
4. **Not done:** re-tuning the variables at a short context, which would need a rolling-context protocol. The calendar result suggests a re-tune would choose different variables.
