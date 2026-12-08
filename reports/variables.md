# Forecast covariates: variables studied and retained

Generated 2026-12-08 00:39 UTC by `bp variables-report` from database `biscuitpilot`. Regenerated at the end of every `bp tune` and `bp backtest`.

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
| 2015-01 (current) | wape | working_days_fr | 0.0653 | 0.0427 | 0.924 | 0.0587 | 0.0396 | 0.829 |
| 2023-01 (previous) | wape | de_biscuit_index |  |  |  |  |  |  |

### Current context: history from 2015-01

- **Retained variables**: `working_days_fr`
- **Tuning criterion**: `wape` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.003
- **Frozen on**: 2026-12-08 00:39 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-28M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 1194 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.0653, WQL 0.0427, MASE 0.924
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/6dc9e0a43ef0d16ae8add6e01011acd9) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/98e99e9f71557735945eb95ddbdd4d9d)

**Rationale (frozen)**

> KEPT: working_days_fr (French working days per month, known over the whole 6-month horizon) — mean_wape 0.0587 vs 0.0653 history-only (-0.0066), beating the baseline by more than the 0.003 margin on EVERY fold (2024-09: 0.0489 vs 0.0581, 2025-03: 0.0527 vs 0.0584, 2025-09: 0.0744 vs 0.0794); mean_wql 0.0395 vs 0.0427 and mean_mase 0.846 vs 0.924 also improve, all metrics agree. DROPPED (all fail the 0.003 drop-one margin on mean and/or per-fold): every production-index composite and single index (dv_eu5imp best pair gain only 0.0019 with per-fold 0.0015/0.0008/0.0032; dv_eu_prod_comp 0.0016; dv_clag 0.0008 with negative fold 2025-03; dv_mix8 0.0575 pair); import/UV candidates (imp_180310_es, imp_283630_pl, imp_151190_be, imp_170199_be, imp_110100_pt, uv_230230_be — pairs 0.0582-0.0599); new BOM input composite dv_inp_new (0.0593 with wd, 0.0659 alone); fetched euro-area consumer confidence ext_consumers_confidence_indicator_and_surve (0.0686 alone, no gain with wd 0.0587) and its yoy dv_conf_yoy (no gain); fred_psoybusdm (0.0582 with wd); weekdays (0.0670 alone, worse than baseline). A 25-variable automated search (90 new experiments) reached best 0.0554 with 5 redundant variables but pruned back to working_days_fr as the only compliant set; discover events were all announced after the validation folds and unmeasurable; retail-sales fetch failed. Final frozen wape 0.0587 vs baseline 0.0653 (-0.0066).

#### Variables studied (168)

Δ alone = the variable as the only covariate, on the tuning criterion `wape` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (wape) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `working_days_fr` | retained | known |  | -0.0066 | -0.0103 | -0.0052 | -0.145 | 878 | Weekdays minus French public holidays in the month |
| `dv_clag` | dropped | past |  |  | -0.0103 | -0.0052 | -0.145 | 166 | Derived: mean(zscore(lag(prod_es_c107, 3)), zscore(lag(prod_it_c1073, 3)), zscore(lag(prod_tr_c1041, 3)), zscore(lag(prod_de_c108, 3)), zscore(lag(prod_lv_c102, 3)), zscore(lag(prod_mk_c10, 3))) (lag-3 aligned composite of best prod indices) |
| `dv_eu5imp` | dropped | past |  | -0.0062 | -0.0103 | -0.0052 | -0.145 | 275 | Derived: mean(zscore(prod_tr_c1041), zscore(prod_de_c108), zscore(prod_lv_c102), zscore(prod_mk_c10), zscore(imp_180310_es)) (best 4 plus cocoa paste imports ES) |
| `dv_eu_prod_comp` | dropped | past |  | -0.0054 | -0.0103 | -0.0052 | -0.145 | 211 | Derived: mean(zscore(prod_tr_c1041), zscore(prod_de_c108), zscore(prod_lv_c102), zscore(prod_mk_c10)) (composite of European production indices that individually failed drop-one (redundant signals): broad EU industrial momentum leads demand) |
| `imp_180310_es` | dropped | past |  | -0.0015 | -0.0103 | -0.0052 | -0.145 | 256 | French imports of Cocoa paste (excl. defatted) (HS6 180310) from Spain (incl. Canary Islands 'XB' from 1997), t (Comext) |
| `prod_de_c108` | dropped | past |  | -0.0029 | -0.0103 | -0.0051 | -0.145 | 225 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of other food products (C108); 2021 = 100 |
| `prod_lv_c102` | dropped | past |  | -0.0052 | -0.0103 | -0.0049 | -0.144 | 154 | Eurostat production index, Latvia, Processing and preserving of fish, crustaceans and molluscs (C102); 2021 = 100 |
| `prod_mk_c10` | dropped | past |  | -0.0025 | -0.0103 | -0.0050 | -0.145 | 115 | Eurostat production index, North Macedonia, Manufacture of food products (C10); 2021 = 100 |
| `dv_mix3` | dropped | past |  |  | -0.0102 | -0.0051 | -0.144 | 8 | Derived: mean(zscore(prod_it_c1073), zscore(prod_es_c107), zscore(imp_180310_es)) (composite of top-3 gainers incl cocoa paste imports) |
| `dv_mix6` | dropped | past |  |  | -0.0102 | -0.0050 | -0.144 | 7 | Derived: mean(zscore(prod_it_c1073), zscore(prod_es_c107), zscore(prod_tr_c1041), zscore(prod_de_c108), zscore(prod_lv_c102), zscore(prod_mk_c10)) (composite of the 6 best individual production-index gainers (each redundant alone)) |
| `dv_mix8` | dropped | past |  |  | -0.0102 | -0.0049 | -0.143 | 8 | Derived: mean(zscore(prod_it_c1073), zscore(prod_es_c107), zscore(prod_tr_c1041), zscore(prod_de_c108), zscore(prod_lv_c102), zscore(prod_mk_c10), zscore(imp_180310_es), zscore(imp_170211_ie)) (composite of top-8 gainers) |
| `prod_tr_c1041` | dropped | past |  | -0.0031 | -0.0102 | -0.0050 | -0.143 | 141 | Eurostat production index, Türkiye, Manufacture of oils and fats (C1041); 2021 = 100 |
| `dv_bakery_comp` | dropped | past |  |  | -0.0101 | -0.0047 | -0.142 | 24 | Derived: mean(zscore(prod_es_c107), zscore(prod_it_c107), zscore(prod_lv_c107), zscore(prod_de_c107)) (composite of EU bakery production indices (C107) as demand-momentum signal for biscuit output) |
| `dv_eu4roll` | dropped | past |  |  | -0.0101 | -0.0048 | -0.142 | 7 | Derived: mean(zscore(rolling_mean(prod_tr_c1041, 3)), zscore(rolling_mean(prod_de_c108, 3)), zscore(rolling_mean(prod_lv_c102, 3)), zscore(rolling_mean(prod_mk_c10, 3))) (3m-smoothed zscore composite of best 4) |
| `imp_110710_gb` | dropped | past |  | +0.0033 | -0.0101 | -0.0048 | -0.142 | 33 | French imports of Malt (excl. roasted) (HS6 110710) from United Kingdom, t (Comext) |
| `imp_170211_ie` | dropped | past |  | +0.0009 | -0.0101 | -0.0047 | -0.141 | 16 | French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Ireland (Eire), t (Comext) |
| `prod_es_c107` | dropped | past |  | -0.0020 | -0.0101 | -0.0048 | -0.143 | 131 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `uv_250100_mg` | dropped | past |  | +0.0011 | -0.0101 | -0.0047 | -0.141 | 26 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Madagascar, EUR/kg (Comext) |
| `dv_cocoa_yoy` | dropped | past |  | +0.0038 | -0.0100 | -0.0047 | -0.141 | 14 | Derived: yoy(fred_pcocousdm) (global cocoa price momentum may signal cost pressure and demand shifts in chocolate biscuits) |
| `dv_meta2` | dropped | past |  |  | -0.0100 | -0.0044 | -0.141 | 7 | Derived: mean(zscore(dv_eu_prod_comp), zscore(dv_haz_uv_yoy), zscore(dv_cocoa_yoy)) (momentum composite plus hazelnut/cocoa cost-shock signals) |
| `imp_170199_all` | dropped | past |  | +0.0000 | -0.0100 | -0.0047 | -0.141 | 45 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, t (Comext) |
| `imp_291241_it` | dropped | past |  | +0.0012 | -0.0100 | -0.0047 | -0.141 | 23 | French imports of Vanillin "4-hydroxy-3-methoxybenzaldehyde" (HS6 291241) from Italy (incl. San Marino 'SM' -> 1993), t (Comext) |
| `dv_cfr` | dropped | past |  |  | -0.0099 | -0.0046 | -0.139 | 7 | Derived: mean(zscore(fr_bakery_index), zscore(fr_food_index), zscore(fr_chocolate_index), zscore(prod_es_c107), zscore(prod_it_c1073)) (composite of French food/bakery/chocolate indices plus ES/IT bakery) |
| `dv_cimp` | dropped | past |  |  | -0.0099 | -0.0045 | -0.140 | 7 | Derived: mean(zscore(imp_283630_pl), zscore(imp_170199_all), zscore(uv_250100_mg), zscore(imp_291241_it), zscore(imp_170211_ie), zscore(imp_180310_es)) (composite of top screening import/uv candidates (bicarbonate, sugar, salt UV, vanillin, lactose, cocoa paste)) |
| `dv_inp6lag1` | dropped | past |  |  | -0.0099 | -0.0047 | -0.140 | 7 | Derived: mean(zscore(lag(imp_110100_all, 1)), zscore(lag(imp_170199_all, 1)), zscore(lag(imp_151190_all, 1)), zscore(lag(imp_080222_all, 1)), zscore(lag(imp_180500_all, 1)), zscore(lag(imp_040900_all, 1))) (biscuit output tracks its own major input purchases (flour, sugar, palm oil, hazelnuts, cocoa, honey) with 1m lag) |
| `dv_mix6raw` | dropped | past |  |  | -0.0099 | -0.0052 | -0.140 | 5 | Derived: mean(prod_it_c1073, prod_es_c107, prod_tr_c1041, prod_de_c108, prod_lv_c102, prod_mk_c10) (raw-level mean of 6 best production indices) |
| `fr_food_index` | dropped | past |  | -0.0025 | -0.0099 | -0.0047 | -0.140 | 28 | Eurostat production index, France, food products (C10) |
| `imp_170114_all` | dropped | past |  |  | -0.0099 | -0.0046 | -0.139 | 7 | French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from all origin countries, t (Comext) |
| `imp_283630_pl` | dropped | past |  | +0.0024 | -0.0099 | -0.0047 | -0.140 | 26 | French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Poland, t (Comext) |
| `dv_haz_tr_lag2` | dropped | past |  |  | -0.0098 | -0.0046 | -0.139 | 9 | Derived: lag(imp_080222_tr, 2) (Hazelnut import tonnage 2 months earlier leads output with a lag) |
| `fr_bakery_index` | dropped | past |  | +0.0008 | -0.0098 | -0.0046 | -0.138 | 30 | Eurostat production index, France, bakery and farinaceous products (C107) |
| `dv_inp6` | dropped | past |  |  | -0.0097 | -0.0046 | -0.137 | 7 | Derived: mean(zscore(imp_110100_all), zscore(imp_170199_all), zscore(imp_151190_all), zscore(imp_080222_all), zscore(imp_180500_all), zscore(imp_040900_all)) (input tonnage composite, no lag) |
| `fr_chocolate_index` | dropped | past |  | -0.0014 | -0.0097 | -0.0045 | -0.137 | 25 | Eurostat production index, France, cocoa, chocolate and confectionery (C1082) |
| `fred_psoybusdm` | dropped | past |  | +0.0006 | -0.0097 | -0.0047 | -0.136 | 20 | Global soybean price, USD/t (FRED PSOYBUSDM) |
| `imp_170199_be` | dropped | past |  | -0.0004 | -0.0097 | -0.0045 | -0.136 | 18 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) |
| `imp_180400_gb` | dropped | past |  |  | -0.0097 | -0.0046 | -0.137 | 7 | French imports of Cocoa butter, fat and oil (HS6 180400) from United Kingdom, t (Comext) |
| `imp_250100_br` | dropped | past |  |  | -0.0097 | -0.0046 | -0.137 | 7 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Brazil, t (Comext) |
| `imp_283630_us` | dropped | past |  | +0.0030 | -0.0097 | -0.0045 | -0.136 | 15 | French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from United States (incl. Navassa Island (part of 'UM') from 1995 -> 2000), t (Comext) |
| `dv_eu5it` | dropped | past |  |  | -0.0096 | -0.0047 | -0.135 | 5 | Derived: mean(zscore(prod_tr_c1041), zscore(prod_de_c108), zscore(prod_lv_c102), zscore(prod_mk_c10), zscore(prod_it_c1073)) (best 4 plus IT biscuits) |
| `imp_110100_pt` | dropped | past |  | -0.0002 | -0.0096 | -0.0044 | -0.135 | 16 | French imports of Wheat or meslin flour (HS6 110100) from Portugal, t (Comext) |
| `prod_fr_c109` | dropped | past |  | -0.0029 | -0.0096 | -0.0045 | -0.135 | 11 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of prepared animal feeds (C109); 2021 = 100 |
| `de_biscuit_index` | dropped | past |  | -0.0026 | -0.0095 | -0.0048 | -0.134 | 43 | Eurostat production index, Germany, rusks and biscuits (C1072) |
| `imp_080222_tr` | dropped | past |  | -0.0019 | -0.0094 | -0.0047 | -0.133 | 20 | French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Türkiye, t (Comext) |
| `imp_170199_ae` | dropped | past |  |  | -0.0094 | -0.0043 | -0.132 | 8 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from United Arab Emirates, t (Comext) |
| `prod_es_c1071` | dropped | past |  | -0.0010 | -0.0094 | -0.0045 | -0.132 | 29 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of bread; manufacture of fresh pastry goods and cakes (C1071); 2021 = 100 |
| `prod_it_c1073` | dropped | past |  | -0.0004 | -0.0094 | -0.0047 | -0.132 | 48 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of macaroni, noodles, couscous and similar farinaceous products (C1073); 2021 = 100 |
| `uv_170114_it` | dropped | past |  | +0.0027 | -0.0094 | -0.0045 | -0.133 | 11 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) |
| `prod_gr_c1072` | dropped | past |  | +0.0014 | -0.0093 | -0.0048 | -0.131 | 9 | Eurostat production index, Greece, Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 |
| `dv_haz_tr_yoy` | dropped | past |  |  | -0.0092 | -0.0043 | -0.130 | 7 | Derived: yoy(imp_080222_tr) (Turkish hazelnut import volume growth as supply-disruption signal for choc-hazelnut biscuit output) |
| `fred_pcocousdm` | dropped | past |  | +0.0059 | -0.0092 | -0.0047 | -0.130 | 10 | Global cocoa price, USD/t (FRED PCOCOUSDM) |
| `fred_psugaisausdm` | dropped | past |  |  | -0.0092 | -0.0042 | -0.129 | 6 | Global sugar price, USD/lb (FRED PSUGAISAUSDM) |
| `prod_it_c101` | dropped | past |  | -0.0015 | -0.0092 | -0.0044 | -0.130 | 11 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Processing and preserving of meat and production of meat products (C101); 2021 = 100 |
| `imp_151190_be` | dropped | past |  | +0.0002 | -0.0091 | -0.0043 | -0.129 | 19 | French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) |
| `uv_230230_be` | dropped | past |  | +0.0022 | -0.0091 | -0.0043 | -0.129 | 15 | Unit value of French imports of Bran, sharps and other residues of wheat, whether or not in the for... (HS6 230230) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `prod_it_c1072` | dropped | past |  | -0.0006 | -0.0090 | -0.0048 | -0.126 | 11 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 |
| `prod_es_c106` | dropped | past |  | -0.0004 | -0.0089 | -0.0042 | -0.125 | 12 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of grain mill products, starches and starch products (C106); 2021 = 100 |
| `prod_fr_c101` | dropped | past |  | +0.0001 | -0.0088 | -0.0044 | -0.124 | 6 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Processing and preserving of meat and production of meat products (C101); 2021 = 100 |
| `prod_it_c106` | dropped | past |  | +0.0002 | -0.0087 | -0.0042 | -0.122 | 10 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of grain mill products, starches and starch products (C106); 2021 = 100 |
| `prod_es_c1072` | dropped | past |  | +0.0006 | -0.0086 | -0.0043 | -0.120 | 11 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 |
| `prod_es_c11` | dropped | past |  | -0.0014 | -0.0086 | -0.0043 | -0.122 | 6 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of beverages (C11); 2021 = 100 |
| `prod_es_c110` | dropped | past |  | -0.0014 | -0.0086 | -0.0043 | -0.122 | 6 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of beverages (C110); 2021 = 100 |
| `prod_it_c10` | dropped | past |  | -0.0015 | -0.0086 | -0.0040 | -0.122 | 6 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of food products (C10); 2021 = 100 |
| `prod_de_c107` | dropped | past |  |  | -0.0085 | -0.0041 | -0.120 | 4 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `prod_it_c107` | dropped | past |  |  | -0.0085 | -0.0043 | -0.120 | 18 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `prod_lv_c107` | dropped | past |  |  | -0.0085 | -0.0041 | -0.120 | 11 | Eurostat production index, Latvia, Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `prod_gr_c107` | dropped | past |  |  | -0.0084 | -0.0043 | -0.119 | 4 | Eurostat production index, Greece, Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `imp_040900_es` | dropped | past |  | -0.0022 | -0.0083 | -0.0037 | -0.117 | 42 | French imports of Natural honey (HS6 040900) from Spain (incl. Canary Islands 'XB' from 1997), t (Comext) |
| `imp_151329_es` | dropped | past |  |  | -0.0083 | -0.0035 | -0.116 | 3 | French imports of Palm kernel and babassu oil and their fractions, whether or not ref... (HS6 151329) from Spain (incl. Canary Islands 'XB' from 1997), t (Comext) |
| `imp_170199_de` | dropped | past |  |  | -0.0083 | -0.0034 | -0.117 | 3 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Germany (incl. German Democratic Republic 'DD' from 1991), t (Comext) |
| `uv_080222_ge` | dropped | past |  | +0.0033 | -0.0083 | -0.0037 | -0.117 | 10 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Georgia, EUR/kg (Comext) |
| `uv_170114_all` | dropped | past |  | +0.0043 | -0.0083 | -0.0036 | -0.117 | 7 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from all origin countries, EUR/kg (Comext) |
| `prod_it_c1061` | dropped | past |  | +0.0002 | -0.0082 | -0.0042 | -0.115 | 6 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of grain mill products (C1061); 2021 = 100 |
| `prod_lt_c107` | dropped | past |  |  | -0.0082 | -0.0040 | -0.116 | 4 | Eurostat production index, Lithuania, Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `dv_es107_yoy` | dropped | past |  | +0.0025 | -0.0081 | -0.0038 | -0.114 | 5 | Derived: yoy(prod_es_c107) (Spanish bakery production growth as a smoother momentum signal for French biscuit demand) |
| `imp_180310_it` | dropped | past |  |  | -0.0081 | -0.0034 | -0.114 | 3 | French imports of Cocoa paste (excl. defatted) (HS6 180310) from Italy (incl. San Marino 'SM' -> 1993), t (Comext) |
| `imp_180500_gb` | dropped | past |  |  | -0.0081 | -0.0037 | -0.113 | 3 | French imports of Cocoa powder, not containing added sugar or other sweetening matter (HS6 180500) from United Kingdom, t (Comext) |
| `prod_es_b08` | dropped | past |  | -0.0006 | -0.0081 | -0.0040 | -0.114 | 7 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Other mining and quarrying (B08); 2021 = 100 |
| `prod_es_c1061` | dropped | past |  | +0.0004 | -0.0081 | -0.0042 | -0.115 | 6 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of grain mill products (C1061); 2021 = 100 |
| `prod_es_c2013` | dropped | past |  | -0.0016 | -0.0081 | -0.0041 | -0.115 | 6 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of other inorganic basic chemicals (C2013); 2021 = 100 |
| `prod_pl_c10` | dropped | past |  | +0.0020 | -0.0081 | -0.0041 | -0.114 | 6 | Eurostat production index, Poland, Manufacture of food products (C10); 2021 = 100 |
| `uv_170114_be` | dropped | past |  | +0.0061 | -0.0080 | -0.0037 | -0.114 | 7 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_170114_nl` | dropped | past |  | +0.0034 | -0.0080 | -0.0037 | -0.112 | 81 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Netherlands, EUR/kg (Comext) |
| `uv_170211_ie` | dropped | past |  | -0.0002 | -0.0080 | -0.0037 | -0.112 | 45 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Ireland (Eire), EUR/kg (Comext) |
| `dv_eu4raw` | dropped | past |  |  | -0.0079 | -0.0041 | -0.112 | 1 | Derived: mean(prod_tr_c1041, prod_de_c108, prod_lv_c102, prod_mk_c10) (raw-level mean of 4 production indices (all base 2021=100, comparable)) |
| `imp_180310_be` | dropped | past |  |  | -0.0079 | -0.0032 | -0.111 | 3 | French imports of Cocoa paste (excl. defatted) (HS6 180310) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) |
| `prod_es_c105` | dropped | past |  | +0.0017 | -0.0079 | -0.0038 | -0.112 | 11 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of dairy products (C105); 2021 = 100 |
| `uv_170211_gb` | dropped | past |  |  | -0.0079 | -0.0037 | -0.111 | 3 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from United Kingdom, EUR/kg (Comext) |
| `imp_080222_it` | dropped | past |  |  | -0.0078 | -0.0032 | -0.110 | 3 | French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Italy (incl. San Marino 'SM' -> 1993), t (Comext) |
| `imp_180500_de` | dropped | past |  |  | -0.0078 | -0.0033 | -0.110 | 3 | French imports of Cocoa powder, not containing added sugar or other sweetening matter (HS6 180500) from Germany (incl. German Democratic Republic 'DD' from 1991), t (Comext) |
| `imp_250100_us` | dropped | past |  |  | -0.0078 | -0.0032 | -0.111 | 3 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from United States (incl. Navassa Island (part of 'UM') from 1995 -> 2000), t (Comext) |
| `imp_291241_all` | dropped | past |  |  | -0.0078 | -0.0036 | -0.109 | 3 | French imports of Vanillin "4-hydroxy-3-methoxybenzaldehyde" (HS6 291241) from all origin countries, t (Comext) |
| `prod_it_c1039` | dropped | past |  | +0.0011 | -0.0078 | -0.0038 | -0.110 | 6 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Other processing and preserving of fruit and vegetables (C1039); 2021 = 100 |
| `uv_170114_br` | dropped | past |  | +0.0062 | -0.0078 | -0.0036 | -0.110 | 5 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Brazil, EUR/kg (Comext) |
| `uv_170219_all` | dropped | past |  | -0.0001 | -0.0078 | -0.0036 | -0.110 | 5 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170219) from all origin countries, EUR/kg (Comext) |
| `uv_250100_ch` | dropped | past |  | +0.0012 | -0.0078 | -0.0036 | -0.111 | 7 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Switzerland (incl. Liechtenstein 'LI' -> 1994), EUR/kg (Comext) |
| `imp_180310_nl` | dropped | past |  |  | -0.0077 | -0.0032 | -0.109 | 3 | French imports of Cocoa paste (excl. defatted) (HS6 180310) from Netherlands, t (Comext) |
| `uv_250100_il` | dropped | past |  |  | -0.0077 | -0.0037 | -0.109 | 3 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Israel (incl. West Bank and Gaza Strip 'XP' -> 1994), EUR/kg (Comext) |
| `prod_fr_c107` | dropped | past |  |  | -0.0076 | -0.0038 | -0.107 | 4 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `uv_040510_dk` | dropped | past |  |  | -0.0076 | -0.0035 | -0.107 | 3 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Denmark, EUR/kg (Comext) |
| `uv_250100_de` | dropped | past |  |  | -0.0076 | -0.0034 | -0.107 | 3 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `uv_250100_za` | dropped | past |  | +0.0003 | -0.0076 | -0.0035 | -0.107 | 7 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from South Africa (incl. Namibia 'NA' -> 1989), EUR/kg (Comext) |
| `uv_291241_de` | dropped | past |  | +0.0017 | -0.0076 | -0.0035 | -0.106 | 5 | Unit value of French imports of Vanillin "4-hydroxy-3-methoxybenzaldehyde" (HS6 291241) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `imp_170219_nl` | dropped | past |  |  | -0.0075 | -0.0031 | -0.105 | 3 | French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170219) from Netherlands, t (Comext) |
| `prod_tr_c107` | dropped | past |  |  | -0.0075 | -0.0037 | -0.106 | 4 | Eurostat production index, Türkiye, Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `uv_110100_jp` | dropped | past |  | +0.0004 | -0.0075 | -0.0035 | -0.105 | 5 | Unit value of French imports of Wheat or meslin flour (HS6 110100) from Japan, EUR/kg (Comext) |
| `uv_170199_cz` | dropped | past |  | +0.0022 | -0.0075 | -0.0033 | -0.106 | 7 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Czechia, EUR/kg (Comext) |
| `uv_170219_nl` | dropped | past |  | +0.0011 | -0.0075 | -0.0033 | -0.105 | 7 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170219) from Netherlands, EUR/kg (Comext) |
| `uv_250100_nl` | dropped | past |  | +0.0037 | -0.0075 | -0.0035 | -0.106 | 7 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Netherlands, EUR/kg (Comext) |
| `uv_250100_pk` | dropped | past |  | +0.0016 | -0.0075 | -0.0035 | -0.105 | 5 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Pakistan, EUR/kg (Comext) |
| `uv_292320_be` | dropped | past |  | +0.0018 | -0.0075 | -0.0035 | -0.106 | 5 | Unit value of French imports of Lecithins and other phosphoaminolipids, whether or not chemically d... (HS6 292320) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `dv_eu8raw` | dropped | past |  |  | -0.0074 | -0.0038 | -0.105 | 1 | Derived: mean(prod_it_c1073, prod_es_c107, prod_tr_c1041, prod_de_c108, prod_lv_c102, prod_mk_c10, prod_es_c1071, prod_it_c1071) (raw-level mean of 8 best production indices) |
| `uv_040510_it` | dropped | past |  | +0.0009 | -0.0074 | -0.0034 | -0.105 | 5 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) |
| `uv_040900_be` | dropped | past |  | +0.0006 | -0.0074 | -0.0036 | -0.104 | 5 | Unit value of French imports of Natural honey (HS6 040900) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_170114_es` | dropped | past |  |  | -0.0074 | -0.0034 | -0.105 | 3 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) |
| `uv_110100_ie` | dropped | past |  |  | -0.0073 | -0.0034 | -0.103 | 3 | Unit value of French imports of Wheat or meslin flour (HS6 110100) from Ireland (Eire), EUR/kg (Comext) |
| `uv_170211_dk` | dropped | past |  | +0.0020 | -0.0073 | -0.0034 | -0.103 | 5 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Denmark, EUR/kg (Comext) |
| `uv_230230_all` | dropped | past |  | -0.0012 | -0.0073 | -0.0034 | -0.103 | 35 | Unit value of French imports of Bran, sharps and other residues of wheat, whether or not in the for... (HS6 230230) from all origin countries, EUR/kg (Comext) |
| `prod_nl_b08` | dropped | past |  | -0.0022 | -0.0072 | -0.0042 | -0.101 | 3 | Eurostat production index, Netherlands, Other mining and quarrying (B08); 2021 = 100 |
| `uv_180400_gb` | dropped | past |  |  | -0.0072 | -0.0037 | -0.101 | 3 | Unit value of French imports of Cocoa butter, fat and oil (HS6 180400) from United Kingdom, EUR/kg (Comext) |
| `uv_292320_nl` | dropped | past |  |  | -0.0072 | -0.0033 | -0.102 | 3 | Unit value of French imports of Lecithins and other phosphoaminolipids, whether or not chemically d... (HS6 292320) from Netherlands, EUR/kg (Comext) |
| `uv_040221_nl` | dropped | past |  | +0.0018 | -0.0071 | -0.0032 | -0.100 | 5 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from Netherlands, EUR/kg (Comext) |
| `uv_283630_pl` | dropped | past |  | +0.0009 | -0.0071 | -0.0033 | -0.100 | 5 | Unit value of French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Poland, EUR/kg (Comext) |
| `fred_poilbreusdm` | dropped | past |  |  | -0.0070 | -0.0034 | -0.099 | 2 | Brent crude oil price, USD/barrel (FRED POILBREUSDM) |
| `prod_fr_c1071` | dropped | past |  |  | -0.0070 | -0.0035 | -0.099 | 1 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of bread; manufacture of fresh pastry goods and cakes (C1071); 2021 = 100 |
| `prod_lt_c102` | dropped | past |  | -0.0032 | -0.0070 | -0.0039 | -0.098 | 3 | Eurostat production index, Lithuania, Processing and preserving of fish, crustaceans and molluscs (C102); 2021 = 100 |
| `uv_151321_nl` | dropped | past |  |  | -0.0070 | -0.0033 | -0.099 | 3 | Unit value of French imports of Crude palm kernel and babassu oil (HS6 151321) from Netherlands, EUR/kg (Comext) |
| `uv_230230_de` | dropped | past |  | +0.0009 | -0.0070 | -0.0033 | -0.098 | 5 | Unit value of French imports of Bran, sharps and other residues of wheat, whether or not in the for... (HS6 230230) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `fred_pngaseuusdm` | dropped | past |  |  | -0.0069 | -0.0032 | -0.098 | 2 | Natural gas price, Europe, USD/MMBtu (FRED PNGASEUUSDM) |
| `prod_fr_c10` | dropped | past |  |  | -0.0069 | -0.0035 | -0.097 | 3 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of food products (C10); 2021 = 100 |
| `prod_it_b08` | dropped | past |  | -0.0028 | -0.0069 | -0.0038 | -0.098 | 3 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Other mining and quarrying (B08); 2021 = 100 |
| `uv_180310_de` | dropped | past |  | +0.0079 | -0.0069 | -0.0033 | -0.097 | 5 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `fred_exuseu` | dropped | past |  |  | -0.0068 | -0.0034 | -0.097 | 2 | Exchange rate, US dollars per euro (FRED EXUSEU) |
| `uv_040221_de` | dropped | past |  | +0.0025 | -0.0068 | -0.0031 | -0.095 | 5 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `uv_040900_hu` | dropped | past |  | +0.0010 | -0.0068 | -0.0031 | -0.097 | 5 | Unit value of French imports of Natural honey (HS6 040900) from Hungary, EUR/kg (Comext) |
| `weekdays` | dropped | known |  | +0.0017 | -0.0068 | -0.0032 | -0.097 | 25 | Number of weekdays (Mon-Fri) in the month |
| `fred_psunousdm` | dropped | past |  |  | -0.0067 | -0.0033 | -0.095 | 2 | Global sunflower oil price, USD/t (FRED PSUNOUSDM) |
| `uv_180500_be` | dropped | past |  |  | -0.0067 | -0.0035 | -0.095 | 3 | Unit value of French imports of Cocoa powder, not containing added sugar or other sweetening matter (HS6 180500) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `dv_conf_yoy` | dropped | past |  |  | -0.0066 | -0.0031 | -0.094 | 1 | Derived: yoy(ext_consumers_confidence_indicator_and_surve) (consumer confidence momentum as demand signal) |
| `dv_haz_uv_yoy` | dropped | past |  |  | -0.0066 | -0.0031 | -0.094 | 1 | Derived: yoy(uv_080222_tr) (Hazelnut import unit-value growth signals cost shock pass-through to production) |
| `ext_consumers_confidence_indicator_and_surve` | dropped | past |  | +0.0033 | -0.0066 | -0.0031 | -0.094 | 2 | Consumers confidence indicator and survey results - monthly data (EI_BSCO_M) (Eurostat (European Commission)); Balance (percentage points); monthly; fetched by the web agent from ec.europa.eu |
| `uv_180100_nl` | dropped | past |  | +0.0065 | -0.0066 | -0.0035 | -0.094 | 5 | Unit value of French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from Netherlands, EUR/kg (Comext) |
| `fred_pfoodindexm` | dropped | past |  |  | -0.0065 | -0.0032 | -0.091 | 2 | Global food price index (FRED PFOODINDEXM) |
| `fred_pmaizmtusdm` | dropped | past |  |  | -0.0065 | -0.0032 | -0.093 | 2 | Global maize price, USD/t (FRED PMAIZMTUSDM) |
| `prod_pt_c20` | dropped | past |  | +0.0019 | -0.0065 | -0.0037 | -0.092 | 3 | Eurostat production index, Portugal, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `ext_fao_food_price_index_nominal_indices_fro` | dropped | past |  |  | -0.0064 | -0.0032 | -0.091 | 2 | FAO Food Price Index (Nominal indices from 1990 onwards, monthly) (Food and Agriculture Organization of the United...); Index (2014-2016=100 baseline); monthly; fetched by the web agent from www.fao.org |
| `fred_proilusdm` | dropped | past |  |  | -0.0064 | -0.0032 | -0.091 | 2 | Global rapeseed oil price, USD/t (FRED PROILUSDM) |
| `prod_tr_c1051` | dropped | past |  | +0.0009 | -0.0064 | -0.0036 | -0.089 | 3 | Eurostat production index, Türkiye, Operation of dairies and cheese making (C1051); 2021 = 100 |
| `fred_pbarlusdm` | dropped | past |  |  | -0.0063 | -0.0031 | -0.089 | 2 | Global barley price, USD/t (FRED PBARLUSDM) |
| `prod_tr_c1073` | dropped | past |  | +0.0014 | -0.0063 | -0.0036 | -0.089 | 3 | Eurostat production index, Türkiye, Manufacture of macaroni, noodles, couscous and similar farinaceous products (C1073); 2021 = 100 |
| `dv_cyoyo6` | dropped | past |  |  | -0.0061 | -0.0028 | -0.087 | 1 | Derived: mean(yoy(prod_it_c1073), yoy(prod_es_c107), yoy(prod_tr_c1041), yoy(prod_de_c108), yoy(prod_lv_c102), yoy(prod_mk_c10)) (composite of yoy growth of 6 best prod indices) |
| `prod_de_c1073` | dropped | past |  | -0.0022 | -0.0061 | -0.0031 | -0.085 | 3 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of macaroni, noodles, couscous and similar farinaceous products (C1073); 2021 = 100 |
| `dv_inp_new` | dropped | past |  | +0.0006 | -0.0060 | -0.0029 | -0.085 | 2 | Derived: mean(zscore(imp_151190_be), zscore(imp_170199_be), zscore(imp_110100_pt), zscore(fred_psoybusdm)) (composite of BOM-relevant input flows (palm oil BE, sugar BE, wheat flour PT, soy price) as one supply-cost signal) |
| `fred_ppoilusdm` | dropped | past |  |  | -0.0060 | -0.0029 | -0.085 | 2 | Global palm oil price, USD/t (FRED PPOILUSDM) |
| `prod_lt_c104` | dropped | past |  | +0.0008 | -0.0060 | -0.0030 | -0.085 | 3 | Eurostat production index, Lithuania, Manufacture of vegetable and animal oils and fats (C104); 2021 = 100 |
| `fred_pwheamtusdm` | dropped | past |  |  | -0.0059 | -0.0028 | -0.083 | 2 | Global wheat price, USD/t (FRED PWHEAMTUSDM) |
| `prod_cz_c10` | dropped | past |  | -0.0001 | -0.0059 | -0.0034 | -0.084 | 3 | Eurostat production index, Czechia, Manufacture of food products (C10); 2021 = 100 |
| `dv_eu4yoy` | dropped | past |  |  | -0.0058 | -0.0026 | -0.082 | 1 | Derived: mean(yoy(prod_tr_c1041), yoy(prod_de_c108), yoy(prod_lv_c102), yoy(prod_mk_c10)) (yoy composite of best 4) |
| `prod_dk_c10` | dropped | past |  | +0.0000 | -0.0058 | -0.0030 | -0.082 | 3 | Eurostat production index, Denmark, Manufacture of food products (C10); 2021 = 100 |
| `prod_pt_c11` | dropped | past |  | -0.0028 | -0.0057 | -0.0027 | -0.081 | 3 | Eurostat production index, Portugal, Manufacture of beverages (C11); 2021 = 100 |
| `dv_cocoa_uv_idx` | dropped | past |  |  | -0.0055 | -0.0025 | -0.078 | 1 | Derived: mean(zscore(uv_180100_all), zscore(uv_180310_all), zscore(uv_180620_all), zscore(uv_180500_all)) (composite of cocoa-product import unit values (beans, butter, powder) as one processing-cost signal for fat-reduced cocoa flows) |
| `dv_hazel_uv_idx` | dropped | past |  |  | -0.0055 | -0.0025 | -0.078 | 1 | Derived: mean(zscore(uv_080222_ge), zscore(uv_080222_tr), zscore(uv_080222_all)) (composite of hazelnut import unit values by origin (Germany, Turkey, all) as one hazelnut cost signal) |
| `dv_vol_idx` | dropped | past |  |  | -0.0055 | -0.0025 | -0.078 | 1 | Derived: mean(zscore(imp_151110_all), zscore(imp_170199_all)) (composite of palm oil and sugar import tonnage as one input-volume/tightness signal) |
| `prod_it_b089` | dropped | past |  | -0.0001 | -0.0053 | -0.0029 | -0.074 | 3 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Mining and quarrying n.e.c. (B089); 2021 = 100 |
| `prod_it_c1083` | dropped | past |  | +0.0000 | -0.0048 | -0.0031 | -0.068 | 3 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Processing of tea and coffee (C1083); 2021 = 100 |
| `prod_cz_c11` | dropped | past |  | -0.0027 | -0.0045 | -0.0021 | -0.063 | 3 | Eurostat production index, Czechia, Manufacture of beverages (C11); 2021 = 100 |
| `prod_it_c103` | dropped | past |  | +0.0008 | -0.0045 | -0.0028 | -0.063 | 3 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Processing and preserving of fruit and vegetables (C103); 2021 = 100 |
| `prod_it_c102` | dropped | past |  | -0.0018 | -0.0044 | -0.0025 | -0.061 | 3 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Processing and preserving of fish, crustaceans and molluscs (C102); 2021 = 100 |
| `imp_080222_all` | dropped | past |  | -0.0021 | -0.0027 | -0.0012 | -0.038 | 34 | French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from all origin countries, t (Comext) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-08, final holdout). 3 backtest run(s) in this context, 2 distinct frozen config(s); latest run 2026-12-05 14:43 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b08ff669e64eac8874bb30ee6b88ede5).

Note: this backtest predates the current frozen config (frozen 2026-12-08 00:39 UTC); its `timestral_vibe` row used the variables listed below, not the current ones. It has not been re-run.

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
| previous | 2026-12-05 13:21 | wape | working_days_fr,de_biscuit_index | 25 | 0 | 0.0579 | 0.0391 | 0.818 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/5a126ea1d9c909e7f4dbb300d6c4c064) |
| previous | 2026-12-07 23:04 | wape | working_days_fr | 323 | 2 | 0.0587 | 0.0396 | 0.829 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/4c68343319e9351988bcf10c8d5f9bc8) |
| previous | 2026-12-07 23:32 | wape | working_days_fr | 289 | 2 | 0.0587 | 0.0396 | 0.829 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/a05356cb7115bcc310d86664ba3afe29) |
| previous | 2026-12-07 23:58 | wape | working_days_fr | 313 | 2 | 0.0587 | 0.0396 | 0.829 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/c763f94e22f6a595da0953896dbfd221) |
| current | 2026-12-08 00:39 | wape | working_days_fr | 105 | 3 | 0.0587 | 0.0396 | 0.829 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/98e99e9f71557735945eb95ddbdd4d9d) |

Current vs previous config on the validation folds: WAPE +0.0000, WQL +0.0000, MASE +0.000 (negative = the current config is better).

#### Candidate catalogue and pre-screening

Catalogue: 749 series (imp 277, prod 247, uv 207, fred 13, ext 5; prod = production indices, imp = imports in tonnes, uv = import unit values, fred = commodity prices / FX, ext = fetched by the web agent).
Screening (`bp screen-vars`, 2026-12-08 00:32 UTC): 789 candidates x 1 scope(s), YoY rank correlation at usable lags, data before 2024-09 only (earliest validation fold); top 15 kept per scope. With this many comparisons the top of the list holds chance correlations: only validation decides.

| rank | candidate (scope all) | score | r | lag | n | status |
|---:|---|---:|---:|---:|---:|---|
| 1 | `imp_283630_pl` | 0.409 | +0.409 | 3 | 101 | dropped |
| 2 | `imp_170199_all` | 0.399 | +0.399 | 5 | 99 | dropped |
| 3 | `dv_cocoa_yoy` | 0.388 | -0.388 | 6 | 86 | dropped |
| 4 | `uv_250100_mg` | 0.387 | +0.387 | 7 | 93 | dropped |
| 5 | `dv_cimp` | 0.382 | -0.382 | 4 | 89 | dropped |
| 6 | `dv_eu_prod_comp` | 0.381 | -0.381 | 7 | 86 | dropped |
| 7 | `dv_haz_tr_yoy` | 0.376 | -0.376 | 6 | 86 | dropped |
| 8 | `dv_eu4raw` | 0.365 | -0.365 | 7 | 97 | dropped |
| 9 | `imp_291241_it` | 0.360 | +0.360 | 8 | 96 | dropped |
| 10 | `dv_mix8` | 0.358 | -0.358 | 7 | 86 | dropped |
| 11 | `dv_haz_tr_lag2` | 0.355 | -0.355 | 4 | 98 | dropped |
| 12 | `imp_080222_tr` | 0.355 | -0.355 | 6 | 98 | dropped |
| 13 | `imp_170211_ie` | 0.355 | -0.355 | 7 | 97 | dropped |
| 14 | `prod_es_c107` | 0.354 | +0.354 | 3 | 101 | dropped |
| 15 | `imp_151190_be` | 0.352 | +0.352 | 8 | 96 | dropped |

Catalogue series tested by the tuner: 162 (0 retained).

#### Web agent (H) calls by the tuner (latest tuning run)

3 call(s): fetch-series 2, discover 1

| tool | status | request | result |
|---|---|---|---|
| fetch-series | ok | Monthly consumer confidence indicator for France (household sentiment survey), downloadable as CSV from an official statistics API such as INSEE or Eurostat, be | ext_consumers_confidence_indicator_and_surve |
| discover | ok | Dated events or outlooks announced in 2024-2026 that affect European food manufacturing demand or supply (retail demand outlooks, regulatory changes, commodity  | 4 signal(s) |
| fetch-series | error | Monthly retail trade volume or retail sales index for France or the euro area (e.g. Eurostat sts or Comext-adjacent), as a directly downloadable CSV via an offi | FetchError: file larger than 20 MB |

**Series fetched by the web agent** (any session; status for this target):

| name | dataset | source | months | lag | status |
|---|---|---|---|---:|---|
| `ext_producer_price_index_by_commodity_proces` | Producer Price Index by Commodity: Processed Foods and Feeds (U.S. Bureau of Labor Statistic) | https://fred.stlouisfed.org/series/WPU0252 | 2015-01..2026-10 | 1 | not tried |
| `ext_gistemp_v4_global_mean_surface_temperatu` | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-O (NASA Goddard Institute for Spa) | https://data.giss.nasa.gov/gistemp/ | 2015-01..2026-10 | 1 (default) | not tried |
| `ext_fao_food_price_index_nominal_indices_fro` | FAO Food Price Index (Nominal indices from 1990 onwards, mon (Food and Agriculture Organizat) | https://www.fao.org/worldfoodsituation/foodpricesindex | 2015-01..2026-11 | 1 | dropped |
| `ext_frankfurter_eur_try_exchange_rates` | Frankfurter — EUR/TRY exchange rates (Frankfurter (open-source proje) | https://frankfurter.dev/ | 2015-01..2026-12 | 1 (default) | not tried |
| `ext_consumers_confidence_indicator_and_surve` | Consumers confidence indicator and survey results - monthly  (Eurostat (European Commission)) |  | 2015-02..2026-11 | 1 (default) | dropped |

## price

**Backtest runs per window** (every run is kept; the one-run rule ended with the hackathon):

| window | kind | runs |
|---|---|---:|
| 2026-03..2026-08 | final holdout | 3 |

**Validation folds, by context start** (mean over the folds; MASE is scaled by each series' in-context seasonal-naive error, so it is not strictly comparable across context lengths):

| context from | criterion | retained | baseline WAPE | baseline WQL | baseline MASE | frozen WAPE | frozen WQL | frozen MASE |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 2015-01 (current) | wape | - | 0.2104 | 0.1414 | 0.975 | 0.2104 | 0.1414 | 0.975 |
| 2023-01 (previous) | wape | cocoa_price, wheat_price, palm_oil_price |  |  |  |  |  |  |

### Current context: history from 2015-01

- **Retained variables**: (none: history only)
- **Tuning criterion**: `wape` (mean over the validation folds 2024-09, 2025-03, 2025-09), min gain 0.003
- **Frozen on**: 2026-12-08 00:17 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-28M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 1872 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.2104, WQL 0.1414, MASE 0.975
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/53c2b7cabcacdf41d3b3a56ade325673) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/e478755e5c44b11c5f70e9b1e1127a03)

**Rationale (frozen)**

> [source=auto] Vibe stopped (turn_limit) without freezing; automatic freeze of history only: no set of the session passes the margin rule: kept nothing; validation wape 0.2104 vs history only 0.2104. Best set seen (not compliant): dv_rel_price,dv_own_uv_rm3,dv_mega_uv,dv_own_uv,dv_cocoa_spread,dv_own_uv_z (0.1953).

#### Variables studied (191)

Δ alone = the variable as the only covariate, on the tuning criterion `wape` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (wape) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `dv_cocoa_spread` | dropped | past |  | -0.0045 | -0.0151 | -0.0103 | -0.068 | 101 | Derived: ratio(uv_180500_all, uv_180100_all) (cocoa powder vs beans UV spread: processing margin signal for fat-reduced cocoa flows) |
| `dv_mega_uv` | dropped | past |  | -0.0024 | -0.0151 | -0.0103 | -0.068 | 308 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all) (single composite: each flow's own market UV plus all-origin UVs of cocoa products, hazelnuts and palm oil, one input-cost signal) |
| `dv_own_uv` | dropped | past |  | -0.0070 | -0.0151 | -0.0103 | -0.068 | 856 | Derived: per_flow(uv_{hs6}_all) (each flow gets the all-origin unit value of its own HS6 product: own-market price level for every material) |
| `dv_own_uv_rm3` | dropped | past |  | -0.0076 | -0.0151 | -0.0103 | -0.068 | 422 | Derived: rolling_mean(per_flow(uv_{hs6}_all), 3) (smoothed own-market UV per flow) |
| `dv_own_uv_z` | dropped | past |  | -0.0049 | -0.0151 | -0.0103 | -0.068 | 114 | Derived: zscore(per_flow(uv_{hs6}_all)) (own-market UV deviation from its own past) |
| `dv_rel_price` | dropped | past |  | -0.0037 | -0.0151 | -0.0103 | -0.068 | 241 | Derived: ratio(own_unit_price, per_flow(uv_{hs6}_all)) (hypothesis: a supplier's volume depends on its price relative to the average import price of the same product (origin competitiveness)) |
| `dv_self_uv_lag` | dropped | past |  | -0.0006 | -0.0149 | -0.0096 | -0.068 | 73 | Derived: per_flow(uv_{hs6}_{country}) (each flow's own public import unit value from its own origin (lagged by publication delay) as autoregressive anchor) |
| `dv_market_yoy` | dropped | past |  |  | -0.0146 | -0.0100 | -0.060 | 190 | Derived: yoy(hs6_total_imports) |
| `dv_own_price_yoy` | dropped | past |  | +0.0013 | -0.0146 | -0.0097 | -0.055 | 18 | Derived: yoy(own_unit_price) |
| `dv_w_uv3` | dropped | past |  | -0.0020 | -0.0146 | -0.0102 | -0.066 | 81 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_080222_ge, uv_151110_all) (compact composite: own UV + cocoa beans + hazelnut + palm UV) |
| `fred_pbarlusdm` | dropped | past |  | -0.0003 | -0.0145 | -0.0103 | -0.064 | 88 | Global barley price, USD/t (FRED PBARLUSDM) |
| `uv_080222_ge` | dropped | past |  | -0.0010 | -0.0145 | -0.0100 | -0.063 | 57 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Georgia, EUR/kg (Comext) |
| `dv_own_uv_yoy` | dropped | past |  | +0.0017 | -0.0144 | -0.0100 | -0.060 | 42 | Derived: yoy(per_flow(uv_{hs6}_all)) (yoy growth of each flow's own all-origin import UV: momentum of its own market) |
| `dv_hazel_spread` | dropped | past |  |  | -0.0143 | -0.0099 | -0.060 | 4 | Derived: ratio(uv_080222_all, uv_080222_tr) (all-origin vs Turkey hazelnut UV: origin premium signal for hazelnut flows) |
| `dv_hazel_lvl` | dropped | past |  | -0.0001 | -0.0142 | -0.0098 | -0.064 | 22 | Derived: mean(uv_080222_ge, uv_080222_tr, uv_080222_all) (raw-level composite of hazelnut import UVs by origin) |
| `ext_fao_food_price_index_nominal_indices_fro` | dropped | past |  | +0.0020 | -0.0142 | -0.0103 | -0.066 | 28 | FAO Food Price Index (Nominal indices from 1990 onwards, monthly) (Food and Agriculture Organization of the United...); Index (2014-2016=100 baseline); monthly; fetched by the web agent from www.fao.org |
| `dv_meta2` | dropped | past |  |  | -0.0141 | -0.0100 | -0.062 | 8 | Derived: mean(zscore(dv_eu_prod_comp), zscore(dv_haz_uv_yoy), zscore(dv_cocoa_yoy)) (momentum composite plus hazelnut/cocoa cost-shock signals) |
| `dv_mkt_uv` | dropped | past |  | -0.0031 | -0.0141 | -0.0097 | -0.066 | 22 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all) (market UV composite of cocoa products, hazelnuts, palm oil (no own-flow term) to complement dv_own_uv) |
| `dv_vol_idx` | dropped | past |  | +0.0005 | -0.0141 | -0.0097 | -0.067 | 21 | Derived: mean(zscore(imp_151110_all), zscore(imp_170199_all)) (composite of palm oil and sugar import tonnage as one input-volume/tightness signal) |
| `dv_w_uv2` | dropped |  |  | -0.0052 | -0.0139 | -0.0094 | -0.064 | 200 | (no longer in the registry) |
| `imp_170199_all` | dropped | past |  | +0.0013 | -0.0139 | -0.0098 | -0.069 | 444 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, t (Comext) |
| `dv_w_uv1` | dropped |  |  | -0.0027 | -0.0137 | -0.0090 | -0.061 | 8 | (no longer in the registry) |
| `dv_w_uv5` | dropped |  |  | -0.0047 | -0.0137 | -0.0089 | -0.061 | 16 | (no longer in the registry) |
| `fred_exuseu` | dropped | past |  | +0.0015 | -0.0137 | -0.0101 | -0.060 | 10 | Exchange rate, US dollars per euro (FRED EXUSEU) |
| `fred_proilusdm` | dropped | past |  | +0.0019 | -0.0137 | -0.0100 | -0.066 | 22 | Global rapeseed oil price, USD/t (FRED PROILUSDM) |
| `dv_w_uv4` | dropped |  |  | -0.0037 | -0.0136 | -0.0089 | -0.062 | 6 | (no longer in the registry) |
| `dv_other_big` | dropped | past |  | +0.0012 | -0.0135 | -0.0088 | -0.058 | 9 | Derived: mean(uv_080222_ge, uv_080222_tr, uv_080222_all, uv_151110_all, zscore(imp_151110_all), zscore(imp_170199_all)) (non-cocoa composite: hazelnut UVs by origin, palm oil UV, normalized palm/sugar import tonnage) |
| `uv_151110_all` | dropped | past |  | +0.0015 | -0.0135 | -0.0097 | -0.067 | 36 | Unit value of French imports of Crude palm oil (HS6 151110) from all origin countries, EUR/kg (Comext) |
| `uv_180100_all` | dropped | past |  | -0.0020 | -0.0135 | -0.0088 | -0.061 | 18 | Unit value of French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from all origin countries, EUR/kg (Comext) |
| `dv_vol_lvl` | dropped | past |  | +0.0003 | -0.0133 | -0.0094 | -0.064 | 22 | Derived: mean(imp_151110_all, imp_170199_all) (raw-level composite of palm oil and sugar import tonnes) |
| `dv_w_uv6` | dropped |  |  | -0.0025 | -0.0133 | -0.0089 | -0.061 | 6 | (no longer in the registry) |
| `uv_040210_all` | dropped | past |  | +0.0037 | -0.0133 | -0.0097 | -0.065 | 25 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) |
| `dv_mega_mix` | dropped | past |  | +0.0014 | -0.0131 | -0.0090 | -0.060 | 10 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_180310_all, uv_180620_all, uv_080222_all, uv_151110_all, zscore(imp_151110_all), zscore(imp_170199_all)) (single composite: own market UV plus cocoa/hazel/palm UVs plus normalized import tonnage of palm oil and sugar) |
| `cocoa_price_record_surge` | dropped | known |  | -0.0007 | -0.0130 | -0.0092 | -0.060 | 60 | Cocoa prices surged to a record $10.75/kg in January 2025, the largest increase in over six decades, driven by poor weather in West Africa and Cacao swollen shoot virus, raising costs for European fat-reduced cocoa powder producers. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2025-02-06, source: h-agent) |
| `imp_151110_all` | dropped | past |  | -0.0004 | -0.0130 | -0.0098 | -0.069 | 377 | French imports of Crude palm oil (HS6 151110) from all origin countries, t (Comext) |
| `uv_080222_ge@hazelnuts` | dropped | past | yes | -0.0025 | -0.0130 | -0.0098 | -0.063 | 274 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Georgia, EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_151110_all@palm_oil` | dropped | past | yes | -0.0012 | -0.0130 | -0.0098 | -0.069 | 242 | Unit value of French imports of Crude palm oil (HS6 151110) from all origin countries, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_180100_all@fat_reduced_cocoa` | dropped | past | yes | -0.0029 | -0.0130 | -0.0098 | -0.069 | 417 | Unit value of French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from all origin countries, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_180310_all@fat_reduced_cocoa` | dropped | past | yes | -0.0024 | -0.0130 | -0.0098 | -0.069 | 427 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from all origin countries, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_180620_all@fat_reduced_cocoa` | dropped | past | yes | -0.0028 | -0.0130 | -0.0098 | -0.069 | 298 | Unit value of French imports of Chocolate and other food preparations containing cocoa, in blocks,... (HS6 180620) from all origin countries, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `palm_oil_supply_constraints_2025` | dropped | known |  | +0.0008 | -0.0129 | -0.0087 | -0.059 | 13 | MARC Ratings forecast crude palm oil prices to rise to RM4,600/tonne in 2025 due to supply-side challenges including weather disruptions in Malaysia and reduced exports from Indonesia, affecting palm oil and palm kernel oil costs for European manufacturers. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2024-12-20, source: h-agent) |
| `dv_x8` | dropped | past |  | +0.0006 | -0.0128 | -0.0087 | -0.057 | 7 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_080222_ge, uv_080222_tr, uv_151110_all, zscore(imp_170199_all), zscore(imp_151110_all)) (market composite with hazelnut origins and palm/sugar tonnage) |
| `turkey_april_frost_hazelnut_crop_damage` | dropped | known |  | -0.0004 | -0.0128 | -0.0091 | -0.057 | 20 | Severe frost in April 2025 devastated Turkey's hazelnut crops across 36 provinces, driving wholesale prices up 34% and disrupting global confectionery supply chains. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2025-08-10, source: h-agent) |
| `uv_180100_ec@fat_reduced_cocoa` | dropped | past | yes |  | -0.0128 | -0.0097 | -0.056 | 11 | Unit value of French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from Ecuador, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_170199_mu@cane_sugar` | dropped | past | yes |  | -0.0127 | -0.0097 | -0.058 | 11 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Mauritius, EUR/kg (Comext) [only for the cane_sugar series] |
| `cocoa_price` | dropped | past |  | -0.0011 | -0.0126 | -0.0083 | -0.068 | 266 | Global cocoa price, USD/t (FRED PCOCOUSDM) |
| `dv_haz_uv_yoy` | dropped | past |  |  | -0.0126 | -0.0088 | -0.061 | 8 | Derived: yoy(uv_080222_tr) (Hazelnut import unit-value growth signals cost shock pass-through to production) |
| `dv_mkt_uv2` | dropped | past |  | -0.0021 | -0.0126 | -0.0085 | -0.059 | 7 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_tr, uv_151110_all) (same with Turkey hazelnut UV instead of Germany) |
| `dv_x7` | dropped | past |  | -0.0018 | -0.0126 | -0.0087 | -0.058 | 14 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all, zscore(imp_170199_all)) (market composite incl sugar tonnage to complement own UV) |
| `imp_151321_all` | dropped | past |  | +0.0002 | -0.0126 | -0.0096 | -0.069 | 105 | French imports of Crude palm kernel and babassu oil (HS6 151321) from all origin countries, t (Comext) |
| `imp_180100_all` | dropped | past |  | +0.0046 | -0.0126 | -0.0096 | -0.069 | 168 | French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from all origin countries, t (Comext) |
| `uv_040210_all@milk_powder` | dropped | past | yes | -0.0007 | -0.0126 | -0.0095 | -0.069 | 147 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) [only for the milk_powder series] |
| `uv_040510_all@milk_powder` | dropped | past | yes | -0.0011 | -0.0126 | -0.0083 | -0.069 | 110 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from all origin countries, EUR/kg (Comext) [only for the milk_powder series] |
| `uv_080222_all@hazelnuts` | dropped | past | yes | -0.0014 | -0.0126 | -0.0095 | -0.069 | 196 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from all origin countries, EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_110811_all@wheat_flour` | dropped | past | yes | -0.0009 | -0.0126 | -0.0096 | -0.055 | 25 | Unit value of French imports of Wheat starch (HS6 110811) from all origin countries, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_151110_all@palm_kernel_oil` | dropped | past | yes | -0.0019 | -0.0126 | -0.0083 | -0.069 | 195 | Unit value of French imports of Crude palm oil (HS6 151110) from all origin countries, EUR/kg (Comext) [only for the palm_kernel_oil series] |
| `uv_170199_all@cane_sugar` | dropped | past | yes |  | -0.0126 | -0.0096 | -0.055 | 11 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, EUR/kg (Comext) [only for the cane_sugar series] |
| `uv_170199_all@sugar` | dropped | past | yes | -0.0011 | -0.0126 | -0.0096 | -0.055 | 27 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, EUR/kg (Comext) [only for the sugar series] |
| `uv_180500_all@fat_reduced_cocoa` | dropped | past | yes | -0.0023 | -0.0126 | -0.0096 | -0.069 | 238 | Unit value of French imports of Cocoa powder, not containing added sugar or other sweetening matter (HS6 180500) from all origin countries, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_040510_pt@hazelnuts` | dropped | past | yes |  | -0.0125 | -0.0088 | -0.048 | 5 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Portugal, EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_110811_be@wheat_flour` | dropped | past | yes |  | -0.0125 | -0.0096 | -0.054 | 11 | Unit value of French imports of Wheat starch (HS6 110811) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_180100_gh@fat_reduced_cocoa` | dropped | past | yes |  | -0.0125 | -0.0095 | -0.055 | 11 | Unit value of French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from Ghana, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `dv_hazel_uv_idx` | dropped | past |  | +0.0015 | -0.0124 | -0.0078 | -0.059 | 17 | Derived: mean(zscore(uv_080222_ge), zscore(uv_080222_tr), zscore(uv_080222_all)) (composite of hazelnut import unit values by origin (Germany, Turkey, all) as one hazelnut cost signal) |
| `dv_cocoa_big` | dropped | past |  | -0.0015 | -0.0123 | -0.0075 | -0.062 | 6 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_180100_ec, uv_180100_gh, cocoa_price) (broad cocoa cost composite: all-origin UVs of beans/butter/powder/paste plus selected origin UVs and the global cocoa price) |
| `fred_pwheamtusdm` | dropped | past |  |  | -0.0123 | -0.0093 | -0.059 | 11 | Global wheat price, USD/t (FRED PWHEAMTUSDM) |
| `uv_040510_all@hazelnuts` | dropped | past | yes |  | -0.0123 | -0.0085 | -0.048 | 5 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from all origin countries, EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_151190_all@palm_oil` | dropped | past | yes | -0.0009 | -0.0123 | -0.0085 | -0.050 | 11 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from all origin countries, EUR/kg (Comext) [only for the palm_oil series] |
| `hs6_total_imports` | dropped | past | yes | +0.0023 | -0.0122 | -0.0092 | -0.069 | 197 | Per flow: total French imports of the flow's product (HS6 code) from all origin countries, tonnes (market size and substitution between origins; Comext) |
| `prod_tr_b08@hazelnuts` | dropped | past | yes |  | -0.0122 | -0.0091 | -0.054 | 11 | Eurostat production index, Türkiye, Other mining and quarrying (B08); 2021 = 100 [only for the hazelnuts series] |
| `uv_110811_de@wheat_flour` | dropped | past | yes |  | -0.0122 | -0.0085 | -0.047 | 5 | Unit value of French imports of Wheat starch (HS6 110811) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_110811_it@wheat_flour` | dropped | past | yes |  | -0.0122 | -0.0085 | -0.047 | 5 | Unit value of French imports of Wheat starch (HS6 110811) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_170199_be@cane_sugar` | dropped | past | yes |  | -0.0122 | -0.0084 | -0.046 | 5 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) [only for the cane_sugar series] |
| `uv_180500_nl@fat_reduced_cocoa` | dropped | past | yes |  | -0.0122 | -0.0084 | -0.048 | 5 | Unit value of French imports of Cocoa powder, not containing added sugar or other sweetening matter (HS6 180500) from Netherlands, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_180620_ci@fat_reduced_cocoa` | dropped | past | yes |  | -0.0122 | -0.0094 | -0.053 | 11 | Unit value of French imports of Chocolate and other food preparations containing cocoa, in blocks,... (HS6 180620) from Côte d’Ivoire (Ivory Coast), EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_283630_tr@wheat_flour` | dropped | past | yes |  | -0.0122 | -0.0085 | -0.047 | 5 | Unit value of French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Türkiye, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_151190_it@fat_reduced_cocoa` | dropped | past | yes |  | -0.0121 | -0.0082 | -0.047 | 5 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_180310_es@fat_reduced_cocoa` | dropped | past | yes |  | -0.0121 | -0.0083 | -0.046 | 5 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_151321_all@fat_reduced_cocoa` | dropped | past | yes |  | -0.0119 | -0.0078 | -0.045 | 5 | Unit value of French imports of Crude palm kernel and babassu oil (HS6 151321) from all origin countries, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_180310_cm@hazelnuts` | dropped | past | yes |  | -0.0119 | -0.0093 | -0.054 | 11 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from Cameroon, EUR/kg (Comext) [only for the hazelnuts series] |
| `fred_pmaizmtusdm` | dropped | past |  |  | -0.0118 | -0.0092 | -0.060 | 11 | Global maize price, USD/t (FRED PMAIZMTUSDM) |
| `uv_080222_tr@hazelnuts` | dropped | past | yes | -0.0002 | -0.0118 | -0.0091 | -0.053 | 13 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Türkiye, EUR/kg (Comext) [only for the hazelnuts series] |
| `palm_oil_price` | dropped | past |  | +0.0014 | -0.0115 | -0.0085 | -0.060 | 12 | Global palm oil price, USD/t (FRED PPOILUSDM) |
| `dv_cocoa_uv_idx` | dropped | past |  | +0.0031 | -0.0114 | -0.0082 | -0.055 | 17 | Derived: mean(zscore(uv_180100_all), zscore(uv_180310_all), zscore(uv_180620_all), zscore(uv_180500_all)) (composite of cocoa-product import unit values (beans, butter, powder) as one processing-cost signal for fat-reduced cocoa flows) |
| `dv_hazel_yoy_idx` | dropped | past |  | +0.0042 | -0.0114 | -0.0079 | -0.054 | 10 | Derived: mean(yoy(uv_080222_ge), yoy(uv_080222_tr), yoy(uv_080222_all)) (yoy composite of hazelnut import UVs) |
| `uv_180310_all@hazelnuts` | dropped | past | yes |  | -0.0114 | -0.0080 | -0.046 | 5 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from all origin countries, EUR/kg (Comext) [only for the hazelnuts series] |
| `wheat_price` | dropped | past |  | +0.0024 | -0.0113 | -0.0082 | -0.052 | 12 | Global wheat price, USD/t (FRED PWHEAMTUSDM) |
| `fred_pfoodindexm` | dropped | past |  | +0.0015 | -0.0112 | -0.0083 | -0.054 | 16 | Global food price index (FRED PFOODINDEXM) |
| `dv_cocoa_lvl` | dropped | past |  | +0.0007 | -0.0110 | -0.0068 | -0.053 | 22 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all) (raw-level composite of cocoa product import UVs) |
| `uv_080222_tr` | dropped | past |  |  | -0.0109 | -0.0078 | -0.048 | 8 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Türkiye, EUR/kg (Comext) |
| `uv_151110_be` | dropped | past |  | +0.0017 | -0.0109 | -0.0079 | -0.059 | 17 | Unit value of French imports of Crude palm oil (HS6 151110) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `matched_sector_origin` | dropped | past | yes | +0.0027 | -0.0108 | -0.0077 | -0.047 | 14 | Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country (supply-side activity where the goods come from); missing (masked) when Eurostat does not cover that country |
| `uv_151190_all` | dropped | past |  | +0.0013 | -0.0105 | -0.0074 | -0.051 | 21 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from all origin countries, EUR/kg (Comext) |
| `ext_frankfurter_eur_try_exchange_rates@hazelnuts` | dropped | past | yes |  | -0.0104 | -0.0072 | -0.040 | 1 | Frankfurter — EUR/TRY exchange rates (Frankfurter (open-source project by Hakan Ensar...); Turkish lira per euro (TRY per EUR); daily; fetched by the web agent from frankfurter.dev [only for the hazelnuts series] |
| `matched_sector_fr` | dropped | past | yes | +0.0022 | -0.0103 | -0.0070 | -0.049 | 14 | Per flow: Eurostat production index in France of the flow's own material sector (NACE code from the materials master data, e.g. dairy for milk powder, grain milling for flour) - French demand-side activity for that material |
| `dv_cocoa_yoy_idx` | dropped | past |  | +0.0038 | -0.0102 | -0.0070 | -0.058 | 18 | Derived: mean(yoy(uv_180100_all), yoy(uv_180310_all), yoy(uv_180620_all), yoy(uv_180500_all)) (yoy composite of cocoa product import UVs) |
| `uv_180310_all` | dropped | past |  | -0.0015 | -0.0102 | -0.0068 | -0.052 | 13 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from all origin countries, EUR/kg (Comext) |
| `uv_110811_nl` | dropped | past |  | +0.0040 | -0.0101 | -0.0070 | -0.058 | 17 | Unit value of French imports of Wheat starch (HS6 110811) from Netherlands, EUR/kg (Comext) |
| `sugar_price` | dropped | past |  | +0.0029 | -0.0100 | -0.0078 | -0.046 | 11 | Global sugar price, USD/lb (FRED PSUGAISAUSDM) |
| `fr_oils_fats_index` | dropped | past |  | +0.0028 | -0.0099 | -0.0072 | -0.048 | 9 | Eurostat production index, France, vegetable and animal oils and fats (C104) |
| `fred_pcocousdm` | dropped | past |  |  | -0.0099 | -0.0064 | -0.050 | 5 | Global cocoa price, USD/t (FRED PCOCOUSDM) |
| `dv_try_yoy@hazelnuts` | dropped | past | yes |  | -0.0098 | -0.0069 | -0.038 | 1 | Derived: yoy(ext_frankfurter_eur_try_exchange_rates) (lira depreciation momentum (yoy) as cost-pass-through signal for Turkish-origin flows) [only for the hazelnuts series] |
| `imp_040210_all` | dropped | past |  | +0.0009 | -0.0098 | -0.0067 | -0.066 | 5 | French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, t (Comext) |
| `imp_080222_all` | dropped | past |  |  | -0.0098 | -0.0067 | -0.066 | 3 | French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from all origin countries, t (Comext) |
| `dv_cocoa_lvl@fat_reduced_cocoa` | dropped | past | yes |  | -0.0092 | -0.0069 | -0.042 | 6 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all) (raw-level composite of cocoa product import UVs) [only for the fat_reduced_cocoa series] |
| `dv_hazel_lvl@hazelnuts` | dropped | past | yes | -0.0016 | -0.0092 | -0.0069 | -0.042 | 10 | Derived: mean(uv_080222_ge, uv_080222_tr, uv_080222_all) (raw-level composite of hazelnut import UVs by origin) [only for the hazelnuts series] |
| `uv_180620_all` | dropped | past |  | -0.0020 | -0.0091 | -0.0067 | -0.047 | 13 | Unit value of French imports of Chocolate and other food preparations containing cocoa, in blocks,... (HS6 180620) from all origin countries, EUR/kg (Comext) |
| `dv_cocoa_yoy_idx@fat_reduced_cocoa` | dropped | past | yes |  | -0.0090 | -0.0063 | -0.041 | 2 | Derived: mean(yoy(uv_180100_all), yoy(uv_180310_all), yoy(uv_180620_all), yoy(uv_180500_all)) (yoy composite of cocoa product import UVs) [only for the fat_reduced_cocoa series] |
| `dv_cocoa_big@fat_reduced_cocoa` | dropped | past | yes |  | -0.0089 | -0.0053 | -0.038 | 3 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_180100_ec, uv_180100_gh, cocoa_price) (broad cocoa cost composite: all-origin UVs of beans/butter/powder/paste plus selected origin UVs and the global cocoa price) [only for the fat_reduced_cocoa series] |
| `dv_hazel_yoy_idx@hazelnuts` | dropped | past | yes |  | -0.0086 | -0.0064 | -0.041 | 2 | Derived: mean(yoy(uv_080222_ge), yoy(uv_080222_tr), yoy(uv_080222_all)) (yoy composite of hazelnut import UVs) [only for the hazelnuts series] |
| `dv_w7` | dropped |  |  |  | -0.0086 | -0.0052 | -0.037 | 1 | (no longer in the registry) |
| `dv_w11` | dropped |  |  |  | -0.0085 | -0.0067 | -0.035 | 1 | (no longer in the registry) |
| `dv_w8` | dropped |  |  |  | -0.0085 | -0.0053 | -0.039 | 1 | (no longer in the registry) |
| `uv_180500_all` | dropped | past |  |  | -0.0084 | -0.0054 | -0.041 | 8 | Unit value of French imports of Cocoa powder, not containing added sugar or other sweetening matter (HS6 180500) from all origin countries, EUR/kg (Comext) |
| `dv_cocoa_spread@fat_reduced_cocoa` | dropped | past | yes |  | -0.0083 | -0.0058 | -0.028 | 2 | Derived: ratio(uv_180500_all, uv_180100_all) (cocoa powder vs beans UV spread: processing margin signal for fat-reduced cocoa flows) [only for the fat_reduced_cocoa series] |
| `dv_w9` | dropped |  |  |  | -0.0080 | -0.0049 | -0.039 | 1 | (no longer in the registry) |
| `dv_hazel_spread@hazelnuts` | dropped | past | yes |  | -0.0078 | -0.0044 | -0.027 | 2 | Derived: ratio(uv_080222_all, uv_080222_tr) (all-origin vs Turkey hazelnut UV: origin premium signal for hazelnut flows) [only for the hazelnuts series] |
| `dv_w10` | dropped |  |  |  | -0.0077 | -0.0065 | -0.035 | 1 | (no longer in the registry) |
| `uv_080222_all` | dropped | past |  | +0.0000 | -0.0075 | -0.0049 | -0.029 | 2 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from all origin countries, EUR/kg (Comext) |
| `dv_cocoa_uv_idx@fat_reduced_cocoa` | dropped | past | yes |  | -0.0074 | -0.0044 | -0.035 | 4 | Derived: mean(zscore(uv_180100_all), zscore(uv_180310_all), zscore(uv_180620_all), zscore(uv_180500_all)) (composite of cocoa-product import unit values (beans, butter, powder) as one processing-cost signal for fat-reduced cocoa flows) [only for the fat_reduced_cocoa series] |
| `dv_hazel_uv_idx@hazelnuts` | dropped | past | yes |  | -0.0074 | -0.0044 | -0.035 | 4 | Derived: mean(zscore(uv_080222_ge), zscore(uv_080222_tr), zscore(uv_080222_all)) (composite of hazelnut import unit values by origin (Germany, Turkey, all) as one hazelnut cost signal) [only for the hazelnuts series] |
| `dv_w13` | dropped |  |  |  | -0.0074 | -0.0060 | -0.029 | 1 | (no longer in the registry) |
| `eu_wheat_production_decline_2024` | dropped | known |  |  | -0.0074 | -0.0051 | -0.052 | 5 | Copa-Cogeca forecast a 4.7% drop in EU cereals production for 2024, with wheat down 6.3%, due to adverse weather affecting the harvest. (external signal, 1 occurrence(s), scope=wheat_flour, announced from 2024-07-13, source: h-agent) |
| `france_honey_production_plummet_2024` | dropped | known |  |  | -0.0074 | -0.0051 | -0.052 | 4 | France's 2024 honey production fell 20–80% depending on region; the spring harvest fell by as much as 80% in some parts due to cold temperatures and relentless rain that prevented foraging. (external signal, 1 occurrence(s), scope=honey, announced from 2024-09-09, source: h-agent) |
| `uv_170199_mu@sugar` | dropped | past | yes | -0.0012 | -0.0074 | -0.0049 | -0.042 | 6 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Mauritius, EUR/kg (Comext) [only for the sugar series] |
| `dv_w12` | dropped |  |  |  | -0.0073 | -0.0058 | -0.029 | 1 | (no longer in the registry) |
| `uv_110811_all` | dropped | past |  | +0.0000 | -0.0073 | -0.0045 | -0.039 | 46 | Unit value of French imports of Wheat starch (HS6 110811) from all origin countries, EUR/kg (Comext) |
| `uv_110811_be` | dropped | past |  | -0.0017 | -0.0073 | -0.0045 | -0.039 | 48 | Unit value of French imports of Wheat starch (HS6 110811) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_151110_my` | dropped | past |  | -0.0015 | -0.0073 | -0.0040 | -0.029 | 4 | Unit value of French imports of Crude palm oil (HS6 151110) from Malaysia, EUR/kg (Comext) |
| `uv_040510_de` | dropped | past |  | +0.0027 | -0.0072 | -0.0039 | -0.034 | 4 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `uv_110811_de` | dropped | past |  | -0.0001 | -0.0072 | -0.0038 | -0.031 | 4 | Unit value of French imports of Wheat starch (HS6 110811) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `dv_self_imp` | dropped | past |  |  | -0.0070 | -0.0038 | -0.029 | 1 | Derived: per_flow(imp_{hs6}_{country}) (each flow's own lagged import volume from its origin: supply tightness of that flow) |
| `uv_040510_es` | dropped | past |  | +0.0015 | -0.0070 | -0.0039 | -0.034 | 4 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) |
| `uv_040510_pl` | dropped | past |  | +0.0007 | -0.0070 | -0.0036 | -0.037 | 4 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Poland, EUR/kg (Comext) |
| `fred_psoybusdm` | dropped | past |  |  | -0.0069 | -0.0050 | -0.056 | 1 | Global soybean price, USD/t (FRED PSOYBUSDM) |
| `uv_040510_all@skimmed_milk_powder` | dropped | past | yes |  | -0.0069 | -0.0044 | -0.052 | 1 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from all origin countries, EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_040510_nl` | dropped | past |  | +0.0031 | -0.0068 | -0.0038 | -0.036 | 8 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Netherlands, EUR/kg (Comext) |
| `uv_110811_it` | dropped | past |  | -0.0008 | -0.0068 | -0.0038 | -0.029 | 4 | Unit value of French imports of Wheat starch (HS6 110811) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) |
| `uv_040510_all` | dropped | past |  | +0.0028 | -0.0067 | -0.0036 | -0.054 | 27 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from all origin countries, EUR/kg (Comext) |
| `uv_040900_all@honey` | dropped | past | yes |  | -0.0066 | -0.0041 | -0.051 | 2 | Unit value of French imports of Natural honey (HS6 040900) from all origin countries, EUR/kg (Comext) [only for the honey series] |
| `uv_110811_all@wheat_starch` | dropped | past | yes |  | -0.0066 | -0.0041 | -0.051 | 2 | Unit value of French imports of Wheat starch (HS6 110811) from all origin countries, EUR/kg (Comext) [only for the wheat_starch series] |
| `uv_151321_all@palm_kernel_oil` | dropped | past | yes |  | -0.0066 | -0.0043 | -0.051 | 1 | Unit value of French imports of Crude palm kernel and babassu oil (HS6 151321) from all origin countries, EUR/kg (Comext) [only for the palm_kernel_oil series] |
| `uv_151110_my@palm_oil` | dropped | past | yes |  | -0.0065 | -0.0040 | -0.050 | 1 | Unit value of French imports of Crude palm oil (HS6 151110) from Malaysia, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_040510_ie` | dropped | past |  | +0.0023 | -0.0063 | -0.0036 | -0.035 | 8 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Ireland (Eire), EUR/kg (Comext) |
| `uv_151190_es` | dropped | past |  | +0.0011 | -0.0063 | -0.0038 | -0.033 | 8 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) |
| `uv_151190_se` | dropped | past |  | +0.0011 | -0.0063 | -0.0037 | -0.029 | 8 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Sweden, EUR/kg (Comext) |
| `ext_frankfurter_eur_try_exchange_rates` | dropped | past |  | +0.0033 | -0.0062 | -0.0046 | -0.028 | 2 | Frankfurter — EUR/TRY exchange rates (Frankfurter (open-source project by Hakan Ensar...); Turkish lira per euro (TRY per EUR); daily; fetched by the web agent from frankfurter.dev |
| `fred_poilbreusdm` | dropped | past |  |  | -0.0061 | -0.0046 | -0.050 | 1 | Brent crude oil price, USD/barrel (FRED POILBREUSDM) |
| `uv_040210_all@skimmed_milk_powder` | dropped | past | yes | -0.0013 | -0.0061 | -0.0050 | -0.040 | 5 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_151190_be` | dropped | past |  | +0.0011 | -0.0061 | -0.0037 | -0.028 | 4 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `fred_psunousdm` | dropped | past |  |  | -0.0060 | -0.0049 | -0.057 | 1 | Global sunflower oil price, USD/t (FRED PSUNOUSDM) |
| `uv_040210_de` | dropped | past |  | +0.0042 | -0.0060 | -0.0038 | -0.033 | 8 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `uv_151190_nl` | dropped | past |  | +0.0008 | -0.0060 | -0.0033 | -0.028 | 4 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Netherlands, EUR/kg (Comext) |
| `uv_040510_be` | dropped | past |  | +0.0032 | -0.0056 | -0.0031 | -0.035 | 4 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_040900_ua` | dropped | past |  | +0.0031 | -0.0055 | -0.0033 | -0.029 | 4 | Unit value of French imports of Natural honey (HS6 040900) from Ukraine, EUR/kg (Comext) |
| `uv_151190_all@palm_kernel_oil` | dropped | past | yes |  | -0.0055 | -0.0035 | -0.045 | 1 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from all origin countries, EUR/kg (Comext) [only for the palm_kernel_oil series] |
| `fred_pngaseuusdm` | dropped | past |  | +0.0032 | -0.0048 | -0.0029 | -0.030 | 8 | Natural gas price, Europe, USD/MMBtu (FRED PNGASEUUSDM) |
| `ext_gistemp_v4_global_mean_surface_temperatu` | dropped | past |  |  | -0.0043 | -0.0020 | -0.034 | 1 | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-Ocean Temperature Index) (NASA Goddard Institute for Space Studies (GISS)); Degrees Celsius (°C) — deviations fro...; monthly; fetched by the web agent from data.giss.nasa.gov |
| `ext_producer_price_index_by_commodity_proces@cane_sugar` | dropped | past | yes |  | -0.0040 | -0.0018 | -0.034 | 1 | Producer Price Index by Commodity: Processed Foods and Feeds: Raw Cane Sugar and Sugar... (U.S. Bureau of Labor Statistics (via FRED, Fede...); Index 1982=100, Not Seasonally Adjusted; monthly; fetched by the web agent from fred.stlouisfed.org [only for the cane_sugar series] |
| `ext_producer_price_index_by_commodity_proces@sugar` | dropped | past | yes | -0.0010 | -0.0040 | -0.0018 | -0.034 | 2 | Producer Price Index by Commodity: Processed Foods and Feeds: Raw Cane Sugar and Sugar... (U.S. Bureau of Labor Statistics (via FRED, Fede...); Index 1982=100, Not Seasonally Adjusted; monthly; fetched by the web agent from fred.stlouisfed.org [only for the sugar series] |
| `dv_own_uv@cane_sugar` | dropped | past | yes |  | -0.0032 | -0.0008 | -0.017 | 6 | Derived: per_flow(uv_{hs6}_all) (each flow gets the all-origin unit value of its own HS6 product: own-market price level for every material) [only for the cane_sugar series] |
| `dv_own_uv@fat_reduced_cocoa` | dropped | past | yes |  | -0.0032 | -0.0008 | -0.017 | 6 | Derived: per_flow(uv_{hs6}_all) (each flow gets the all-origin unit value of its own HS6 product: own-market price level for every material) [only for the fat_reduced_cocoa series] |
| `dv_own_uv@hazelnuts` | dropped | past | yes | -0.0014 | -0.0032 | -0.0011 | -0.017 | 10 | Derived: per_flow(uv_{hs6}_all) (each flow gets the all-origin unit value of its own HS6 product: own-market price level for every material) [only for the hazelnuts series] |
| `dv_own_uv@palm_oil` | dropped | past | yes |  | -0.0032 | -0.0008 | -0.017 | 6 | Derived: per_flow(uv_{hs6}_all) (each flow gets the all-origin unit value of its own HS6 product: own-market price level for every material) [only for the palm_oil series] |
| `dv_own_uv@raising_agents` | dropped | past | yes |  | -0.0032 | -0.0008 | -0.017 | 6 | Derived: per_flow(uv_{hs6}_all) (each flow gets the all-origin unit value of its own HS6 product: own-market price level for every material) [only for the raising_agents series] |
| `dv_own_uv@wheat_flour` | dropped | past | yes |  | -0.0032 | -0.0008 | -0.017 | 6 | Derived: per_flow(uv_{hs6}_all) (each flow gets the all-origin unit value of its own HS6 product: own-market price level for every material) [only for the wheat_flour series] |
| `fred_ppoilusdm` | dropped | past |  |  | -0.0032 | -0.0016 | -0.042 | 1 | Global palm oil price, USD/t (FRED PPOILUSDM) |
| `dv_self_uv_lag@hazelnuts` | dropped | past | yes | -0.0010 | -0.0028 | -0.0017 | -0.007 | 28 | Derived: per_flow(uv_{hs6}_{country}) (each flow's own public import unit value from its own origin (lagged by publication delay) as autoregressive anchor) [only for the hazelnuts series] |
| `dv_w_uv3@hazelnuts` | dropped | past | yes | -0.0012 | -0.0028 | -0.0017 | -0.007 | 16 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_080222_ge, uv_151110_all) (compact composite: own UV + cocoa beans + hazelnut + palm UV) [only for the hazelnuts series] |
| `dv_mkt_uv@hazelnuts` | dropped | past | yes | -0.0012 | -0.0026 | -0.0014 | -0.007 | 4 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all) (market UV composite of cocoa products, hazelnuts, palm oil (no own-flow term) to complement dv_own_uv) [only for the hazelnuts series] |
| `dv_other_big@hazelnuts` | dropped | past | yes | -0.0006 | -0.0026 | -0.0012 | -0.006 | 4 | Derived: mean(uv_080222_ge, uv_080222_tr, uv_080222_all, uv_151110_all, zscore(imp_151110_all), zscore(imp_170199_all)) (non-cocoa composite: hazelnut UVs by origin, palm oil UV, normalized palm/sugar import tonnage) [only for the hazelnuts series] |
| `dv_x7@hazelnuts` | dropped | past | yes | -0.0009 | -0.0026 | -0.0015 | -0.006 | 4 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all, zscore(imp_170199_all)) (market composite incl sugar tonnage to complement own UV) [only for the hazelnuts series] |
| `dv_mega_uv@hazelnuts` | dropped | past | yes | -0.0013 | -0.0025 | -0.0016 | -0.006 | 4 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all) (single composite: each flow's own market UV plus all-origin UVs of cocoa products, hazelnuts and palm oil, one input-cost signal) [only for the hazelnuts series] |
| `dv_own_uv_rm3@hazelnuts` | dropped | past | yes | -0.0006 | -0.0025 | -0.0011 | -0.006 | 4 | Derived: rolling_mean(per_flow(uv_{hs6}_all), 3) (smoothed own-market UV per flow) [only for the hazelnuts series] |
| `ext_producer_price_index_by_commodity_proces` | dropped | past |  |  | -0.0025 | -0.0007 | -0.031 | 1 | Producer Price Index by Commodity: Processed Foods and Feeds: Raw Cane Sugar and Sugar... (U.S. Bureau of Labor Statistics (via FRED, Fede...); Index 1982=100, Not Seasonally Adjusted; monthly; fetched by the web agent from fred.stlouisfed.org |
| `imp_151110_all@palm_oil` | dropped | past | yes |  | -0.0025 | -0.0003 | -0.013 | 3 | French imports of Crude palm oil (HS6 151110) from all origin countries, t (Comext) [only for the palm_oil series] |
| `imp_180100_all@fat_reduced_cocoa` | dropped | past | yes |  | -0.0025 | -0.0003 | -0.013 | 3 | French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from all origin countries, t (Comext) [only for the fat_reduced_cocoa series] |
| `imp_040210_all@milk_powder` | dropped | past | yes |  | -0.0023 | -0.0001 | -0.012 | 2 | French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, t (Comext) [only for the milk_powder series] |
| `dv_mkt_uv2@hazelnuts` | dropped | past | yes | -0.0009 | -0.0022 | -0.0012 | -0.006 | 4 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_tr, uv_151110_all) (same with Turkey hazelnut UV instead of Germany) [only for the hazelnuts series] |
| `dv_x8@hazelnuts` | dropped | past | yes | -0.0001 | -0.0022 | -0.0010 | -0.006 | 4 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_080222_ge, uv_080222_tr, uv_151110_all, zscore(imp_170199_all), zscore(imp_151110_all)) (market composite with hazelnut origins and palm/sugar tonnage) [only for the hazelnuts series] |
| `dv_mega_mix@hazelnuts` | dropped | past | yes | -0.0006 | -0.0017 | -0.0007 | -0.005 | 4 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_180310_all, uv_180620_all, uv_080222_all, uv_151110_all, zscore(imp_151110_all), zscore(imp_170199_all)) (single composite: own market UV plus cocoa/hazel/palm UVs plus normalized import tonnage of palm oil and sugar) [only for the hazelnuts series] |
| `dv_cocoa_yoy_idx@hazelnuts` | dropped | past | yes | +0.0017 | -0.0008 | -0.0003 | -0.003 | 4 | Derived: mean(yoy(uv_180100_all), yoy(uv_180310_all), yoy(uv_180620_all), yoy(uv_180500_all)) (yoy composite of cocoa product import UVs) [only for the hazelnuts series] |
| `uv_080222_it@hazelnuts` | dropped | past | yes | -0.0006 | -0.0006 | +0.0004 | -0.002 | 1 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_170199_all` | dropped | past |  | +0.0013 | +0.0013 | +0.0005 | +0.007 | 1 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, EUR/kg (Comext) |
| `fr_dairy_index` | dropped | past |  | +0.0051 | +0.0021 | +0.0006 | -0.010 | 3 | Eurostat production index, France, dairy products (C105) |
| `fr_grain_mill_index` | dropped | past |  | +0.0036 | +0.0021 | +0.0006 | -0.010 | 3 | Eurostat production index, France, grain mill and starch products (C106) |
| `cocoa_price_shock_2024_25` | discovered | known |  |  |  |  |  | 0 | Cocoa futures surged to record levels above US$10,000–12,000/tonne in 2024–25 due to poor West African harvests, crop diseases (black pod, swollen shoot) and El Niño; manufacturers (Hershey, Mondelez, Barry Callebaut) cut cocoa content and reformulated products, with prices remaining historically elevated through 2026. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2026-06-01, source: h-agent) |
| `georgian_hazelnut_crop_damage` | discovered | known |  |  |  |  |  | 0 | Heavy August rainfall and brown marmorated stink bug damage cut Georgia's 2026 hazelnut crop by ~18–20% (below 40,000 t vs 49,300 t in 2025); kernel exports forecast at 10,000–12,000 t vs 18,500 t last season, tightening premium Georgian-origin supply for EU confectionery buyers. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2026-10-29, source: h-agent) |
| `indonesia_palm_oil_b50_biodiesel_2027_supply_tightness` | discovered | known |  |  |  |  |  | 0 | Indonesia's B50 biodiesel mandate (from July 2026) is absorbing domestic palm oil supply, while El Niño-related yield losses are projected to cut 2027 production by 4–5 million tonnes (8.7% drop), tightening global palm oil availability from 2027. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-10-06, source: h-agent) |
| `palm_oil_el_nino_2027` | discovered | known |  |  |  |  |  | 0 | El Niño-driven prolonged dry weather is projected to cut Indonesia and Malaysia palm oil production by ~3% in 2027; Indonesia's mandatory B50 biodiesel mandate (effective July 2026) further tightens available supply for food-grade palm oil imports into the EU. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-09-28, source: h-agent) |
| `ukrainian_honey_shortage` | discovered | known |  |  |  |  |  | 0 | Ukraine faces a honey shortage due to spring frosts, war-related apiary losses, and the harsh winter of 2025–26, with exports expected to drop 10–20% in 2026 and procurement prices nearly doubling from 65–70 to 130 UAH/kg. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-18, source: h-agent) |
| `ukrainian_honey_supply_disruption` | discovered | known |  |  |  |  |  | 0 | Harsh winter wiped out ~50% of bee colonies and ongoing hostilities disrupted acacia honey harvests; rising fuel costs and Middle East shipping disruptions (Strait of Hormuz) pushed Ukrainian honey export prices from €1.90/kg to nearly €3.20/kg, with exports down 10–20% in 2026. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-15, source: h-agent) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-08, final holdout). 3 backtest run(s) in this context, 2 distinct frozen config(s); latest run 2026-12-05 14:43 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b08ff669e64eac8874bb30ee6b88ede5).

Note: this backtest predates the current frozen config (frozen 2026-12-08 00:17 UTC); its `timestral_vibe` row used the variables listed below, not the current ones. It has not been re-run.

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
| previous | 2026-12-05 13:22 | wape | cocoa_price,hs6_total_imports,uv_151110_all@palm_oil,uv_180500_all@fat_reduced_cocoa,uv_040210_all@milk_powder | 19 | 0 | 0.2063 | 0.1395 | 0.942 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/6a668a99a8805f8f89921598102ac902) |
| previous | 2026-12-07 23:10 | wape | (history only) | 343 | 1 | 0.2104 | 0.1414 | 0.975 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/8c7b89bce9639194610507564f5e90c0) |
| previous | 2026-12-07 23:35 | wape | (history only) | 464 | 0 | 0.2104 | 0.1414 | 0.975 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/68458fb0e2f59fd4afb96f975695075c) |
| previous | 2026-12-08 00:00 | wape | dv_rel_price,dv_w_uv2 | 388 | 0 | 0.2018 | 0.1349 | 0.943 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/caf9f46a4e2ff1c92b5ffb0724769cea) |
| current | 2026-12-08 00:17 | wape | (history only) | 309 | 5 | 0.2104 | 0.1414 | 0.975 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/e478755e5c44b11c5f70e9b1e1127a03) |

Current vs previous config on the validation folds: WAPE +0.0086, WQL +0.0065, MASE +0.032 (negative = the current config is better).

#### Candidate catalogue and pre-screening

Catalogue: 749 series (imp 277, prod 247, uv 207, fred 13, ext 5; prod = production indices, imp = imports in tonnes, uv = import unit values, fred = commodity prices / FX, ext = fetched by the web agent).
Screening (`bp screen-vars`, 2026-12-08 00:01 UTC): 800 candidates x 19 scope(s), YoY rank correlation at usable lags, data before 2024-09 only (earliest validation fold); top 15 kept per scope. With this many comparisons the top of the list holds chance correlations: only validation decides.

| rank | candidate (scope all) | score | r | lag | n | status |
|---:|---|---:|---:|---:|---:|---|
| 1 | `dv_self_uv_lag` | 0.455 | +0.451 | 3 | 99 | dropped |
| 2 | `dv_own_uv` | 0.406 | +0.389 | 3 | 99 | dropped |
| 3 | `dv_own_price_yoy` | 0.397 | +0.387 | 3 | 87 | dropped |
| 4 | `dv_own_uv_rm3` | 0.384 | +0.369 | 3 | 97 | dropped |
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
| cane_sugar | `uv_170199_mu` 0.59 L3 dropped; `ext_producer_price_index_by_commodity_proces` 0.57 L3 dropped; `dv_self_uv_lag` 0.55 L3 not tried |
| fat_reduced_cocoa | `dv_cocoa_uv_idx` 0.41 L6 dropped; `dv_own_uv_z` 0.40 L4 not tried; `dv_own_uv_rm3` 0.40 L3 not tried |
| hazelnuts | `dv_cocoa_yoy_idx` 0.59 L8 dropped; `dv_mega_uv` 0.57 L3 dropped; `dv_mkt_uv` 0.57 L3 dropped |
| honey | `ext_fao_food_price_index_nominal_indices_fro` 0.50 L6 not tried; `fred_proilusdm` 0.48 L8 not tried; `uv_151110_all` 0.47 L7 not tried |
| lactose | `dv_self_uv_lag` 0.47 L3 not tried; `fred_exuseu` 0.46 L3 not tried; `uv_040210_de` 0.44 L3 not tried |
| malted_barley_flour | `uv_151190_nl` 0.44 L8 not tried; `imp_110710_gb` 0.43 L7 not tried; `uv_151110_be` 0.43 L8 not tried |
| milk_powder | `fred_pbarlusdm` 0.47 L7 not tried; `uv_040210_all` 0.47 L3 dropped; `dv_own_price_yoy` 0.47 L3 not tried |
| palm_kernel_oil | `uv_151110_all` 0.65 L3 dropped; `fred_psoybusdm` 0.63 L4 not tried; `fred_pfoodindexm` 0.62 L4 not tried |
| palm_oil | `dv_self_uv_lag` 0.62 L3 not tried; `uv_151110_all` 0.55 L3 dropped; `dv_own_uv` 0.54 L3 dropped |
| raising_agents | `uv_110811_it` 0.48 L4 not tried; `uv_110811_all` 0.48 L7 not tried; `uv_110100_de` 0.47 L4 not tried |
| salt | `dv_hazel_yoy_idx` 0.36 L6 not tried; `uv_110811_nl` 0.36 L8 not tried; `uv_110811_all` 0.35 L8 not tried |
| skimmed_milk_powder | `fred_pbarlusdm` 0.58 L6 not tried; `dv_own_uv_yoy` 0.56 L3 not tried; `dv_own_price_yoy` 0.55 L3 not tried |
| soy_lecithin | `uv_040210_pt` 0.35 L3 not tried; `fred_exuseu` 0.32 L4 not tried; `prod_lv_c11` 0.32 L4 not tried |
| sugar | `uv_170199_mu` 0.59 L3 dropped; `ext_producer_price_index_by_commodity_proces` 0.57 L3 dropped; `dv_self_uv_lag` 0.55 L3 not tried |
| vanillin | `dv_own_price_yoy` 0.44 L8 not tried; `uv_040900_ua` 0.43 L5 not tried; `uv_151190_se` 0.40 L5 not tried |
| wheat_bran | `prod_tr_c1051` 0.34 L8 not tried; `dv_hazel_yoy_idx` 0.34 L4 not tried; `dv_haz_uv_yoy` 0.33 L6 not tried |
| wheat_flour | `uv_110811_be` 0.56 L4 dropped; `uv_110811_all` 0.56 L4 dropped; `uv_110811_it` 0.54 L3 dropped |
| wheat_starch | `uv_110811_nl` 0.81 L5 not tried; `fred_pngaseuusdm` 0.78 L5 not tried; `dv_own_uv_yoy` 0.78 L6 not tried |

Catalogue series tested by the tuner: 158 (0 retained).

#### Web agent (H) calls by the tuner (latest tuning run)

5 call(s): fetch-series 4, discover 1

| tool | status | request | result |
|---|---|---|---|
| fetch-series | error | Monthly cocoa grindings (cocoa beans ground, tonnes) for Europe and/or Asia from the European Cocoa Association ECA or Cocoa Association of Asia CAA, because gr | FetchError: the web agent found no downloadable file for this request |
| fetch-series | error | Monthly EUR/TRY exchange rate (Turkish lira per euro), because Turkish-origin import prices in EUR/kg move with the lira and Turkey dominates the hazelnut flows | HTTPStatusError: Client error '400 Bad Request' for url 'https://api.statistiken.bundesbank.de/.enodia/challenge?redirec |
| fetch-series | error | Monthly Turkish hazelnut price in USD per kg (export price or TMO/announced price), because Turkey is the dominant origin of French hazelnut imports and its pri | FetchError: the web agent found no downloadable file for this request |
| fetch-series | ok | Monthly average EUR/TRY exchange rate (Turkish lira per euro) for recent years up to the latest month, from a downloadable API such as api.frankfurter.dev or ex | ext_frankfurter_eur_try_exchange_rates |
| discover | ok | Dated events announced in 2025 (crop forecasts, supply deficits, export restrictions, harvest estimates, central bank moves) affecting hazelnut, cocoa, dairy/ m | 5 signal(s) |

**Series fetched by the web agent** (any session; status for this target):

| name | dataset | source | months | lag | status |
|---|---|---|---|---:|---|
| `ext_producer_price_index_by_commodity_proces` | Producer Price Index by Commodity: Processed Foods and Feeds (U.S. Bureau of Labor Statistic) | https://fred.stlouisfed.org/series/WPU0252 | 2015-01..2026-10 | 1 | dropped |
| `ext_gistemp_v4_global_mean_surface_temperatu` | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-O (NASA Goddard Institute for Spa) | https://data.giss.nasa.gov/gistemp/ | 2015-01..2026-10 | 1 (default) | dropped |
| `ext_fao_food_price_index_nominal_indices_fro` | FAO Food Price Index (Nominal indices from 1990 onwards, mon (Food and Agriculture Organizat) | https://www.fao.org/worldfoodsituation/foodpricesindex | 2015-01..2026-11 | 1 | dropped |
| `ext_frankfurter_eur_try_exchange_rates` | Frankfurter — EUR/TRY exchange rates (Frankfurter (open-source proje) | https://frankfurter.dev/ | 2015-01..2026-12 | 1 (default) | dropped |
| `ext_consumers_confidence_indicator_and_surve` | Consumers confidence indicator and survey results - monthly  (Eurostat (European Commission)) |  | 2015-02..2026-11 | 1 (default) | not tried |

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
- **Frozen on**: 2026-12-08 00:39 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-28M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 637 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.2773, WQL 0.1801, MASE 1.061
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/38e8440a3268c8fc94dd11155ed8862c) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/572b34b93db5005afaa46bc6657105eb)

**Rationale (frozen)**

> kept: none (history only, validation mase 1.0613 = baseline, gain 0.000). Round-4 exploration beyond the previous run: new derived commodity/FX momentum variables (dv_palm_yoy, dv_sugar_yoy, dv_wheat_yoy, dv_suno_yoy, dv_food_yoy, dv_try_yoy, dv_try_yoy_lag, dv_try_yoy@raising_agents), market-size variables (hs6_total_imports, dv_market_yoy), and 5 automated searches (UV top-30 seeded with uv_151190_se+dv_self_imp; a 13-variable FX/commodity-momentum pool; per-material pools for salt, skimmed_milk_powder, hazelnuts) plus direct tests of EUR/TRY (ext_frankfurter_eur_try_exchange_rates) and all usable event signals. Best mean-mase sets (1.054-1.056: ext_frankfurter+dv_palm_yoy+dv_try_yoy+dv_food_yoy; prod_nl_c20+uv_151110_all; uv_151190_se+dv_self_imp) all fail the every-fold rule: fold 2025-09 (mase 1.253 vs 1.243 needed) is never improved by 0.01 - best observed delta there is -0.001 - because it is driven by lumpy one-off spikes and origin substitutions (salt__TN Jan-Feb 2026 spike 23k/42k t, hazelnuts IT +171%/TR -42%, vanillin CN -98%/IN +212%, palm_oil DE -88%, skimmed_milk_powder GB +139%) that no public covariate anticipates. Dropped this round: all new dv_*_yoy momentum variables, EUR/TRY series, dv_market_yoy, hs6_total_imports, per-material suffixed candidates for salt/skimmed_milk_powder/hazelnuts, and fetched-series attempts (EUR/TND, freight index - no downloadable file found; discover-inserted palm/vanillin/cereal event signals are not registered as usable variables). Final mase 1.0613 = history-only baseline (wape 0.2773, wql 0.1801).

#### Variables studied (261)

Δ alone = the variable as the only covariate, on the tuning criterion `mase` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (mase) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `dv_food_yoy` | dropped | past |  | +0.002 | -0.0018 | -0.0013 | -0.007 | 15 | Derived: yoy(fred_pfoodindexm) (FAO food price momentum as broad input-cost signal) |
| `dv_market_yoy` | dropped | past |  | +0.000 | -0.0031 | -0.0023 | -0.007 | 21 | Derived: yoy(hs6_total_imports) |
| `dv_palm_yoy` | dropped | past |  | +0.001 | -0.0025 | -0.0014 | -0.007 | 34 | Derived: yoy(fred_ppoilusdm) (palm oil price momentum signals supply tightness for palm flows) |
| `dv_suno_yoy` | dropped | past |  | +0.002 | -0.0013 | -0.0015 | -0.007 | 5 | Derived: yoy(fred_psunousdm) (sunflower oil price momentum for oil/fat flows) |
| `dv_try_yoy` | dropped | past |  | +0.001 | -0.0025 | -0.0020 | -0.007 | 25 | Derived: yoy(ext_frankfurter_eur_try_exchange_rates) (lira depreciation momentum (yoy) as cost-pass-through signal for Turkish-origin flows) |
| `dv_wheat_yoy` | dropped | past |  | +0.004 | -0.0020 | -0.0017 | -0.007 | 5 | Derived: yoy(fred_pwheamtusdm) (wheat price momentum leads wheat product flows) |
| `ext_frankfurter_eur_try_exchange_rates` | dropped | past |  | -0.003 | -0.0030 | -0.0024 | -0.007 | 44 | Frankfurter — EUR/TRY exchange rates (Frankfurter (open-source project by Hakan Ensar...); Turkish lira per euro (TRY per EUR); daily; fetched by the web agent from frankfurter.dev |
| `dv_hazel_yoy_idx` | dropped | past |  | +0.001 | -0.0016 | -0.0018 | -0.006 | 5 | Derived: mean(yoy(uv_080222_ge), yoy(uv_080222_tr), yoy(uv_080222_all)) (yoy composite of hazelnut import UVs) |
| `dv_meta2` | dropped | past |  | +0.004 | -0.0030 | -0.0021 | -0.006 | 5 | Derived: mean(zscore(dv_eu_prod_comp), zscore(dv_haz_uv_yoy), zscore(dv_cocoa_yoy)) (momentum composite plus hazelnut/cocoa cost-shock signals) |
| `dv_try_z` | dropped | past |  | +0.001 | -0.0022 | -0.0020 | -0.006 | 5 | Derived: zscore(ext_frankfurter_eur_try_exchange_rates) (lira deviation from its own past) |
| `prod_nl_c20` | dropped | past |  | -0.004 | -0.0047 | -0.0026 | -0.006 | 61 | Eurostat production index, Netherlands, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `uv_040510_dk@wheat_flour` | dropped | past | yes | +0.002 | -0.0039 | -0.0022 | -0.006 | 15 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Denmark, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_151110_all` | dropped | past |  | -0.001 | -0.0024 | -0.0014 | -0.006 | 20 | Unit value of French imports of Crude palm oil (HS6 151110) from all origin countries, EUR/kg (Comext) |
| `uv_170199_lu@wheat_flour` | dropped | past | yes | -0.003 | -0.0039 | -0.0023 | -0.006 | 3 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Luxembourg, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_170199_se@wheat_flour` | dropped | past | yes | -0.001 | -0.0036 | -0.0021 | -0.006 | 3 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Sweden, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_180310_cm@wheat_flour` | dropped | past | yes | -0.003 | -0.0039 | -0.0023 | -0.006 | 28 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from Cameroon, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_283630_all@wheat_flour` | dropped | past | yes | -0.001 | -0.0033 | -0.0017 | -0.006 | 3 | Unit value of French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from all origin countries, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_283630_es@wheat_flour` | dropped | past | yes | +0.001 | -0.0034 | -0.0018 | -0.006 | 3 | Unit value of French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) [only for the wheat_flour series] |
| `dv_cocoa_yoy` | dropped | past |  | -0.001 | -0.0030 | -0.0016 | -0.005 | 4 | Derived: yoy(fred_pcocousdm) (global cocoa price momentum may signal cost pressure and demand shifts in chocolate biscuits) |
| `dv_haz_uv_yoy` | dropped | past |  | +0.003 | -0.0021 | -0.0020 | -0.005 | 6 | Derived: yoy(uv_080222_tr) (Hazelnut import unit-value growth signals cost shock pass-through to production) |
| `dv_sector_yoy` | dropped | past |  | +0.001 | -0.0025 | -0.0010 | -0.005 | 4 | Derived: yoy(matched_sector_fr) |
| `dv_self_imp` | dropped | past |  | +0.000 | -0.0034 | -0.0021 | -0.005 | 35 | Derived: per_flow(imp_{hs6}_{country}) (each flow's own lagged import volume from its origin: supply tightness of that flow) |
| `dv_sugar_yoy` | dropped | past |  | +0.004 | -0.0013 | -0.0015 | -0.005 | 5 | Derived: yoy(fred_psugaisausdm) (sugar price momentum signals sugar-flow volume shifts) |
| `dv_try_yoy_lag` | dropped | past |  | +0.000 | -0.0026 | -0.0023 | -0.005 | 5 | Derived: lag(yoy(ext_frankfurter_eur_try_exchange_rates), 3) (EUR/TRY depreciation 3 months earlier makes Turkish-origin goods cheaper, raising TR flow volumes) |
| `imp_040510_pl@wheat_flour` | dropped | past | yes | +0.007 | -0.0032 | -0.0019 | -0.005 | 3 | French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Poland, t (Comext) [only for the wheat_flour series] |
| `uv_040510_fi@wheat_flour` | dropped | past | yes | +0.003 | -0.0030 | -0.0018 | -0.005 | 3 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Finland, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_110811_at` | dropped | past |  | +0.000 | -0.0035 | -0.0020 | -0.005 | 3 | Unit value of French imports of Wheat starch (HS6 110811) from Austria, EUR/kg (Comext) |
| `uv_151190_se` | dropped | past |  | -0.005 | -0.0051 | -0.0049 | -0.005 | 78 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Sweden, EUR/kg (Comext) |
| `uv_170114_mu@wheat_flour` | dropped | past | yes | +0.000 | -0.0034 | -0.0019 | -0.005 | 3 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Mauritius, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_180400_de@wheat_flour` | dropped | past | yes | +0.003 | -0.0033 | -0.0017 | -0.005 | 3 | Unit value of French imports of Cocoa butter, fat and oil (HS6 180400) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) [only for the wheat_flour series] |
| `weekdays` | dropped | known |  | +0.001 | -0.0057 | -0.0052 | -0.005 | 23 | Number of weekdays (Mon-Fri) in the month |
| `fred_exuseu` | dropped | past |  | +0.002 | -0.0033 | -0.0026 | -0.004 | 21 | Exchange rate, US dollars per euro (FRED EXUSEU) |
| `fred_pcocousdm` | dropped | past |  | -0.003 | -0.0044 | -0.0027 | -0.004 | 35 | Global cocoa price, USD/t (FRED PCOCOUSDM) |
| `hs6_total_imports` | dropped | past | yes | +0.000 | -0.0058 | -0.0052 | -0.004 | 26 | Per flow: total French imports of the flow's product (HS6 code) from all origin countries, tonnes (market size and substitution between origins; Comext) |
| `prod_at_b08@wheat_flour` | dropped | past | yes | +0.005 | -0.0030 | -0.0017 | -0.004 | 3 | Eurostat production index, Austria, Other mining and quarrying (B08); 2021 = 100 [only for the wheat_flour series] |
| `uv_040221_all` | dropped | past |  | +0.001 | -0.0014 | -0.0015 | -0.004 | 3 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from all origin countries, EUR/kg (Comext) |
| `uv_040221_de` | dropped | past |  | +0.000 | -0.0029 | -0.0018 | -0.004 | 3 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `uv_040510_dk` | dropped | past |  | +0.001 | -0.0017 | -0.0009 | -0.004 | 6 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Denmark, EUR/kg (Comext) |
| `uv_080222_tr` | dropped | past |  | +0.001 | -0.0025 | -0.0014 | -0.004 | 5 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Türkiye, EUR/kg (Comext) |
| `uv_110811_all` | dropped | past |  | -0.002 | -0.0020 | -0.0013 | -0.004 | 6 | Unit value of French imports of Wheat starch (HS6 110811) from all origin countries, EUR/kg (Comext) |
| `uv_151190_nl` | dropped | past |  | -0.002 | -0.0026 | -0.0022 | -0.004 | 3 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Netherlands, EUR/kg (Comext) |
| `uv_170211_it@wheat_flour` | dropped | past | yes | +0.003 | -0.0028 | -0.0017 | -0.004 | 3 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_180310_es@wheat_flour` | dropped | past | yes | -0.001 | -0.0028 | -0.0017 | -0.004 | 3 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) [only for the wheat_flour series] |
| `working_days_fr` | dropped | known |  | +0.002 | -0.0058 | -0.0052 | -0.004 | 23 | Weekdays minus French public holidays in the month |
| `dv_own_price_yoy` | dropped | past |  | +0.001 | -0.0017 | -0.0009 | -0.003 | 5 | Derived: yoy(own_unit_price) |
| `imp_151321_all` | dropped | past |  | +0.002 | -0.0025 | -0.0011 | -0.003 | 2 | French imports of Crude palm kernel and babassu oil (HS6 151321) from all origin countries, t (Comext) |
| `matched_sector_fr` | dropped | past | yes | +0.005 | -0.0055 | -0.0048 | -0.003 | 20 | Per flow: Eurostat production index in France of the flow's own material sector (NACE code from the materials master data, e.g. dairy for milk powder, grain milling for flour) - French demand-side activity for that material |
| `own_unit_price` | dropped | past | yes | +0.004 | -0.0058 | -0.0052 | -0.003 | 24 | Per flow: the flow's own import unit value, EUR/kg (price signal for the volume of that same flow; Comext) |
| `prod_fr_c2013` | dropped | past |  | +0.003 | +0.0004 | +0.0013 | -0.003 | 2 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of other inorganic basic chemicals (C2013); 2021 = 100 |
| `uv_040210_de` | dropped | past |  | +0.003 | -0.0007 | -0.0004 | -0.003 | 5 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `uv_040221_pt` | dropped | past |  | -0.001 | -0.0031 | -0.0019 | -0.003 | 3 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from Portugal, EUR/kg (Comext) |
| `uv_040510_es` | dropped | past |  | +0.002 | -0.0007 | -0.0008 | -0.003 | 3 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) |
| `uv_110100_all` | dropped | past |  | +0.003 | -0.0018 | -0.0008 | -0.003 | 3 | Unit value of French imports of Wheat or meslin flour (HS6 110100) from all origin countries, EUR/kg (Comext) |
| `uv_110811_be` | dropped | past |  | +0.000 | -0.0025 | -0.0011 | -0.003 | 5 | Unit value of French imports of Wheat starch (HS6 110811) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_151329_nl` | dropped | past |  | +0.000 | -0.0021 | -0.0012 | -0.003 | 3 | Unit value of French imports of Palm kernel and babassu oil and their fractions, whether or not ref... (HS6 151329) from Netherlands, EUR/kg (Comext) |
| `ext_gistemp_v4_global_mean_surface_temperatu@hazelnuts` | dropped | past | yes | -0.002 | -0.0008 | -0.0007 | -0.002 | 15 | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-Ocean Temperature Index) (NASA Goddard Institute for Space Studies (GISS)); Degrees Celsius (°C) — deviations fro...; monthly; fetched by the web agent from data.giss.nasa.gov [only for the hazelnuts series] |
| `fr_grain_mill_index` | dropped | past |  | +0.003 | -0.0035 | -0.0041 | -0.002 | 7 | Eurostat production index, France, grain mill and starch products (C106) |
| `fred_poilbreusdm` | dropped | past |  | +0.000 | -0.0024 | -0.0012 | -0.002 | 3 | Brent crude oil price, USD/barrel (FRED POILBREUSDM) |
| `fred_ppoilusdm` | dropped | past |  | +0.001 | -0.0020 | -0.0011 | -0.002 | 4 | Global palm oil price, USD/t (FRED PPOILUSDM) |
| `fred_psoybusdm` | dropped | past |  | +0.007 | -0.0029 | -0.0013 | -0.002 | 4 | Global soybean price, USD/t (FRED PSOYBUSDM) |
| `imp_040210_gb@hazelnuts` | dropped | past | yes | -0.001 | -0.0007 | -0.0007 | -0.002 | 2 | French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from United Kingdom, t (Comext) [only for the hazelnuts series] |
| `imp_180620_pl@hazelnuts` | dropped | past | yes | -0.001 | -0.0008 | -0.0006 | -0.002 | 2 | French imports of Chocolate and other food preparations containing cocoa, in blocks,... (HS6 180620) from Poland, t (Comext) [only for the hazelnuts series] |
| `imp_283630_lu@hazelnuts` | dropped | past | yes | +0.000 | -0.0007 | -0.0006 | -0.002 | 2 | French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Luxembourg, t (Comext) [only for the hazelnuts series] |
| `prod_at_b08` | dropped | past |  | +0.003 | -0.0047 | -0.0026 | -0.002 | 2 | Eurostat production index, Austria, Other mining and quarrying (B08); 2021 = 100 |
| `prod_dk_c20` | dropped | past |  | +0.003 | +0.0001 | +0.0004 | -0.002 | 2 | Eurostat production index, Denmark, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `prod_es_c1083` | dropped | past |  | +0.000 | -0.0008 | -0.0003 | -0.002 | 2 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Processing of tea and coffee (C1083); 2021 = 100 |
| `prod_gr_c1073` | dropped | past |  | -0.002 | +0.0007 | -0.0003 | -0.002 | 2 | Eurostat production index, Greece, Manufacture of macaroni, noodles, couscous and similar farinaceous products (C1073); 2021 = 100 |
| `prod_gr_c11@hazelnuts` | dropped | past | yes | -0.001 | -0.0007 | -0.0006 | -0.002 | 2 | Eurostat production index, Greece, Manufacture of beverages (C11); 2021 = 100 [only for the hazelnuts series] |
| `prod_hu_c10` | dropped | past |  | +0.005 | -0.0011 | -0.0001 | -0.002 | 2 | Eurostat production index, Hungary, Manufacture of food products (C10); 2021 = 100 |
| `prod_hu_c10@hazelnuts` | dropped | past | yes | -0.001 | -0.0007 | -0.0007 | -0.002 | 2 | Eurostat production index, Hungary, Manufacture of food products (C10); 2021 = 100 [only for the hazelnuts series] |
| `prod_it_c1071@hazelnuts` | dropped | past | yes | -0.001 | -0.0007 | -0.0006 | -0.002 | 2 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of bread; manufacture of fresh pastry goods and cakes (C1071); 2021 = 100 [only for the hazelnuts series] |
| `prod_lt_c105` | dropped | past |  | +0.000 | -0.0020 | -0.0018 | -0.002 | 2 | Eurostat production index, Lithuania, Manufacture of dairy products (C105); 2021 = 100 |
| `prod_lt_c20` | dropped | past |  | +0.003 | -0.0004 | -0.0001 | -0.002 | 2 | Eurostat production index, Lithuania, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `uv_040510_all` | dropped | past |  | +0.002 | -0.0020 | -0.0013 | -0.002 | 6 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from all origin countries, EUR/kg (Comext) |
| `uv_040510_be` | dropped | past |  | +0.002 | -0.0008 | -0.0009 | -0.002 | 5 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_040510_de` | dropped | past |  | +0.002 | -0.0017 | -0.0011 | -0.002 | 3 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `uv_110811_it` | dropped | past |  | +0.001 | -0.0019 | -0.0005 | -0.002 | 5 | Unit value of French imports of Wheat starch (HS6 110811) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) |
| `uv_151110_be` | dropped | past |  | +0.001 | -0.0011 | -0.0008 | -0.002 | 3 | Unit value of French imports of Crude palm oil (HS6 151110) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_151110_my` | dropped | past |  | +0.001 | -0.0022 | -0.0013 | -0.002 | 3 | Unit value of French imports of Crude palm oil (HS6 151110) from Malaysia, EUR/kg (Comext) |
| `uv_170219_nl@hazelnuts` | dropped | past | yes | +0.000 | -0.0007 | -0.0006 | -0.002 | 2 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170219) from Netherlands, EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_180100_gh@wheat_flour` | dropped | past | yes | +0.005 | -0.0023 | -0.0013 | -0.002 | 3 | Unit value of French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from Ghana, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_180310_es` | dropped | past |  | -0.002 | -0.0027 | -0.0012 | -0.002 | 3 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) |
| `uv_180620_ci@wheat_flour` | dropped | past | yes | +0.000 | -0.0023 | -0.0012 | -0.002 | 3 | Unit value of French imports of Chocolate and other food preparations containing cocoa, in blocks,... (HS6 180620) from Côte d’Ivoire (Ivory Coast), EUR/kg (Comext) [only for the wheat_flour series] |
| `dv_haz_uv_yoy@salt` | dropped | past | yes | +0.000 | -0.0034 | -0.0017 | -0.001 | 3 | Derived: yoy(uv_080222_tr) (Hazelnut import unit-value growth signals cost shock pass-through to production) [only for the salt series] |
| `dv_hazel_yoy_idx@salt` | dropped | past | yes | +0.001 | -0.0040 | -0.0020 | -0.001 | 3 | Derived: mean(yoy(uv_080222_ge), yoy(uv_080222_tr), yoy(uv_080222_all)) (yoy composite of hazelnut import UVs) [only for the salt series] |
| `dv_own_price_yoy@hazelnuts` | dropped | past | yes | +0.000 | -0.0007 | -0.0006 | -0.001 | 2 | Derived: yoy(own_unit_price) [only for the hazelnuts series] |
| `dv_own_price_yoy@salt` | dropped | past | yes | +0.000 | -0.0035 | -0.0020 | -0.001 | 3 | Derived: yoy(own_unit_price) [only for the salt series] |
| `fr_oils_fats_index` | dropped | past |  | +0.005 | -0.0035 | -0.0036 | -0.001 | 5 | Eurostat production index, France, vegetable and animal oils and fats (C104) |
| `fred_pbarlusdm` | dropped | past |  | +0.002 | -0.0035 | -0.0014 | -0.001 | 3 | Global barley price, USD/t (FRED PBARLUSDM) |
| `fred_pngaseuusdm` | dropped | past |  | +0.002 | -0.0027 | -0.0016 | -0.001 | 3 | Natural gas price, Europe, USD/MMBtu (FRED PNGASEUUSDM) |
| `fred_proilusdm` | dropped | past |  | +0.000 | -0.0031 | -0.0012 | -0.001 | 3 | Global rapeseed oil price, USD/t (FRED PROILUSDM) |
| `fred_psugaisausdm` | dropped | past |  | +0.006 | -0.0033 | -0.0007 | -0.001 | 4 | Global sugar price, USD/lb (FRED PSUGAISAUSDM) |
| `fred_psunousdm` | dropped | past |  | +0.004 | -0.0025 | -0.0014 | -0.001 | 3 | Global sunflower oil price, USD/t (FRED PSUNOUSDM) |
| `imp_040900_pt@salt` | dropped | past | yes | +0.000 | -0.0041 | -0.0034 | -0.001 | 4 | French imports of Natural honey (HS6 040900) from Portugal, t (Comext) [only for the salt series] |
| `imp_110100_gb@hazelnuts` | dropped | past | yes | -0.001 | -0.0007 | -0.0007 | -0.001 | 2 | French imports of Wheat or meslin flour (HS6 110100) from United Kingdom, t (Comext) [only for the hazelnuts series] |
| `imp_110710_gb@salt` | dropped | past | yes | +0.000 | -0.0032 | -0.0026 | -0.001 | 4 | French imports of Malt (excl. roasted) (HS6 110710) from United Kingdom, t (Comext) [only for the salt series] |
| `imp_250100_all@hazelnuts` | dropped | past | yes | +0.000 | -0.0007 | -0.0006 | -0.001 | 2 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from all origin countries, t (Comext) [only for the hazelnuts series] |
| `imp_250100_in@hazelnuts` | dropped | past | yes | +0.000 | -0.0014 | -0.0013 | -0.001 | 3 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from India, t (Comext) [only for the hazelnuts series] |
| `imp_250100_se@salt` | dropped | past | yes | +0.001 | -0.0032 | -0.0037 | -0.001 | 5 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Sweden, t (Comext) [only for the salt series] |
| `imp_283630_it@salt` | dropped | past | yes | +0.000 | -0.0040 | -0.0035 | -0.001 | 16 | French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Italy (incl. San Marino 'SM' -> 1993), t (Comext) [only for the salt series] |
| `matched_sector_origin` | dropped | past | yes | +0.006 | -0.0037 | -0.0038 | -0.001 | 12 | Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country (supply-side activity where the goods come from); missing (masked) when Eurostat does not cover that country |
| `prod_es_c1072` | dropped | past |  | +0.003 | +0.0003 | +0.0007 | -0.001 | 2 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 |
| `prod_gr_c101@salt` | dropped | past | yes | -0.001 | -0.0041 | -0.0047 | -0.001 | 15 | Eurostat production index, Greece, Processing and preserving of meat and production of meat products (C101); 2021 = 100 [only for the salt series] |
| `prod_nl_b08` | dropped | past |  | +0.005 | -0.0032 | -0.0029 | -0.001 | 2 | Eurostat production index, Netherlands, Other mining and quarrying (B08); 2021 = 100 |
| `uv_040210_all` | dropped | past |  | +0.005 | -0.0012 | -0.0007 | -0.001 | 7 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) |
| `uv_040210_nl` | dropped | past |  | +0.004 | -0.0010 | -0.0010 | -0.001 | 3 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Netherlands, EUR/kg (Comext) |
| `uv_040510_ie` | dropped | past |  | +0.003 | -0.0009 | -0.0009 | -0.001 | 5 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Ireland (Eire), EUR/kg (Comext) |
| `uv_040510_nl` | dropped | past |  | +0.004 | -0.0016 | -0.0008 | -0.001 | 3 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Netherlands, EUR/kg (Comext) |
| `uv_040900_es@hazelnuts` | dropped | past | yes | -0.001 | -0.0007 | -0.0006 | -0.001 | 2 | Unit value of French imports of Natural honey (HS6 040900) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_151190_se@salt` | dropped | past | yes | +0.000 | -0.0040 | -0.0040 | -0.001 | 29 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Sweden, EUR/kg (Comext) [only for the salt series] |
| `uv_170211_at@hazelnuts` | dropped | past | yes | -0.001 | -0.0007 | -0.0007 | -0.001 | 2 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Austria, EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_292320_be@hazelnuts` | dropped | past | yes | +0.000 | -0.0008 | -0.0006 | -0.001 | 2 | Unit value of French imports of Lecithins and other phosphoaminolipids, whether or not chemically d... (HS6 292320) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) [only for the hazelnuts series] |
| `dv_own_price_yoy@palm_oil` | dropped | past | yes | +0.001 | -0.0006 | -0.0007 | +0.000 | 2 | Derived: yoy(own_unit_price) [only for the palm_oil series] |
| `dv_own_uv_yoy@sugar` | dropped | past | yes | +0.001 | -0.0007 | -0.0006 | +0.000 | 2 | Derived: yoy(per_flow(uv_{hs6}_all)) (yoy growth of each flow's own all-origin import UV: momentum of its own market) [only for the sugar series] |
| `dv_self_imp@salt` | dropped | past | yes | +0.001 | -0.0026 | -0.0011 | +0.000 | 3 | Derived: per_flow(imp_{hs6}_{country}) (each flow's own lagged import volume from its origin: supply tightness of that flow) [only for the salt series] |
| `dv_try_yoy@salt` | dropped | past | yes | +0.000 | -0.0036 | -0.0020 | +0.000 | 3 | Derived: yoy(ext_frankfurter_eur_try_exchange_rates) (lira depreciation momentum (yoy) as cost-pass-through signal for Turkish-origin flows) [only for the salt series] |
| `fred_pcocousdm@raising_agents` | dropped | past | yes | +0.000 | -0.0008 | -0.0007 | +0.000 | 2 | Global cocoa price, USD/t (FRED PCOCOUSDM) [only for the raising_agents series] |
| `fred_pfoodindexm` | dropped | past |  | +0.004 | -0.0022 | -0.0011 | +0.000 | 3 | Global food price index (FRED PFOODINDEXM) |
| `fred_pmaizmtusdm` | dropped | past |  | +0.002 | -0.0027 | -0.0014 | +0.000 | 4 | Global maize price, USD/t (FRED PMAIZMTUSDM) |
| `fred_pngaseuusdm@salt` | dropped | past | yes | +0.000 | -0.0028 | -0.0029 | +0.000 | 2 | Natural gas price, Europe, USD/MMBtu (FRED PNGASEUUSDM) [only for the salt series] |
| `fred_ppoilusdm@palm_kernel_oil` | dropped | past | yes |  | -0.0003 | -0.0005 | +0.000 | 1 | Global palm oil price, USD/t (FRED PPOILUSDM) [only for the palm_kernel_oil series] |
| `fred_ppoilusdm@palm_oil` | dropped | past | yes |  | -0.0003 | -0.0005 | +0.000 | 1 | Global palm oil price, USD/t (FRED PPOILUSDM) [only for the palm_oil series] |
| `fred_pwheamtusdm` | dropped | past |  | +0.003 | -0.0028 | -0.0008 | +0.000 | 4 | Global wheat price, USD/t (FRED PWHEAMTUSDM) |
| `imp_110811_at@palm_oil` | dropped | past | yes | +0.001 | -0.0009 | -0.0008 | +0.000 | 2 | French imports of Wheat starch (HS6 110811) from Austria, t (Comext) [only for the palm_oil series] |
| `imp_151110_nl@fat_reduced_cocoa` | dropped | past | yes |  | -0.0014 | -0.0013 | +0.000 | 1 | French imports of Crude palm oil (HS6 151110) from Netherlands, t (Comext) [only for the fat_reduced_cocoa series] |
| `imp_151110_nl@raising_agents` | dropped | past | yes | +0.001 | -0.0007 | -0.0008 | +0.000 | 2 | French imports of Crude palm oil (HS6 151110) from Netherlands, t (Comext) [only for the raising_agents series] |
| `imp_151321_all@raising_agents` | dropped | past | yes | +0.000 | -0.0010 | -0.0007 | +0.000 | 2 | French imports of Crude palm kernel and babassu oil (HS6 151321) from all origin countries, t (Comext) [only for the raising_agents series] |
| `imp_170211_ie@salt` | dropped | past | yes | +0.000 | -0.0027 | -0.0030 | +0.000 | 2 | French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Ireland (Eire), t (Comext) [only for the salt series] |
| `imp_180100_cm@sugar` | dropped | past | yes | +0.001 | -0.0007 | -0.0006 | +0.000 | 2 | French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from Cameroon, t (Comext) [only for the sugar series] |
| `imp_180400_it@salt` | dropped | past | yes | +0.000 | -0.0038 | -0.0037 | +0.000 | 4 | French imports of Cocoa butter, fat and oil (HS6 180400) from Italy (incl. San Marino 'SM' -> 1993), t (Comext) [only for the salt series] |
| `imp_180620_de@salt` | dropped | past | yes | +0.000 | -0.0034 | -0.0034 | +0.000 | 2 | French imports of Chocolate and other food preparations containing cocoa, in blocks,... (HS6 180620) from Germany (incl. German Democratic Republic 'DD' from 1991), t (Comext) [only for the salt series] |
| `imp_250100_ch@salt` | dropped | past | yes | +0.000 | -0.0037 | -0.0038 | +0.000 | 4 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Switzerland (incl. Liechtenstein 'LI' -> 1994), t (Comext) [only for the salt series] |
| `imp_283630_be@raising_agents` | dropped | past | yes | +0.001 | -0.0007 | -0.0008 | +0.000 | 2 | French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) [only for the raising_agents series] |
| `prod_cz_b08` | dropped | past |  | +0.005 | -0.0044 | -0.0023 | +0.000 | 2 | Eurostat production index, Czechia, Other mining and quarrying (B08); 2021 = 100 |
| `prod_cz_c20` | dropped | past |  | +0.005 | +0.0003 | -0.0004 | +0.000 | 2 | Eurostat production index, Czechia, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `prod_de_b089` | dropped | past |  | +0.006 | +0.0002 | +0.0004 | +0.000 | 2 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Mining and quarrying n.e.c. (B089); 2021 = 100 |
| `prod_de_c201` | dropped | past |  | +0.001 | +0.0017 | +0.0011 | +0.000 | 2 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of basic chemicals, fertilisers and nitrogen compounds, plastics and synthetic rubber in primary forms (C201); 2021 = 100 |
| `prod_de_c2014@palm_oil` | dropped | past | yes | +0.000 | -0.0008 | -0.0008 | +0.000 | 2 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of other organic basic chemicals (C2014); 2021 = 100 [only for the palm_oil series] |
| `prod_es_c201` | dropped | past |  | +0.003 | -0.0009 | +0.0002 | +0.000 | 2 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of basic chemicals, fertilisers and nitrogen compounds, plastics and synthetic rubber in primary forms (C201); 2021 = 100 |
| `prod_gr_c1082@salt` | dropped | past | yes | +0.000 | -0.0036 | -0.0047 | +0.000 | 4 | Eurostat production index, Greece, Manufacture of cocoa, chocolate and sugar confectionery (C1082); 2021 = 100 [only for the salt series] |
| `prod_gr_c20@sugar` | dropped | past | yes | +0.001 | -0.0007 | -0.0008 | +0.000 | 2 | Eurostat production index, Greece, Manufacture of chemicals and chemical products (C20); 2021 = 100 [only for the sugar series] |
| `prod_hu_c20` | dropped | past |  | +0.004 | -0.0005 | +0.0006 | +0.000 | 2 | Eurostat production index, Hungary, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `prod_ie_c10` | dropped | past |  | +0.004 | -0.0001 | +0.0002 | +0.000 | 2 | Eurostat production index, Ireland (Eire), Manufacture of food products (C10); 2021 = 100 |
| `prod_tr_b089@palm_oil` | dropped | past | yes | +0.001 | -0.0007 | -0.0007 | +0.000 | 2 | Eurostat production index, Türkiye, Mining and quarrying n.e.c. (B089); 2021 = 100 [only for the palm_oil series] |
| `prod_tr_c103` | dropped | past |  | +0.005 | -0.0010 | -0.0011 | +0.000 | 2 | Eurostat production index, Türkiye, Processing and preserving of fruit and vegetables (C103); 2021 = 100 |
| `turkey_april_frost_hazelnut_crop_damage` | dropped | known |  | +0.000 | -0.0015 | +0.0000 | +0.000 | 3 | Severe frost in April 2025 devastated Turkey's hazelnut crops across 36 provinces, driving wholesale prices up 34% and disrupting global confectionery supply chains. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2025-08-10, source: h-agent) |
| `uv_040210_dk@palm_oil` | dropped | past | yes | +0.000 | -0.0008 | -0.0007 | +0.000 | 2 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Denmark, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_040210_pt@salt` | dropped | past | yes | +0.001 | -0.0024 | -0.0031 | +0.000 | 2 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Portugal, EUR/kg (Comext) [only for the salt series] |
| `uv_040221_de@raising_agents` | dropped | past | yes | +0.000 | -0.0010 | -0.0009 | +0.000 | 2 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) [only for the raising_agents series] |
| `uv_040510_all@raising_agents` | dropped | past | yes | +0.000 | -0.0009 | -0.0007 | +0.000 | 2 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from all origin countries, EUR/kg (Comext) [only for the raising_agents series] |
| `uv_040510_be@raising_agents` | dropped | past | yes | +0.000 | -0.0009 | -0.0007 | +0.000 | 2 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) [only for the raising_agents series] |
| `uv_040510_ie@raising_agents` | dropped | past | yes | +0.000 | -0.0011 | -0.0008 | +0.000 | 2 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Ireland (Eire), EUR/kg (Comext) [only for the raising_agents series] |
| `uv_040510_nl@raising_agents` | dropped | past | yes | +0.000 | -0.0009 | -0.0007 | +0.000 | 2 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Netherlands, EUR/kg (Comext) [only for the raising_agents series] |
| `uv_040510_pt` | dropped | past |  | +0.005 | -0.0014 | -0.0003 | +0.000 | 3 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Portugal, EUR/kg (Comext) |
| `uv_040900_es@palm_oil` | dropped | past | yes | +0.000 | -0.0006 | -0.0005 | +0.000 | 2 | Unit value of French imports of Natural honey (HS6 040900) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) [only for the palm_oil series] |
| `uv_080222_all@hazelnuts` | dropped | past | yes | +0.000 | -0.0007 | -0.0008 | +0.000 | 3 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from all origin countries, EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_110100_jp@sugar` | dropped | past | yes | +0.001 | -0.0007 | -0.0006 | +0.000 | 2 | Unit value of French imports of Wheat or meslin flour (HS6 110100) from Japan, EUR/kg (Comext) [only for the sugar series] |
| `uv_151110_my@sugar` | dropped | past | yes | +0.001 | -0.0007 | -0.0006 | +0.000 | 2 | Unit value of French imports of Crude palm oil (HS6 151110) from Malaysia, EUR/kg (Comext) [only for the sugar series] |
| `uv_151190_all@raising_agents` | dropped | past | yes | +0.000 | -0.0009 | -0.0008 | +0.000 | 2 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from all origin countries, EUR/kg (Comext) [only for the raising_agents series] |
| `uv_151190_all@sugar` | dropped | past | yes | +0.001 | -0.0008 | -0.0007 | +0.000 | 2 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from all origin countries, EUR/kg (Comext) [only for the sugar series] |
| `uv_151190_be@sugar` | dropped | past | yes | +0.000 | -0.0008 | -0.0008 | +0.000 | 15 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) [only for the sugar series] |
| `uv_151190_es@sugar` | dropped | past | yes | +0.001 | -0.0008 | -0.0007 | +0.000 | 2 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) [only for the sugar series] |
| `uv_151190_gb@raising_agents` | dropped | past | yes | +0.001 | -0.0008 | -0.0007 | +0.000 | 2 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from United Kingdom, EUR/kg (Comext) [only for the raising_agents series] |
| `uv_151190_it@palm_oil` | dropped | past | yes | +0.000 | -0.0007 | -0.0008 | +0.000 | 2 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) [only for the palm_oil series] |
| `uv_151190_nl@raising_agents` | dropped | past | yes | +0.001 | -0.0009 | -0.0007 | +0.000 | 2 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Netherlands, EUR/kg (Comext) [only for the raising_agents series] |
| `uv_151190_nl@sugar` | dropped | past | yes | +0.000 | -0.0008 | -0.0007 | +0.000 | 2 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Netherlands, EUR/kg (Comext) [only for the sugar series] |
| `uv_151329_all@raising_agents` | dropped | past | yes | +0.000 | -0.0008 | -0.0007 | +0.000 | 2 | Unit value of French imports of Palm kernel and babassu oil and their fractions, whether or not ref... (HS6 151329) from all origin countries, EUR/kg (Comext) [only for the raising_agents series] |
| `uv_170114_de@raising_agents` | dropped | past | yes | +0.000 | -0.0010 | -0.0008 | +0.000 | 2 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) [only for the raising_agents series] |
| `uv_170114_it@salt` | dropped | past | yes | +0.000 | -0.0030 | -0.0033 | +0.000 | 4 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) [only for the salt series] |
| `uv_170199_all` | dropped | past |  | +0.004 | -0.0008 | -0.0008 | +0.000 | 3 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, EUR/kg (Comext) |
| `uv_170199_br@palm_oil` | dropped | past | yes | +0.000 | -0.0009 | -0.0008 | +0.000 | 15 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Brazil, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_170211_all@palm_oil` | dropped | past | yes | +0.000 | -0.0006 | -0.0006 | +0.000 | 2 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from all origin countries, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_170211_dk@sugar` | dropped | past | yes | +0.001 | -0.0007 | -0.0006 | +0.000 | 2 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Denmark, EUR/kg (Comext) [only for the sugar series] |
| `uv_170211_ie@salt` | dropped | past | yes | +0.000 | -0.0029 | -0.0035 | +0.000 | 4 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Ireland (Eire), EUR/kg (Comext) [only for the salt series] |
| `uv_170211_ie@sugar` | dropped | past | yes | +0.001 | -0.0007 | -0.0006 | +0.000 | 2 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Ireland (Eire), EUR/kg (Comext) [only for the sugar series] |
| `uv_283630_es@raising_agents` | dropped | past | yes | +0.000 | -0.0011 | -0.0009 | +0.000 | 15 | Unit value of French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) [only for the raising_agents series] |
| `dv_own_price_yoy@skimmed_milk_powder` | dropped | past | yes | +0.001 | -0.0005 | -0.0006 | +0.001 | 1 | Derived: yoy(own_unit_price) [only for the skimmed_milk_powder series] |
| `dv_own_uv_yoy` | dropped | past |  | +0.001 | -0.0008 | +0.0002 | +0.001 | 3 | Derived: yoy(per_flow(uv_{hs6}_all)) (yoy growth of each flow's own all-origin import UV: momentum of its own market) |
| `dv_try_yoy@raising_agents` | dropped | past | yes | +0.001 | -0.0005 | -0.0006 | +0.001 | 1 | Derived: yoy(ext_frankfurter_eur_try_exchange_rates) (lira depreciation momentum (yoy) as cost-pass-through signal for Turkish-origin flows) [only for the raising_agents series] |
| `eu_wheat_production_decline_2024` | dropped | known |  | +0.001 | -0.0015 | -0.0002 | +0.001 | 2 | Copa-Cogeca forecast a 4.7% drop in EU cereals production for 2024, with wheat down 6.3%, due to adverse weather affecting the harvest. (external signal, 1 occurrence(s), scope=wheat_flour, announced from 2024-07-13, source: h-agent) |
| `fr_dairy_index` | dropped | past |  | +0.014 | -0.0033 | -0.0036 | +0.001 | 6 | Eurostat production index, France, dairy products (C105) |
| `imp_040900_nl@skimmed_milk_powder` | dropped | past | yes | +0.001 | -0.0005 | -0.0006 | +0.001 | 1 | French imports of Natural honey (HS6 040900) from Netherlands, t (Comext) [only for the skimmed_milk_powder series] |
| `imp_180400_nl@palm_oil` | dropped | past | yes | +0.001 | -0.0006 | -0.0007 | +0.001 | 2 | French imports of Cocoa butter, fat and oil (HS6 180400) from Netherlands, t (Comext) [only for the palm_oil series] |
| `prod_fr_c1072@sugar` | dropped | past | yes | +0.001 | -0.0006 | -0.0007 | +0.001 | 2 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 [only for the sugar series] |
| `prod_it_c108@skimmed_milk_powder` | dropped | past | yes | +0.001 | -0.0005 | -0.0006 | +0.001 | 1 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of other food products (C108); 2021 = 100 [only for the skimmed_milk_powder series] |
| `prod_lv_b08` | dropped | past |  | +0.009 | -0.0022 | -0.0002 | +0.001 | 2 | Eurostat production index, Latvia, Other mining and quarrying (B08); 2021 = 100 |
| `prod_lv_c11@palm_oil` | dropped | past | yes | +0.001 | -0.0006 | -0.0007 | +0.001 | 2 | Eurostat production index, Latvia, Manufacture of beverages (C11); 2021 = 100 [only for the palm_oil series] |
| `prod_pt_c20` | dropped | past |  | +0.005 | +0.0004 | -0.0007 | +0.001 | 2 | Eurostat production index, Portugal, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `prod_tr_b08@palm_oil` | dropped | past | yes | +0.001 | -0.0007 | -0.0007 | +0.001 | 2 | Eurostat production index, Türkiye, Other mining and quarrying (B08); 2021 = 100 [only for the palm_oil series] |
| `uv_040510_fi` | dropped | past |  | +0.003 | -0.0007 | -0.0006 | +0.001 | 2 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Finland, EUR/kg (Comext) |
| `uv_040900_ar@skimmed_milk_powder` | dropped | past | yes | +0.001 | -0.0005 | -0.0006 | +0.001 | 1 | Unit value of French imports of Natural honey (HS6 040900) from Argentina, EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_110100_all@wheat_flour` | dropped | past | yes | +0.001 | -0.0007 | -0.0008 | +0.001 | 3 | Unit value of French imports of Wheat or meslin flour (HS6 110100) from all origin countries, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_110710_be@skimmed_milk_powder` | dropped | past | yes | +0.001 | -0.0005 | -0.0006 | +0.001 | 1 | Unit value of French imports of Malt (excl. roasted) (HS6 110710) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_110811_all@skimmed_milk_powder` | dropped | past | yes | +0.001 | -0.0005 | -0.0006 | +0.001 | 1 | Unit value of French imports of Wheat starch (HS6 110811) from all origin countries, EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_110811_nl@skimmed_milk_powder` | dropped | past | yes | +0.001 | -0.0005 | -0.0006 | +0.001 | 2 | Unit value of French imports of Wheat starch (HS6 110811) from Netherlands, EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_151110_all@palm_oil` | dropped | past | yes | +0.001 | -0.0007 | -0.0008 | +0.001 | 3 | Unit value of French imports of Crude palm oil (HS6 151110) from all origin countries, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_151190_be@skimmed_milk_powder` | dropped | past | yes | +0.001 | -0.0005 | -0.0006 | +0.001 | 1 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_151190_se@skimmed_milk_powder` | dropped | past | yes | +0.001 | -0.0005 | -0.0006 | +0.001 | 1 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Sweden, EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_170114_it@cane_sugar` | dropped | past | yes |  | -0.0005 | -0.0004 | +0.001 | 1 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) [only for the cane_sugar series] |
| `uv_170114_it@sugar` | dropped | past | yes | +0.001 | -0.0007 | -0.0007 | +0.001 | 3 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) [only for the sugar series] |
| `uv_180310_ci@skimmed_milk_powder` | dropped | past | yes | +0.001 | -0.0005 | -0.0005 | +0.001 | 1 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from Côte d’Ivoire (Ivory Coast), EUR/kg (Comext) [only for the skimmed_milk_powder series] |
| `uv_180400_all@palm_oil` | dropped | past | yes | +0.001 | -0.0004 | -0.0005 | +0.001 | 2 | Unit value of French imports of Cocoa butter, fat and oil (HS6 180400) from all origin countries, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_180400_gb@palm_oil` | dropped | past | yes | +0.001 | -0.0003 | -0.0005 | +0.001 | 2 | Unit value of French imports of Cocoa butter, fat and oil (HS6 180400) from United Kingdom, EUR/kg (Comext) [only for the palm_oil series] |
| `dv_own_uv_yoy@skimmed_milk_powder` | dropped | past | yes | +0.002 | -0.0004 | -0.0006 | +0.002 | 1 | Derived: yoy(per_flow(uv_{hs6}_all)) (yoy growth of each flow's own all-origin import UV: momentum of its own market) [only for the skimmed_milk_powder series] |
| `dv_self_uv_lag` | dropped | past |  |  | -0.0013 | -0.0011 | +0.002 | 2 | Derived: per_flow(uv_{hs6}_{country}) (each flow's own public import unit value from its own origin (lagged by publication delay) as autoregressive anchor) |
| `european_drought_2022` | dropped |  |  |  | -0.0052 | -0.0038 | +0.002 | 2 | (no longer in the registry) |
| `european_energy_crisis_2022` | dropped |  |  |  | -0.0052 | -0.0038 | +0.002 | 2 | (no longer in the registry) |
| `imp_040210_gb` | dropped | past |  | +0.002 | +0.0005 | +0.0010 | +0.002 | 1 | French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from United Kingdom, t (Comext) |
| `indonesia_palm_oil_export_ban` | dropped |  |  |  | -0.0052 | -0.0038 | +0.002 | 2 | (no longer in the registry) |
| `palm_oil_supply_constraints_2025` | dropped | known |  | +0.002 | -0.0015 | +0.0001 | +0.002 | 2 | MARC Ratings forecast crude palm oil prices to rise to RM4,600/tonne in 2025 due to supply-side challenges including weather disruptions in Malaysia and reduced exports from Indonesia, affecting palm oil and palm kernel oil costs for European manufacturers. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2024-12-20, source: h-agent) |
| `prod_bg_c20@palm_oil` | dropped | past | yes | +0.003 | -0.0005 | -0.0005 | +0.002 | 2 | Eurostat production index, Bulgaria, Manufacture of chemicals and chemical products (C20); 2021 = 100 [only for the palm_oil series] |
| `prod_de_c10` | dropped | past |  |  | -0.0007 | -0.0029 | +0.002 | 1 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of food products (C10); 2021 = 100 |
| `prod_de_c2014@sugar` | dropped | past | yes | +0.002 | -0.0004 | -0.0005 | +0.002 | 2 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of other organic basic chemicals (C2014); 2021 = 100 [only for the sugar series] |
| `prod_es_c10` | dropped | past |  |  | -0.0007 | -0.0029 | +0.002 | 1 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of food products (C10); 2021 = 100 |
| `prod_es_c1072@skimmed_milk_powder` | dropped | past | yes | +0.002 | -0.0004 | -0.0005 | +0.002 | 1 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 [only for the skimmed_milk_powder series] |
| `prod_es_c1072@sugar` | dropped | past | yes | +0.002 | -0.0002 | -0.0004 | +0.002 | 2 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 [only for the sugar series] |
| `prod_fr_c10` | dropped | past |  |  | -0.0007 | -0.0029 | +0.002 | 1 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of food products (C10); 2021 = 100 |
| `prod_hu_c11` | dropped | past |  | +0.008 | -0.0003 | +0.0004 | +0.002 | 2 | Eurostat production index, Hungary, Manufacture of beverages (C11); 2021 = 100 |
| `prod_it_c10` | dropped | past |  |  | -0.0007 | -0.0029 | +0.002 | 1 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of food products (C10); 2021 = 100 |
| `prod_it_c1082@skimmed_milk_powder` | dropped | past | yes | +0.002 | -0.0003 | -0.0005 | +0.002 | 1 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of cocoa, chocolate and sugar confectionery (C1082); 2021 = 100 [only for the skimmed_milk_powder series] |
| `prod_it_c2014` | dropped | past |  | +0.003 | -0.0002 | -0.0006 | +0.002 | 2 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of other organic basic chemicals (C2014); 2021 = 100 |
| `russia_ukraine_war` | dropped |  |  |  | -0.0052 | -0.0038 | +0.002 | 2 | (no longer in the registry) |
| `uv_170199_all@sugar` | dropped | past | yes |  | -0.0007 | -0.0008 | +0.002 | 2 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, EUR/kg (Comext) [only for the sugar series] |
| `dv_own_uv_rm3` | dropped | past |  | +0.004 | -0.0005 | -0.0011 | +0.003 | 2 | Derived: rolling_mean(per_flow(uv_{hs6}_all), 3) (smoothed own-market UV per flow) |
| `dv_own_uv_z` | dropped | past |  | +0.003 | +0.0002 | +0.0002 | +0.003 | 2 | Derived: zscore(per_flow(uv_{hs6}_all)) (own-market UV deviation from its own past) |
| `dv_rel_price` | dropped | past |  | +0.008 | +0.0002 | -0.0003 | +0.003 | 3 | Derived: ratio(own_unit_price, per_flow(uv_{hs6}_all)) (hypothesis: a supplier's volume depends on its price relative to the average import price of the same product (origin competitiveness)) |
| `france_honey_production_plummet_2024` | dropped | known |  | +0.003 | -0.0015 | +0.0001 | +0.003 | 2 | France's 2024 honey production fell 20–80% depending on region; the spring harvest fell by as much as 80% in some parts due to cold temperatures and relentless rain that prevented foraging. (external signal, 1 occurrence(s), scope=honey, announced from 2024-09-09, source: h-agent) |
| `prod_be_c11` | dropped | past |  | +0.008 | -0.0018 | -0.0018 | +0.003 | 2 | Eurostat production index, Belgium (incl. Luxembourg 'LU' -> 1998), Manufacture of beverages (C11); 2021 = 100 |
| `prod_de_c2014` | dropped | past |  | +0.003 | +0.0025 | +0.0012 | +0.003 | 2 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of other organic basic chemicals (C2014); 2021 = 100 |
| `prod_es_c2014` | dropped | past |  | +0.008 | +0.0006 | +0.0016 | +0.003 | 2 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of other organic basic chemicals (C2014); 2021 = 100 |
| `prod_hu_b08` | dropped | past |  | +0.011 | -0.0020 | -0.0018 | +0.003 | 2 | Eurostat production index, Hungary, Other mining and quarrying (B08); 2021 = 100 |
| `prod_lv_c11` | dropped | past |  | +0.006 | -0.0013 | -0.0019 | +0.003 | 2 | Eurostat production index, Latvia, Manufacture of beverages (C11); 2021 = 100 |
| `prod_ro_c20` | dropped | past |  | +0.008 | -0.0010 | +0.0002 | +0.003 | 2 | Eurostat production index, Romania, Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `prod_tr_c103@skimmed_milk_powder` | dropped | past | yes | +0.003 | -0.0002 | -0.0004 | +0.003 | 1 | Eurostat production index, Türkiye, Processing and preserving of fruit and vegetables (C103); 2021 = 100 [only for the skimmed_milk_powder series] |
| `cocoa_price_record_surge` | dropped | known |  | +0.005 | -0.0015 | +0.0001 | +0.004 | 2 | Cocoa prices surged to a record $10.75/kg in January 2025, the largest increase in over six decades, driven by poor weather in West Africa and Cacao swollen shoot virus, raising costs for European fat-reduced cocoa powder producers. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2025-02-06, source: h-agent) |
| `fred_pmaizmtusdm@milk_powder` | dropped | past | yes |  | -0.0001 | -0.0002 | +0.004 | 1 | Global maize price, USD/t (FRED PMAIZMTUSDM) [only for the milk_powder series] |
| `fred_psugaisausdm@malted_barley_flour` | dropped | past | yes |  | -0.0001 | -0.0002 | +0.004 | 1 | Global sugar price, USD/lb (FRED PSUGAISAUSDM) [only for the malted_barley_flour series] |
| `prod_at_c11` | dropped | past |  | +0.007 | -0.0011 | -0.0020 | +0.004 | 2 | Eurostat production index, Austria, Manufacture of beverages (C11); 2021 = 100 |
| `prod_cz_b08@skimmed_milk_powder` | dropped | past | yes | +0.004 | -0.0002 | -0.0004 | +0.004 | 1 | Eurostat production index, Czechia, Other mining and quarrying (B08); 2021 = 100 [only for the skimmed_milk_powder series] |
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
| `ext_gistemp_v4_global_mean_surface_temperatu` | dropped | past |  | +0.008 | +0.0015 | +0.0019 | +0.008 | 2 | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-Ocean Temperature Index) (NASA Goddard Institute for Space Studies (GISS)); Degrees Celsius (°C) — deviations fro...; monthly; fetched by the web agent from data.giss.nasa.gov |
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

Note: this backtest predates the current frozen config (frozen 2026-12-08 00:39 UTC); its `timestral_vibe` row used the variables listed below, not the current ones. It has not been re-run.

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
| previous | 2026-12-07 21:35 | mase | (history only) | 8 | 0 | 0.2773 | 0.1801 | 1.061 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/bb78dc6fcf87b262dfdf79a5dd8d1c04) |
| previous | 2026-12-07 22:55 | mase | (history only) | 246 | 2 | 0.2773 | 0.1801 | 1.061 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/dc9cc6d460e04ce945c5b1c68bc3d839) |
| previous | 2026-12-07 23:23 | mase | (history only) | 160 | 0 | 0.2773 | 0.1801 | 1.061 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/af31d064db912bd4f91498329d3e4ef5) |
| current | 2026-12-08 00:39 | mase | (history only) | 169 | 4 | 0.2773 | 0.1801 | 1.061 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/572b34b93db5005afaa46bc6657105eb) |

Current vs previous config on the validation folds: WAPE +0.0000, WQL +0.0000, MASE +0.000 (negative = the current config is better).

#### Candidate catalogue and pre-screening

Catalogue: 749 series (imp 277, prod 247, uv 207, fred 13, ext 5; prod = production indices, imp = imports in tonnes, uv = import unit values, fred = commodity prices / FX, ext = fetched by the web agent).
Screening (`bp screen-vars`, 2026-12-08 00:32 UTC): 803 candidates x 19 scope(s), YoY rank correlation at usable lags, data before 2024-09 only (earliest validation fold); top 15 kept per scope. With this many comparisons the top of the list holds chance correlations: only validation decides.

| rank | candidate (scope all) | score | r | lag | n | status |
|---:|---|---:|---:|---:|---:|---|
| 1 | `dv_self_imp` | 0.190 | +0.171 | 3 | 99 | dropped |
| 2 | `dv_haz_uv_yoy` | 0.175 | -0.054 | 7 | 83 | dropped |
| 3 | `dv_hazel_yoy_idx` | 0.171 | -0.046 | 6 | 84 | dropped |
| 4 | `uv_151190_se` | 0.171 | -0.013 | 6 | 65 | dropped |
| 5 | `uv_040510_dk` | 0.170 | +0.005 | 6 | 68 | dropped |
| 6 | `uv_040210_all` | 0.168 | -0.001 | 5 | 97 | dropped |
| 7 | `dv_meta2` | 0.167 | -0.047 | 6 | 74 | dropped |
| 8 | `fred_exuseu` | 0.166 | +0.008 | 7 | 95 | dropped |
| 9 | `uv_040210_de` | 0.166 | +0.008 | 5 | 97 | dropped |
| 10 | `dv_cocoa_yoy` | 0.165 | +0.015 | 8 | 82 | dropped |
| 11 | `uv_040510_be` | 0.163 | +0.004 | 7 | 95 | dropped |
| 12 | `uv_040510_all` | 0.162 | +0.005 | 7 | 95 | dropped |
| 13 | `uv_040510_ie` | 0.162 | +0.011 | 7 | 95 | dropped |
| 14 | `uv_110811_be` | 0.161 | -0.016 | 8 | 94 | dropped |
| 15 | `uv_110811_all` | 0.161 | -0.002 | 8 | 94 | dropped |

Top 3 per material (full top list in `screening.csv`; status of the scoped name `<candidate>@<material>`):

| material | top candidates (score, lag, status) |
|---|---|
| cane_sugar | `uv_170114_it` 0.29 L5 dropped; `uv_170211_dk` 0.28 L3 not tried; `prod_gr_c20` 0.26 L7 not tried |
| fat_reduced_cocoa | `imp_151110_nl` 0.32 L7 dropped; `dv_meta2` 0.31 L4 not tried; `prod_mk_b08` 0.28 L6 not tried |
| hazelnuts | `uv_292320_be` 0.29 L7 dropped; `imp_283630_lu` 0.26 L5 dropped; `imp_250100_in` 0.25 L3 dropped |
| honey | `dv_cocoa_yoy` 0.34 L8 not tried; `uv_170211_dk` 0.32 L8 not tried; `uv_040221_all` 0.28 L7 not tried |
| lactose | `dv_meta2` 0.30 L5 not tried; `dv_x7` 0.28 L7 not tried; `uv_151110_be` 0.27 L4 not tried |
| malted_barley_flour | `uv_180310_gh` 0.37 L7 not tried; `fred_psugaisausdm` 0.35 L6 dropped; `dv_own_uv_yoy` 0.33 L7 not tried |
| milk_powder | `fred_pmaizmtusdm` 0.29 L5 dropped; `prod_es_c1073` 0.29 L4 not tried; `uv_291241_be` 0.28 L7 not tried |
| palm_kernel_oil | `dv_self_uv_lag` 0.40 L8 not tried; `dv_own_price_yoy` 0.29 L8 not tried; `dv_rel_price` 0.29 L8 not tried |
| palm_oil | `uv_180400_gb` 0.29 L4 dropped; `prod_lv_c11` 0.27 L7 dropped; `uv_170199_br` 0.26 L7 dropped |
| raising_agents | `imp_283630_be` 0.30 L6 dropped; `uv_283630_es` 0.28 L8 dropped; `uv_040510_be` 0.27 L8 dropped |
| salt | `imp_250100_se` 0.31 L7 dropped; `uv_170114_it` 0.29 L8 dropped; `uv_151190_se` 0.29 L4 dropped |
| skimmed_milk_powder | `dv_own_price_yoy` 0.29 L6 dropped; `uv_110811_nl` 0.29 L6 dropped; `uv_151190_se` 0.27 L6 dropped |
| soy_lecithin | `prod_nl_b08` 0.31 L7 not tried; `uv_110100_it` 0.31 L8 not tried; `dv_cyoyo6` 0.30 L8 not tried |
| sugar | `uv_170114_it` 0.29 L5 dropped; `uv_170211_dk` 0.28 L3 dropped; `prod_gr_c20` 0.26 L7 dropped |
| vanillin | `dv_own_price_yoy` 0.38 L6 not tried; `dv_eu5it` 0.24 L7 not tried; `dv_mix8` 0.23 L8 not tried |
| wheat_bran | `fred_exuseu` 0.36 L5 not tried; `prod_tr_c1051` 0.34 L3 not tried; `dv_own_price_yoy` 0.33 L3 not tried |
| wheat_flour | `uv_170211_it` 0.31 L5 dropped; `uv_283630_all` 0.30 L6 dropped; `ext_frankfurter_eur_try_exchange_rates` 0.30 L4 not tried |
| wheat_starch | `uv_180310_all` 0.34 L3 dropped; `prod_de_c1106` 0.33 L5 not tried; `prod_de_c2013` 0.33 L8 not tried |

Catalogue series tested by the tuner: 237 (0 retained).

#### Web agent (H) calls by the tuner (latest tuning run)

4 call(s): discover 2, fetch-series 2

| tool | status | request | result |
|---|---|---|---|
| discover | ok | dated announcements in 2025 about Indonesia palm oil export policy, biodiesel mandate B40/B50 for 2026, export levies or duties on palm oil, because palm oil an | 5 signal(s) |
| fetch-series | error | monthly Baltic Dry Index or global bulk freight rate index, because freight costs drive CIF import volumes of bulk raw materials like salt and wheat flour | FetchError: the web agent found no downloadable file for this request |
| fetch-series | error | monthly EUR/TND exchange rate (euro to Tunisian dinar), because Tunisian salt is the largest import flow and dinar moves change its EUR cost and import volume | FetchError: the web agent found no downloadable file for this request |
| discover | ok | dated announcements in 2025 about the 2025 EU cereal and oilseed harvest results and Copa-Cogeca forecasts, plus any announced EU import tariff or tariff-rate q | 4 signal(s) |

**Series fetched by the web agent** (any session; status for this target):

| name | dataset | source | months | lag | status |
|---|---|---|---|---:|---|
| `ext_producer_price_index_by_commodity_proces` | Producer Price Index by Commodity: Processed Foods and Feeds (U.S. Bureau of Labor Statistic) | https://fred.stlouisfed.org/series/WPU0252 | 2015-01..2026-10 | 1 | dropped |
| `ext_gistemp_v4_global_mean_surface_temperatu` | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-O (NASA Goddard Institute for Spa) | https://data.giss.nasa.gov/gistemp/ | 2015-01..2026-10 | 1 (default) | dropped |
| `ext_fao_food_price_index_nominal_indices_fro` | FAO Food Price Index (Nominal indices from 1990 onwards, mon (Food and Agriculture Organizat) | https://www.fao.org/worldfoodsituation/foodpricesindex | 2015-01..2026-11 | 1 | not tried |
| `ext_frankfurter_eur_try_exchange_rates` | Frankfurter — EUR/TRY exchange rates (Frankfurter (open-source proje) | https://frankfurter.dev/ | 2015-01..2026-12 | 1 (default) | dropped |
| `ext_consumers_confidence_indicator_and_surve` | Consumers confidence indicator and survey results - monthly  (Eurostat (European Commission)) |  | 2015-02..2026-11 | 1 (default) | not tried |
