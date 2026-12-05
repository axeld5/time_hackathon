# Forecast covariates: variables studied and retained

Generated 2026-12-05 12:52 UTC by `bp variables-report` from database `biscuitpilot`. Regenerated at the end of every `bp tune` and `bp backtest`.

**Evaluation.** Variables are selected by the tuner on validation folds only (2024-09, 2025-03, 2025-09). The tuner never scores on the 2026-03 window (enforced in code). The final backtest uses frozen configurations and is run once.

- **status**: `retained` = in the frozen config; `dropped` = tried, not kept; `discovered` = external signal found by the discovery agent, never tried; `not tried`.
- **best Δ**: best mean validation score among the experiments containing the variable minus the history-only baseline (negative = better). Optimistic per-variable summary (a variable that appears in the best run inherits its score); **Δ alone** is the variable as the only covariate. The rationale explains the decision.
- **metrics**: WAPE (pooled, dominated by the largest series), WQL (pooled quantile loss over P10/P50/P90), MASE (per series, scaled by its seasonal naive, averaged: every series counts equally).
- **per series**: the covariate is matched to each series (its material's sector, its origin country, its product, its own flow) instead of one series for all.
- **windows**: the tuner scores only the validation folds 2024-09, 2025-03, 2025-09; the final holdout 2026-03..2026-08 is never scored while tuning and is backtested once (run counter below).
- **context**: models read history from `config.HISTORY_START` = 2015-01; validation results obtained with another context start, if any, are listed below as previous runs.

## demand

**Backtest run counter** (each window is backtested once per context; a re-run needs `--force`):

| window | kind | runs |
|---|---|---:|
| 2026-03..2026-08 | final holdout | 1 |

### Current context: history from 2015-01

- **Retained variables**: `working_days_fr`
- **Tuning criterion**: `wape` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.003
- **Frozen on**: 2026-12-05 12:45 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-28M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 15 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.0653, WQL 0.0427, MASE 0.924
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/dbbae715cd110110132102f2fe90f040) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/7fd2549e1d743e2dda7b453677971ed1)

**Rationale (frozen)**

> KEPT: working_days_fr — wape 0.0587 vs baseline 0.0653, gain -0.0066, better on all 3 folds (0.0489/0.0527/0.0744 vs 0.0581/0.0584/0.0794); dropping it from the best index-only set (0.0626) costs +0.0039, above the 0.003 margin. DROPPED: weekdays (0.0670 alone, +0.0017 worse than baseline; with working_days_fr 0.0618 vs 0.0587 — redundant and harmful); fr_bakery_index (0.0661 alone, worse than baseline; adds nothing on top of working_days_fr: 0.0588); fr_chocolate_index (0.0639 alone, -0.0014 below margin; with working_days_fr 0.0587, zero gain); fr_food_index (0.0628 alone, -0.0025 below margin; with working_days_fr 0.0585, only -0.0002); de_biscuit_index (0.0627 alone, -0.0026 below margin; best combo working_days_fr+de_biscuit_index 0.0579 and all-indices combo 0.0578 are only -0.0008/-0.0009 vs working_days_fr alone, within the 0.003 noise margin, so the smaller set is preferred). FINAL: wape 0.0587 vs baseline 0.0653, gain -0.0066 (-10.1%); wql 0.0396 vs 0.0427 and mase 0.829 vs 0.924 agree in the same direction.

#### Variables studied (6)

Δ alone = the variable as the only covariate, on the tuning criterion `wape` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (wape) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `working_days_fr` | retained | known |  | -0.0066 | -0.0075 | -0.0036 | -0.106 | 8 | Weekdays minus French public holidays in the month |
| `de_biscuit_index` | dropped | past |  | -0.0026 | -0.0075 | -0.0036 | -0.106 | 5 | Eurostat production index, Germany, rusks and biscuits (C1072) |
| `fr_bakery_index` | dropped | past |  | +0.0008 | -0.0075 | -0.0036 | -0.105 | 3 | Eurostat production index, France, bakery and farinaceous products (C107) |
| `fr_chocolate_index` | dropped | past |  | -0.0014 | -0.0075 | -0.0036 | -0.105 | 4 | Eurostat production index, France, cocoa, chocolate and confectionery (C1082) |
| `fr_food_index` | dropped | past |  | -0.0025 | -0.0075 | -0.0036 | -0.106 | 5 | Eurostat production index, France, food products (C10) |
| `weekdays` | dropped | known |  | +0.0017 | -0.0035 | -0.0016 | -0.050 | 2 | Number of weekdays (Mon-Fri) in the month |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-08, final holdout). 1 backtest run(s) in this context, 1 distinct frozen config(s); latest run 2026-12-05 12:51 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/67b36d6cbcbe0648937991aeda7f6879).

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.028 | 0.028 | 0.430 | -0.028 | 0.00 | - |
| timestral_history_only | 0.054 | 0.031 | 0.839 | -0.025 | 0.83 | - |
| timestral_vibe | 0.065 | 0.034 | 1.001 | -0.016 | 1.00 | working_days_fr |
| timestral_enriched | 0.065 | 0.034 | 1.001 | -0.016 | 1.00 | working_days_fr |


## price

**Backtest run counter** (each window is backtested once per context; a re-run needs `--force`):

| window | kind | runs |
|---|---|---:|
| 2026-03..2026-08 | final holdout | 1 |

### Current context: history from 2015-01

- **Retained variables**: (none: history only)
- **Tuning criterion**: `wape` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.003
- **Frozen on**: 2026-12-05 12:48 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-28M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 35 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.2104, WQL 0.1414, MASE 0.975
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/15493f3f51706f429068f850e3753fe2) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/f3593e87f482e6057997d491246da696)

**Rationale (frozen)**

> KEPT: none - no covariate set lowered mean validation wape by the required >=0.003 vs the best set without it. Best candidate was cocoa_price,hs6_total_imports at wape 0.2080 (delta -0.0024 vs baseline 0.2104), within noise; ablation showed hs6 adds only -0.0013 over cocoa_price alone (0.2093) and cocoa_price alone is only -0.0011 vs baseline, so both fail the keep-margin and the smaller set is preferred. DROPPED: cocoa_price (best single, -0.0011, below margin); hs6_total_imports (+0.0023 alone, and only -0.0013 when added to cocoa_price); sugar_price (+0.0029 alone), wheat_price (+0.0024), palm_oil_price (+0.0014) all hurt wape alone; fr_oils_fats_index (+0.0028), fr_dairy_index (+0.0051), fr_grain_mill_index (+0.0036) all hurt; matched_sector_fr (+0.0022), matched_sector_origin (+0.0027) hurt alone and in combination; all multi-var combinations (all-commodities 0.2108, per-flow triple 0.2140, all-10 0.2125) were at or above baseline. Note: wql and mase moved favorably with cocoa-containing sets (e.g. cocoa+hs6: wql 0.1395, mase 0.956) but the tuning criterion is wape only. FINAL: vars='' history-only, wape 0.2104, gain vs baseline 0.0000.

#### Variables studied (10)

Δ alone = the variable as the only covariate, on the tuning criterion `wape` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (wape) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `cocoa_price` | dropped | past |  | -0.0011 | -0.0024 | -0.0019 | -0.030 | 16 | Global cocoa price, USD/t (FRED PCOCOUSDM) |
| `hs6_total_imports` | dropped | past | yes | +0.0023 | -0.0024 | -0.0019 | -0.030 | 14 | Per flow: total French imports of the flow's product (HS6 code) from all origin countries, tonnes (market size and substitution between origins; Comext) |
| `matched_sector_fr` | dropped | past | yes | +0.0022 | -0.0022 | -0.0017 | -0.018 | 8 | Per flow: Eurostat production index in France of the flow's own material sector (NACE code from the materials master data, e.g. dairy for milk powder, grain milling for flour) - French demand-side activity for that material |
| `wheat_price` | dropped | past |  | +0.0024 | -0.0020 | -0.0016 | -0.024 | 7 | Global wheat price, USD/t (FRED PWHEAMTUSDM) |
| `palm_oil_price` | dropped | past |  | +0.0014 | -0.0017 | -0.0013 | -0.030 | 7 | Global palm oil price, USD/t (FRED PPOILUSDM) |
| `fr_oils_fats_index` | dropped | past |  | +0.0028 | -0.0012 | -0.0016 | -0.019 | 5 | Eurostat production index, France, vegetable and animal oils and fats (C104) |
| `matched_sector_origin` | dropped | past | yes | +0.0027 | -0.0012 | -0.0009 | -0.019 | 8 | Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country (supply-side activity where the goods come from); missing (masked) when Eurostat does not cover that country |
| `sugar_price` | dropped | past |  | +0.0029 | +0.0001 | -0.0006 | -0.014 | 6 | Global sugar price, USD/lb (FRED PSUGAISAUSDM) |
| `fr_dairy_index` | dropped | past |  | +0.0051 | +0.0021 | +0.0006 | -0.010 | 3 | Eurostat production index, France, dairy products (C105) |
| `fr_grain_mill_index` | dropped | past |  | +0.0036 | +0.0021 | +0.0006 | -0.010 | 3 | Eurostat production index, France, grain mill and starch products (C106) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-08, final holdout). 1 backtest run(s) in this context, 1 distinct frozen config(s); latest run 2026-12-05 12:51 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/67b36d6cbcbe0648937991aeda7f6879).

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.324 | 0.324 | 1.259 | -0.101 | 0.00 | - |
| timestral_history_only | 0.218 | 0.142 | 0.943 | -0.049 | 0.79 | - |
| timestral_vibe | 0.218 | 0.142 | 0.943 | -0.049 | 0.79 | - |
| timestral_enriched | 0.218 | 0.142 | 0.943 | -0.049 | 0.79 | - |


## volume

**Backtest run counter** (each window is backtested once per context; a re-run needs `--force`):

| window | kind | runs |
|---|---|---:|
| 2026-03..2026-08 | final holdout | 1 |

### Current context: history from 2015-01

- **Retained variables**: (none: history only)
- **Tuning criterion**: `mase` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.01
- **Frozen on**: 2026-12-05 12:51 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-28M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 30 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.2773, WQL 0.1801, MASE 1.061
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/20294cfb6346f2b63181dee739ae5ad2) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/8a19c227311995251c397f247fb8618e)

**Rationale (frozen)**

> kept: none - no covariate lowered mean validation mase by the required 0.01 vs the history-only baseline (best covariate set weekdays,working_days_fr,hs6_total_imports,own_unit_price,matched_sector_fr reached mase 1.058 vs baseline 1.061, only -0.003, within noise and the smaller set is preferred within 0.01). dropped: weekdays (+0.001 alone, in best set contributes <0.01), working_days_fr (+0.002 alone), hs6_total_imports (0.000 alone), own_unit_price (+0.004 alone), matched_sector_fr (+0.005 alone), matched_sector_origin (+0.006 alone, worst single), fr_oils_fats_index (+0.005), fr_dairy_index (+0.014, worst), fr_grain_mill_index (+0.003); all pairs/triples tested were >= baseline or within 0.01 of it. final mase 1.061 = baseline, gain 0.000; wape 0.2773 and wql 0.1801 unchanged. History-only is the frozen choice for volume.

#### Variables studied (9)

Δ alone = the variable as the only covariate, on the tuning criterion `mase` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (mase) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `hs6_total_imports` | dropped | past | yes | +0.000 | -0.0049 | -0.0048 | -0.003 | 15 | Per flow: total French imports of the flow's product (HS6 code) from all origin countries, tonnes (market size and substitution between origins; Comext) |
| `matched_sector_fr` | dropped | past | yes | +0.005 | -0.0051 | -0.0048 | -0.003 | 13 | Per flow: Eurostat production index in France of the flow's own material sector (NACE code from the materials master data, e.g. dairy for milk powder, grain milling for flour) - French demand-side activity for that material |
| `own_unit_price` | dropped | past | yes | +0.004 | -0.0057 | -0.0048 | -0.003 | 14 | Per flow: the flow's own import unit value, EUR/kg (price signal for the volume of that same flow; Comext) |
| `weekdays` | dropped | known |  | +0.001 | -0.0049 | -0.0048 | -0.003 | 10 | Number of weekdays (Mon-Fri) in the month |
| `working_days_fr` | dropped | known |  | +0.002 | -0.0057 | -0.0048 | -0.003 | 9 | Weekdays minus French public holidays in the month |
| `fr_grain_mill_index` | dropped | past |  | +0.003 | -0.0035 | -0.0041 | -0.002 | 4 | Eurostat production index, France, grain mill and starch products (C106) |
| `matched_sector_origin` | dropped | past | yes | +0.006 | -0.0037 | -0.0038 | -0.001 | 8 | Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country (supply-side activity where the goods come from); missing (masked) when Eurostat does not cover that country |
| `fr_dairy_index` | dropped | past |  | +0.014 | -0.0019 | -0.0036 | +0.001 | 3 | Eurostat production index, France, dairy products (C105) |
| `fr_oils_fats_index` | dropped | past |  | +0.005 | -0.0019 | -0.0036 | +0.001 | 3 | Eurostat production index, France, vegetable and animal oils and fats (C104) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-08, final holdout). 1 backtest run(s) in this context, 1 distinct frozen config(s); latest run 2026-12-05 12:52 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/67b36d6cbcbe0648937991aeda7f6879).

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.409 | 0.409 | 1.283 | +0.112 | 0.01 | - |
| timestral_history_only | 0.271 | 0.177 | 0.932 | -0.010 | 0.76 | - |
| timestral_vibe | 0.271 | 0.177 | 0.932 | -0.010 | 0.76 | - |
| timestral_enriched | 0.271 | 0.177 | 0.932 | -0.010 | 0.76 | - |
