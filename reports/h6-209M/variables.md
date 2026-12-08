# Forecast covariates: variables studied and retained

Generated 2026-12-08 09:35 UTC by `bp variables-report` from database `biscuitpilot`. Regenerated at the end of every `bp tune` and `bp backtest`.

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

### Current context: history from 2015-01

- **Retained variables**: `dv_mix8`, `fr_food_index`
- **Tuning criterion**: `wape` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.003
- **Frozen on**: 2026-12-08 09:17 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-209M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 99 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.0673, WQL 0.0442, MASE 0.950
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/784ba0e8a98e061c567e050cd5530839) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/bcf55f480da68e9bf65f1a793ddd4e5e)

**Rationale (frozen)**

> Kept: dv_mix8 (zscore composite of 6 EU production indices IT biscuits/ES bakery/TR milling/DE sugar/LV food/MK food plus ES cocoa-paste and IE lactose imports) and fr_food_index (French food production index C10). Final mean wape 0.0574 vs history-only baseline 0.0673 (delta -0.0099); per-fold wape 0.0533/0.0496/0.0694 vs baseline 0.0595/0.0555/0.0868, i.e. gains of 0.0062/0.0059/0.0174, each fold above the 0.003 margin. Ablation: dropping dv_mix8 worsens mean to 0.0611 (gain 0.0037, per-fold gains 0.0024/0.0031/0.0055, verdict keep); dropping fr_food_index worsens mean to 0.0622 (gain 0.0048, per-fold 0.0011/0.0055/0.0077, verdict keep). Dropped after testing: weekdays/working_days_fr (big mean gain -0.0093 but HURTS fold 2024-09 by 0.007, fails margin rule); fr_bakery_index, fr_chocolate_index, prod_es_c107 alone or added (fold gains under 0.003 on at least one fold); dv_eu_prod_comp (compliant alone at 0.0605 but weaker; adding it to the kept set worsens mean to 0.0588); dv_eu4raw+fr_food (0.0584, fold 2024-09 fails); imp_170199_all, imp_283630_pl, dv_cocoa_yoy, dv_try_yoy_lag (all worsen wape vs baseline, high screening scores were chance). Hypothesis: broad EU food-industry production momentum plus French food-sector activity lead biscuit output with publication-lag-compatible timing.

#### Variables studied (24)

Δ alone = the variable as the only covariate, on the tuning criterion `wape` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (wape) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `fr_food_index` | retained | past |  | -0.0062 | -0.0129 | -0.0077 | -0.182 | 22 | Eurostat production index, France, food products (C10) |
| `dv_mix8` | retained | past |  | -0.0051 | -0.0122 | -0.0070 | -0.173 | 16 | Derived: mean(zscore(prod_it_c1073), zscore(prod_es_c107), zscore(prod_tr_c1041), zscore(prod_de_c108), zscore(prod_lv_c102), zscore(prod_mk_c10), zscore(imp_180310_es), zscore(imp_170211_ie)) (composite of top-8 gainers) |
| `dv_eu4raw` | dropped | past |  | -0.0066 | -0.0133 | -0.0081 | -0.188 | 11 | Derived: mean(prod_tr_c1041, prod_de_c108, prod_lv_c102, prod_mk_c10) (raw-level mean of 4 production indices (all base 2021=100, comparable)) |
| `fr_bakery_index` | dropped | past |  | -0.0057 | -0.0133 | -0.0081 | -0.188 | 6 | Eurostat production index, France, bakery and farinaceous products (C107) |
| `prod_es_c107` | dropped | past |  | -0.0048 | -0.0133 | -0.0080 | -0.188 | 8 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `weekdays` | dropped | known |  | -0.0093 | -0.0133 | -0.0081 | -0.188 | 29 | Number of weekdays (Mon-Fri) in the month |
| `fr_chocolate_index` | dropped | past |  | -0.0051 | -0.0128 | -0.0074 | -0.181 | 10 | Eurostat production index, France, cocoa, chocolate and confectionery (C1082) |
| `de_biscuit_index` | dropped | past |  | -0.0040 | -0.0124 | -0.0071 | -0.176 | 3 | Eurostat production index, Germany, rusks and biscuits (C1072) |
| `dv_eu_prod_comp` | dropped | past |  | -0.0068 | -0.0120 | -0.0065 | -0.170 | 31 | Derived: mean(zscore(prod_tr_c1041), zscore(prod_de_c108), zscore(prod_lv_c102), zscore(prod_mk_c10)) (composite of European production indices that individually failed drop-one (redundant signals): broad EU industrial momentum leads demand) |
| `working_days_fr` | dropped | known |  | -0.0086 | -0.0119 | -0.0072 | -0.170 | 3 | Weekdays minus French public holidays in the month |
| `dv_mix6` | dropped | past |  | -0.0050 | -0.0115 | -0.0064 | -0.163 | 4 | Derived: mean(zscore(prod_it_c1073), zscore(prod_es_c107), zscore(prod_tr_c1041), zscore(prod_de_c108), zscore(prod_lv_c102), zscore(prod_mk_c10)) (composite of the 6 best individual production-index gainers (each redundant alone)) |
| `dv_cfr` | dropped | past |  | -0.0030 | -0.0110 | -0.0064 | -0.157 | 2 | Derived: mean(zscore(fr_bakery_index), zscore(fr_food_index), zscore(fr_chocolate_index), zscore(prod_es_c107), zscore(prod_it_c1073)) (composite of French food/bakery/chocolate indices plus ES/IT bakery) |
| `imp_080222_tr` | dropped | past |  | -0.0034 | -0.0095 | -0.0049 | -0.135 | 4 | French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Türkiye, t (Comext) |
| `dv_cyoyo6` | dropped | past |  |  | -0.0085 | -0.0050 | -0.119 | 1 | Derived: mean(yoy(prod_it_c1073), yoy(prod_es_c107), yoy(prod_tr_c1041), yoy(prod_de_c108), yoy(prod_lv_c102), yoy(prod_mk_c10)) (composite of yoy growth of 6 best prod indices) |
| `imp_170199_all` | dropped | past |  | +0.0010 | -0.0083 | -0.0043 | -0.118 | 4 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, t (Comext) |
| `dv_cimp` | dropped | past |  | +0.0000 | -0.0081 | -0.0049 | -0.116 | 5 | Derived: mean(zscore(imp_283630_pl), zscore(imp_170199_all), zscore(uv_250100_mg), zscore(imp_291241_it), zscore(imp_170211_ie), zscore(imp_180310_es)) (composite of top screening import/uv candidates (bicarbonate, sugar, salt UV, vanillin, lactose, cocoa paste)) |
| `imp_283630_pl` | dropped | past |  | +0.0019 | -0.0081 | -0.0040 | -0.114 | 4 | French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Poland, t (Comext) |
| `dv_cocoa_yoy` | dropped | past |  | +0.0013 | -0.0080 | -0.0041 | -0.113 | 4 | Derived: yoy(fred_pcocousdm) (global cocoa price momentum may signal cost pressure and demand shifts in chocolate biscuits) |
| `imp_291241_it` | dropped | past |  | +0.0006 | -0.0080 | -0.0043 | -0.113 | 4 | French imports of Vanillin "4-hydroxy-3-methoxybenzaldehyde" (HS6 291241) from Italy (incl. San Marino 'SM' -> 1993), t (Comext) |
| `uv_250100_mg` | dropped | past |  | +0.0014 | -0.0080 | -0.0037 | -0.113 | 5 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Madagascar, EUR/kg (Comext) |
| `dv_try_yoy_lag` | dropped | past |  | -0.0001 | -0.0072 | -0.0043 | -0.103 | 4 | Derived: lag(yoy(ext_frankfurter_eur_try_exchange_rates), 3) (EUR/TRY depreciation 3 months earlier makes Turkish-origin goods cheaper, raising TR flow volumes) |
| `dv_haz_tr_yoy` | dropped | past |  | +0.0001 | -0.0068 | -0.0034 | -0.097 | 4 | Derived: yoy(imp_080222_tr) (Turkish hazelnut import volume growth as supply-disruption signal for choc-hazelnut biscuit output) |
| `dv_haz_tr_lag2` | dropped | past |  | -0.0024 | -0.0063 | -0.0039 | -0.088 | 2 | Derived: lag(imp_080222_tr, 2) (Hazelnut import tonnage 2 months earlier leads output with a lag) |
| `imp_170211_ie` | dropped | past |  | -0.0004 | -0.0047 | -0.0028 | -0.064 | 2 | French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Ireland (Eire), t (Comext) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-08, final holdout). 3 backtest run(s) in this context, 2 distinct frozen config(s); latest run 2026-12-05 14:43 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b08ff669e64eac8874bb30ee6b88ede5).

Note: this backtest predates the current frozen config (frozen 2026-12-08 09:17 UTC); its `timestral_vibe` row used the variables listed below, not the current ones. It has not been re-run.

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.028 | 0.028 | 0.430 | -0.028 | 0.00 | - |
| timestral_history_only | 0.054 | 0.031 | 0.839 | -0.025 | 0.83 | - |
| timestral_vibe | 0.063 | 0.033 | 0.981 | -0.016 | 1.00 | working_days_fr, de_biscuit_index |
| timestral_enriched | 0.063 | 0.033 | 0.981 | -0.016 | 1.00 | working_days_fr, de_biscuit_index |


#### Frozen configs of this context (validation folds; the latest is the current one)

| config | frozen | criterion | variables | experiments | web-agent calls | WAPE | WQL | MASE | Vibe trace |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| history only | - | - | - | - | - | 0.0673 | 0.0442 | 0.950 | |
| current | 2026-12-08 09:17 | wape | dv_mix8,fr_food_index | 99 | 0 | 0.0574 | 0.0382 | 0.813 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/bcf55f480da68e9bf65f1a793ddd4e5e) |

#### Candidate catalogue and pre-screening

Catalogue: 749 series (imp 277, prod 247, uv 207, fred 13, ext 5; prod = production indices, imp = imports in tonnes, uv = import unit values, fred = commodity prices / FX, ext = fetched by the web agent).
Screening (`bp screen-vars`, 2026-12-08 08:48 UTC): 797 candidates x 1 scope(s), YoY rank correlation at usable lags, data before 2024-09 only (earliest validation fold); top 15 kept per scope. With this many comparisons the top of the list holds chance correlations: only validation decides.

| rank | candidate (scope all) | score | r | lag | n | status |
|---:|---|---:|---:|---:|---:|---|
| 1 | `dv_try_yoy_lag` | 0.434 | +0.434 | 6 | 83 | dropped |
| 2 | `imp_283630_pl` | 0.409 | +0.409 | 3 | 101 | dropped |
| 3 | `imp_170199_all` | 0.399 | +0.399 | 5 | 99 | dropped |
| 4 | `dv_cocoa_yoy` | 0.388 | -0.388 | 6 | 86 | dropped |
| 5 | `uv_250100_mg` | 0.387 | +0.387 | 7 | 93 | dropped |
| 6 | `dv_cimp` | 0.382 | -0.382 | 4 | 89 | dropped |
| 7 | `dv_eu_prod_comp` | 0.381 | -0.381 | 7 | 86 | dropped |
| 8 | `dv_haz_tr_yoy` | 0.376 | -0.376 | 6 | 86 | dropped |
| 9 | `dv_eu4raw` | 0.365 | -0.365 | 7 | 97 | dropped |
| 10 | `imp_291241_it` | 0.360 | +0.360 | 8 | 96 | dropped |
| 11 | `dv_mix8` | 0.358 | -0.358 | 7 | 86 | retained |
| 12 | `dv_haz_tr_lag2` | 0.355 | -0.355 | 4 | 98 | dropped |
| 13 | `imp_080222_tr` | 0.355 | -0.355 | 6 | 98 | dropped |
| 14 | `imp_170211_ie` | 0.355 | -0.355 | 7 | 97 | dropped |
| 15 | `prod_es_c107` | 0.354 | +0.354 | 3 | 101 | dropped |

Catalogue series tested by the tuner: 18 (1 retained).

#### Web agent (H) calls by the tuner (latest tuning run)

0 call(s).

**Series fetched by the web agent** (any session; status for this target):

| name | dataset | source | months | lag | status |
|---|---|---|---|---:|---|
| `ext_producer_price_index_by_commodity_proces` | Producer Price Index by Commodity: Processed Foods and Feeds (U.S. Bureau of Labor Statistic) | https://fred.stlouisfed.org/series/WPU0252 | 2015-01..2026-10 | 1 | not tried |
| `ext_gistemp_v4_global_mean_surface_temperatu` | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-O (NASA Goddard Institute for Spa) | https://data.giss.nasa.gov/gistemp/ | 2015-01..2026-10 | 1 (default) | not tried |
| `ext_fao_food_price_index_nominal_indices_fro` | FAO Food Price Index (Nominal indices from 1990 onwards, mon (Food and Agriculture Organizat) | https://www.fao.org/worldfoodsituation/foodpricesindex | 2015-01..2026-11 | 1 | not tried |
| `ext_frankfurter_eur_try_exchange_rates` | Frankfurter — EUR/TRY exchange rates (Frankfurter (open-source proje) | https://frankfurter.dev/ | 2015-01..2026-12 | 1 (default) | not tried |
| `ext_consumers_confidence_indicator_and_surve` | Consumers confidence indicator and survey results - monthly  (Eurostat (European Commission)) |  | 2015-02..2026-11 | 1 (default) | not tried |

## price

**Backtest runs per window** (every run is kept; the one-run rule ended with the hackathon):

| window | kind | runs |
|---|---|---:|
| 2026-03..2026-08 | final holdout | 3 |

### Current context: history from 2015-01

- **Retained variables**: `dv_own_uv_rm3`, `cocoa_price_record_surge`, `dv_self_uv_lag`, `palm_oil_supply_constraints_2025`
- **Tuning criterion**: `wape` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.003
- **Frozen on**: 2026-12-08 09:15 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-209M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 141 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.2084, WQL 0.1399, MASE 0.965
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b5f791505ced9fbe42308eaf1c218b8c) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b007b99f596d341aff2e661ae3373cb1)

**Rationale (frozen)**

> Kept (wape 0.2084 -> 0.1980, delta -0.0104; per-fold gains 0.0176 / 0.0102 / 0.0034, each >= 0.003 margin; ablate verdict keep for all four): dv_own_uv_rm3 = rolling 3m mean of each flow's own all-origin import unit value (own-market price level anchor, biggest gain, drop-one gain +0.0077); dv_self_uv_lag = each flow's own origin-country public import UV lagged by publication delay (autoregressive anchor, drop-one +0.0010, fold-3 gain +0.0038); cocoa_price_record_surge = Jan-2025 record cocoa price event signal (input-cost shock for cocoa/fat flows, drop-one +0.0011); palm_oil_supply_constraints_2025 = 2025 palm supply/price outlook signal (drop-one +0.0004). Tested but dropped: dv_own_uv and dv_own_uv_yoy (helped folds 1-2 but hurt fold 3), dv_own_uv_z (fold-3 gain only 0.0002), dv_own_price_yoy (no gain), dv_self_uv_lag alone (fold 1 worse), fred_pbarlusdm / FAO food price index / fred_pfoodindexm (added to the set they broke the fold-1 or fold-3 margin), hazelnut-scoped composites (uv_080222_tr@hazelnuts, dv_mega_uv@hazelnuts etc. - never passed the margin rule alone), remaining event signals eu_wheat_production_decline_2024 and france_honey_production_plummet_2024 (no measurable gain in folds where usable). Final mean wape 0.1980 vs history-only baseline 0.2084.

#### Variables studied (53)

Δ alone = the variable as the only covariate, on the tuning criterion `wape` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (wape) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `cocoa_price_record_surge` | retained | known |  | -0.0023 | -0.0113 | -0.0074 | -0.055 | 62 | Cocoa prices surged to a record $10.75/kg in January 2025, the largest increase in over six decades, driven by poor weather in West Africa and Cacao swollen shoot virus, raising costs for European fat-reduced cocoa powder producers. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2025-02-06, source: h-agent) |
| `dv_own_uv_rm3` | retained | past |  | -0.0072 | -0.0113 | -0.0074 | -0.055 | 86 | Derived: rolling_mean(per_flow(uv_{hs6}_all), 3) (smoothed own-market UV per flow) |
| `dv_self_uv_lag` | retained | past |  | -0.0005 | -0.0113 | -0.0074 | -0.055 | 52 | Derived: per_flow(uv_{hs6}_{country}) (each flow's own public import unit value from its own origin (lagged by publication delay) as autoregressive anchor) |
| `palm_oil_supply_constraints_2025` | retained | known |  | -0.0004 | -0.0113 | -0.0074 | -0.055 | 49 | MARC Ratings forecast crude palm oil prices to rise to RM4,600/tonne in 2025 due to supply-side challenges including weather disruptions in Malaysia and reduced exports from Indonesia, affecting palm oil and palm kernel oil costs for European manufacturers. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2024-12-20, source: h-agent) |
| `dv_cocoa_uv_idx@fat_reduced_cocoa` | dropped | past | yes |  | -0.0113 | -0.0074 | -0.046 | 3 | Derived: mean(zscore(uv_180100_all), zscore(uv_180310_all), zscore(uv_180620_all), zscore(uv_180500_all)) (composite of cocoa-product import unit values (beans, butter, powder) as one processing-cost signal for fat-reduced cocoa flows) [only for the fat_reduced_cocoa series] |
| `dv_own_uv_yoy` | dropped | past |  | +0.0000 | -0.0113 | -0.0074 | -0.054 | 24 | Derived: yoy(per_flow(uv_{hs6}_all)) (yoy growth of each flow's own all-origin import UV: momentum of its own market) |
| `fred_pbarlusdm` | dropped | past |  | -0.0001 | -0.0113 | -0.0074 | -0.055 | 36 | Global barley price, USD/t (FRED PBARLUSDM) |
| `turkey_april_frost_hazelnut_crop_damage` | dropped | known |  | -0.0005 | -0.0113 | -0.0074 | -0.044 | 12 | Severe frost in April 2025 devastated Turkey's hazelnut crops across 36 provinces, driving wholesale prices up 34% and disrupting global confectionery supply chains. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2025-08-10, source: h-agent) |
| `france_honey_production_plummet_2024` | dropped | known |  | +0.0002 | -0.0111 | -0.0071 | -0.042 | 7 | France's 2024 honey production fell 20–80% depending on region; the spring harvest fell by as much as 80% in some parts due to cold temperatures and relentless rain that prevented foraging. (external signal, 1 occurrence(s), scope=honey, announced from 2024-09-09, source: h-agent) |
| `eu_wheat_production_decline_2024` | dropped | known |  | -0.0007 | -0.0109 | -0.0072 | -0.039 | 7 | Copa-Cogeca forecast a 4.7% drop in EU cereals production for 2024, with wheat down 6.3%, due to adverse weather affecting the harvest. (external signal, 1 occurrence(s), scope=wheat_flour, announced from 2024-07-13, source: h-agent) |
| `uv_080222_tr@hazelnuts` | dropped | past | yes |  | -0.0109 | -0.0071 | -0.046 | 3 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Türkiye, EUR/kg (Comext) [only for the hazelnuts series] |
| `dv_own_uv` | dropped | past |  | -0.0062 | -0.0101 | -0.0063 | -0.039 | 11 | Derived: per_flow(uv_{hs6}_all) (each flow gets the all-origin unit value of its own HS6 product: own-market price level for every material) |
| `dv_own_uv_z` | dropped | past |  | -0.0038 | -0.0100 | -0.0064 | -0.046 | 12 | Derived: zscore(per_flow(uv_{hs6}_all)) (own-market UV deviation from its own past) |
| `fred_pfoodindexm` | dropped | past |  | +0.0014 | -0.0097 | -0.0065 | -0.046 | 5 | Global food price index (FRED PFOODINDEXM) |
| `fred_proilusdm` | dropped | past |  | +0.0016 | -0.0097 | -0.0062 | -0.047 | 5 | Global rapeseed oil price, USD/t (FRED PROILUSDM) |
| `ext_fao_food_price_index_nominal_indices_fro` | dropped | past |  | +0.0023 | -0.0094 | -0.0059 | -0.050 | 6 | FAO Food Price Index (Nominal indices from 1990 onwards, monthly) (Food and Agriculture Organization of the United...); Index (2014-2016=100 baseline); monthly; fetched by the web agent from www.fao.org |
| `uv_151110_all` | dropped | past |  | +0.0018 | -0.0089 | -0.0053 | -0.055 | 5 | Unit value of French imports of Crude palm oil (HS6 151110) from all origin countries, EUR/kg (Comext) |
| `dv_own_price_yoy` | dropped | past |  | +0.0005 | -0.0075 | -0.0041 | -0.043 | 6 | Derived: yoy(own_unit_price) |
| `uv_110811_nl` | dropped | past |  | +0.0008 | -0.0065 | -0.0038 | -0.045 | 2 | Unit value of French imports of Wheat starch (HS6 110811) from Netherlands, EUR/kg (Comext) |
| `uv_151110_be` | dropped | past |  | +0.0007 | -0.0063 | -0.0046 | -0.043 | 2 | Unit value of French imports of Crude palm oil (HS6 151110) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_151190_all` | dropped | past |  | +0.0013 | -0.0061 | -0.0039 | -0.035 | 2 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from all origin countries, EUR/kg (Comext) |
| `uv_040210_all` | dropped | past |  | +0.0016 | -0.0057 | -0.0033 | -0.034 | 2 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) |
| `dv_own_uv_rm3@hazelnuts` | dropped | past | yes | -0.0014 | -0.0025 | -0.0027 | -0.012 | 13 | Derived: rolling_mean(per_flow(uv_{hs6}_all), 3) (smoothed own-market UV per flow) [only for the hazelnuts series] |
| `dv_self_uv_lag@hazelnuts` | dropped | past | yes | -0.0006 | -0.0025 | -0.0019 | -0.012 | 2 | Derived: per_flow(uv_{hs6}_{country}) (each flow's own public import unit value from its own origin (lagged by publication delay) as autoregressive anchor) [only for the hazelnuts series] |
| `dv_w_uv3@hazelnuts` | dropped | past | yes | -0.0013 | -0.0024 | -0.0022 | -0.012 | 2 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_080222_ge, uv_151110_all) (compact composite: own UV + cocoa beans + hazelnut + palm UV) [only for the hazelnuts series] |
| `dv_hazel_lvl@hazelnuts` | dropped | past | yes | -0.0010 | -0.0023 | -0.0013 | -0.012 | 2 | Derived: mean(uv_080222_ge, uv_080222_tr, uv_080222_all) (raw-level composite of hazelnut import UVs by origin) [only for the hazelnuts series] |
| `dv_mega_uv@hazelnuts` | dropped | past | yes | -0.0010 | -0.0022 | -0.0027 | -0.012 | 2 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all) (single composite: each flow's own market UV plus all-origin UVs of cocoa products, hazelnuts and palm oil, one input-cost signal) [only for the hazelnuts series] |
| `dv_own_uv@hazelnuts` | dropped | past | yes | -0.0013 | -0.0022 | -0.0015 | -0.012 | 2 | Derived: per_flow(uv_{hs6}_all) (each flow gets the all-origin unit value of its own HS6 product: own-market price level for every material) [only for the hazelnuts series] |
| `uv_080222_all@hazelnuts` | dropped | past | yes | -0.0013 | -0.0022 | -0.0015 | -0.012 | 2 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from all origin countries, EUR/kg (Comext) [only for the hazelnuts series] |
| `dv_mkt_uv@hazelnuts` | dropped | past | yes | -0.0011 | -0.0021 | -0.0024 | -0.012 | 2 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all) (market UV composite of cocoa products, hazelnuts, palm oil (no own-flow term) to complement dv_own_uv) [only for the hazelnuts series] |
| `dv_other_big@hazelnuts` | dropped | past | yes | -0.0005 | -0.0021 | -0.0012 | -0.012 | 2 | Derived: mean(uv_080222_ge, uv_080222_tr, uv_080222_all, uv_151110_all, zscore(imp_151110_all), zscore(imp_170199_all)) (non-cocoa composite: hazelnut UVs by origin, palm oil UV, normalized palm/sugar import tonnage) [only for the hazelnuts series] |
| `dv_x7@hazelnuts` | dropped | past | yes | -0.0011 | -0.0021 | -0.0023 | -0.012 | 2 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all, zscore(imp_170199_all)) (market composite incl sugar tonnage to complement own UV) [only for the hazelnuts series] |
| `dv_mkt_uv2@hazelnuts` | dropped | past | yes | -0.0012 | -0.0017 | -0.0020 | -0.011 | 2 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_tr, uv_151110_all) (same with Turkey hazelnut UV instead of Germany) [only for the hazelnuts series] |
| `dv_x8@hazelnuts` | dropped | past | yes | -0.0005 | -0.0011 | -0.0011 | -0.010 | 2 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_080222_ge, uv_080222_tr, uv_151110_all, zscore(imp_170199_all), zscore(imp_151110_all)) (market composite with hazelnut origins and palm/sugar tonnage) [only for the hazelnuts series] |
| `dv_wheat_yoy@hazelnuts` | dropped | past | yes | -0.0008 | -0.0008 | -0.0008 | -0.007 | 1 | Derived: yoy(fred_pwheamtusdm) (wheat price momentum leads wheat product flows) [only for the hazelnuts series] |
| `dv_mega_mix@hazelnuts` | dropped | past | yes | -0.0002 | -0.0002 | -0.0001 | -0.006 | 1 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_180310_all, uv_180620_all, uv_080222_all, uv_151110_all, zscore(imp_151110_all), zscore(imp_170199_all)) (single composite: own market UV plus cocoa/hazel/palm UVs plus normalized import tonnage of palm oil and sugar) [only for the hazelnuts series] |
| `dv_cocoa_yoy_idx@hazelnuts` | dropped | past | yes | +0.0013 | +0.0008 | -0.0004 | -0.006 | 2 | Derived: mean(yoy(uv_180100_all), yoy(uv_180310_all), yoy(uv_180620_all), yoy(uv_180500_all)) (yoy composite of cocoa product import UVs) [only for the hazelnuts series] |
| `cocoa_price_shock_2024_25` | discovered | known |  |  |  |  |  | 0 | Cocoa futures surged to record levels above US$10,000–12,000/tonne in 2024–25 due to poor West African harvests, crop diseases (black pod, swollen shoot) and El Niño; manufacturers (Hershey, Mondelez, Barry Callebaut) cut cocoa content and reformulated products, with prices remaining historically elevated through 2026. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2026-06-01, source: h-agent) |
| `georgian_hazelnut_crop_damage` | discovered | known |  |  |  |  |  | 0 | Heavy August rainfall and brown marmorated stink bug damage cut Georgia's 2026 hazelnut crop by ~18–20% (below 40,000 t vs 49,300 t in 2025); kernel exports forecast at 10,000–12,000 t vs 18,500 t last season, tightening premium Georgian-origin supply for EU confectionery buyers. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2026-10-29, source: h-agent) |
| `indonesia_palm_oil_b50_biodiesel_2027_supply_tightness` | discovered | known |  |  |  |  |  | 0 | Indonesia's B50 biodiesel mandate (from July 2026) is absorbing domestic palm oil supply, while El Niño-related yield losses are projected to cut 2027 production by 4–5 million tonnes (8.7% drop), tightening global palm oil availability from 2027. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-10-06, source: h-agent) |
| `palm_oil_el_nino_2027` | discovered | known |  |  |  |  |  | 0 | El Niño-driven prolonged dry weather is projected to cut Indonesia and Malaysia palm oil production by ~3% in 2027; Indonesia's mandatory B50 biodiesel mandate (effective July 2026) further tightens available supply for food-grade palm oil imports into the EU. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-09-28, source: h-agent) |
| `ukrainian_honey_shortage` | discovered | known |  |  |  |  |  | 0 | Ukraine faces a honey shortage due to spring frosts, war-related apiary losses, and the harsh winter of 2025–26, with exports expected to drop 10–20% in 2026 and procurement prices nearly doubling from 65–70 to 130 UAH/kg. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-18, source: h-agent) |
| `ukrainian_honey_supply_disruption` | discovered | known |  |  |  |  |  | 0 | Harsh winter wiped out ~50% of bee colonies and ongoing hostilities disrupted acacia honey harvests; rising fuel costs and Middle East shipping disruptions (Strait of Hormuz) pushed Ukrainian honey export prices from €1.90/kg to nearly €3.20/kg, with exports down 10–20% in 2026. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-15, source: h-agent) |
| `cocoa_price` | not tried | past |  |  |  |  |  | 0 | Global cocoa price, USD/t (FRED PCOCOUSDM) |
| `fr_dairy_index` | not tried | past |  |  |  |  |  | 0 | Eurostat production index, France, dairy products (C105) |
| `fr_grain_mill_index` | not tried | past |  |  |  |  |  | 0 | Eurostat production index, France, grain mill and starch products (C106) |
| `fr_oils_fats_index` | not tried | past |  |  |  |  |  | 0 | Eurostat production index, France, vegetable and animal oils and fats (C104) |
| `hs6_total_imports` | not tried | past | yes |  |  |  |  | 0 | Per flow: total French imports of the flow's product (HS6 code) from all origin countries, tonnes (market size and substitution between origins; Comext) |
| `matched_sector_fr` | not tried | past | yes |  |  |  |  | 0 | Per flow: Eurostat production index in France of the flow's own material sector (NACE code from the materials master data, e.g. dairy for milk powder, grain milling for flour) - French demand-side activity for that material |
| `matched_sector_origin` | not tried | past | yes |  |  |  |  | 0 | Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country (supply-side activity where the goods come from); missing (masked) when Eurostat does not cover that country |
| `palm_oil_price` | not tried | past |  |  |  |  |  | 0 | Global palm oil price, USD/t (FRED PPOILUSDM) |
| `sugar_price` | not tried | past |  |  |  |  |  | 0 | Global sugar price, USD/lb (FRED PSUGAISAUSDM) |
| `wheat_price` | not tried | past |  |  |  |  |  | 0 | Global wheat price, USD/t (FRED PWHEAMTUSDM) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-08, final holdout). 3 backtest run(s) in this context, 2 distinct frozen config(s); latest run 2026-12-05 14:43 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b08ff669e64eac8874bb30ee6b88ede5).

Note: this backtest predates the current frozen config (frozen 2026-12-08 09:15 UTC); its `timestral_vibe` row used the variables listed below, not the current ones. It has not been re-run.

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.324 | 0.324 | 1.259 | -0.101 | 0.00 | - |
| timestral_history_only | 0.218 | 0.142 | 0.943 | -0.049 | 0.79 | - |
| timestral_vibe | 0.216 | 0.140 | 0.941 | -0.058 | 0.80 | cocoa_price, hs6_total_imports, uv_151110_all@palm_oil, uv_180500_all@fat_reduced_cocoa, uv_040210_all@milk_powder |
| timestral_enriched | 0.216 | 0.142 | 0.953 | -0.087 | 0.82 | cocoa_price, hs6_total_imports, uv_151110_all@palm_oil, uv_180500_all@fat_reduced_cocoa, uv_040210_all@milk_powder, cocoa_price_record_surge, eu_wheat_production_decline_2024, france_honey_production_plummet_2024, palm_oil_supply_constraints_2025, turkey_april_frost_hazelnut_crop_damage |


#### Frozen configs of this context (validation folds; the latest is the current one)

| config | frozen | criterion | variables | experiments | web-agent calls | WAPE | WQL | MASE | Vibe trace |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| history only | - | - | - | - | - | 0.2084 | 0.1399 | 0.965 | |
| current | 2026-12-08 09:16 | wape | dv_own_uv_rm3,cocoa_price_record_surge,dv_self_uv_lag,palm_oil_supply_constraints_2025 | 141 | 0 | 0.1980 | 0.1334 | 0.924 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b007b99f596d341aff2e661ae3373cb1) |

#### Candidate catalogue and pre-screening

Catalogue: 749 series (imp 277, prod 247, uv 207, fred 13, ext 5; prod = production indices, imp = imports in tonnes, uv = import unit values, fred = commodity prices / FX, ext = fetched by the web agent).
Screening (`bp screen-vars`, 2026-12-08 08:48 UTC): 812 candidates x 19 scope(s), YoY rank correlation at usable lags, data before 2024-09 only (earliest validation fold); top 15 kept per scope. With this many comparisons the top of the list holds chance correlations: only validation decides.

| rank | candidate (scope all) | score | r | lag | n | status |
|---:|---|---:|---:|---:|---:|---|
| 1 | `dv_self_uv_lag` | 0.455 | +0.451 | 3 | 99 | retained |
| 2 | `dv_own_uv` | 0.406 | +0.389 | 3 | 99 | dropped |
| 3 | `dv_own_price_yoy` | 0.397 | +0.387 | 3 | 87 | dropped |
| 4 | `dv_own_uv_rm3` | 0.384 | +0.369 | 3 | 97 | retained |
| 5 | `dv_own_uv_yoy` | 0.345 | +0.328 | 3 | 87 | dropped |
| 6 | `dv_own_uv_z` | 0.338 | +0.326 | 3 | 88 | dropped |
| 7 | `fred_pbarlusdm` | 0.329 | +0.263 | 8 | 94 | dropped |
| 8 | `ext_fao_food_price_index_nominal_indices_fro` | 0.323 | +0.255 | 7 | 95 | dropped |
| 9 | `fred_proilusdm` | 0.322 | +0.258 | 8 | 94 | dropped |
| 10 | `fred_pfoodindexm` | 0.320 | +0.257 | 8 | 94 | dropped |
| 11 | `uv_040210_all` | 0.319 | +0.286 | 3 | 99 | dropped |
| 12 | `uv_151110_all` | 0.317 | +0.270 | 5 | 97 | dropped |
| 13 | `uv_110811_nl` | 0.309 | +0.220 | 6 | 96 | dropped |
| 14 | `uv_151110_be` | 0.309 | +0.278 | 5 | 94 | dropped |
| 15 | `uv_151190_all` | 0.307 | +0.272 | 3 | 99 | dropped |

Top 3 per material (full top list in `screening.csv`; status of the scoped name `<candidate>@<material>`):

| material | top candidates (score, lag, status) |
|---|---|
| cane_sugar | `uv_170199_mu` 0.59 L3 not tried; `ext_producer_price_index_by_commodity_proces` 0.57 L3 not tried; `dv_self_uv_lag` 0.55 L3 not tried |
| fat_reduced_cocoa | `dv_cocoa_uv_idx` 0.41 L6 dropped; `dv_own_uv_z` 0.40 L4 not tried; `dv_own_uv_rm3` 0.40 L3 not tried |
| hazelnuts | `dv_cocoa_yoy_idx` 0.59 L8 dropped; `dv_mega_uv` 0.57 L3 dropped; `dv_mkt_uv` 0.57 L3 dropped |
| honey | `ext_fao_food_price_index_nominal_indices_fro` 0.50 L6 not tried; `fred_proilusdm` 0.48 L8 not tried; `uv_151110_all` 0.47 L7 not tried |
| lactose | `dv_self_uv_lag` 0.47 L3 not tried; `fred_exuseu` 0.46 L3 not tried; `uv_040210_de` 0.44 L3 not tried |
| malted_barley_flour | `uv_151190_nl` 0.44 L8 not tried; `imp_110710_gb` 0.43 L7 not tried; `uv_151110_be` 0.43 L8 not tried |
| milk_powder | `fred_pbarlusdm` 0.47 L7 not tried; `uv_040210_all` 0.47 L3 not tried; `dv_own_price_yoy` 0.47 L3 not tried |
| palm_kernel_oil | `uv_151110_all` 0.65 L3 not tried; `fred_psoybusdm` 0.63 L4 not tried; `fred_pfoodindexm` 0.62 L4 not tried |
| palm_oil | `dv_self_uv_lag` 0.62 L3 not tried; `uv_151110_all` 0.55 L3 not tried; `dv_own_uv` 0.54 L3 not tried |
| raising_agents | `uv_110811_it` 0.48 L4 not tried; `uv_110811_all` 0.48 L7 not tried; `uv_110100_de` 0.47 L4 not tried |
| salt | `dv_hazel_yoy_idx` 0.36 L6 not tried; `uv_110811_nl` 0.36 L8 not tried; `uv_110811_all` 0.35 L8 not tried |
| skimmed_milk_powder | `fred_pbarlusdm` 0.58 L6 not tried; `dv_own_uv_yoy` 0.56 L3 not tried; `dv_own_price_yoy` 0.55 L3 not tried |
| soy_lecithin | `uv_040210_pt` 0.35 L3 not tried; `fred_exuseu` 0.32 L4 not tried; `prod_lv_c11` 0.32 L4 not tried |
| sugar | `uv_170199_mu` 0.59 L3 not tried; `ext_producer_price_index_by_commodity_proces` 0.57 L3 not tried; `dv_self_uv_lag` 0.55 L3 not tried |
| vanillin | `dv_own_price_yoy` 0.44 L8 not tried; `uv_040900_ua` 0.43 L5 not tried; `uv_151190_se` 0.40 L5 not tried |
| wheat_bran | `prod_tr_c1051` 0.34 L8 not tried; `dv_wheat_yoy` 0.34 L5 not tried; `dv_hazel_yoy_idx` 0.34 L4 not tried |
| wheat_flour | `uv_110811_be` 0.56 L4 not tried; `uv_110811_all` 0.56 L4 not tried; `uv_110811_it` 0.54 L3 not tried |
| wheat_starch | `uv_110811_nl` 0.81 L5 not tried; `fred_pngaseuusdm` 0.78 L5 not tried; `dv_own_uv_yoy` 0.78 L6 not tried |

Catalogue series tested by the tuner: 32 (2 retained).

#### Web agent (H) calls by the tuner (latest tuning run)

0 call(s).

**Series fetched by the web agent** (any session; status for this target):

| name | dataset | source | months | lag | status |
|---|---|---|---|---:|---|
| `ext_producer_price_index_by_commodity_proces` | Producer Price Index by Commodity: Processed Foods and Feeds (U.S. Bureau of Labor Statistic) | https://fred.stlouisfed.org/series/WPU0252 | 2015-01..2026-10 | 1 | not tried |
| `ext_gistemp_v4_global_mean_surface_temperatu` | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-O (NASA Goddard Institute for Spa) | https://data.giss.nasa.gov/gistemp/ | 2015-01..2026-10 | 1 (default) | not tried |
| `ext_fao_food_price_index_nominal_indices_fro` | FAO Food Price Index (Nominal indices from 1990 onwards, mon (Food and Agriculture Organizat) | https://www.fao.org/worldfoodsituation/foodpricesindex | 2015-01..2026-11 | 1 | dropped |
| `ext_frankfurter_eur_try_exchange_rates` | Frankfurter — EUR/TRY exchange rates (Frankfurter (open-source proje) | https://frankfurter.dev/ | 2015-01..2026-12 | 1 (default) | not tried |
| `ext_consumers_confidence_indicator_and_surve` | Consumers confidence indicator and survey results - monthly  (Eurostat (European Commission)) |  | 2015-02..2026-11 | 1 (default) | not tried |

## volume

**Backtest runs per window** (every run is kept; the one-run rule ended with the hackathon):

| window | kind | runs |
|---|---|---:|
| 2026-03..2026-08 | final holdout | 3 |

### Current context: history from 2015-01

- **Retained variables**: `eu_wheat_production_decline_2024`, `prod_hu_c10`, `prod_cz_b08`, `uv_040221_pt`
- **Tuning criterion**: `mase` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.01
- **Frozen on**: 2026-12-08 09:35 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-209M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 206 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.2788, WQL 0.1804, MASE 1.064
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/1bd1ef4ea7a6c932525fa30c0b2ea2ea) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/064ff4d6994fb9286b60cc8e7282420c)

**Rationale (frozen)**

> [source=auto] Vibe stopped (turn_limit) without freezing; automatic freeze of its best set that passes the margin rule: kept eu_wheat_production_decline_2024,prod_hu_c10,prod_cz_b08,uv_040221_pt; validation mase 1.0377 vs history only 1.0637.

#### Variables studied (77)

Δ alone = the variable as the only covariate, on the tuning criterion `mase` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (mase) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `eu_wheat_production_decline_2024` | retained | known |  | -0.003 | -0.0150 | -0.0079 | -0.026 | 8 | Copa-Cogeca forecast a 4.7% drop in EU cereals production for 2024, with wheat down 6.3%, due to adverse weather affecting the harvest. (external signal, 1 occurrence(s), scope=wheat_flour, announced from 2024-07-13, source: h-agent) |
| `prod_cz_b08` | retained | past |  | -0.007 | -0.0150 | -0.0079 | -0.026 | 18 | Eurostat production index, Czechia, Other mining and quarrying (B08); 2021 = 100 |
| `prod_hu_c10` | retained | past |  | -0.008 | -0.0150 | -0.0079 | -0.026 | 38 | Eurostat production index, Hungary, Manufacture of food products (C10); 2021 = 100 |
| `uv_040221_pt` | retained | past |  | -0.009 | -0.0138 | -0.0080 | -0.026 | 81 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from Portugal, EUR/kg (Comext) |
| `matched_sector_origin` | dropped | past | yes | -0.003 | -0.0133 | -0.0070 | -0.024 | 9 | Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country (supply-side activity where the goods come from); missing (masked) when Eurostat does not cover that country |
| `dv_haz_uv_yoy` | dropped | past |  | -0.005 | -0.0136 | -0.0079 | -0.023 | 41 | Derived: yoy(uv_080222_tr) (Hazelnut import unit-value growth signals cost shock pass-through to production) |
| `dv_own_price_yoy` | dropped | past |  | -0.001 | -0.0068 | -0.0044 | -0.012 | 5 | Derived: yoy(own_unit_price) |
| `dv_self_imp` | dropped | past |  | -0.001 | -0.0076 | -0.0075 | -0.012 | 19 | Derived: per_flow(imp_{hs6}_{country}) (each flow's own lagged import volume from its origin: supply tightness of that flow) |
| `prod_be_c11` | dropped | past |  | -0.007 | -0.0079 | -0.0080 | -0.012 | 7 | Eurostat production index, Belgium (incl. Luxembourg 'LU' -> 1998), Manufacture of beverages (C11); 2021 = 100 |
| `prod_dk_c20` | dropped | past |  | -0.003 | -0.0061 | -0.0058 | -0.012 | 3 | Eurostat production index, Denmark, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `prod_es_c201` | dropped | past |  | -0.002 | -0.0049 | -0.0050 | -0.012 | 3 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of basic chemicals, fertilisers and nitrogen compounds, plastics and synthetic rubber in primary forms (C201); 2021 = 100 |
| `prod_lt_c20` | dropped | past |  | -0.001 | -0.0063 | -0.0056 | -0.012 | 3 | Eurostat production index, Lithuania, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `uv_040221_all` | dropped | past |  | -0.007 | -0.0079 | -0.0080 | -0.012 | 47 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from all origin countries, EUR/kg (Comext) |
| `uv_080222_tr` | dropped | past |  | -0.003 | -0.0079 | -0.0080 | -0.012 | 23 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Türkiye, EUR/kg (Comext) |
| `prod_at_b08` | dropped | past |  | -0.006 | -0.0053 | -0.0053 | -0.011 | 2 | Eurostat production index, Austria, Other mining and quarrying (B08); 2021 = 100 |
| `prod_lv_b08` | dropped | past |  | -0.006 | -0.0090 | -0.0054 | -0.011 | 2 | Eurostat production index, Latvia, Other mining and quarrying (B08); 2021 = 100 |
| `uv_110811_at` | dropped | past |  | -0.004 | -0.0063 | -0.0045 | -0.011 | 3 | Unit value of French imports of Wheat starch (HS6 110811) from Austria, EUR/kg (Comext) |
| `matched_sector_fr` | dropped | past | yes | -0.003 | -0.0068 | -0.0069 | -0.010 | 7 | Per flow: Eurostat production index in France of the flow's own material sector (NACE code from the materials master data, e.g. dairy for milk powder, grain milling for flour) - French demand-side activity for that material |
| `prod_de_b089` | dropped | past |  | -0.004 | -0.0048 | -0.0043 | -0.010 | 2 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Mining and quarrying n.e.c. (B089); 2021 = 100 |
| `prod_lv_c11` | dropped | past |  | -0.004 | -0.0047 | -0.0037 | -0.010 | 2 | Eurostat production index, Latvia, Manufacture of beverages (C11); 2021 = 100 |
| `uv_040510_dk` | dropped | past |  | -0.003 | -0.0052 | -0.0034 | -0.010 | 6 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Denmark, EUR/kg (Comext) |
| `uv_151110_all` | dropped | past |  | -0.002 | -0.0052 | -0.0033 | -0.010 | 3 | Unit value of French imports of Crude palm oil (HS6 151110) from all origin countries, EUR/kg (Comext) |
| `fred_exuseu` | dropped | past |  | +0.000 | -0.0035 | -0.0016 | -0.009 | 9 | Exchange rate, US dollars per euro (FRED EXUSEU) |
| `prod_es_c1083` | dropped | past |  | -0.003 | -0.0040 | -0.0035 | -0.009 | 2 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Processing of tea and coffee (C1083); 2021 = 100 |
| `prod_hu_c20` | dropped | past |  | -0.003 | -0.0052 | -0.0039 | -0.009 | 2 | Eurostat production index, Hungary, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `uv_040210_nl` | dropped | past |  | -0.002 | -0.0062 | -0.0037 | -0.009 | 3 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Netherlands, EUR/kg (Comext) |
| `uv_110811_all` | dropped | past |  | -0.006 | -0.0052 | -0.0034 | -0.009 | 3 | Unit value of French imports of Wheat starch (HS6 110811) from all origin countries, EUR/kg (Comext) |
| `uv_151190_se` | dropped | past |  | -0.005 | -0.0051 | -0.0022 | -0.009 | 23 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Sweden, EUR/kg (Comext) |
| `dv_hazel_yoy_idx` | dropped | past |  | -0.005 | -0.0034 | -0.0014 | -0.008 | 4 | Derived: mean(yoy(uv_080222_ge), yoy(uv_080222_tr), yoy(uv_080222_all)) (yoy composite of hazelnut import UVs) |
| `imp_040900_all` | dropped | past |  | -0.003 | -0.0072 | -0.0067 | -0.008 | 5 | French imports of Natural honey (HS6 040900) from all origin countries, t (Comext) |
| `prod_de_c2014` | dropped | past |  | -0.003 | -0.0046 | -0.0040 | -0.008 | 3 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of other organic basic chemicals (C2014); 2021 = 100 |
| `dv_cocoa_yoy` | dropped | past |  | -0.004 | -0.0043 | -0.0020 | -0.007 | 3 | Derived: yoy(fred_pcocousdm) (global cocoa price momentum may signal cost pressure and demand shifts in chocolate biscuits) |
| `dv_wheat_yoy` | dropped | past |  | -0.002 | -0.0011 | -0.0001 | -0.007 | 4 | Derived: yoy(fred_pwheamtusdm) (wheat price momentum leads wheat product flows) |
| `prod_hu_c11` | dropped | past |  | -0.003 | -0.0040 | -0.0040 | -0.007 | 2 | Eurostat production index, Hungary, Manufacture of beverages (C11); 2021 = 100 |
| `prod_it_c2014` | dropped | past |  | +0.002 | -0.0064 | -0.0055 | -0.007 | 3 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of other organic basic chemicals (C2014); 2021 = 100 |
| `uv_040210_de` | dropped | past |  | -0.004 | -0.0041 | -0.0030 | -0.007 | 5 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `uv_040510_ie` | dropped | past |  | -0.002 | -0.0038 | -0.0029 | -0.007 | 5 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Ireland (Eire), EUR/kg (Comext) |
| `uv_110811_be` | dropped | past |  | -0.003 | -0.0057 | -0.0025 | -0.007 | 3 | Unit value of French imports of Wheat starch (HS6 110811) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `dv_sugar_yoy` | dropped | past |  | -0.002 | -0.0027 | -0.0011 | -0.006 | 3 | Derived: yoy(fred_psugaisausdm) (sugar price momentum signals sugar-flow volume shifts) |
| `uv_040210_all` | dropped | past |  | +0.001 | -0.0042 | -0.0029 | -0.006 | 6 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) |
| `uv_040510_all` | dropped | past |  | -0.003 | -0.0050 | -0.0032 | -0.006 | 5 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from all origin countries, EUR/kg (Comext) |
| `dv_meta2` | dropped | past |  | -0.003 | -0.0034 | -0.0014 | -0.005 | 4 | Derived: mean(zscore(dv_eu_prod_comp), zscore(dv_haz_uv_yoy), zscore(dv_cocoa_yoy)) (momentum composite plus hazelnut/cocoa cost-shock signals) |
| `prod_fr_c2013` | dropped | past |  | -0.002 | -0.0028 | -0.0027 | -0.005 | 2 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of other inorganic basic chemicals (C2013); 2021 = 100 |
| `prod_hu_b08` | dropped | past |  | -0.005 | -0.0048 | -0.0049 | -0.005 | 2 | Eurostat production index, Hungary, Other mining and quarrying (B08); 2021 = 100 |
| `uv_040510_nl` | dropped | past |  | -0.002 | -0.0047 | -0.0033 | -0.005 | 3 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Netherlands, EUR/kg (Comext) |
| `uv_110811_it` | dropped | past |  | -0.003 | -0.0050 | -0.0030 | -0.005 | 3 | Unit value of French imports of Wheat starch (HS6 110811) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) |
| `prod_nl_c20` | dropped | past |  | +0.000 | -0.0032 | -0.0030 | -0.004 | 2 | Eurostat production index, Netherlands, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `uv_040510_be` | dropped | past |  | -0.002 | -0.0033 | -0.0024 | -0.004 | 5 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_180310_es` | dropped | past |  | +0.000 | -0.0054 | -0.0036 | -0.004 | 3 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) |
| `dv_x8` | dropped | past |  | -0.003 | -0.0037 | -0.0031 | -0.003 | 1 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_080222_ge, uv_080222_tr, uv_151110_all, zscore(imp_170199_all), zscore(imp_151110_all)) (market composite with hazelnut origins and palm/sugar tonnage) |
| `cocoa_price_record_surge` | dropped | known |  |  | -0.0009 | +0.0453 | -0.002 | 1 | Cocoa prices surged to a record $10.75/kg in January 2025, the largest increase in over six decades, driven by poor weather in West Africa and Cacao swollen shoot virus, raising costs for European fat-reduced cocoa powder producers. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2025-02-06, source: h-agent) |
| `france_honey_production_plummet_2024` | dropped | known |  | +0.003 | -0.0009 | +0.0219 | -0.002 | 2 | France's 2024 honey production fell 20–80% depending on region; the spring harvest fell by as much as 80% in some parts due to cold temperatures and relentless rain that prevented foraging. (external signal, 1 occurrence(s), scope=honey, announced from 2024-09-09, source: h-agent) |
| `palm_oil_supply_constraints_2025` | dropped | known |  |  | -0.0009 | +0.0453 | -0.002 | 1 | MARC Ratings forecast crude palm oil prices to rise to RM4,600/tonne in 2025 due to supply-side challenges including weather disruptions in Malaysia and reduced exports from Indonesia, affecting palm oil and palm kernel oil costs for European manufacturers. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2024-12-20, source: h-agent) |
| `prod_es_c1072` | dropped | past |  | +0.004 | -0.0028 | -0.0035 | -0.002 | 2 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 |
| `turkey_april_frost_hazelnut_crop_damage` | dropped | known |  | +0.000 | -0.0009 | +0.0002 | -0.002 | 2 | Severe frost in April 2025 devastated Turkey's hazelnut crops across 36 provinces, driving wholesale prices up 34% and disrupting global confectionery supply chains. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2025-08-10, source: h-agent) |
| `dv_self_uv_lag` | dropped | past |  | +0.001 | -0.0053 | -0.0029 | -0.001 | 3 | Derived: per_flow(uv_{hs6}_{country}) (each flow's own public import unit value from its own origin (lagged by publication delay) as autoregressive anchor) |
| `dv_mkt_yoy` | dropped | past |  | +0.000 | +0.0006 | +0.0003 | +0.000 | 1 | Derived: yoy(per_flow(imp_{hs6}_all)) (yoy growth of total French imports of each flow's product (market size momentum) as volume driver) |
| `prod_ro_c20` | dropped | past |  | +0.003 | -0.0043 | -0.0042 | +0.000 | 2 | Eurostat production index, Romania, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `dv_own_share` | dropped | past |  | +0.003 | -0.0010 | -0.0009 | +0.003 | 1 | Derived: ratio(per_flow(imp_{hs6}_{country}), per_flow(imp_{hs6}_all)) (each flow's lagged share of total product imports (origin competitiveness anchor)) |
| `dv_rel_price` | dropped | past |  |  | +0.0001 | -0.0005 | +0.003 | 1 | Derived: ratio(own_unit_price, per_flow(uv_{hs6}_all)) (hypothesis: a supplier's volume depends on its price relative to the average import price of the same product (origin competitiveness)) |
| `own_unit_price` | dropped | past | yes |  | +0.0001 | -0.0005 | +0.003 | 1 | Per flow: the flow's own import unit value, EUR/kg (price signal for the volume of that same flow; Comext) |
| `uv_040210_all@skimmed_milk_powder` | dropped | past | yes |  | -0.0025 | -0.0013 | +0.003 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_040900_ar@honey` | dropped | past | yes |  | -0.0025 | -0.0013 | +0.003 | 1 | Unit value of French imports of Natural honey (HS6 040900) from Argentina, EUR/kg (Comext) [only for the honey series] |
| `uv_080222_tr@hazelnuts` | dropped | past | yes |  | -0.0025 | -0.0013 | +0.003 | 1 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Türkiye, EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_110811_all@wheat_starch` | dropped | past | yes |  | -0.0025 | -0.0013 | +0.003 | 1 | Unit value of French imports of Wheat starch (HS6 110811) from all origin countries, EUR/kg (Comext) [only for the wheat_starch series] |
| `hs6_total_imports` | dropped | past | yes | +0.005 | +0.0016 | +0.0000 | +0.005 | 1 | Per flow: total French imports of the flow's product (HS6 code) from all origin countries, tonnes (market size and substitution between origins; Comext) |
| `weekdays` | dropped | known |  |  | +0.0012 | -0.0021 | +0.007 | 1 | Number of weekdays (Mon-Fri) in the month |
| `working_days_fr` | dropped | known |  |  | +0.0012 | -0.0021 | +0.007 | 1 | Weekdays minus French public holidays in the month |
| `cocoa_price_shock_2024_25` | discovered | known |  |  |  |  |  | 0 | Cocoa futures surged to record levels above US$10,000–12,000/tonne in 2024–25 due to poor West African harvests, crop diseases (black pod, swollen shoot) and El Niño; manufacturers (Hershey, Mondelez, Barry Callebaut) cut cocoa content and reformulated products, with prices remaining historically elevated through 2026. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2026-06-01, source: h-agent) |
| `georgian_hazelnut_crop_damage` | discovered | known |  |  |  |  |  | 0 | Heavy August rainfall and brown marmorated stink bug damage cut Georgia's 2026 hazelnut crop by ~18–20% (below 40,000 t vs 49,300 t in 2025); kernel exports forecast at 10,000–12,000 t vs 18,500 t last season, tightening premium Georgian-origin supply for EU confectionery buyers. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2026-10-29, source: h-agent) |
| `indonesia_palm_oil_b50_biodiesel_2027_supply_tightness` | discovered | known |  |  |  |  |  | 0 | Indonesia's B50 biodiesel mandate (from July 2026) is absorbing domestic palm oil supply, while El Niño-related yield losses are projected to cut 2027 production by 4–5 million tonnes (8.7% drop), tightening global palm oil availability from 2027. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-10-06, source: h-agent) |
| `palm_oil_el_nino_2027` | discovered | known |  |  |  |  |  | 0 | El Niño-driven prolonged dry weather is projected to cut Indonesia and Malaysia palm oil production by ~3% in 2027; Indonesia's mandatory B50 biodiesel mandate (effective July 2026) further tightens available supply for food-grade palm oil imports into the EU. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-09-28, source: h-agent) |
| `ukrainian_honey_shortage` | discovered | known |  |  |  |  |  | 0 | Ukraine faces a honey shortage due to spring frosts, war-related apiary losses, and the harsh winter of 2025–26, with exports expected to drop 10–20% in 2026 and procurement prices nearly doubling from 65–70 to 130 UAH/kg. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-18, source: h-agent) |
| `ukrainian_honey_supply_disruption` | discovered | known |  |  |  |  |  | 0 | Harsh winter wiped out ~50% of bee colonies and ongoing hostilities disrupted acacia honey harvests; rising fuel costs and Middle East shipping disruptions (Strait of Hormuz) pushed Ukrainian honey export prices from €1.90/kg to nearly €3.20/kg, with exports down 10–20% in 2026. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-15, source: h-agent) |
| `fr_dairy_index` | not tried | past |  |  |  |  |  | 0 | Eurostat production index, France, dairy products (C105) |
| `fr_grain_mill_index` | not tried | past |  |  |  |  |  | 0 | Eurostat production index, France, grain mill and starch products (C106) |
| `fr_oils_fats_index` | not tried | past |  |  |  |  |  | 0 | Eurostat production index, France, vegetable and animal oils and fats (C104) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-08, final holdout). 3 backtest run(s) in this context, 1 distinct frozen config(s); latest run 2026-12-05 14:44 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b08ff669e64eac8874bb30ee6b88ede5).

Note: this backtest predates the current frozen config (frozen 2026-12-08 09:35 UTC); its `timestral_vibe` row used the variables listed below, not the current ones. It has not been re-run.

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.409 | 0.409 | 1.283 | +0.112 | 0.01 | - |
| timestral_history_only | 0.271 | 0.177 | 0.932 | -0.010 | 0.76 | - |
| timestral_vibe | 0.271 | 0.177 | 0.932 | -0.010 | 0.76 | - |
| timestral_enriched | 0.268 | 0.175 | 0.933 | -0.007 | 0.81 | cocoa_price_record_surge, eu_wheat_production_decline_2024, france_honey_production_plummet_2024, palm_oil_supply_constraints_2025, turkey_april_frost_hazelnut_crop_damage |


#### Frozen configs of this context (validation folds; the latest is the current one)

| config | frozen | criterion | variables | experiments | web-agent calls | WAPE | WQL | MASE | Vibe trace |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| history only | - | - | - | - | - | 0.2788 | 0.1804 | 1.064 | |
| current | 2026-12-08 09:35 | mase | eu_wheat_production_decline_2024,prod_hu_c10,prod_cz_b08,uv_040221_pt | 206 | 0 | 0.2650 | 0.1732 | 1.038 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/064ff4d6994fb9286b60cc8e7282420c) |

#### Candidate catalogue and pre-screening

Catalogue: 749 series (imp 277, prod 247, uv 207, fred 13, ext 5; prod = production indices, imp = imports in tonnes, uv = import unit values, fred = commodity prices / FX, ext = fetched by the web agent).
Screening (`bp screen-vars`, 2026-12-08 08:48 UTC): 811 candidates x 19 scope(s), YoY rank correlation at usable lags, data before 2024-09 only (earliest validation fold); top 15 kept per scope. With this many comparisons the top of the list holds chance correlations: only validation decides.

| rank | candidate (scope all) | score | r | lag | n | status |
|---:|---|---:|---:|---:|---:|---|
| 1 | `dv_self_imp` | 0.190 | +0.171 | 3 | 99 | dropped |
| 2 | `dv_haz_uv_yoy` | 0.175 | -0.054 | 7 | 83 | dropped |
| 3 | `dv_hazel_yoy_idx` | 0.171 | -0.046 | 6 | 84 | dropped |
| 4 | `uv_151190_se` | 0.171 | -0.013 | 6 | 65 | dropped |
| 5 | `uv_040510_dk` | 0.170 | +0.005 | 6 | 68 | dropped |
| 6 | `dv_wheat_yoy` | 0.168 | +0.041 | 8 | 82 | dropped |
| 7 | `uv_040210_all` | 0.168 | -0.001 | 5 | 97 | dropped |
| 8 | `dv_meta2` | 0.167 | -0.047 | 6 | 74 | dropped |
| 9 | `fred_exuseu` | 0.166 | +0.008 | 7 | 95 | dropped |
| 10 | `uv_040210_de` | 0.166 | +0.008 | 5 | 97 | dropped |
| 11 | `dv_sugar_yoy` | 0.166 | +0.035 | 6 | 84 | dropped |
| 12 | `dv_cocoa_yoy` | 0.165 | +0.015 | 8 | 82 | dropped |
| 13 | `uv_040510_be` | 0.163 | +0.004 | 7 | 95 | dropped |
| 14 | `uv_040510_all` | 0.162 | +0.005 | 7 | 95 | dropped |
| 15 | `uv_040510_ie` | 0.162 | +0.011 | 7 | 95 | dropped |

Top 3 per material (full top list in `screening.csv`; status of the scoped name `<candidate>@<material>`):

| material | top candidates (score, lag, status) |
|---|---|
| cane_sugar | `uv_170114_it` 0.29 L5 not tried; `uv_170211_dk` 0.28 L3 not tried; `dv_inp_new` 0.27 L8 not tried |
| fat_reduced_cocoa | `imp_151110_nl` 0.32 L7 not tried; `dv_meta2` 0.31 L4 not tried; `prod_mk_b08` 0.28 L6 not tried |
| hazelnuts | `uv_292320_be` 0.29 L7 not tried; `imp_283630_lu` 0.26 L5 not tried; `imp_250100_in` 0.25 L3 not tried |
| honey | `dv_cocoa_yoy` 0.34 L8 not tried; `uv_170211_dk` 0.32 L8 not tried; `uv_040221_all` 0.28 L7 not tried |
| lactose | `dv_meta2` 0.30 L5 not tried; `dv_food_yoy` 0.29 L6 not tried; `dv_x7` 0.28 L7 not tried |
| malted_barley_flour | `dv_wheat_yoy` 0.42 L7 not tried; `uv_180310_gh` 0.37 L7 not tried; `fred_psugaisausdm` 0.35 L6 not tried |
| milk_powder | `fred_pmaizmtusdm` 0.29 L5 not tried; `prod_es_c1073` 0.29 L4 not tried; `uv_291241_be` 0.28 L7 not tried |
| palm_kernel_oil | `dv_self_uv_lag` 0.40 L8 not tried; `dv_own_price_yoy` 0.29 L8 not tried; `dv_rel_price` 0.29 L8 not tried |
| palm_oil | `uv_180400_gb` 0.29 L4 not tried; `prod_lv_c11` 0.27 L7 not tried; `uv_170199_br` 0.26 L7 not tried |
| raising_agents | `imp_283630_be` 0.30 L6 not tried; `uv_283630_es` 0.28 L8 not tried; `uv_040510_be` 0.27 L8 not tried |
| salt | `imp_250100_se` 0.31 L7 not tried; `uv_170114_it` 0.29 L8 not tried; `uv_151190_se` 0.29 L4 not tried |
| skimmed_milk_powder | `dv_own_price_yoy` 0.29 L6 not tried; `uv_110811_nl` 0.29 L6 not tried; `uv_151190_se` 0.27 L6 not tried |
| soy_lecithin | `prod_nl_b08` 0.31 L7 not tried; `uv_110100_it` 0.31 L8 not tried; `dv_cyoyo6` 0.30 L8 not tried |
| sugar | `uv_170114_it` 0.29 L5 not tried; `uv_170211_dk` 0.28 L3 not tried; `dv_inp_new` 0.27 L8 not tried |
| vanillin | `dv_own_price_yoy` 0.38 L6 not tried; `dv_eu5it` 0.24 L7 not tried; `dv_mix8` 0.23 L8 not tried |
| wheat_bran | `fred_exuseu` 0.36 L5 not tried; `prod_tr_c1051` 0.34 L3 not tried; `dv_own_price_yoy` 0.33 L3 not tried |
| wheat_flour | `uv_170211_it` 0.31 L5 not tried; `uv_283630_all` 0.30 L6 not tried; `ext_frankfurter_eur_try_exchange_rates` 0.30 L4 not tried |
| wheat_starch | `uv_180310_all` 0.34 L3 not tried; `prod_de_c1106` 0.33 L5 not tried; `prod_de_c2013` 0.33 L8 not tried |

Catalogue series tested by the tuner: 57 (3 retained).

#### Web agent (H) calls by the tuner (latest tuning run)

0 call(s).

**Series fetched by the web agent** (any session; status for this target):

| name | dataset | source | months | lag | status |
|---|---|---|---|---:|---|
| `ext_producer_price_index_by_commodity_proces` | Producer Price Index by Commodity: Processed Foods and Feeds (U.S. Bureau of Labor Statistic) | https://fred.stlouisfed.org/series/WPU0252 | 2015-01..2026-10 | 1 | not tried |
| `ext_gistemp_v4_global_mean_surface_temperatu` | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-O (NASA Goddard Institute for Spa) | https://data.giss.nasa.gov/gistemp/ | 2015-01..2026-10 | 1 (default) | not tried |
| `ext_fao_food_price_index_nominal_indices_fro` | FAO Food Price Index (Nominal indices from 1990 onwards, mon (Food and Agriculture Organizat) | https://www.fao.org/worldfoodsituation/foodpricesindex | 2015-01..2026-11 | 1 | not tried |
| `ext_frankfurter_eur_try_exchange_rates` | Frankfurter — EUR/TRY exchange rates (Frankfurter (open-source proje) | https://frankfurter.dev/ | 2015-01..2026-12 | 1 (default) | not tried |
| `ext_consumers_confidence_indicator_and_surve` | Consumers confidence indicator and survey results - monthly  (Eurostat (European Commission)) |  | 2015-02..2026-11 | 1 (default) | not tried |
