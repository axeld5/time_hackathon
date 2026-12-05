# Forecast covariates: variables studied and retained

Generated 2026-12-05 12:36 UTC by `bp variables-report` from database `biscuitpilot`. Regenerated at the end of every `bp tune` and `bp backtest`.

- **status**: `retained` = in the frozen config; `dropped` = tried, not kept; `discovered` = external signal found by the discovery agent, never tried; `not tried`.
- **best Δ**: best mean validation score among the experiments containing the variable minus the history-only baseline (negative = better). Optimistic per-variable summary (a variable that appears in the best run inherits its score); **Δ alone** is the variable as the only covariate. The rationale explains the decision.
- **metrics**: WAPE (pooled, dominated by the largest series), WQL (pooled quantile loss over P10/P50/P90), MASE (per series, scaled by its seasonal naive, averaged: every series counts equally).
- **per series**: the covariate is matched to each series (its material's sector, its origin country, its product, its own flow) instead of one series for all.

## demand

- **Retained variables**: `de_biscuit_index`
- **Tuning criterion**: `wape` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.003
- **Frozen on**: 2026-12-05 11:59 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-28M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 19 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.0793, WQL 0.0473, MASE 1.012
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/7313c2347b172de3f717f7b9fbbbd6ed) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/0a5afcb0979ab6943c468f3447e05a8c)

**Rationale (frozen)**

> KEPT: de_biscuit_index (German biscuit production index) — mean WAPE 0.0714 vs baseline 0.0793, gain 0.0079; it is the only variable whose removal from the best sets is meaningful (best set without it, fr_chocolate_index+fr_food_index+working_days_fr, is 0.0732, so it contributes ~0.004+). DROPPED: fr_chocolate_index (best with de_biscuit_index 0.0699, but adding it to de_biscuit_index+working_days_fr only lowers 0.0701->0.0689, gain 0.0012 < 0.003 noise margin; dropped in favor of the smaller set), working_days_fr (alone 0.0764, with de_biscuit_index 0.0701, marginal gain over de_biscuit_index alone 0.0013 < 0.003), weekdays (alone 0.0780, always worse than working_days_fr and adding it to the best set worsens WAPE to 0.0726), fr_food_index (alone 0.0777, never adds >=0.003 on top of de_biscuit_index), fr_bakery_index (alone 0.0807, worse than baseline). Final mean WAPE 0.0714 vs baseline 0.0793 = 0.0079 improvement; smaller sets preferred since the best 3-var set (0.0689) is within 0.003 of 0.0714.

### Variables studied (6)

Δ alone = the variable as the only covariate, on the tuning criterion `wape` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (wape) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `de_biscuit_index` | retained | past |  | -0.0079 | -0.0104 | -0.0044 | -0.143 | 10 | Eurostat production index, Germany, rusks and biscuits (C1072) |
| `fr_chocolate_index` | dropped | past |  | -0.0038 | -0.0104 | -0.0044 | -0.143 | 9 | Eurostat production index, France, cocoa, chocolate and confectionery (C1082) |
| `working_days_fr` | dropped | known |  | -0.0029 | -0.0104 | -0.0044 | -0.143 | 9 | Weekdays minus French public holidays in the month |
| `fr_food_index` | dropped | past |  | -0.0016 | -0.0103 | -0.0044 | -0.142 | 6 | Eurostat production index, France, food products (C10) |
| `weekdays` | dropped | known |  | -0.0013 | -0.0075 | -0.0031 | -0.103 | 4 | Number of weekdays (Mon-Fri) in the month |
| `fr_bakery_index` | dropped | past |  | +0.0014 | +0.0014 | +0.0010 | +0.019 | 1 | Eurostat production index, France, bakery and farinaceous products (C107) |

### Backtests (never seen while tuning)

**Decision 2024-03** (window 2024-03..2024-08, extra window before the validation folds). Used by 1 backtest run(s), 1 distinct frozen config(s); latest run 2026-12-05 12:36 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/e67ae1e0a945da41dcd2c529ca185a66).

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.103 | 0.103 | 2.565 | +0.028 | 0.00 | - |
| timestral_history_only | 0.052 | 0.030 | 1.306 | -0.027 | 1.00 | - |
| timestral_vibe | 0.052 | 0.030 | 1.297 | -0.026 | 1.00 | de_biscuit_index |
| timestral_enriched | 0.052 | 0.030 | 1.297 | -0.026 | 1.00 | de_biscuit_index |

**Decision 2026-03** (window 2026-03..2026-08, frozen holdout). Used by 1 backtest run(s), 1 distinct frozen config(s); latest run 2026-12-05 11:59 UTC.

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.028 | 0.028 | 0.453 | -0.028 | 0.00 | - |
| timestral_history_only | 0.073 | 0.043 | 1.191 | -0.047 | 0.83 | - |
| timestral_vibe | 0.057 | 0.034 | 0.922 | -0.029 | 0.83 | de_biscuit_index |
| timestral_enriched | 0.057 | 0.034 | 0.922 | -0.029 | 0.83 | de_biscuit_index |


## price

- **Retained variables**: `cocoa_price`, `wheat_price`, `palm_oil_price`
- **Tuning criterion**: `wape` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.003
- **Frozen on**: 2026-12-05 12:15 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-28M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 20 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.2146, WQL 0.1449, MASE 0.910
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/e2504e1f1b055a5c36524f1125ceb1d1) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/3ae6c5600bf475705e297fbda2e5eadf)

**Rationale (frozen)**

> KEPT: cocoa_price + wheat_price + palm_oil_price as a set, mean WAPE 0.2105 vs history-only baseline 0.2146 (gain 0.0041, above the 0.003 margin), and better than baseline on every validation fold (0.2227/0.2008/0.2079 vs 0.2254/0.2085/0.2099), so the gain is consistent, not one-fold noise. Individually each gave only -0.0018/-0.0007/-0.0009, but jointly they reach -0.0041; dropping any one of them yields 0.2114-0.2125, so all three earn their place. DROPPED: sugar_price (alone +0.0013 worse; adding it to the trio gives 0.2115, worse than 0.2105); fr_oils_fats_index (alone +0.0015, and adding it to the trio gives 0.2124); fr_grain_mill_index (alone +0.0015); fr_dairy_index (alone +0.0079, the worst single variable; all three French indices together give 0.2250, +0.0104 vs baseline). The French production indices systematically hurt, so none are kept. Final: mean WAPE 0.2105 vs baseline 0.2146, delta -0.0041.

### Variables studied (10)

Δ alone = the variable as the only covariate, on the tuning criterion `wape` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (wape) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `cocoa_price` | retained | past |  | -0.0018 | -0.0041 | +0.0004 | -0.002 | 9 | Global cocoa price, USD/t (FRED PCOCOUSDM) |
| `palm_oil_price` | retained | past |  | -0.0009 | -0.0041 | +0.0004 | -0.002 | 9 | Global palm oil price, USD/t (FRED PPOILUSDM) |
| `wheat_price` | retained | past |  | -0.0007 | -0.0041 | +0.0004 | -0.002 | 9 | Global wheat price, USD/t (FRED PWHEAMTUSDM) |
| `sugar_price` | dropped | past |  | +0.0013 | -0.0031 | +0.0001 | +0.003 | 6 | Global sugar price, USD/lb (FRED PSUGAISAUSDM) |
| `fr_grain_mill_index` | dropped | past |  | +0.0015 | -0.0023 | -0.0001 | -0.001 | 3 | Eurostat production index, France, grain mill and starch products (C106) |
| `fr_oils_fats_index` | dropped | past |  | +0.0015 | -0.0023 | +0.0001 | -0.001 | 4 | Eurostat production index, France, vegetable and animal oils and fats (C104) |
| `fr_dairy_index` | dropped | past |  | +0.0079 | +0.0079 | +0.0043 | +0.046 | 2 | Eurostat production index, France, dairy products (C105) |
| `hs6_total_imports` | not tried | past | yes |  |  |  |  | 0 | Per flow: total French imports of the flow's product (HS6 code) from all origin countries, tonnes (market size and substitution between origins; Comext) |
| `matched_sector_fr` | not tried | past | yes |  |  |  |  | 0 | Per flow: Eurostat production index in France of the flow's own material sector (NACE code from the materials master data, e.g. dairy for milk powder, grain milling for flour) - French demand-side activity for that material |
| `matched_sector_origin` | not tried | past | yes |  |  |  |  | 0 | Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country (supply-side activity where the goods come from); missing (masked) when Eurostat does not cover that country |

### Backtests (never seen while tuning)

**Decision 2024-03** (window 2024-03..2024-08, extra window before the validation folds). Used by 1 backtest run(s), 1 distinct frozen config(s); latest run 2026-12-05 12:36 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/e67ae1e0a945da41dcd2c529ca185a66).

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.295 | 0.295 | 2.525 | +0.122 | 0.00 | - |
| timestral_history_only | 0.219 | 0.152 | 1.663 | +0.063 | 0.77 | - |
| timestral_vibe | 0.220 | 0.155 | 1.718 | +0.042 | 0.84 | cocoa_price, wheat_price, palm_oil_price |
| timestral_enriched | 0.220 | 0.155 | 1.718 | +0.042 | 0.84 | cocoa_price, wheat_price, palm_oil_price |

**Decision 2026-03** (window 2026-03..2026-08, frozen holdout). Used by 2 backtest run(s), 2 distinct frozen config(s); latest run 2026-12-05 12:17 UTC.

*This window has been scored by 2 backtest runs covering 2 distinct frozen config(s): once a config is chosen after seeing earlier scores of this window, its result is no longer a fully blind test.*

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.324 | 0.324 | 1.142 | -0.101 | 0.00 | - |
| timestral_history_only | 0.226 | 0.147 | 0.854 | -0.056 | 0.79 | - |
| timestral_vibe | 0.224 | 0.144 | 0.847 | -0.063 | 0.78 | cocoa_price, wheat_price, palm_oil_price |
| timestral_enriched | 0.224 | 0.144 | 0.847 | -0.063 | 0.78 | cocoa_price, wheat_price, palm_oil_price |


## volume

- **Retained variables**: `matched_sector_fr`
- **Tuning criterion**: `mase` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.01
- **Frozen on**: 2026-12-05 12:35 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-28M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 35 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.2820, WQL 0.1833, MASE 0.973
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/627139746894bc7dbbbf8ccb3e165d09) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/e286ce2314d65a83a5ebd9f9cff7db76)

**Rationale (frozen)**

> KEPT: matched_sector_fr (per-flow Eurostat production index of the flow's own material sector in France) - mean_mase 0.963 vs history-only baseline 0.973, gain -0.010, the only variable clearing the 0.01 meaningful margin; per-fold mase 0.930/0.884/1.074 vs baseline 0.957/0.884/1.079 (better on two folds, tie on one, none worse, so not noise); it also improves the context metrics (wape 0.280 vs 0.282, wql 0.1831 vs 0.1833). DROPPED: own_unit_price (alone mase 0.968, -0.005; marginal gain in combos only -0.004 vs the single, below the 0.01 margin, and alone it worsens wql +0.0051; pair matched_sector_fr+own_unit_price 0.959 and trio 0.958 are within 0.01 of the single so the smaller set is preferred); hs6_total_imports (alone 0.970, -0.003; marginal gain in combos <=0.003, below margin); matched_sector_origin (alone 0.981, +0.008 harmful; adding it to the pair gives 0.967 and to the trio 0.961, always worse); fr_grain_mill_index (alone 0.969, -0.004; trio+grain 0.957 but marginal -0.001 vs trio, and the generic index adds nothing beyond the matched per-flow index); fr_oils_fats_index (0.971, -0.002, below margin); fr_dairy_index (0.979, +0.006, harmful); weekdays (0.979, +0.006) and working_days_fr (0.974, +0.001) and all calendar combos (pair+weekdays 0.964, pair+working_days 0.962, trio+working_days 0.961 - all worse than the kept single set). FINAL: vars=[matched_sector_fr], mean_mase 0.963 vs baseline 0.973 = -0.010 (wape 0.280 vs 0.282, wql 0.1831 vs 0.1833, all metrics agree).

### Variables studied (9)

Δ alone = the variable as the only covariate, on the tuning criterion `mase` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (mase) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `matched_sector_fr` | retained | past | yes | -0.010 | -0.0094 | -0.0026 | -0.016 | 12 | Per flow: Eurostat production index in France of the flow's own material sector (NACE code from the materials master data, e.g. dairy for milk powder, grain milling for flour) - French demand-side activity for that material |
| `fr_grain_mill_index` | dropped | past |  | -0.004 | -0.0089 | -0.0025 | -0.016 | 11 | Eurostat production index, France, grain mill and starch products (C106) |
| `hs6_total_imports` | dropped | past | yes | -0.003 | -0.0094 | -0.0026 | -0.016 | 7 | Per flow: total French imports of the flow's product (HS6 code) from all origin countries, tonnes (market size and substitution between origins; Comext) |
| `own_unit_price` | dropped | past | yes | -0.005 | -0.0094 | -0.0026 | -0.016 | 9 | Per flow: the flow's own import unit value, EUR/kg (price signal for the volume of that same flow; Comext) |
| `matched_sector_origin` | dropped | past | yes | +0.008 | -0.0083 | +0.0014 | -0.012 | 3 | Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country (supply-side activity where the goods come from); missing (masked) when Eurostat does not cover that country |
| `working_days_fr` | dropped | known |  | +0.001 | -0.0070 | -0.0019 | -0.012 | 7 | Weekdays minus French public holidays in the month |
| `fr_oils_fats_index` | dropped | past |  | -0.002 | -0.0015 | -0.0015 | -0.010 | 8 | Eurostat production index, France, vegetable and animal oils and fats (C104) |
| `weekdays` | dropped | known |  | +0.006 | -0.0043 | +0.0004 | -0.009 | 4 | Number of weekdays (Mon-Fri) in the month |
| `fr_dairy_index` | dropped | past |  | +0.006 | +0.0062 | +0.0079 | +0.002 | 4 | Eurostat production index, France, dairy products (C105) |

### Backtests (never seen while tuning)

**Decision 2024-03** (window 2024-03..2024-08, extra window before the validation folds). Used by 1 backtest run(s), 1 distinct frozen config(s); latest run 2026-12-05 12:36 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/e67ae1e0a945da41dcd2c529ca185a66).

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.364 | 0.364 | 1.556 | -0.085 | 0.02 | - |
| timestral_history_only | 0.285 | 0.211 | 1.315 | -0.107 | 0.80 | - |
| timestral_vibe | 0.287 | 0.211 | 1.309 | -0.108 | 0.80 | matched_sector_fr |
| timestral_enriched | 0.287 | 0.211 | 1.309 | -0.108 | 0.80 | matched_sector_fr |

**Decision 2026-03** (window 2026-03..2026-08, frozen holdout). Used by 3 backtest run(s), 2 distinct frozen config(s); latest run 2026-12-05 12:35 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/8ad77a4f734e5415d06d06f5a97da67c).

*This window has been scored by 3 backtest runs covering 2 distinct frozen config(s): once a config is chosen after seeing earlier scores of this window, its result is no longer a fully blind test.*

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.409 | 0.409 | 1.150 | +0.112 | 0.01 | - |
| timestral_history_only | 0.256 | 0.178 | 0.897 | -0.002 | 0.83 | - |
| timestral_vibe | 0.258 | 0.172 | 0.902 | -0.005 | 0.84 | matched_sector_fr |
| timestral_enriched | 0.258 | 0.172 | 0.902 | -0.005 | 0.84 | matched_sector_fr |
