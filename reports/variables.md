# Forecast covariates: variables studied and retained

Generated 2026-12-07 21:56 UTC by `bp variables-report` from database `biscuitpilot`. Regenerated at the end of every `bp tune` and `bp backtest`.

**Evaluation.** Variables are selected by the tuner on validation folds only (2024-09, 2025-03, 2025-09). The tuner never scores on the 2026-03 window (enforced in code). Since the hackathon ended (2026-12-05) that window is the evaluation set of the tuning loop: every freeze is scored on it by `bp eval` (the agent never sees it; reports/leaderboard.md compares the runs), and backtests of frozen configurations may be re-run.

- **status**: `retained` = in the frozen config; `dropped` = tried, not kept; `discovered` = external signal found by the discovery agent, never tried; `not tried`.
- **best Δ**: best mean validation score among the experiments containing the variable minus the history-only baseline (negative = better). Optimistic per-variable summary (a variable that appears in the best run inherits its score); **Δ alone** is the variable as the only covariate. The rationale explains the decision.
- **metrics**: WAPE (pooled, dominated by the largest series), WQL (pooled quantile loss over P10/P50/P90), MASE (per series, scaled by its seasonal naive, averaged: every series counts equally).
- **per series**: the covariate is matched to each series (its material's sector, its origin country, its product, its own flow) instead of one series for all.
- **windows**: the tuner scores only the validation folds 2024-09, 2025-03, 2025-09; the final holdout 2026-03..2026-08 is never scored while tuning; it is scored after each freeze by `bp eval` (reports/leaderboard.md).
- **context**: models read history from `config.HISTORY_START` = 2015-01; validation results obtained with another context start, if any, are listed below as previous runs.

## demand

**Backtest runs per window** (every run is kept; the one-run rule ended with the hackathon):

| window | kind | runs |
|---|---|---:|
| 2026-03..2026-08 | final holdout | 3 |

**Validation folds, by context start** (mean over the folds; MASE is scaled by each series' in-context seasonal-naive error, so it is not strictly comparable across context lengths):

| context from | criterion | retained | baseline WAPE | baseline WQL | baseline MASE | frozen WAPE | frozen WQL | frozen MASE |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 2015-01 (current) | wape | working_days_fr, de_biscuit_index | 0.0653 | 0.0427 | 0.924 | 0.0579 | 0.0391 | 0.818 |
| 2023-01 (previous) | wape | de_biscuit_index |  |  |  |  |  |  |

### Current context: history from 2015-01

- **Retained variables**: `working_days_fr`, `de_biscuit_index`
- **Tuning criterion**: `wape` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.003
- **Frozen on**: 2026-12-05 13:21 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-28M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 70 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.0653, WQL 0.0427, MASE 0.924
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/d20b9d83f059840f1f55798f492f5bc7) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/c4489717209eda617cc3a63d0eb0fe7d)

**Rationale (frozen)**

> KEPT: working_days_fr (French working days per month, known in advance) and de_biscuit_index (German rusks-and-biscuits production index, past) — together mean_wape 0.0579 vs 0.0653 history-only baseline (delta -0.0074), improving every fold (0.0486/0.0521/0.0730 vs 0.0581/0.0584/0.0794); adding weekdays on top worsens to 0.0610, so the pair is the minimal set. DROPPED: weekdays (redundant with working_days_fr, hurts when added: 0.0610); fr_bakery_index (alone 0.0661 worse than baseline; in combos adds nothing: dropping it from the 5-var set improved to 0.0599); fr_food_index (combo 0.0608-0.0630, no gain over core); fr_chocolate_index+imp_180310_es (0.0630, fold 2025-03 worse than baseline); prod_es_c107 (best use 0.0607 with calendar; gain over core only 0.0011 < 0.003 threshold); prod_es_c1072+prod_it_c1072 (0.0612); prod_it_c1072 added to core (0.0601, gain 0.0021 < 0.003); imp_283630_pl+imp_170199_all (0.0668 worse); imp_151190_be+imp_110100_pt (0.0657 worse); fred_exuseu screening score ~0.03, negligible. Final wape 0.0579 vs baseline 0.0653, gain -0.0074 (-11.3%); mean_wql 0.0391 vs 0.0427 and mean_mase 0.818 vs 0.924 also improve, so all metrics agree.

#### Variables studied (30)

Δ alone = the variable as the only covariate, on the tuning criterion `wape` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (wape) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `de_biscuit_index` | retained | past |  | -0.0026 | -0.0088 | -0.0040 | -0.124 | 25 | Eurostat production index, Germany, rusks and biscuits (C1072) |
| `working_days_fr` | retained | known |  | -0.0066 | -0.0088 | -0.0042 | -0.124 | 51 | Weekdays minus French public holidays in the month |
| `prod_de_c108` | dropped | past |  |  | -0.0088 | -0.0042 | -0.124 | 10 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of other food products (C108); 2021 = 100 |
| `prod_es_c1071` | dropped | past |  | -0.0010 | -0.0088 | -0.0040 | -0.124 | 9 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of bread; manufacture of fresh pastry goods and cakes (C1071); 2021 = 100 |
| `prod_es_c107` | dropped | past |  | -0.0020 | -0.0086 | -0.0042 | -0.122 | 9 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `prod_it_c10` | dropped | past |  |  | -0.0086 | -0.0040 | -0.122 | 3 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of food products (C10); 2021 = 100 |
| `imp_170199_be` | dropped | past |  |  | -0.0084 | -0.0040 | -0.119 | 4 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) |
| `imp_170199_ae` | dropped | past |  |  | -0.0076 | -0.0035 | -0.107 | 1 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from United Arab Emirates, t (Comext) |
| `imp_283630_us` | dropped | past |  |  | -0.0076 | -0.0035 | -0.107 | 1 | French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from United States (incl. Navassa Island (part of 'UM') from 1995 -> 2000), t (Comext) |
| `fr_bakery_index` | dropped | past |  | +0.0008 | -0.0075 | -0.0036 | -0.105 | 11 | Eurostat production index, France, bakery and farinaceous products (C107) |
| `fr_chocolate_index` | dropped | past |  | -0.0014 | -0.0075 | -0.0036 | -0.105 | 5 | Eurostat production index, France, cocoa, chocolate and confectionery (C1082) |
| `fr_food_index` | dropped | past |  | -0.0025 | -0.0075 | -0.0036 | -0.106 | 8 | Eurostat production index, France, food products (C10) |
| `fred_psoybusdm` | dropped | past |  |  | -0.0071 | -0.0035 | -0.100 | 1 | Global soybean price, USD/t (FRED PSOYBUSDM) |
| `imp_110710_gb` | dropped | past |  |  | -0.0071 | -0.0034 | -0.101 | 1 | French imports of Malt (excl. roasted) (HS6 110710) from United Kingdom, t (Comext) |
| `prod_fr_c1071` | dropped | past |  |  | -0.0070 | -0.0035 | -0.099 | 1 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of bread; manufacture of fresh pastry goods and cakes (C1071); 2021 = 100 |
| `uv_250100_mg` | dropped | past |  |  | -0.0069 | -0.0031 | -0.098 | 1 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Madagascar, EUR/kg (Comext) |
| `prod_es_c106` | dropped | past |  |  | -0.0068 | -0.0033 | -0.097 | 1 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of grain mill products, starches and starch products (C106); 2021 = 100 |
| `imp_080222_tr` | dropped | past |  |  | -0.0067 | -0.0029 | -0.095 | 1 | French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Türkiye, t (Comext) |
| `imp_291241_it` | dropped | past |  |  | -0.0066 | -0.0029 | -0.093 | 1 | French imports of Vanillin "4-hydroxy-3-methoxybenzaldehyde" (HS6 291241) from Italy (incl. San Marino 'SM' -> 1993), t (Comext) |
| `prod_pl_c10` | dropped | past |  |  | -0.0066 | -0.0031 | -0.093 | 1 | Eurostat production index, Poland, Manufacture of food products (C10); 2021 = 100 |
| `fred_psugaisausdm` | dropped | past |  |  | -0.0061 | -0.0028 | -0.086 | 1 | Global sugar price, USD/lb (FRED PSUGAISAUSDM) |
| `fred_pcocousdm` | dropped | past |  |  | -0.0059 | -0.0028 | -0.084 | 1 | Global cocoa price, USD/t (FRED PCOCOUSDM) |
| `weekdays` | dropped | known |  | +0.0017 | -0.0054 | -0.0027 | -0.077 | 17 | Number of weekdays (Mon-Fri) in the month |
| `prod_it_c1072` | dropped | past |  |  | -0.0052 | -0.0027 | -0.073 | 2 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 |
| `prod_es_c1072` | dropped | past |  |  | -0.0045 | -0.0024 | -0.064 | 2 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 |
| `imp_180310_es` | dropped | past |  |  | -0.0023 | -0.0001 | -0.032 | 1 | French imports of Cocoa paste (excl. defatted) (HS6 180310) from Spain (incl. Canary Islands 'XB' from 1997), t (Comext) |
| `imp_110100_pt` | dropped | past |  |  | +0.0004 | +0.0005 | +0.005 | 1 | French imports of Wheat or meslin flour (HS6 110100) from Portugal, t (Comext) |
| `imp_151190_be` | dropped | past |  |  | +0.0004 | +0.0005 | +0.005 | 1 | French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) |
| `imp_170199_all` | dropped | past |  |  | +0.0015 | +0.0009 | +0.020 | 1 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, t (Comext) |
| `imp_283630_pl` | dropped | past |  |  | +0.0015 | +0.0009 | +0.020 | 1 | French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Poland, t (Comext) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-08, final holdout). 3 backtest run(s) in this context, 2 distinct frozen config(s); latest run 2026-12-05 14:43 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b08ff669e64eac8874bb30ee6b88ede5).

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.028 | 0.028 | 0.430 | -0.028 | 0.00 | - |
| timestral_history_only | 0.054 | 0.031 | 0.839 | -0.025 | 0.83 | - |
| timestral_vibe | 0.063 | 0.033 | 0.981 | -0.016 | 1.00 | working_days_fr, de_biscuit_index |
| timestral_enriched | 0.063 | 0.033 | 0.981 | -0.016 | 1.00 | working_days_fr, de_biscuit_index |


#### Frozen configs of this context (validation folds; the latest is the current one)

| config | frozen | criterion | variables | experiments | web-agent calls | WAPE | WQL | MASE | Vibe trace |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| history only | - | - | - | - | - | 0.0653 | 0.0427 | 0.924 | |
| previous | 2026-12-05 12:45 | wape | working_days_fr | 15 | 0 | 0.0587 | 0.0396 | 0.829 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/7fd2549e1d743e2dda7b453677971ed1) |
| current | 2026-12-05 13:21 | wape | working_days_fr,de_biscuit_index | 25 | 0 | 0.0579 | 0.0391 | 0.818 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/5a126ea1d9c909e7f4dbb300d6c4c064) |

Current vs previous config on the validation folds: WAPE -0.0008, WQL -0.0005, MASE -0.011 (negative = the current config is better).

#### Candidate catalogue and pre-screening

Catalogue: 747 series (imp 277, prod 247, uv 207, fred 13, ext 3; prod = production indices, imp = imports in tonnes, uv = import unit values, fred = commodity prices / FX, ext = fetched by the web agent).
Screening (`bp screen-vars`, 2026-12-07 21:31 UTC): 745 candidates x 1 scope(s), YoY rank correlation at usable lags, data before 2024-09 only (earliest validation fold); top 15 kept per scope. With this many comparisons the top of the list holds chance correlations: only validation decides.

| rank | candidate (scope all) | score | r | lag | n | status |
|---:|---|---:|---:|---:|---:|---|
| 1 | `imp_283630_pl` | 0.409 | +0.409 | 3 | 101 | dropped |
| 2 | `imp_170199_all` | 0.399 | +0.399 | 5 | 99 | dropped |
| 3 | `uv_250100_mg` | 0.387 | +0.387 | 7 | 93 | dropped |
| 4 | `imp_291241_it` | 0.360 | +0.360 | 8 | 96 | dropped |
| 5 | `imp_080222_tr` | 0.355 | -0.355 | 6 | 98 | dropped |
| 6 | `imp_170211_ie` | 0.355 | -0.355 | 7 | 97 | not tried |
| 7 | `prod_es_c107` | 0.354 | +0.354 | 3 | 101 | dropped |
| 8 | `imp_151190_be` | 0.352 | +0.352 | 8 | 96 | dropped |
| 9 | `imp_180310_es` | 0.352 | -0.352 | 4 | 100 | dropped |
| 10 | `imp_170199_be` | 0.349 | +0.349 | 5 | 99 | dropped |
| 11 | `imp_110710_gb` | 0.340 | +0.340 | 3 | 101 | dropped |
| 12 | `imp_283630_us` | 0.336 | +0.336 | 8 | 96 | dropped |
| 13 | `uv_230230_be` | 0.333 | +0.333 | 5 | 99 | not tried |
| 14 | `prod_mk_c10` | 0.330 | -0.330 | 7 | 97 | not tried |
| 15 | `imp_110100_pt` | 0.330 | -0.330 | 6 | 98 | dropped |

Catalogue series tested by the tuner: 24 (0 retained).

#### Web agent (H) calls by the tuner (latest tuning run)

0 call(s).

**Series fetched by the web agent** (any session; status for this target):

| name | dataset | source | months | lag | status |
|---|---|---|---|---:|---|
| `ext_producer_price_index_by_commodity_proces` | Producer Price Index by Commodity: Processed Foods and Feeds (U.S. Bureau of Labor Statistic) | https://fred.stlouisfed.org/series/WPU0252 | 2015-01..2026-10 | 1 | not tried |
| `ext_gistemp_v4_global_mean_surface_temperatu` | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-O (NASA Goddard Institute for Spa) | https://data.giss.nasa.gov/gistemp/ | 2015-01..2026-10 | 1 (default) | not tried |
| `ext_fao_food_price_index_nominal_indices_fro` | FAO Food Price Index (Nominal indices from 1990 onwards, mon (Food and Agriculture Organizat) | https://www.fao.org/worldfoodsituation/foodpricesindex | 2015-01..2026-11 | 1 | not tried |

## price

**Backtest runs per window** (every run is kept; the one-run rule ended with the hackathon):

| window | kind | runs |
|---|---|---:|
| 2026-03..2026-08 | final holdout | 3 |

**Validation folds, by context start** (mean over the folds; MASE is scaled by each series' in-context seasonal-naive error, so it is not strictly comparable across context lengths):

| context from | criterion | retained | baseline WAPE | baseline WQL | baseline MASE | frozen WAPE | frozen WQL | frozen MASE |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 2015-01 (current) | wape | cocoa_price, hs6_total_imports, uv_151110_all@palm_oil, uv_180500_all@fat_reduced_cocoa, uv_040210_all@milk_powder | 0.2104 | 0.1414 | 0.975 | 0.2063 | 0.1395 | 0.942 |
| 2023-01 (previous) | wape | cocoa_price, wheat_price, palm_oil_price |  |  |  |  |  |  |

### Current context: history from 2015-01

- **Retained variables**: `cocoa_price`, `hs6_total_imports`, `uv_151110_all@palm_oil`, `uv_180500_all@fat_reduced_cocoa`, `uv_040210_all@milk_powder`
- **Tuning criterion**: `wape` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.003
- **Frozen on**: 2026-12-05 13:21 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-28M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 205 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.2104, WQL 0.1414, MASE 0.975
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/836cdb45a5063a43541748c3a4c1178e) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/1bfa4362cf77c0bd5bb11cd733e7ab2e)

**Rationale (frozen)**

> KEPT (final wape 0.2063, delta -0.0041 vs history-only baseline 0.2104; per-fold wape 0.2201/0.2023/0.1966 vs baseline 0.2205/0.2127/0.1979, i.e. better on every fold): cocoa_price (global cocoa price, USD/t; dropping it worsens wape to 0.2089, +0.0026); hs6_total_imports (per-flow total French imports of the flow's HS6, market size; dropping it worsens to 0.2086, +0.0023); uv_151110_all@palm_oil (all-origin unit value of crude palm oil for palm_oil flows; alone -0.0012 vs baseline, dropping it from the set worsens to 0.2067); uv_180500_all@fat_reduced_cocoa (all-origin cocoa-powder unit value for cocoa flows); uv_040210_all@milk_powder (all-origin milk-powder unit value for milk flows) - the three per-material all-origin unit values together give -0.0028 alone and anchor the largest flows to their own market price level. DROPPED: fred_exuseu (USD/EUR, +0.0015 alone, +0.0027 added to a near-best set - currency effect not needed on top of commodity UVs); fred_pngaseuusdm (gas, +0.0022 with FX); fred_pfoodindexm (global food index, +0.0015); fred_pbarlusdm (barley, -0.0003, noise); fred_proilusdm (rapeseed oil, +0.0019); uv_170199_all@sugar (adding it to the final set: 0.2062 vs 0.2063, within noise, smaller set preferred); sugar_price (+0.0029), wheat_price (+0.0024), palm_oil_price (+0.0014) alone; fr_oils_fats_index/fr_dairy_index/fr_grain_mill_index and matched_sector_fr/matched_sector_origin all hurt alone and in combos. wql and mase agree with wape here (final set: wql 0.1395 vs 0.1414, mase 0.942 vs 0.975). FINAL: vars='cocoa_price,hs6_total_imports,uv_151110_all@palm_oil,uv_180500_all@fat_reduced_cocoa,uv_040210_all@milk_powder', mean_wape 0.2063 vs baseline 0.2104, gain -0.0041.

#### Variables studied (66)

Δ alone = the variable as the only covariate, on the tuning criterion `wape` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (wape) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `cocoa_price` | retained | past |  | -0.0011 | -0.0100 | -0.0069 | -0.067 | 137 | Global cocoa price, USD/t (FRED PCOCOUSDM) |
| `uv_040210_all@milk_powder` | retained | past | yes |  | -0.0100 | -0.0074 | -0.069 | 106 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) [only for the milk_powder series] |
| `uv_151110_all@palm_oil` | retained | past | yes | -0.0012 | -0.0100 | -0.0074 | -0.069 | 126 | Unit value of French imports of Crude palm oil (HS6 151110) from all origin countries, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_180500_all@fat_reduced_cocoa` | retained | past | yes | -0.0023 | -0.0100 | -0.0074 | -0.069 | 118 | Unit value of French imports of Cocoa powder, not containing added sugar or other sweetening matter (HS6 180500) from all origin countries, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `hs6_total_imports` | retained | past | yes | +0.0023 | -0.0099 | -0.0074 | -0.069 | 129 | Per flow: total French imports of the flow's product (HS6 code) from all origin countries, tonnes (market size and substitution between origins; Comext) |
| `imp_151110_all` | dropped | past |  | -0.0004 | -0.0100 | -0.0074 | -0.069 | 70 | French imports of Crude palm oil (HS6 151110) from all origin countries, t (Comext) |
| `imp_151321_all` | dropped | past |  | +0.0002 | -0.0100 | -0.0074 | -0.069 | 22 | French imports of Crude palm kernel and babassu oil (HS6 151321) from all origin countries, t (Comext) |
| `imp_170199_all` | dropped | past |  | +0.0013 | -0.0100 | -0.0074 | -0.069 | 22 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, t (Comext) |
| `imp_180100_all` | dropped | past |  | +0.0046 | -0.0100 | -0.0074 | -0.069 | 66 | French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from all origin countries, t (Comext) |
| `uv_040510_all@milk_powder` | dropped | past | yes |  | -0.0100 | -0.0074 | -0.069 | 33 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from all origin countries, EUR/kg (Comext) [only for the milk_powder series] |
| `uv_080222_all@hazelnuts` | dropped | past | yes |  | -0.0100 | -0.0074 | -0.069 | 58 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from all origin countries, EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_151110_all@palm_kernel_oil` | dropped | past | yes |  | -0.0100 | -0.0074 | -0.069 | 62 | Unit value of French imports of Crude palm oil (HS6 151110) from all origin countries, EUR/kg (Comext) [only for the palm_kernel_oil series] |
| `uv_180100_all@fat_reduced_cocoa` | dropped | past | yes |  | -0.0100 | -0.0074 | -0.069 | 49 | Unit value of French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from all origin countries, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_180310_all@fat_reduced_cocoa` | dropped | past | yes |  | -0.0100 | -0.0074 | -0.069 | 66 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from all origin countries, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_180620_all@fat_reduced_cocoa` | dropped | past | yes |  | -0.0100 | -0.0074 | -0.069 | 59 | Unit value of French imports of Chocolate and other food preparations containing cocoa, in blocks,... (HS6 180620) from all origin countries, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `imp_040210_all` | dropped | past |  | +0.0009 | -0.0098 | -0.0067 | -0.066 | 5 | French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, t (Comext) |
| `imp_080222_all` | dropped | past |  |  | -0.0098 | -0.0067 | -0.066 | 2 | French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from all origin countries, t (Comext) |
| `cocoa_price_record_surge` | dropped | known |  |  | -0.0074 | -0.0051 | -0.053 | 6 | Cocoa prices surged to a record $10.75/kg in January 2025, the largest increase in over six decades, driven by poor weather in West Africa and Cacao swollen shoot virus, raising costs for European fat-reduced cocoa powder producers. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2025-02-06, source: h-agent) |
| `eu_wheat_production_decline_2024` | dropped | known |  |  | -0.0074 | -0.0051 | -0.052 | 5 | Copa-Cogeca forecast a 4.7% drop in EU cereals production for 2024, with wheat down 6.3%, due to adverse weather affecting the harvest. (external signal, 1 occurrence(s), scope=wheat_flour, announced from 2024-07-13, source: h-agent) |
| `france_honey_production_plummet_2024` | dropped | known |  |  | -0.0074 | -0.0051 | -0.052 | 4 | France's 2024 honey production fell 20–80% depending on region; the spring harvest fell by as much as 80% in some parts due to cold temperatures and relentless rain that prevented foraging. (external signal, 1 occurrence(s), scope=honey, announced from 2024-09-09, source: h-agent) |
| `palm_oil_supply_constraints_2025` | dropped | known |  |  | -0.0074 | -0.0051 | -0.054 | 6 | MARC Ratings forecast crude palm oil prices to rise to RM4,600/tonne in 2025 due to supply-side challenges including weather disruptions in Malaysia and reduced exports from Indonesia, affecting palm oil and palm kernel oil costs for European manufacturers. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2024-12-20, source: h-agent) |
| `turkey_april_frost_hazelnut_crop_damage` | dropped | known |  |  | -0.0074 | -0.0051 | -0.053 | 6 | Severe frost in April 2025 devastated Turkey's hazelnut crops across 36 provinces, driving wholesale prices up 34% and disrupting global confectionery supply chains. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2025-08-10, source: h-agent) |
| `fred_psoybusdm` | dropped | past |  |  | -0.0069 | -0.0050 | -0.056 | 1 | Global soybean price, USD/t (FRED PSOYBUSDM) |
| `uv_040510_all@skimmed_milk_powder` | dropped | past | yes |  | -0.0069 | -0.0044 | -0.052 | 1 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from all origin countries, EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_040900_all@honey` | dropped | past | yes |  | -0.0066 | -0.0041 | -0.051 | 2 | Unit value of French imports of Natural honey (HS6 040900) from all origin countries, EUR/kg (Comext) [only for the honey series] |
| `uv_110811_all@wheat_starch` | dropped | past | yes |  | -0.0066 | -0.0041 | -0.051 | 2 | Unit value of French imports of Wheat starch (HS6 110811) from all origin countries, EUR/kg (Comext) [only for the wheat_starch series] |
| `uv_151321_all@palm_kernel_oil` | dropped | past | yes |  | -0.0066 | -0.0043 | -0.051 | 1 | Unit value of French imports of Crude palm kernel and babassu oil (HS6 151321) from all origin countries, EUR/kg (Comext) [only for the palm_kernel_oil series] |
| `uv_170199_all@sugar` | dropped | past | yes |  | -0.0066 | -0.0041 | -0.053 | 8 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, EUR/kg (Comext) [only for the sugar series] |
| `uv_151110_my@palm_oil` | dropped | past | yes |  | -0.0065 | -0.0040 | -0.050 | 1 | Unit value of French imports of Crude palm oil (HS6 151110) from Malaysia, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_151190_all@palm_oil` | dropped | past | yes |  | -0.0065 | -0.0040 | -0.050 | 2 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from all origin countries, EUR/kg (Comext) [only for the palm_oil series] |
| `fred_poilbreusdm` | dropped | past |  |  | -0.0061 | -0.0046 | -0.050 | 1 | Brent crude oil price, USD/barrel (FRED POILBREUSDM) |
| `fred_psunousdm` | dropped | past |  |  | -0.0060 | -0.0049 | -0.057 | 1 | Global sunflower oil price, USD/t (FRED PSUNOUSDM) |
| `uv_151190_all@palm_kernel_oil` | dropped | past | yes |  | -0.0055 | -0.0035 | -0.045 | 1 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from all origin countries, EUR/kg (Comext) [only for the palm_kernel_oil series] |
| `uv_040510_all` | dropped | past |  | +0.0028 | -0.0054 | -0.0030 | -0.054 | 17 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from all origin countries, EUR/kg (Comext) |
| `uv_040210_all@skimmed_milk_powder` | dropped | past | yes |  | -0.0050 | -0.0033 | -0.040 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_170199_mu@sugar` | dropped | past | yes |  | -0.0050 | -0.0032 | -0.042 | 1 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Mauritius, EUR/kg (Comext) [only for the sugar series] |
| `ext_gistemp_v4_global_mean_surface_temperatu` | dropped | past |  |  | -0.0043 | -0.0020 | -0.034 | 1 | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-Ocean Temperature Index) (NASA Goddard Institute for Space Studies (GISS)); Degrees Celsius (°C) — deviations fro...; monthly; fetched by the web agent from data.giss.nasa.gov |
| `ext_producer_price_index_by_commodity_proces@cane_sugar` | dropped | past | yes |  | -0.0040 | -0.0018 | -0.034 | 1 | Producer Price Index by Commodity: Processed Foods and Feeds: Raw Cane Sugar and Sugar... (U.S. Bureau of Labor Statistics (via FRED, Fede...); Index 1982=100, Not Seasonally Adjusted; monthly; fetched by the web agent from fred.stlouisfed.org [only for the cane_sugar series] |
| `ext_producer_price_index_by_commodity_proces@sugar` | dropped | past | yes |  | -0.0040 | -0.0018 | -0.034 | 1 | Producer Price Index by Commodity: Processed Foods and Feeds: Raw Cane Sugar and Sugar... (U.S. Bureau of Labor Statistics (via FRED, Fede...); Index 1982=100, Not Seasonally Adjusted; monthly; fetched by the web agent from fred.stlouisfed.org [only for the sugar series] |
| `uv_110811_all@wheat_flour` | dropped | past | yes |  | -0.0034 | -0.0017 | -0.026 | 3 | Unit value of French imports of Wheat starch (HS6 110811) from all origin countries, EUR/kg (Comext) [only for the wheat_flour series] |
| `fred_ppoilusdm` | dropped | past |  |  | -0.0032 | -0.0016 | -0.042 | 1 | Global palm oil price, USD/t (FRED PPOILUSDM) |
| `fred_exuseu` | dropped | past |  | +0.0015 | -0.0027 | -0.0011 | -0.024 | 3 | Exchange rate, US dollars per euro (FRED EXUSEU) |
| `ext_producer_price_index_by_commodity_proces` | dropped | past |  |  | -0.0025 | -0.0007 | -0.031 | 1 | Producer Price Index by Commodity: Processed Foods and Feeds: Raw Cane Sugar and Sugar... (U.S. Bureau of Labor Statistics (via FRED, Fede...); Index 1982=100, Not Seasonally Adjusted; monthly; fetched by the web agent from fred.stlouisfed.org |
| `imp_151110_all@palm_oil` | dropped | past | yes |  | -0.0025 | -0.0003 | -0.013 | 3 | French imports of Crude palm oil (HS6 151110) from all origin countries, t (Comext) [only for the palm_oil series] |
| `imp_180100_all@fat_reduced_cocoa` | dropped | past | yes |  | -0.0025 | -0.0003 | -0.013 | 3 | French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from all origin countries, t (Comext) [only for the fat_reduced_cocoa series] |
| `imp_040210_all@milk_powder` | dropped | past | yes |  | -0.0023 | -0.0001 | -0.012 | 2 | French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, t (Comext) [only for the milk_powder series] |
| `matched_sector_fr` | dropped | past | yes | +0.0022 | -0.0022 | -0.0017 | -0.018 | 8 | Per flow: Eurostat production index in France of the flow's own material sector (NACE code from the materials master data, e.g. dairy for milk powder, grain milling for flour) - French demand-side activity for that material |
| `wheat_price` | dropped | past |  | +0.0024 | -0.0020 | -0.0016 | -0.024 | 7 | Global wheat price, USD/t (FRED PWHEAMTUSDM) |
| `palm_oil_price` | dropped | past |  | +0.0014 | -0.0017 | -0.0013 | -0.030 | 7 | Global palm oil price, USD/t (FRED PPOILUSDM) |
| `fr_oils_fats_index` | dropped | past |  | +0.0028 | -0.0012 | -0.0016 | -0.019 | 5 | Eurostat production index, France, vegetable and animal oils and fats (C104) |
| `matched_sector_origin` | dropped | past | yes | +0.0027 | -0.0012 | -0.0009 | -0.019 | 8 | Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country (supply-side activity where the goods come from); missing (masked) when Eurostat does not cover that country |
| `fred_pbarlusdm` | dropped | past |  | -0.0003 | -0.0003 | -0.0002 | +0.003 | 1 | Global barley price, USD/t (FRED PBARLUSDM) |
| `sugar_price` | dropped | past |  | +0.0029 | +0.0001 | -0.0006 | -0.014 | 6 | Global sugar price, USD/lb (FRED PSUGAISAUSDM) |
| `uv_151190_all` | dropped | past |  | +0.0013 | +0.0013 | +0.0012 | +0.004 | 1 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from all origin countries, EUR/kg (Comext) |
| `uv_170199_all` | dropped | past |  | +0.0013 | +0.0013 | +0.0005 | +0.007 | 1 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, EUR/kg (Comext) |
| `fred_pfoodindexm` | dropped | past |  | +0.0015 | +0.0015 | +0.0005 | +0.001 | 1 | Global food price index (FRED PFOODINDEXM) |
| `fred_proilusdm` | dropped | past |  | +0.0019 | +0.0019 | +0.0011 | -0.005 | 1 | Global rapeseed oil price, USD/t (FRED PROILUSDM) |
| `fr_dairy_index` | dropped | past |  | +0.0051 | +0.0021 | +0.0006 | -0.010 | 3 | Eurostat production index, France, dairy products (C105) |
| `fr_grain_mill_index` | dropped | past |  | +0.0036 | +0.0021 | +0.0006 | -0.010 | 3 | Eurostat production index, France, grain mill and starch products (C106) |
| `fred_pngaseuusdm` | dropped | past |  |  | +0.0022 | +0.0005 | -0.009 | 1 | Natural gas price, Europe, USD/MMBtu (FRED PNGASEUUSDM) |
| `cocoa_price_shock_2024_25` | discovered | known |  |  |  |  |  | 0 | Cocoa futures surged to record levels above US$10,000–12,000/tonne in 2024–25 due to poor West African harvests, crop diseases (black pod, swollen shoot) and El Niño; manufacturers (Hershey, Mondelez, Barry Callebaut) cut cocoa content and reformulated products, with prices remaining historically elevated through 2026. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2026-06-01, source: h-agent) |
| `georgian_hazelnut_crop_damage` | discovered | known |  |  |  |  |  | 0 | Heavy August rainfall and brown marmorated stink bug damage cut Georgia's 2026 hazelnut crop by ~18–20% (below 40,000 t vs 49,300 t in 2025); kernel exports forecast at 10,000–12,000 t vs 18,500 t last season, tightening premium Georgian-origin supply for EU confectionery buyers. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2026-10-29, source: h-agent) |
| `indonesia_palm_oil_b50_biodiesel_2027_supply_tightness` | discovered | known |  |  |  |  |  | 0 | Indonesia's B50 biodiesel mandate (from July 2026) is absorbing domestic palm oil supply, while El Niño-related yield losses are projected to cut 2027 production by 4–5 million tonnes (8.7% drop), tightening global palm oil availability from 2027. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-10-06, source: h-agent) |
| `palm_oil_el_nino_2027` | discovered | known |  |  |  |  |  | 0 | El Niño-driven prolonged dry weather is projected to cut Indonesia and Malaysia palm oil production by ~3% in 2027; Indonesia's mandatory B50 biodiesel mandate (effective July 2026) further tightens available supply for food-grade palm oil imports into the EU. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-09-28, source: h-agent) |
| `ukrainian_honey_shortage` | discovered | known |  |  |  |  |  | 0 | Ukraine faces a honey shortage due to spring frosts, war-related apiary losses, and the harsh winter of 2025–26, with exports expected to drop 10–20% in 2026 and procurement prices nearly doubling from 65–70 to 130 UAH/kg. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-18, source: h-agent) |
| `ukrainian_honey_supply_disruption` | discovered | known |  |  |  |  |  | 0 | Harsh winter wiped out ~50% of bee colonies and ongoing hostilities disrupted acacia honey harvests; rising fuel costs and Middle East shipping disruptions (Strait of Hormuz) pushed Ukrainian honey export prices from €1.90/kg to nearly €3.20/kg, with exports down 10–20% in 2026. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-15, source: h-agent) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-08, final holdout). 3 backtest run(s) in this context, 2 distinct frozen config(s); latest run 2026-12-05 14:43 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b08ff669e64eac8874bb30ee6b88ede5).

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.324 | 0.324 | 1.259 | -0.101 | 0.00 | - |
| timestral_history_only | 0.218 | 0.142 | 0.943 | -0.049 | 0.79 | - |
| timestral_vibe | 0.216 | 0.140 | 0.941 | -0.058 | 0.80 | cocoa_price, hs6_total_imports, uv_151110_all@palm_oil, uv_180500_all@fat_reduced_cocoa, uv_040210_all@milk_powder |
| timestral_enriched | 0.216 | 0.142 | 0.953 | -0.087 | 0.82 | cocoa_price, hs6_total_imports, uv_151110_all@palm_oil, uv_180500_all@fat_reduced_cocoa, uv_040210_all@milk_powder, cocoa_price_record_surge, eu_wheat_production_decline_2024, france_honey_production_plummet_2024, palm_oil_supply_constraints_2025, turkey_april_frost_hazelnut_crop_damage |


#### Frozen configs of this context (validation folds; the latest is the current one)

| config | frozen | criterion | variables | experiments | web-agent calls | WAPE | WQL | MASE | Vibe trace |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| history only | - | - | - | - | - | 0.2104 | 0.1414 | 0.975 | |
| previous | 2026-12-05 12:48 | wape | (history only) | 35 | 0 | 0.2104 | 0.1414 | 0.975 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/f3593e87f482e6057997d491246da696) |
| current | 2026-12-05 13:22 | wape | cocoa_price,hs6_total_imports,uv_151110_all@palm_oil,uv_180500_all@fat_reduced_cocoa,uv_040210_all@milk_powder | 19 | 0 | 0.2063 | 0.1395 | 0.942 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/6a668a99a8805f8f89921598102ac902) |

Current vs previous config on the validation folds: WAPE -0.0041, WQL -0.0019, MASE -0.033 (negative = the current config is better).

#### Candidate catalogue and pre-screening

Catalogue: 747 series (imp 277, prod 247, uv 207, fred 13, ext 3; prod = production indices, imp = imports in tonnes, uv = import unit values, fred = commodity prices / FX, ext = fetched by the web agent).
Screening (`bp screen-vars`, 2026-12-07 21:31 UTC): 746 candidates x 19 scope(s), YoY rank correlation at usable lags, data before 2024-09 only (earliest validation fold); top 15 kept per scope. With this many comparisons the top of the list holds chance correlations: only validation decides.

| rank | candidate (scope all) | score | r | lag | n | status |
|---:|---|---:|---:|---:|---:|---|
| 1 | `fred_pbarlusdm` | 0.329 | +0.263 | 8 | 94 | dropped |
| 2 | `fred_proilusdm` | 0.322 | +0.258 | 8 | 94 | dropped |
| 3 | `fred_pfoodindexm` | 0.320 | +0.257 | 8 | 94 | dropped |
| 4 | `uv_040210_all` | 0.319 | +0.286 | 3 | 99 | not tried |
| 5 | `uv_151110_all` | 0.317 | +0.270 | 5 | 97 | not tried |
| 6 | `uv_110811_nl` | 0.309 | +0.220 | 6 | 96 | not tried |
| 7 | `uv_151110_be` | 0.309 | +0.278 | 5 | 94 | not tried |
| 8 | `uv_151190_all` | 0.307 | +0.272 | 3 | 99 | dropped |
| 9 | `fred_pngaseuusdm` | 0.305 | +0.183 | 6 | 96 | dropped |
| 10 | `uv_110811_all` | 0.303 | +0.223 | 3 | 99 | not tried |
| 11 | `uv_151190_es` | 0.303 | +0.275 | 5 | 97 | not tried |
| 12 | `uv_040510_ie` | 0.302 | +0.209 | 4 | 98 | not tried |
| 13 | `uv_151190_se` | 0.301 | +0.262 | 3 | 66 | not tried |
| 14 | `uv_040210_de` | 0.301 | +0.268 | 4 | 98 | not tried |
| 15 | `uv_040510_nl` | 0.299 | +0.208 | 3 | 99 | not tried |

Top 3 per material (full top list in `screening.csv`; status of the scoped name `<candidate>@<material>`):

| material | top candidates (score, lag, status) |
|---|---|
| cane_sugar | `uv_170199_mu` 0.59 L3 not tried; `ext_producer_price_index_by_commodity_proces` 0.57 L3 dropped; `prod_lt_c104` 0.54 L8 not tried |
| fat_reduced_cocoa | `uv_180500_all` 0.38 L4 retained; `uv_180310_all` 0.37 L6 dropped; `uv_180620_ci` 0.37 L3 not tried |
| hazelnuts | `uv_080222_all` 0.51 L3 dropped; `uv_080222_ge` 0.48 L4 not tried; `prod_tr_b08` 0.47 L5 not tried |
| honey | `fred_proilusdm` 0.48 L8 not tried; `uv_151110_all` 0.47 L7 not tried; `fred_pngaseuusdm` 0.47 L4 not tried |
| lactose | `fred_exuseu` 0.46 L3 not tried; `uv_040210_de` 0.44 L3 not tried; `uv_040210_all` 0.41 L3 not tried |
| malted_barley_flour | `uv_151190_nl` 0.44 L8 not tried; `imp_110710_gb` 0.43 L7 not tried; `uv_151110_be` 0.43 L8 not tried |
| milk_powder | `fred_pbarlusdm` 0.47 L7 not tried; `uv_040210_all` 0.47 L3 retained; `uv_040210_de` 0.45 L3 not tried |
| palm_kernel_oil | `uv_151110_all` 0.65 L3 dropped; `fred_psoybusdm` 0.63 L4 not tried; `fred_pfoodindexm` 0.62 L4 not tried |
| palm_oil | `uv_151110_all` 0.55 L3 retained; `uv_151190_all` 0.54 L3 dropped; `fred_proilusdm` 0.52 L5 not tried |
| raising_agents | `uv_110811_it` 0.48 L4 not tried; `uv_110811_all` 0.48 L7 not tried; `uv_110100_de` 0.47 L4 not tried |
| salt | `uv_110811_nl` 0.36 L8 not tried; `uv_110811_all` 0.35 L8 not tried; `uv_110811_it` 0.35 L6 not tried |
| skimmed_milk_powder | `fred_pbarlusdm` 0.58 L6 not tried; `uv_040210_all` 0.54 L3 dropped; `fred_proilusdm` 0.49 L6 not tried |
| soy_lecithin | `uv_040210_pt` 0.35 L3 not tried; `fred_exuseu` 0.32 L4 not tried; `prod_lv_c11` 0.32 L4 not tried |
| sugar | `uv_170199_mu` 0.59 L3 dropped; `ext_producer_price_index_by_commodity_proces` 0.57 L3 dropped; `prod_lt_c104` 0.54 L8 not tried |
| vanillin | `uv_040900_ua` 0.43 L5 not tried; `uv_151190_se` 0.40 L5 not tried; `imp_291241_de` 0.37 L5 not tried |
| wheat_bran | `prod_tr_c1051` 0.34 L8 not tried; `imp_040210_ie` 0.33 L6 not tried; `imp_040900_ar` 0.32 L6 not tried |
| wheat_flour | `uv_110811_be` 0.56 L4 not tried; `uv_110811_all` 0.56 L4 dropped; `uv_110811_it` 0.54 L3 not tried |
| wheat_starch | `uv_110811_nl` 0.81 L5 not tried; `fred_pngaseuusdm` 0.78 L5 not tried; `uv_040510_all` 0.74 L3 not tried |

Catalogue series tested by the tuner: 45 (3 retained).

#### Web agent (H) calls by the tuner (latest tuning run)

0 call(s).

**Series fetched by the web agent** (any session; status for this target):

| name | dataset | source | months | lag | status |
|---|---|---|---|---:|---|
| `ext_producer_price_index_by_commodity_proces` | Producer Price Index by Commodity: Processed Foods and Feeds (U.S. Bureau of Labor Statistic) | https://fred.stlouisfed.org/series/WPU0252 | 2015-01..2026-10 | 1 | dropped |
| `ext_gistemp_v4_global_mean_surface_temperatu` | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-O (NASA Goddard Institute for Spa) | https://data.giss.nasa.gov/gistemp/ | 2015-01..2026-10 | 1 (default) | dropped |
| `ext_fao_food_price_index_nominal_indices_fro` | FAO Food Price Index (Nominal indices from 1990 onwards, mon (Food and Agriculture Organizat) | https://www.fao.org/worldfoodsituation/foodpricesindex | 2015-01..2026-11 | 1 | not tried |

## volume

**Backtest runs per window** (every run is kept; the one-run rule ended with the hackathon):

| window | kind | runs |
|---|---|---:|
| 2026-03..2026-08 | final holdout | 3 |

**Validation folds, by context start** (mean over the folds; MASE is scaled by each series' in-context seasonal-naive error, so it is not strictly comparable across context lengths):

| context from | criterion | retained | baseline WAPE | baseline WQL | baseline MASE | frozen WAPE | frozen WQL | frozen MASE |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 2015-01 (current) | mase | - | 0.2773 | 0.1801 | 1.061 | 0.2773 | 0.1801 | 1.061 |
| 2023-01 (previous) | mase | matched_sector_fr |  |  |  |  |  |  |

### Current context: history from 2015-01

- **Retained variables**: (none: history only)
- **Tuning criterion**: `mase` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.01
- **Frozen on**: 2026-12-07 21:35 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-28M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 62 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.2773, WQL 0.1801, MASE 1.061
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/81a41955c0435f7d5961c4bff4d6a8e9) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/bb78dc6fcf87b262dfdf79a5dd8d1c04)

**Rationale (frozen)**

> kept: none. History-only baseline (mase 1.061) is the best validated choice: no tested covariate lowered mean validation mase by >=0.01 vs baseline with the gain holding on every fold. Newly tested this run and dropped: per-material own-product import unit values (15 suffixed uv_*_all@material, mase +0.006; uv_151110_all@palm_oil +0.001; uv_110100_all@wheat_flour +0.001; uv_080222_all@hazelnuts 0.000; 4-material own-price group +0.002), Turkish origin-sector indices prod_tr_c104+prod_tr_c105 +0.012, best 5-var base combo (weekdays,working_days_fr,hs6_total_imports,own_unit_price,matched_sector_fr) -0.003 mean but below the 0.01 margin and worse on fold 2025-09-01 (+0.026 vs baseline) so it fails the every-fold rule. Previously tested and dropped: all base vars individually, commodity price baskets (fred_p*), fred_exuseu, substitute import flows, downstream food production indices, top per-material screening hits, and all discovered event signals (deltas +0.000 to +0.014). Screening scores over 746 candidates were not predictive of validation gains (chance). Final mase 1.061 = baseline, gain 0.000 (wape 0.2773, wql 0.1801).

#### Variables studied (72)

Δ alone = the variable as the only covariate, on the tuning criterion `mase` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (mase) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `hs6_total_imports` | dropped | past | yes | +0.000 | -0.0052 | -0.0048 | -0.003 | 17 | Per flow: total French imports of the flow's product (HS6 code) from all origin countries, tonnes (market size and substitution between origins; Comext) |
| `matched_sector_fr` | dropped | past | yes | +0.005 | -0.0052 | -0.0048 | -0.003 | 15 | Per flow: Eurostat production index in France of the flow's own material sector (NACE code from the materials master data, e.g. dairy for milk powder, grain milling for flour) - French demand-side activity for that material |
| `own_unit_price` | dropped | past | yes | +0.004 | -0.0057 | -0.0048 | -0.003 | 16 | Per flow: the flow's own import unit value, EUR/kg (price signal for the volume of that same flow; Comext) |
| `weekdays` | dropped | known |  | +0.001 | -0.0052 | -0.0048 | -0.003 | 12 | Number of weekdays (Mon-Fri) in the month |
| `working_days_fr` | dropped | known |  | +0.002 | -0.0057 | -0.0048 | -0.003 | 11 | Weekdays minus French public holidays in the month |
| `fr_grain_mill_index` | dropped | past |  | +0.003 | -0.0035 | -0.0041 | -0.002 | 4 | Eurostat production index, France, grain mill and starch products (C106) |
| `matched_sector_origin` | dropped | past | yes | +0.006 | -0.0037 | -0.0038 | -0.001 | 8 | Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country (supply-side activity where the goods come from); missing (masked) when Eurostat does not cover that country |
| `fred_ppoilusdm@palm_kernel_oil` | dropped | past | yes |  | -0.0003 | -0.0005 | +0.000 | 1 | Global palm oil price, USD/t (FRED PPOILUSDM) [only for the palm_kernel_oil series] |
| `fred_ppoilusdm@palm_oil` | dropped | past | yes |  | -0.0003 | -0.0005 | +0.000 | 1 | Global palm oil price, USD/t (FRED PPOILUSDM) [only for the palm_oil series] |
| `imp_151110_nl@fat_reduced_cocoa` | dropped | past | yes |  | -0.0014 | -0.0013 | +0.000 | 1 | French imports of Crude palm oil (HS6 151110) from Netherlands, t (Comext) [only for the fat_reduced_cocoa series] |
| `imp_250100_in@hazelnuts` | dropped | past | yes |  | -0.0014 | -0.0013 | +0.000 | 1 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from India, t (Comext) [only for the hazelnuts series] |
| `imp_250100_se@salt` | dropped | past | yes |  | -0.0014 | -0.0013 | +0.000 | 1 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Sweden, t (Comext) [only for the salt series] |
| `turkey_april_frost_hazelnut_crop_damage` | dropped | known |  | +0.000 | -0.0015 | +0.0000 | +0.000 | 2 | Severe frost in April 2025 devastated Turkey's hazelnut crops across 36 provinces, driving wholesale prices up 34% and disrupting global confectionery supply chains. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2025-08-10, source: h-agent) |
| `uv_040210_all` | dropped | past |  |  | +0.0005 | -0.0006 | +0.000 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) |
| `uv_040510_dk` | dropped | past |  |  | +0.0005 | -0.0006 | +0.000 | 1 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Denmark, EUR/kg (Comext) |
| `uv_080222_all@hazelnuts` | dropped | past | yes | +0.000 | -0.0007 | -0.0008 | +0.000 | 3 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from all origin countries, EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_151190_se` | dropped | past |  |  | +0.0005 | -0.0006 | +0.000 | 1 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Sweden, EUR/kg (Comext) |
| `eu_wheat_production_decline_2024` | dropped | known |  | +0.001 | -0.0015 | -0.0002 | +0.001 | 2 | Copa-Cogeca forecast a 4.7% drop in EU cereals production for 2024, with wheat down 6.3%, due to adverse weather affecting the harvest. (external signal, 1 occurrence(s), scope=wheat_flour, announced from 2024-07-13, source: h-agent) |
| `fr_dairy_index` | dropped | past |  | +0.014 | -0.0019 | -0.0036 | +0.001 | 3 | Eurostat production index, France, dairy products (C105) |
| `fr_oils_fats_index` | dropped | past |  | +0.005 | -0.0019 | -0.0036 | +0.001 | 3 | Eurostat production index, France, vegetable and animal oils and fats (C104) |
| `uv_040510_all` | dropped | past |  |  | -0.0011 | -0.0010 | +0.001 | 1 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from all origin countries, EUR/kg (Comext) |
| `uv_110100_all@wheat_flour` | dropped | past | yes | +0.001 | -0.0007 | -0.0008 | +0.001 | 3 | Unit value of French imports of Wheat or meslin flour (HS6 110100) from all origin countries, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_110811_all` | dropped | past |  |  | -0.0011 | -0.0010 | +0.001 | 1 | Unit value of French imports of Wheat starch (HS6 110811) from all origin countries, EUR/kg (Comext) |
| `uv_151110_all` | dropped | past |  |  | -0.0011 | -0.0010 | +0.001 | 1 | Unit value of French imports of Crude palm oil (HS6 151110) from all origin countries, EUR/kg (Comext) |
| `uv_151110_all@palm_oil` | dropped | past | yes | +0.001 | -0.0007 | -0.0008 | +0.001 | 3 | Unit value of French imports of Crude palm oil (HS6 151110) from all origin countries, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_170114_it@cane_sugar` | dropped | past | yes |  | -0.0005 | -0.0004 | +0.001 | 1 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) [only for the cane_sugar series] |
| `uv_170114_it@sugar` | dropped | past | yes |  | -0.0005 | -0.0004 | +0.001 | 1 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) [only for the sugar series] |
| `european_drought_2022` | dropped |  |  |  | -0.0052 | -0.0038 | +0.002 | 2 | (no longer in the registry) |
| `european_energy_crisis_2022` | dropped |  |  |  | -0.0052 | -0.0038 | +0.002 | 2 | (no longer in the registry) |
| `fred_exuseu` | dropped | past |  | +0.002 | +0.0005 | +0.0010 | +0.002 | 1 | Exchange rate, US dollars per euro (FRED EXUSEU) |
| `indonesia_palm_oil_export_ban` | dropped |  |  |  | -0.0052 | -0.0038 | +0.002 | 2 | (no longer in the registry) |
| `palm_oil_supply_constraints_2025` | dropped | known |  | +0.002 | -0.0015 | +0.0001 | +0.002 | 2 | MARC Ratings forecast crude palm oil prices to rise to RM4,600/tonne in 2025 due to supply-side challenges including weather disruptions in Malaysia and reduced exports from Indonesia, affecting palm oil and palm kernel oil costs for European manufacturers. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2024-12-20, source: h-agent) |
| `prod_de_c10` | dropped | past |  |  | -0.0007 | -0.0029 | +0.002 | 1 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of food products (C10); 2021 = 100 |
| `prod_es_c10` | dropped | past |  |  | -0.0007 | -0.0029 | +0.002 | 1 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of food products (C10); 2021 = 100 |
| `prod_fr_c10` | dropped | past |  |  | -0.0007 | -0.0029 | +0.002 | 1 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of food products (C10); 2021 = 100 |
| `prod_it_c10` | dropped | past |  |  | -0.0007 | -0.0029 | +0.002 | 1 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of food products (C10); 2021 = 100 |
| `russia_ukraine_war` | dropped |  |  |  | -0.0052 | -0.0038 | +0.002 | 2 | (no longer in the registry) |
| `uv_170199_all@sugar` | dropped | past | yes |  | -0.0007 | -0.0008 | +0.002 | 2 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, EUR/kg (Comext) [only for the sugar series] |
| `france_honey_production_plummet_2024` | dropped | known |  | +0.003 | -0.0015 | +0.0001 | +0.003 | 2 | France's 2024 honey production fell 20–80% depending on region; the spring harvest fell by as much as 80% in some parts due to cold temperatures and relentless rain that prevented foraging. (external signal, 1 occurrence(s), scope=honey, announced from 2024-09-09, source: h-agent) |
| `fred_pcocousdm` | dropped | past |  |  | -0.0005 | +0.0004 | +0.003 | 1 | Global cocoa price, USD/t (FRED PCOCOUSDM) |
| `fred_pmaizmtusdm` | dropped | past |  |  | -0.0005 | +0.0004 | +0.003 | 1 | Global maize price, USD/t (FRED PMAIZMTUSDM) |
| `fred_ppoilusdm` | dropped | past |  |  | -0.0005 | +0.0004 | +0.003 | 1 | Global palm oil price, USD/t (FRED PPOILUSDM) |
| `fred_psoybusdm` | dropped | past |  |  | -0.0005 | +0.0004 | +0.003 | 1 | Global soybean price, USD/t (FRED PSOYBUSDM) |
| `fred_psugaisausdm` | dropped | past |  |  | -0.0005 | +0.0004 | +0.003 | 1 | Global sugar price, USD/lb (FRED PSUGAISAUSDM) |
| `fred_pwheamtusdm` | dropped | past |  |  | -0.0005 | +0.0004 | +0.003 | 1 | Global wheat price, USD/t (FRED PWHEAMTUSDM) |
| `cocoa_price_record_surge` | dropped | known |  | +0.005 | -0.0015 | +0.0001 | +0.004 | 2 | Cocoa prices surged to a record $10.75/kg in January 2025, the largest increase in over six decades, driven by poor weather in West Africa and Cacao swollen shoot virus, raising costs for European fat-reduced cocoa powder producers. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2025-02-06, source: h-agent) |
| `fred_pfoodindexm` | dropped | past |  | +0.004 | +0.0012 | +0.0008 | +0.004 | 1 | Global food price index (FRED PFOODINDEXM) |
| `fred_pmaizmtusdm@milk_powder` | dropped | past | yes |  | -0.0001 | -0.0002 | +0.004 | 1 | Global maize price, USD/t (FRED PMAIZMTUSDM) [only for the milk_powder series] |
| `fred_psugaisausdm@malted_barley_flour` | dropped | past | yes |  | -0.0001 | -0.0002 | +0.004 | 1 | Global sugar price, USD/lb (FRED PSUGAISAUSDM) [only for the malted_barley_flour series] |
| `uv_110811_nl@skimmed_milk_powder` | dropped | past | yes |  | -0.0001 | -0.0002 | +0.004 | 1 | Unit value of French imports of Wheat starch (HS6 110811) from Netherlands, EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_180310_all@wheat_starch` | dropped | past | yes |  | -0.0001 | -0.0002 | +0.004 | 1 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from all origin countries, EUR/kg (Comext) [only for the wheat_starch series] |
| `uv_040210_all@skimmed_milk_powder` | dropped | past | yes |  | +0.0006 | -0.0008 | +0.006 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_040221_all@milk_powder` | dropped | past | yes |  | +0.0006 | -0.0008 | +0.006 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from all origin countries, EUR/kg (Comext) [only for the milk_powder series] |
| `uv_040900_all@honey` | dropped | past | yes |  | +0.0006 | -0.0008 | +0.006 | 1 | Unit value of French imports of Natural honey (HS6 040900) from all origin countries, EUR/kg (Comext) [only for the honey series] |
| `uv_110811_all@wheat_starch` | dropped | past | yes |  | +0.0006 | -0.0008 | +0.006 | 1 | Unit value of French imports of Wheat starch (HS6 110811) from all origin countries, EUR/kg (Comext) [only for the wheat_starch series] |
| `uv_151321_all@palm_kernel_oil` | dropped | past | yes |  | +0.0006 | -0.0008 | +0.006 | 1 | Unit value of French imports of Crude palm kernel and babassu oil (HS6 151321) from all origin countries, EUR/kg (Comext) [only for the palm_kernel_oil series] |
| `uv_170114_all@cane_sugar` | dropped | past | yes |  | +0.0006 | -0.0008 | +0.006 | 1 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from all origin countries, EUR/kg (Comext) [only for the cane_sugar series] |
| `uv_170211_all@lactose` | dropped | past | yes |  | +0.0006 | -0.0008 | +0.006 | 1 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from all origin countries, EUR/kg (Comext) [only for the lactose series] |
| `uv_180310_all@fat_reduced_cocoa` | dropped | past | yes |  | +0.0006 | -0.0008 | +0.006 | 1 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from all origin countries, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_250100_all@salt` | dropped | past | yes |  | +0.0006 | -0.0008 | +0.006 | 1 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from all origin countries, EUR/kg (Comext) [only for the salt series] |
| `uv_291241_all@vanillin` | dropped | past | yes |  | +0.0006 | -0.0008 | +0.006 | 1 | Unit value of French imports of Vanillin "4-hydroxy-3-methoxybenzaldehyde" (HS6 291241) from all origin countries, EUR/kg (Comext) [only for the vanillin series] |
| `uv_292320_all@soy_lecithin` | dropped | past | yes |  | +0.0006 | -0.0008 | +0.006 | 1 | Unit value of French imports of Lecithins and other phosphoaminolipids, whether or not chemically d... (HS6 292320) from all origin countries, EUR/kg (Comext) [only for the soy_lecithin series] |
| `ext_gistemp_v4_global_mean_surface_temperatu` | dropped | past |  | +0.008 | +0.0015 | +0.0019 | +0.008 | 1 | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-Ocean Temperature Index) (NASA Goddard Institute for Space Studies (GISS)); Degrees Celsius (°C) — deviations fro...; monthly; fetched by the web agent from data.giss.nasa.gov |
| `ext_producer_price_index_by_commodity_proces` | dropped | past |  | +0.010 | +0.0006 | -0.0001 | +0.010 | 1 | Producer Price Index by Commodity: Processed Foods and Feeds: Raw Cane Sugar and Sugar... (U.S. Bureau of Labor Statistics (via FRED, Fede...); Index 1982=100, Not Seasonally Adjusted; monthly; fetched by the web agent from fred.stlouisfed.org |
| `prod_tr_c104` | dropped | past |  |  | +0.0019 | -0.0007 | +0.012 | 1 | Eurostat production index, Türkiye, Manufacture of vegetable and animal oils and fats (C104); 2021 = 100 |
| `prod_tr_c105` | dropped | past |  |  | +0.0019 | -0.0007 | +0.012 | 1 | Eurostat production index, Türkiye, Manufacture of dairy products (C105); 2021 = 100 |
| `cocoa_price_shock_2024_25` | discovered | known |  |  |  |  |  | 0 | Cocoa futures surged to record levels above US$10,000–12,000/tonne in 2024–25 due to poor West African harvests, crop diseases (black pod, swollen shoot) and El Niño; manufacturers (Hershey, Mondelez, Barry Callebaut) cut cocoa content and reformulated products, with prices remaining historically elevated through 2026. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2026-06-01, source: h-agent) |
| `georgian_hazelnut_crop_damage` | discovered | known |  |  |  |  |  | 0 | Heavy August rainfall and brown marmorated stink bug damage cut Georgia's 2026 hazelnut crop by ~18–20% (below 40,000 t vs 49,300 t in 2025); kernel exports forecast at 10,000–12,000 t vs 18,500 t last season, tightening premium Georgian-origin supply for EU confectionery buyers. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2026-10-29, source: h-agent) |
| `indonesia_palm_oil_b50_biodiesel_2027_supply_tightness` | discovered | known |  |  |  |  |  | 0 | Indonesia's B50 biodiesel mandate (from July 2026) is absorbing domestic palm oil supply, while El Niño-related yield losses are projected to cut 2027 production by 4–5 million tonnes (8.7% drop), tightening global palm oil availability from 2027. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-10-06, source: h-agent) |
| `palm_oil_el_nino_2027` | discovered | known |  |  |  |  |  | 0 | El Niño-driven prolonged dry weather is projected to cut Indonesia and Malaysia palm oil production by ~3% in 2027; Indonesia's mandatory B50 biodiesel mandate (effective July 2026) further tightens available supply for food-grade palm oil imports into the EU. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-09-28, source: h-agent) |
| `ukrainian_honey_shortage` | discovered | known |  |  |  |  |  | 0 | Ukraine faces a honey shortage due to spring frosts, war-related apiary losses, and the harsh winter of 2025–26, with exports expected to drop 10–20% in 2026 and procurement prices nearly doubling from 65–70 to 130 UAH/kg. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-18, source: h-agent) |
| `ukrainian_honey_supply_disruption` | discovered | known |  |  |  |  |  | 0 | Harsh winter wiped out ~50% of bee colonies and ongoing hostilities disrupted acacia honey harvests; rising fuel costs and Middle East shipping disruptions (Strait of Hormuz) pushed Ukrainian honey export prices from €1.90/kg to nearly €3.20/kg, with exports down 10–20% in 2026. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-15, source: h-agent) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-08, final holdout). 3 backtest run(s) in this context, 1 distinct frozen config(s); latest run 2026-12-05 14:44 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b08ff669e64eac8874bb30ee6b88ede5).

Note: this backtest predates the current frozen config (frozen 2026-12-07 21:35 UTC); its `timestral_vibe` row used the variables listed below, not the current ones. It has not been re-run.

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.409 | 0.409 | 1.283 | +0.112 | 0.01 | - |
| timestral_history_only | 0.271 | 0.177 | 0.932 | -0.010 | 0.76 | - |
| timestral_vibe | 0.271 | 0.177 | 0.932 | -0.010 | 0.76 | - |
| timestral_enriched | 0.268 | 0.175 | 0.933 | -0.007 | 0.81 | cocoa_price_record_surge, eu_wheat_production_decline_2024, france_honey_production_plummet_2024, palm_oil_supply_constraints_2025, turkey_april_frost_hazelnut_crop_damage |


#### Frozen configs of this context (validation folds; the latest is the current one)

| config | frozen | criterion | variables | experiments | web-agent calls | WAPE | WQL | MASE | Vibe trace |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| history only | - | - | - | - | - | 0.2773 | 0.1801 | 1.061 | |
| previous | 2026-12-05 12:51 | mase | (history only) | 30 | 0 | 0.2773 | 0.1801 | 1.061 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/8a19c227311995251c397f247fb8618e) |
| previous | 2026-12-05 13:25 | mase | (history only) | 13 | 2 | 0.2773 | 0.1801 | 1.061 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/6c83db3ef2af32429043e0ba88f750e7) |
| current | 2026-12-07 21:35 | mase | (history only) | 8 | 0 | 0.2773 | 0.1801 | 1.061 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/bb78dc6fcf87b262dfdf79a5dd8d1c04) |

Current vs previous config on the validation folds: WAPE +0.0000, WQL +0.0000, MASE +0.000 (negative = the current config is better).

#### Candidate catalogue and pre-screening

Catalogue: 747 series (imp 277, prod 247, uv 207, fred 13, ext 3; prod = production indices, imp = imports in tonnes, uv = import unit values, fred = commodity prices / FX, ext = fetched by the web agent).
Screening (`bp screen-vars`, 2026-12-07 21:31 UTC): 746 candidates x 19 scope(s), YoY rank correlation at usable lags, data before 2024-09 only (earliest validation fold); top 15 kept per scope. With this many comparisons the top of the list holds chance correlations: only validation decides.

| rank | candidate (scope all) | score | r | lag | n | status |
|---:|---|---:|---:|---:|---:|---|
| 1 | `uv_151190_se` | 0.171 | -0.013 | 6 | 65 | dropped |
| 2 | `uv_040510_dk` | 0.170 | +0.005 | 6 | 68 | dropped |
| 3 | `uv_040210_all` | 0.168 | -0.001 | 5 | 97 | dropped |
| 4 | `fred_exuseu` | 0.166 | +0.008 | 7 | 95 | dropped |
| 5 | `uv_040210_de` | 0.166 | +0.008 | 5 | 97 | not tried |
| 6 | `uv_040510_be` | 0.163 | +0.004 | 7 | 95 | not tried |
| 7 | `uv_040510_all` | 0.162 | +0.005 | 7 | 95 | dropped |
| 8 | `uv_040510_ie` | 0.162 | +0.011 | 7 | 95 | not tried |
| 9 | `uv_110811_be` | 0.161 | -0.016 | 8 | 94 | not tried |
| 10 | `uv_110811_all` | 0.161 | -0.002 | 8 | 94 | dropped |
| 11 | `uv_080222_tr` | 0.160 | -0.030 | 6 | 96 | not tried |
| 12 | `uv_110811_it` | 0.160 | -0.020 | 8 | 94 | not tried |
| 13 | `uv_151110_all` | 0.160 | +0.044 | 6 | 96 | dropped |
| 14 | `prod_dk_c20` | 0.159 | +0.016 | 6 | 96 | not tried |
| 15 | `uv_180310_es` | 0.159 | -0.007 | 7 | 93 | not tried |

Top 3 per material (full top list in `screening.csv`; status of the scoped name `<candidate>@<material>`):

| material | top candidates (score, lag, status) |
|---|---|
| cane_sugar | `uv_170114_it` 0.29 L5 dropped; `uv_170211_dk` 0.28 L3 not tried; `prod_gr_c20` 0.26 L7 not tried |
| fat_reduced_cocoa | `imp_151110_nl` 0.32 L7 dropped; `prod_mk_b08` 0.28 L6 not tried; `imp_110100_pt` 0.27 L5 not tried |
| hazelnuts | `uv_292320_be` 0.29 L7 not tried; `imp_283630_lu` 0.26 L5 not tried; `imp_250100_in` 0.25 L3 dropped |
| honey | `uv_170211_dk` 0.32 L8 not tried; `uv_040221_all` 0.28 L7 not tried; `imp_110710_de` 0.27 L8 not tried |
| lactose | `uv_151110_be` 0.27 L4 not tried; `uv_151110_all` 0.27 L5 not tried; `imp_170211_it` 0.27 L5 not tried |
| malted_barley_flour | `uv_180310_gh` 0.37 L7 not tried; `fred_psugaisausdm` 0.35 L6 dropped; `prod_tr_c1051` 0.33 L8 not tried |
| milk_powder | `fred_pmaizmtusdm` 0.29 L5 dropped; `prod_es_c1073` 0.29 L4 not tried; `uv_291241_be` 0.28 L7 not tried |
| palm_kernel_oil | `uv_040210_nl` 0.24 L7 not tried; `imp_170114_es` 0.22 L8 not tried; `imp_151190_be` 0.22 L6 not tried |
| palm_oil | `uv_180400_gb` 0.29 L4 not tried; `prod_lv_c11` 0.27 L7 not tried; `uv_170199_br` 0.26 L7 not tried |
| raising_agents | `imp_283630_be` 0.30 L6 not tried; `uv_283630_es` 0.28 L8 not tried; `uv_040510_be` 0.27 L8 not tried |
| salt | `imp_250100_se` 0.31 L7 dropped; `uv_170114_it` 0.29 L8 not tried; `uv_151190_se` 0.29 L4 not tried |
| skimmed_milk_powder | `uv_110811_nl` 0.29 L6 dropped; `uv_151190_se` 0.27 L6 not tried; `uv_040900_ar` 0.27 L8 not tried |
| soy_lecithin | `prod_nl_b08` 0.31 L7 not tried; `uv_110100_it` 0.31 L8 not tried; `uv_110100_vn` 0.28 L6 not tried |
| sugar | `uv_170114_it` 0.29 L5 dropped; `uv_170211_dk` 0.28 L3 not tried; `prod_gr_c20` 0.26 L7 not tried |
| vanillin | `prod_it_b089` 0.23 L5 not tried; `uv_283630_pl` 0.23 L4 not tried; `imp_170199_de` 0.23 L7 not tried |
| wheat_bran | `fred_exuseu` 0.36 L5 not tried; `prod_tr_c1051` 0.34 L3 not tried; `uv_110811_be` 0.32 L5 not tried |
| wheat_flour | `uv_170211_it` 0.31 L5 not tried; `uv_283630_all` 0.30 L6 not tried; `uv_040510_fi` 0.28 L3 not tried |
| wheat_starch | `uv_180310_all` 0.34 L3 dropped; `prod_de_c1106` 0.33 L5 not tried; `prod_de_c2013` 0.33 L8 not tried |

Catalogue series tested by the tuner: 48 (0 retained).

#### Web agent (H) calls by the tuner (latest tuning run)

1 call(s): fetch-series 1

| tool | status | request | result |
|---|---|---|---|
| fetch-series | error | monthly Baltic Dry Index or global container freight rate index (e.g. Freightos FBX or HARPEX), because ocean freight cost affects the delivered cost and volume | FetchError: the web agent found no downloadable file for this request |

**Series fetched by the web agent** (any session; status for this target):

| name | dataset | source | months | lag | status |
|---|---|---|---|---:|---|
| `ext_producer_price_index_by_commodity_proces` | Producer Price Index by Commodity: Processed Foods and Feeds (U.S. Bureau of Labor Statistic) | https://fred.stlouisfed.org/series/WPU0252 | 2015-01..2026-10 | 1 | dropped |
| `ext_gistemp_v4_global_mean_surface_temperatu` | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-O (NASA Goddard Institute for Spa) | https://data.giss.nasa.gov/gistemp/ | 2015-01..2026-10 | 1 (default) | dropped |
| `ext_fao_food_price_index_nominal_indices_fro` | FAO Food Price Index (Nominal indices from 1990 onwards, mon (Food and Agriculture Organizat) | https://www.fao.org/worldfoodsituation/foodpricesindex | 2015-01..2026-11 | 1 | not tried |
