# Forecast covariates: variables studied and retained

Generated 2026-12-08 14:13 UTC by `bp variables-report` from database `biscuitpilot`. Regenerated at the end of every `bp tune` and `bp backtest`.

**Evaluation.** Variables are selected by the tuner on validation folds only (2024-09, 2024-12, 2025-03, 2025-06, 2025-09, 2025-12). The tuner never scores on the 2026-03 window (enforced in code). Since the hackathon ended (2026-12-05) that window is the evaluation set of the tuning loop: every freeze is scored on it by `bp eval` (the agent never sees it; reports/leaderboard.md compares the runs), and backtests of frozen configurations may be re-run.

- **status**: `retained` = in the frozen config; `dropped` = tried, not kept; `discovered` = external signal found by the discovery agent, never tried; `not tried`.
- **best Δ**: best mean validation score among the experiments containing the variable minus the history-only baseline (negative = better). Optimistic per-variable summary (a variable that appears in the best run inherits its score); **Δ alone** is the variable as the only covariate. The rationale explains the decision.
- **metrics**: WAPE (pooled, dominated by the largest series), WQL (pooled quantile loss over P10/P50/P90), MASE (per series, scaled by its seasonal naive, averaged: every series counts equally).
- **per series**: the covariate is matched to each series (its material's sector, its origin country, its product, its own flow) instead of one series for all.
- **windows**: the tuner scores only the validation folds 2024-09, 2024-12, 2025-03, 2025-06, 2025-09, 2025-12; the final holdout 2026-03..2026-05 is never scored while tuning; it is scored after each freeze by `bp eval` (reports/leaderboard.md).
- **context**: models read history from `config.HISTORY_START` = 2015-01; validation results obtained with another context start, if any, are listed below as previous runs.

## demand

**Backtest runs per window** (every run is kept; the one-run rule ended with the hackathon):

| window | kind | runs |
|---|---|---:|
| 2026-03..2026-05 | final holdout | 3 |
| 2026-06..2026-08 | final holdout | 0 |

### Current context: history from 2015-01

- **Retained variables**: `prod_lv_c11`, `prod_de_c11`, `prod_de_c1073`, `prod_fr_c101`, `prod_tr_c1072`
- **Tuning criterion**: `wape` (mean over the validation folds 2024-09, 2024-12, 2025-03, 2025-06, 2025-09, 2025-12), min gain 0.003
- **Frozen on**: 2026-12-08 13:51 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-209M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 505 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.0766, WQL 0.0455, MASE 1.087
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/38c2f96623cb4e305403e356f075a2bb) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b0bdfa36984e13ade4f243f3e626d9d0)

**Rationale (frozen)**

> KEPT (all verdict keep in ablate, each beats history-only by >=0.003 wape on every one of the 6 folds, set mean_wape 0.0606 vs 0.0766 baseline, delta -0.0160; per-fold deltas -0.0042/-0.0246/-0.0036/-0.0088/-0.0350/-0.0200): prod_lv_c11 (Latvia beverages C11, drop-one gain +0.0040), prod_de_c11 (Germany beverages C11, +0.0034), prod_de_c1073 (Germany biscuits C1073, +0.0015), prod_fr_c101 (France meat/food C101, +0.0002), prod_tr_c1072 (Türkiye rusks/biscuits C1072, +0.0012). Economic hypothesis: in the 12-month low-data window Timestral cannot learn level/seasonality, so EU partner-country production indices of adjacent food/drink sectors (beverage C11 and biscuit C1072/C1073 industries) carry the demand-momentum signal for French choc-hazelnut biscuit output. DROPPED: working_days_fr/weekdays calendar (big mean gain -0.012 alone but fails the margin on folds 2024-09/2025-06/2025-12 and fails drop-one on 2025-12); dv_mix6raw, dv_haz_tr_lag2, prod_es_c101, prod_be_c11, prod_lv_c11-plus-combos (pass fold margins in larger sets but each fails drop-one on some fold, mostly 2025-09/2025-12); fr_bakery_index, fr_food_index, fr_chocolate_index, cocoa/hazelnut/sugar import flows and composites (dv_cimp, dv_cocoa_yoy, fred_pcocousdm, imp_170199_all, imp_080222_tr, imp_283630_pl), consumer confidence: individually near-neutral or fold-inconsistent, and several were pure passengers (identical output to calendar-only runs). WQL and MASE agree (0.0388 vs 0.0455, 0.876 vs 1.087).

#### Variables studied (153)

Δ alone = the variable as the only covariate, on the tuning criterion `wape` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (wape) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `prod_de_c1073` | retained | past |  | -0.0030 | -0.0191 | -0.0090 | -0.267 | 115 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of macaroni, noodles, couscous and similar farinaceous products (C1073); 2021 = 100 |
| `prod_de_c11` | retained | past |  |  | -0.0191 | -0.0090 | -0.267 | 164 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of beverages (C11); 2021 = 100 |
| `prod_fr_c101` | retained | past |  |  | -0.0191 | -0.0087 | -0.267 | 87 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Processing and preserving of meat and production of meat products (C101); 2021 = 100 |
| `prod_lv_c11` | retained | past |  | +0.0006 | -0.0191 | -0.0090 | -0.267 | 228 | Eurostat production index, Latvia, Manufacture of beverages (C11); 2021 = 100 |
| `prod_tr_c1072` | retained | past |  |  | -0.0160 | -0.0074 | -0.223 | 11 | Eurostat production index, Türkiye, Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 |
| `dv_haz_tr_lag2` | dropped | past |  | -0.0025 | -0.0191 | -0.0089 | -0.267 | 354 | Derived: lag(imp_080222_tr, 2) (Hazelnut import tonnage 2 months earlier leads output with a lag) |
| `working_days_fr` | dropped | known |  | -0.0120 | -0.0191 | -0.0090 | -0.267 | 402 | Weekdays minus French public holidays in the month |
| `dv_mix6raw` | dropped | past |  | -0.0014 | -0.0189 | -0.0082 | -0.264 | 368 | Derived: mean(prod_it_c1073, prod_es_c107, prod_tr_c1041, prod_de_c108, prod_lv_c102, prod_mk_c10) (raw-level mean of 6 best production indices) |
| `prod_es_c101` | dropped | past |  |  | -0.0188 | -0.0083 | -0.263 | 218 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Processing and preserving of meat and production of meat products (C101); 2021 = 100 |
| `prod_fr_c109` | dropped | past |  | -0.0024 | -0.0184 | -0.0078 | -0.257 | 8 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of prepared animal feeds (C109); 2021 = 100 |
| `prod_de_c108` | dropped | past |  |  | -0.0182 | -0.0075 | -0.253 | 3 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of other food products (C108); 2021 = 100 |
| `prod_tr_c106` | dropped | past |  |  | -0.0182 | -0.0079 | -0.254 | 3 | Eurostat production index, Türkiye, Manufacture of grain mill products, starches and starch products (C106); 2021 = 100 |
| `prod_be_c11` | dropped | past |  |  | -0.0181 | -0.0081 | -0.253 | 39 | Eurostat production index, Belgium (incl. Luxembourg 'LU' -> 1998), Manufacture of beverages (C11); 2021 = 100 |
| `prod_fr_c10` | dropped | past |  |  | -0.0180 | -0.0076 | -0.253 | 4 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of food products (C10); 2021 = 100 |
| `prod_fr_c107` | dropped | past |  | -0.0004 | -0.0180 | -0.0078 | -0.252 | 7 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `prod_de_c101` | dropped | past |  |  | -0.0178 | -0.0080 | -0.250 | 3 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Processing and preserving of meat and production of meat products (C101); 2021 = 100 |
| `prod_cz_c10` | dropped | past |  |  | -0.0177 | -0.0074 | -0.247 | 5 | Eurostat production index, Czechia, Manufacture of food products (C10); 2021 = 100 |
| `prod_it_c102` | dropped | past |  |  | -0.0176 | -0.0077 | -0.246 | 5 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Processing and preserving of fish, crustaceans and molluscs (C102); 2021 = 100 |
| `prod_es_b08` | dropped | past |  |  | -0.0174 | -0.0071 | -0.243 | 5 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Other mining and quarrying (B08); 2021 = 100 |
| `prod_fr_c1071` | dropped | past |  |  | -0.0174 | -0.0074 | -0.244 | 4 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of bread; manufacture of fresh pastry goods and cakes (C1071); 2021 = 100 |
| `prod_it_c103` | dropped | past |  |  | -0.0174 | -0.0072 | -0.242 | 5 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Processing and preserving of fruit and vegetables (C103); 2021 = 100 |
| `prod_it_c1039` | dropped | past |  |  | -0.0174 | -0.0072 | -0.243 | 5 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Other processing and preserving of fruit and vegetables (C1039); 2021 = 100 |
| `prod_it_c106` | dropped | past |  |  | -0.0174 | -0.0072 | -0.243 | 5 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of grain mill products, starches and starch products (C106); 2021 = 100 |
| `prod_it_c1061` | dropped | past |  |  | -0.0174 | -0.0072 | -0.243 | 5 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of grain mill products (C1061); 2021 = 100 |
| `prod_pl_c10` | dropped | past |  |  | -0.0174 | -0.0071 | -0.245 | 5 | Eurostat production index, Poland, Manufacture of food products (C10); 2021 = 100 |
| `prod_es_c107` | dropped | past |  | -0.0002 | -0.0173 | -0.0072 | -0.242 | 8 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `prod_es_c1072` | dropped | past |  |  | -0.0173 | -0.0073 | -0.242 | 7 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 |
| `prod_it_b089` | dropped | past |  |  | -0.0173 | -0.0073 | -0.242 | 5 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Mining and quarrying n.e.c. (B089); 2021 = 100 |
| `prod_it_c1072` | dropped | past |  |  | -0.0173 | -0.0071 | -0.241 | 7 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 |
| `prod_de_c1106` | dropped | past |  |  | -0.0172 | -0.0077 | -0.242 | 4 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of malt (C1106); 2021 = 100 |
| `prod_it_c1051` | dropped | past |  |  | -0.0172 | -0.0074 | -0.240 | 4 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Operation of dairies and cheese making (C1051); 2021 = 100 |
| `prod_it_c20` | dropped | past |  |  | -0.0171 | -0.0077 | -0.240 | 4 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of chemicals and chemical products (C20); 2021 = 100 |
| `prod_tr_c1073` | dropped | past |  |  | -0.0171 | -0.0071 | -0.238 | 5 | Eurostat production index, Türkiye, Manufacture of macaroni, noodles, couscous and similar farinaceous products (C1073); 2021 = 100 |
| `prod_es_c1061` | dropped | past |  |  | -0.0170 | -0.0071 | -0.238 | 5 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of grain mill products (C1061); 2021 = 100 |
| `prod_es_c1071` | dropped | past |  |  | -0.0170 | -0.0070 | -0.238 | 5 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of bread; manufacture of fresh pastry goods and cakes (C1071); 2021 = 100 |
| `prod_gr_c1083` | dropped | past |  |  | -0.0170 | -0.0076 | -0.238 | 3 | Eurostat production index, Greece, Processing of tea and coffee (C1083); 2021 = 100 |
| `prod_lt_c104` | dropped | past |  |  | -0.0170 | -0.0069 | -0.237 | 4 | Eurostat production index, Lithuania, Manufacture of vegetable and animal oils and fats (C104); 2021 = 100 |
| `prod_es_c10` | dropped | past |  |  | -0.0169 | -0.0072 | -0.236 | 3 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of food products (C10); 2021 = 100 |
| `prod_es_c2013` | dropped | past |  |  | -0.0169 | -0.0072 | -0.237 | 5 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of other inorganic basic chemicals (C2013); 2021 = 100 |
| `prod_it_c101` | dropped | past |  | -0.0017 | -0.0169 | -0.0070 | -0.236 | 8 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Processing and preserving of meat and production of meat products (C101); 2021 = 100 |
| `prod_tr_c1051` | dropped | past |  |  | -0.0169 | -0.0075 | -0.238 | 4 | Eurostat production index, Türkiye, Operation of dairies and cheese making (C1051); 2021 = 100 |
| `prod_cz_c11` | dropped | past |  |  | -0.0168 | -0.0074 | -0.235 | 7 | Eurostat production index, Czechia, Manufacture of beverages (C11); 2021 = 100 |
| `prod_it_c1073` | dropped | past |  | +0.0004 | -0.0168 | -0.0069 | -0.235 | 9 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of macaroni, noodles, couscous and similar farinaceous products (C1073); 2021 = 100 |
| `prod_it_c1083` | dropped | past |  |  | -0.0168 | -0.0073 | -0.235 | 4 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Processing of tea and coffee (C1083); 2021 = 100 |
| `prod_dk_c10` | dropped | past |  |  | -0.0167 | -0.0066 | -0.234 | 5 | Eurostat production index, Denmark, Manufacture of food products (C10); 2021 = 100 |
| `prod_fr_c1081` | dropped | past |  |  | -0.0167 | -0.0069 | -0.233 | 3 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of sugar (C1081); 2021 = 100 |
| `prod_de_c102` | dropped | past |  |  | -0.0166 | -0.0068 | -0.231 | 3 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Processing and preserving of fish, crustaceans and molluscs (C102); 2021 = 100 |
| `prod_es_c106` | dropped | past |  | +0.0003 | -0.0166 | -0.0069 | -0.233 | 8 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of grain mill products, starches and starch products (C106); 2021 = 100 |
| `prod_pl_c11` | dropped | past |  |  | -0.0165 | -0.0073 | -0.231 | 6 | Eurostat production index, Poland, Manufacture of beverages (C11); 2021 = 100 |
| `prod_pt_c11` | dropped | past |  |  | -0.0165 | -0.0074 | -0.230 | 6 | Eurostat production index, Portugal, Manufacture of beverages (C11); 2021 = 100 |
| `prod_es_c11` | dropped | past |  |  | -0.0164 | -0.0069 | -0.231 | 7 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of beverages (C11); 2021 = 100 |
| `prod_es_c110` | dropped | past |  |  | -0.0164 | -0.0069 | -0.231 | 7 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of beverages (C110); 2021 = 100 |
| `prod_gr_c1072` | dropped | past |  |  | -0.0164 | -0.0072 | -0.231 | 5 | Eurostat production index, Greece, Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 |
| `prod_lt_c107` | dropped | past |  |  | -0.0164 | -0.0072 | -0.230 | 3 | Eurostat production index, Lithuania, Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `prod_mk_b08` | dropped | past |  |  | -0.0164 | -0.0074 | -0.230 | 4 | Eurostat production index, North Macedonia, Other mining and quarrying (B08); 2021 = 100 |
| `prod_gr_c1071` | dropped | past |  |  | -0.0163 | -0.0071 | -0.229 | 3 | Eurostat production index, Greece, Manufacture of bread; manufacture of fresh pastry goods and cakes (C1071); 2021 = 100 |
| `prod_it_c10` | dropped | past |  |  | -0.0163 | -0.0066 | -0.228 | 5 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of food products (C10); 2021 = 100 |
| `prod_es_c105` | dropped | past |  |  | -0.0162 | -0.0066 | -0.225 | 5 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Manufacture of dairy products (C105); 2021 = 100 |
| `prod_bg_c11` | dropped | past |  |  | -0.0160 | -0.0074 | -0.222 | 2 | Eurostat production index, Bulgaria, Manufacture of beverages (C11); 2021 = 100 |
| `prod_fr_c1073` | dropped | past |  |  | -0.0159 | -0.0071 | -0.224 | 4 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of macaroni, noodles, couscous and similar farinaceous products (C1073); 2021 = 100 |
| `prod_tr_c104` | dropped | past |  |  | -0.0159 | -0.0068 | -0.222 | 4 | Eurostat production index, Türkiye, Manufacture of vegetable and animal oils and fats (C104); 2021 = 100 |
| `prod_at_c11` | dropped | past |  |  | -0.0157 | -0.0072 | -0.218 | 2 | Eurostat production index, Austria, Manufacture of beverages (C11); 2021 = 100 |
| `prod_hu_c11` | dropped | past |  |  | -0.0157 | -0.0071 | -0.218 | 2 | Eurostat production index, Hungary, Manufacture of beverages (C11); 2021 = 100 |
| `prod_gr_c11` | dropped | past |  |  | -0.0156 | -0.0072 | -0.218 | 2 | Eurostat production index, Greece, Manufacture of beverages (C11); 2021 = 100 |
| `dv_mix6` | dropped | past |  | +0.0058 | -0.0155 | -0.0061 | -0.218 | 8 | Derived: mean(zscore(prod_it_c1073), zscore(prod_es_c107), zscore(prod_tr_c1041), zscore(prod_de_c108), zscore(prod_lv_c102), zscore(prod_mk_c10)) (composite of the 6 best individual production-index gainers (each redundant alone)) |
| `prod_lt_c102` | dropped | past |  |  | -0.0155 | -0.0068 | -0.218 | 4 | Eurostat production index, Lithuania, Processing and preserving of fish, crustaceans and molluscs (C102); 2021 = 100 |
| `prod_de_c1072` | dropped | past |  | +0.0032 | -0.0152 | -0.0058 | -0.212 | 6 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of rusks and biscuits; manufacture of preserved pastry goods and cakes (C1072); 2021 = 100 |
| `prod_gr_c1082` | dropped | past |  |  | -0.0151 | -0.0060 | -0.211 | 4 | Eurostat production index, Greece, Manufacture of cocoa, chocolate and sugar confectionery (C1082); 2021 = 100 |
| `prod_lt_c11` | dropped | past |  |  | -0.0150 | -0.0069 | -0.208 | 2 | Eurostat production index, Lithuania, Manufacture of beverages (C11); 2021 = 100 |
| `prod_nl_c11` | dropped | past |  |  | -0.0149 | -0.0065 | -0.207 | 2 | Eurostat production index, Netherlands, Manufacture of beverages (C11); 2021 = 100 |
| `weekdays` | dropped | known |  | -0.0020 | -0.0149 | -0.0067 | -0.211 | 6 | Number of weekdays (Mon-Fri) in the month |
| `prod_es_b0893` | dropped | past |  |  | -0.0148 | -0.0056 | -0.207 | 4 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Extraction of salt (B0893); 2021 = 100 |
| `prod_it_c11` | dropped | past |  |  | -0.0147 | -0.0065 | -0.206 | 2 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of beverages (C11); 2021 = 100 |
| `prod_fi_c11` | dropped | past |  |  | -0.0146 | -0.0065 | -0.203 | 2 | Eurostat production index, Finland, Manufacture of beverages (C11); 2021 = 100 |
| `prod_fr_c11` | dropped | past |  |  | -0.0144 | -0.0065 | -0.202 | 2 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of beverages (C11); 2021 = 100 |
| `prod_fr_c110` | dropped | past |  |  | -0.0144 | -0.0065 | -0.202 | 2 | Eurostat production index, France (incl. Saint Barthélemy 'BL' -> 2012; incl. French Guiana 'GF', Guadeloupe 'GP', Martinique 'MQ', Réunion 'RE' from 1997; incl. Mayotte 'YT' from 2014), Manufacture of beverages (C110); 2021 = 100 |
| `prod_no_c11` | dropped | past |  |  | -0.0144 | -0.0065 | -0.201 | 2 | Eurostat production index, Norway (incl. Svalbard and Jan Mayen 'SJ' -> 1994 and again from 1997), Manufacture of beverages (C11); 2021 = 100 |
| `dv_eu8raw` | dropped | past |  |  | -0.0143 | -0.0054 | -0.201 | 1 | Derived: mean(prod_it_c1073, prod_es_c107, prod_tr_c1041, prod_de_c108, prod_lv_c102, prod_mk_c10, prod_es_c1071, prod_it_c1071) (raw-level mean of 8 best production indices) |
| `imp_180310_ci` | dropped | past |  |  | -0.0137 | -0.0058 | -0.195 | 1 | French imports of Cocoa paste (excl. defatted) (HS6 180310) from Côte d’Ivoire (Ivory Coast), t (Comext) |
| `imp_080222_tr` | dropped | past |  | +0.0001 | -0.0135 | -0.0050 | -0.190 | 4 | French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Türkiye, t (Comext) |
| `imp_151329_es` | dropped | past |  |  | -0.0135 | -0.0050 | -0.190 | 1 | French imports of Palm kernel and babassu oil and their fractions, whether or not ref... (HS6 151329) from Spain (incl. Canary Islands 'XB' from 1997), t (Comext) |
| `imp_291241_us` | dropped | past |  |  | -0.0135 | -0.0053 | -0.191 | 1 | French imports of Vanillin "4-hydroxy-3-methoxybenzaldehyde" (HS6 291241) from United States (incl. Navassa Island (part of 'UM') from 1995 -> 2000), t (Comext) |
| `imp_291241_all` | dropped | past |  |  | -0.0134 | -0.0052 | -0.189 | 1 | French imports of Vanillin "4-hydroxy-3-methoxybenzaldehyde" (HS6 291241) from all origin countries, t (Comext) |
| `prod_mk_c11` | dropped | past |  |  | -0.0134 | -0.0055 | -0.187 | 2 | Eurostat production index, North Macedonia, Manufacture of beverages (C11); 2021 = 100 |
| `imp_291241_it` | dropped | past |  |  | -0.0132 | -0.0051 | -0.187 | 1 | French imports of Vanillin "4-hydroxy-3-methoxybenzaldehyde" (HS6 291241) from Italy (incl. San Marino 'SM' -> 1993), t (Comext) |
| `prod_it_c107` | dropped | past |  | +0.0001 | -0.0132 | -0.0053 | -0.188 | 4 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of bakery and farinaceous products (C107); 2021 = 100 |
| `imp_180400_es` | dropped | past |  |  | -0.0131 | -0.0051 | -0.186 | 1 | French imports of Cocoa butter, fat and oil (HS6 180400) from Spain (incl. Canary Islands 'XB' from 1997), t (Comext) |
| `uv_170114_nl` | dropped | past |  |  | -0.0130 | -0.0053 | -0.184 | 1 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Netherlands, EUR/kg (Comext) |
| `dv_cocoa_yoy` | dropped | past |  |  | -0.0128 | -0.0050 | -0.178 | 3 | Derived: yoy(fred_pcocousdm) (global cocoa price momentum may signal cost pressure and demand shifts in chocolate biscuits) |
| `dv_eu5it` | dropped | past |  |  | -0.0128 | -0.0050 | -0.178 | 3 | Derived: mean(zscore(prod_tr_c1041), zscore(prod_de_c108), zscore(prod_lv_c102), zscore(prod_mk_c10), zscore(prod_it_c1073)) (best 4 plus IT biscuits) |
| `uv_170211_dk` | dropped | past |  |  | -0.0128 | -0.0052 | -0.182 | 1 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Denmark, EUR/kg (Comext) |
| `imp_283630_pl` | dropped | past |  | +0.0010 | -0.0127 | -0.0048 | -0.179 | 5 | French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Poland, t (Comext) |
| `imp_170199_be` | dropped | past |  | -0.0004 | -0.0125 | -0.0054 | -0.177 | 4 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) |
| `imp_170219_nl` | dropped | past |  |  | -0.0125 | -0.0049 | -0.177 | 1 | French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170219) from Netherlands, t (Comext) |
| `uv_110100_ie` | dropped | past |  |  | -0.0125 | -0.0049 | -0.177 | 1 | Unit value of French imports of Wheat or meslin flour (HS6 110100) from Ireland (Eire), EUR/kg (Comext) |
| `uv_250100_za` | dropped | past |  |  | -0.0125 | -0.0046 | -0.178 | 1 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from South Africa (incl. Namibia 'NA' -> 1989), EUR/kg (Comext) |
| `imp_170114_all` | dropped | past |  |  | -0.0123 | -0.0050 | -0.174 | 1 | French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from all origin countries, t (Comext) |
| `imp_151110_all` | dropped | past |  |  | -0.0122 | -0.0050 | -0.173 | 1 | French imports of Crude palm oil (HS6 151110) from all origin countries, t (Comext) |
| `imp_170199_all` | dropped | past |  | +0.0016 | -0.0119 | -0.0053 | -0.168 | 4 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, t (Comext) |
| `uv_292320_nl` | dropped | past |  |  | -0.0119 | -0.0044 | -0.170 | 1 | Unit value of French imports of Lecithins and other phosphoaminolipids, whether or not chemically d... (HS6 292320) from Netherlands, EUR/kg (Comext) |
| `imp_180310_gh` | dropped | past |  |  | -0.0118 | -0.0046 | -0.167 | 1 | French imports of Cocoa paste (excl. defatted) (HS6 180310) from Ghana, t (Comext) |
| `imp_170199_de` | dropped | past |  |  | -0.0117 | -0.0051 | -0.165 | 1 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Germany (incl. German Democratic Republic 'DD' from 1991), t (Comext) |
| `imp_180310_ch` | dropped | past |  |  | -0.0117 | -0.0050 | -0.165 | 1 | French imports of Cocoa paste (excl. defatted) (HS6 180310) from Switzerland (incl. Liechtenstein 'LI' -> 1994), t (Comext) |
| `imp_180310_es` | dropped | past |  | -0.0001 | -0.0117 | -0.0049 | -0.165 | 4 | French imports of Cocoa paste (excl. defatted) (HS6 180310) from Spain (incl. Canary Islands 'XB' from 1997), t (Comext) |
| `uv_170219_all` | dropped | past |  |  | -0.0117 | -0.0047 | -0.166 | 1 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170219) from all origin countries, EUR/kg (Comext) |
| `uv_170219_nl` | dropped | past |  |  | -0.0116 | -0.0048 | -0.164 | 1 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170219) from Netherlands, EUR/kg (Comext) |
| `imp_170211_be` | dropped | past |  |  | -0.0115 | -0.0048 | -0.163 | 1 | French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) |
| `imp_250100_be` | dropped | past |  |  | -0.0115 | -0.0042 | -0.161 | 1 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) |
| `uv_170114_it` | dropped | past |  |  | -0.0115 | -0.0049 | -0.163 | 1 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) |
| `imp_180400_gb` | dropped | past |  |  | -0.0112 | -0.0045 | -0.161 | 1 | French imports of Cocoa butter, fat and oil (HS6 180400) from United Kingdom, t (Comext) |
| `imp_250100_br` | dropped | past |  |  | -0.0112 | -0.0043 | -0.158 | 1 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Brazil, t (Comext) |
| `imp_040510_fi` | dropped | past |  |  | -0.0111 | -0.0041 | -0.156 | 1 | French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Finland, t (Comext) |
| `imp_180310_be` | dropped | past |  |  | -0.0111 | -0.0047 | -0.158 | 1 | French imports of Cocoa paste (excl. defatted) (HS6 180310) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) |
| `uv_170199_cz` | dropped | past |  |  | -0.0111 | -0.0045 | -0.157 | 1 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Czechia, EUR/kg (Comext) |
| `imp_250100_at` | dropped | past |  |  | -0.0110 | -0.0045 | -0.156 | 1 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Austria, t (Comext) |
| `uv_040900_hu` | dropped | past |  |  | -0.0110 | -0.0043 | -0.155 | 1 | Unit value of French imports of Natural honey (HS6 040900) from Hungary, EUR/kg (Comext) |
| `uv_180310_de` | dropped | past |  |  | -0.0110 | -0.0045 | -0.156 | 1 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `fred_pcocousdm` | dropped | past |  | +0.0027 | -0.0109 | -0.0045 | -0.155 | 5 | Global cocoa price, USD/t (FRED PCOCOUSDM) |
| `uv_110100_jp` | dropped | past |  |  | -0.0109 | -0.0045 | -0.155 | 1 | Unit value of French imports of Wheat or meslin flour (HS6 110100) from Japan, EUR/kg (Comext) |
| `imp_180500_us` | dropped | past |  |  | -0.0108 | -0.0045 | -0.152 | 1 | French imports of Cocoa powder, not containing added sugar or other sweetening matter (HS6 180500) from United States (incl. Navassa Island (part of 'UM') from 1995 -> 2000), t (Comext) |
| `uv_250100_il` | dropped | past |  |  | -0.0108 | -0.0038 | -0.153 | 1 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Israel (incl. West Bank and Gaza Strip 'XP' -> 1994), EUR/kg (Comext) |
| `uv_170211_ie` | dropped | past |  |  | -0.0107 | -0.0044 | -0.152 | 1 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Ireland (Eire), EUR/kg (Comext) |
| `imp_230230_be` | dropped | past |  |  | -0.0103 | -0.0038 | -0.147 | 1 | French imports of Bran, sharps and other residues of wheat, whether or not in the for... (HS6 230230) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) |
| `dv_bakery_comp` | dropped | past |  |  | -0.0102 | -0.0039 | -0.146 | 1 | Derived: mean(zscore(prod_es_c107), zscore(prod_it_c107), zscore(prod_lv_c107), zscore(prod_de_c107)) (composite of EU bakery production indices (C107) as demand-momentum signal for biscuit output) |
| `dv_cfr` | dropped | past |  |  | -0.0102 | -0.0039 | -0.146 | 1 | Derived: mean(zscore(fr_bakery_index), zscore(fr_food_index), zscore(fr_chocolate_index), zscore(prod_es_c107), zscore(prod_it_c1073)) (composite of French food/bakery/chocolate indices plus ES/IT bakery) |
| `dv_cimp` | dropped | past |  | +0.0058 | -0.0102 | -0.0040 | -0.146 | 4 | Derived: mean(zscore(imp_283630_pl), zscore(imp_170199_all), zscore(uv_250100_mg), zscore(imp_291241_it), zscore(imp_170211_ie), zscore(imp_180310_es)) (composite of top screening import/uv candidates (bicarbonate, sugar, salt UV, vanillin, lactose, cocoa paste)) |
| `dv_clag` | dropped | past |  |  | -0.0102 | -0.0039 | -0.146 | 1 | Derived: mean(zscore(lag(prod_es_c107, 3)), zscore(lag(prod_it_c1073, 3)), zscore(lag(prod_tr_c1041, 3)), zscore(lag(prod_de_c108, 3)), zscore(lag(prod_lv_c102, 3)), zscore(lag(prod_mk_c10, 3))) (lag-3 aligned composite of best prod indices) |
| `dv_cyoyo6` | dropped | past |  |  | -0.0102 | -0.0039 | -0.146 | 1 | Derived: mean(yoy(prod_it_c1073), yoy(prod_es_c107), yoy(prod_tr_c1041), yoy(prod_de_c108), yoy(prod_lv_c102), yoy(prod_mk_c10)) (composite of yoy growth of 6 best prod indices) |
| `dv_eu4roll` | dropped | past |  |  | -0.0102 | -0.0039 | -0.146 | 1 | Derived: mean(zscore(rolling_mean(prod_tr_c1041, 3)), zscore(rolling_mean(prod_de_c108, 3)), zscore(rolling_mean(prod_lv_c102, 3)), zscore(rolling_mean(prod_mk_c10, 3))) (3m-smoothed zscore composite of best 4) |
| `dv_eu5imp` | dropped | past |  |  | -0.0102 | -0.0039 | -0.146 | 2 | Derived: mean(zscore(prod_tr_c1041), zscore(prod_de_c108), zscore(prod_lv_c102), zscore(prod_mk_c10), zscore(imp_180310_es)) (best 4 plus cocoa paste imports ES) |
| `dv_mix3` | dropped | past |  |  | -0.0102 | -0.0039 | -0.146 | 1 | Derived: mean(zscore(prod_it_c1073), zscore(prod_es_c107), zscore(imp_180310_es)) (composite of top-3 gainers incl cocoa paste imports) |
| `dv_mix8` | dropped | past |  |  | -0.0102 | -0.0039 | -0.146 | 1 | Derived: mean(zscore(prod_it_c1073), zscore(prod_es_c107), zscore(prod_tr_c1041), zscore(prod_de_c108), zscore(prod_lv_c102), zscore(prod_mk_c10), zscore(imp_180310_es), zscore(imp_170211_ie)) (composite of top-8 gainers) |
| `dv_vol_idx` | dropped | past |  | +0.0058 | -0.0102 | -0.0040 | -0.146 | 4 | Derived: mean(zscore(imp_151110_all), zscore(imp_170199_all)) (composite of palm oil and sugar import tonnage as one input-volume/tightness signal) |
| `imp_292320_all` | dropped | past |  |  | -0.0102 | -0.0041 | -0.145 | 1 | French imports of Lecithins and other phosphoaminolipids, whether or not chemically d... (HS6 292320) from all origin countries, t (Comext) |
| `uv_170114_es` | dropped | past |  |  | -0.0102 | -0.0040 | -0.146 | 1 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) |
| `uv_040221_nl` | dropped | past |  |  | -0.0101 | -0.0041 | -0.142 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from Netherlands, EUR/kg (Comext) |
| `uv_230230_all` | dropped | past |  |  | -0.0101 | -0.0039 | -0.143 | 1 | Unit value of French imports of Bran, sharps and other residues of wheat, whether or not in the for... (HS6 230230) from all origin countries, EUR/kg (Comext) |
| `imp_110710_gb` | dropped | past |  | +0.0009 | -0.0098 | -0.0043 | -0.138 | 4 | French imports of Malt (excl. roasted) (HS6 110710) from United Kingdom, t (Comext) |
| `uv_170114_all` | dropped | past |  |  | -0.0098 | -0.0041 | -0.140 | 1 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from all origin countries, EUR/kg (Comext) |
| `imp_151110_be` | dropped | past |  |  | -0.0097 | -0.0042 | -0.137 | 1 | French imports of Crude palm oil (HS6 151110) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) |
| `imp_110100_pt` | dropped | past |  |  | -0.0096 | -0.0038 | -0.136 | 1 | French imports of Wheat or meslin flour (HS6 110100) from Portugal, t (Comext) |
| `imp_170114_br` | dropped | past |  |  | -0.0093 | -0.0036 | -0.132 | 1 | French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Brazil, t (Comext) |
| `uv_250100_ch` | dropped | past |  |  | -0.0090 | -0.0039 | -0.128 | 1 | Unit value of French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Switzerland (incl. Liechtenstein 'LI' -> 1994), EUR/kg (Comext) |
| `dv_es107_yoy` | dropped | past |  |  | -0.0089 | -0.0039 | -0.129 | 1 | Derived: yoy(prod_es_c107) (Spanish bakery production growth as a smoother momentum signal for French biscuit demand) |
| `ext_consumers_confidence_indicator_and_surve` | dropped | past |  |  | -0.0089 | -0.0039 | -0.129 | 1 | Consumers confidence indicator and survey results - monthly data (EI_BSCO_M) (Eurostat (European Commission)); Balance (percentage points); monthly; fetched by the web agent from ec.europa.eu |
| `uv_230230_be` | dropped | past |  | +0.0023 | -0.0083 | -0.0031 | -0.118 | 4 | Unit value of French imports of Bran, sharps and other residues of wheat, whether or not in the for... (HS6 230230) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_180100_all` | dropped | past |  |  | -0.0081 | -0.0033 | -0.116 | 1 | Unit value of French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from all origin countries, EUR/kg (Comext) |
| `uv_180400_gb` | dropped | past |  |  | -0.0081 | -0.0032 | -0.116 | 1 | Unit value of French imports of Cocoa butter, fat and oil (HS6 180400) from United Kingdom, EUR/kg (Comext) |
| `imp_110100_jp` | dropped | past |  |  | -0.0074 | -0.0033 | -0.104 | 1 | French imports of Wheat or meslin flour (HS6 110100) from Japan, t (Comext) |
| `fr_food_index` | dropped | past |  | -0.0009 | -0.0009 | -0.0006 | -0.014 | 1 | Eurostat production index, France, food products (C10) |
| `fr_bakery_index` | dropped | past |  | -0.0004 | -0.0004 | -0.0007 | -0.007 | 1 | Eurostat production index, France, bakery and farinaceous products (C107) |
| `fr_chocolate_index` | dropped | past |  | +0.0005 | +0.0005 | +0.0004 | +0.007 | 1 | Eurostat production index, France, cocoa, chocolate and confectionery (C1082) |
| `de_biscuit_index` | not tried | past |  |  |  |  |  | 0 | Eurostat production index, Germany, rusks and biscuits (C1072) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-05, final holdout). 3 backtest run(s) in this context, 2 distinct frozen config(s); latest run 2026-12-05 14:43 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b08ff669e64eac8874bb30ee6b88ede5).

Note: this backtest predates the current frozen config (frozen 2026-12-08 13:51 UTC); its `timestral_vibe` row used the variables listed below, not the current ones. It has not been re-run.

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.028 | 0.028 | 0.430 | -0.028 | 0.00 | - |
| timestral_history_only | 0.054 | 0.031 | 0.839 | -0.025 | 0.83 | - |
| timestral_vibe | 0.063 | 0.033 | 0.981 | -0.016 | 1.00 | working_days_fr, de_biscuit_index |
| timestral_enriched | 0.063 | 0.033 | 0.981 | -0.016 | 1.00 | working_days_fr, de_biscuit_index |


#### Frozen configs of this context (validation folds; the latest is the current one)

| config | frozen | criterion | variables | experiments | web-agent calls | WAPE | WQL | MASE | Vibe trace |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| history only | - | - | - | - | - | 0.0766 | 0.0455 | 1.087 | |
| current | 2026-12-08 13:52 | wape | prod_lv_c11,prod_de_c11,prod_de_c1073,prod_fr_c101,prod_tr_c1072 | 505 | 0 | 0.0606 | 0.0384 | 0.864 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b0bdfa36984e13ade4f243f3e626d9d0) |

#### Candidate catalogue and pre-screening

Catalogue: 749 series (imp 277, prod 247, uv 207, fred 13, ext 5; prod = production indices, imp = imports in tonnes, uv = import unit values, fred = commodity prices / FX, ext = fetched by the web agent).
Screening (`bp screen-vars`, 2026-12-08 13:26 UTC): 797 candidates x 1 scope(s), YoY rank correlation at usable lags, data before 2024-09 only (earliest validation fold); top 15 kept per scope. With this many comparisons the top of the list holds chance correlations: only validation decides.

| rank | candidate (scope all) | score | r | lag | n | status |
|---:|---|---:|---:|---:|---:|---|
| 1 | `imp_283630_pl` | 0.409 | +0.409 | 3 | 101 | dropped |
| 2 | `imp_170199_all` | 0.399 | +0.399 | 5 | 99 | dropped |
| 3 | `dv_cimp` | 0.382 | -0.382 | 4 | 89 | dropped |
| 4 | `dv_haz_tr_lag2` | 0.355 | -0.355 | 4 | 98 | dropped |
| 5 | `prod_es_c107` | 0.354 | +0.354 | 3 | 101 | dropped |
| 6 | `imp_180310_es` | 0.352 | -0.352 | 4 | 100 | dropped |
| 7 | `imp_170199_be` | 0.349 | +0.349 | 5 | 99 | dropped |
| 8 | `imp_110710_gb` | 0.340 | +0.340 | 3 | 101 | dropped |
| 9 | `dv_mix6` | 0.336 | +0.336 | 3 | 90 | dropped |
| 10 | `uv_230230_be` | 0.333 | +0.333 | 5 | 99 | dropped |
| 11 | `dv_mix6raw` | 0.328 | -0.328 | 4 | 100 | dropped |
| 12 | `prod_it_c101` | 0.326 | +0.326 | 3 | 101 | dropped |
| 13 | `dv_vol_idx` | 0.322 | -0.322 | 3 | 90 | dropped |
| 14 | `prod_fr_c109` | 0.320 | -0.320 | 4 | 100 | dropped |
| 15 | `prod_es_c106` | 0.317 | +0.317 | 3 | 101 | dropped |

Catalogue series tested by the tuner: 147 (5 retained).

#### Web agent (H) calls by the tuner (latest tuning run)

0 call(s).

**Series fetched by the web agent** (any session; status for this target):

| name | dataset | source | months | lag | status |
|---|---|---|---|---:|---|
| `ext_producer_price_index_by_commodity_proces` | Producer Price Index by Commodity: Processed Foods and Feeds (U.S. Bureau of Labor Statistic) | https://fred.stlouisfed.org/series/WPU0252 | 2015-01..2026-10 | 1 | not tried |
| `ext_gistemp_v4_global_mean_surface_temperatu` | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-O (NASA Goddard Institute for Spa) | https://data.giss.nasa.gov/gistemp/ | 2015-01..2026-10 | 1 (default) | not tried |
| `ext_fao_food_price_index_nominal_indices_fro` | FAO Food Price Index (Nominal indices from 1990 onwards, mon (Food and Agriculture Organizat) | https://www.fao.org/worldfoodsituation/foodpricesindex | 2015-01..2026-11 | 1 | not tried |
| `ext_frankfurter_eur_try_exchange_rates` | Frankfurter — EUR/TRY exchange rates (Frankfurter (open-source proje) | https://frankfurter.dev/ | 2015-01..2026-12 | 1 (default) | not tried |
| `ext_consumers_confidence_indicator_and_surve` | Consumers confidence indicator and survey results - monthly  (Eurostat (European Commission)) |  | 2015-02..2026-11 | 1 (default) | dropped |

## price

**Backtest runs per window** (every run is kept; the one-run rule ended with the hackathon):

| window | kind | runs |
|---|---|---:|
| 2026-03..2026-05 | final holdout | 3 |
| 2026-06..2026-08 | final holdout | 0 |

### Current context: history from 2015-01

- **Retained variables**: (none: history only)
- **Tuning criterion**: `wape` (mean over the validation folds 2024-09, 2024-12, 2025-03, 2025-06, 2025-09, 2025-12), min gain 0.003
- **Frozen on**: 2026-12-08 14:13 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-209M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 221 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.2104, WQL 0.1422, MASE 0.924
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/615a393faeb7bb0d90ccfc8a531a5021) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/7c7f736e441ffd273d382e504dc2cf86)

**Rationale (frozen)**

> [source=auto] Vibe stopped (turn_limit) without freezing; automatic freeze of history only: no set of the session passes the margin rule: kept nothing; validation wape 0.2104 vs history only 0.2104. Best set seen (not compliant): uv_110811_nl,dv_own_price_yoy,uv_151190_nl,cocoa_price_record_surge,turkey_april_frost_hazelnut_crop_damage,dv_cocoa_yoy,uv_110100_all,dv_wheat_yoy (0.2009).

#### Variables studied (83)

Δ alone = the variable as the only covariate, on the tuning criterion `wape` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (wape) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `cocoa_price_record_surge` | dropped | known |  | +0.0021 | -0.0101 | -0.0043 | -0.025 | 92 | Cocoa prices surged to a record $10.75/kg in January 2025, the largest increase in over six decades, driven by poor weather in West Africa and Cacao swollen shoot virus, raising costs for European fat-reduced cocoa powder producers. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2025-02-06, source: h-agent) |
| `dv_cocoa_yoy` | dropped | past |  |  | -0.0101 | -0.0043 | -0.025 | 83 | Derived: yoy(fred_pcocousdm) (global cocoa price momentum may signal cost pressure and demand shifts in chocolate biscuits) |
| `dv_own_price_yoy` | dropped | past |  | -0.0001 | -0.0101 | -0.0043 | -0.025 | 125 | Derived: yoy(own_unit_price) |
| `dv_wheat_yoy` | dropped | past |  |  | -0.0101 | -0.0043 | -0.020 | 26 | Derived: yoy(fred_pwheamtusdm) (wheat price momentum leads wheat product flows) |
| `turkey_april_frost_hazelnut_crop_damage` | dropped | known |  |  | -0.0101 | -0.0043 | -0.025 | 93 | Severe frost in April 2025 devastated Turkey's hazelnut crops across 36 provinces, driving wholesale prices up 34% and disrupting global confectionery supply chains. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2025-08-10, source: h-agent) |
| `uv_110100_all` | dropped | past |  |  | -0.0101 | -0.0043 | -0.025 | 40 | Unit value of French imports of Wheat or meslin flour (HS6 110100) from all origin countries, EUR/kg (Comext) |
| `uv_151190_nl` | dropped | past |  | -0.0039 | -0.0101 | -0.0043 | -0.025 | 106 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Netherlands, EUR/kg (Comext) |
| `uv_110811_nl` | dropped | past |  | -0.0032 | -0.0097 | -0.0033 | -0.025 | 106 | Unit value of French imports of Wheat starch (HS6 110811) from Netherlands, EUR/kg (Comext) |
| `uv_170199_mu@sugar` | dropped | past | yes |  | -0.0094 | -0.0026 | -0.025 | 6 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Mauritius, EUR/kg (Comext) [only for the sugar series] |
| `uv_151190_be` | dropped | past |  | -0.0035 | -0.0093 | -0.0028 | -0.013 | 3 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_080222_all` | dropped | past |  |  | -0.0092 | -0.0016 | -0.025 | 5 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from all origin countries, EUR/kg (Comext) |
| `fr_grain_mill_index` | dropped | past |  |  | -0.0090 | -0.0031 | -0.016 | 2 | Eurostat production index, France, grain mill and starch products (C106) |
| `fr_oils_fats_index` | dropped | past |  |  | -0.0090 | -0.0033 | -0.011 | 1 | Eurostat production index, France, vegetable and animal oils and fats (C104) |
| `dv_own_uv_yoy` | dropped | past |  | -0.0001 | -0.0088 | -0.0016 | -0.013 | 7 | Derived: yoy(per_flow(uv_{hs6}_all)) (yoy growth of each flow's own all-origin import UV: momentum of its own market) |
| `dv_own_uv_z` | dropped | past |  | +0.0004 | -0.0088 | -0.0019 | -0.015 | 6 | Derived: zscore(per_flow(uv_{hs6}_all)) (own-market UV deviation from its own past) |
| `uv_040210_all` | dropped | past |  | -0.0020 | -0.0087 | -0.0025 | -0.008 | 8 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) |
| `dv_haz_uv_yoy` | dropped | past |  |  | -0.0086 | -0.0020 | -0.014 | 2 | Derived: yoy(uv_080222_tr) (Hazelnut import unit-value growth signals cost shock pass-through to production) |
| `uv_080222_tr` | dropped | past |  |  | -0.0086 | -0.0004 | -0.020 | 3 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Türkiye, EUR/kg (Comext) |
| `matched_sector_fr` | dropped | past | yes |  | -0.0084 | -0.0023 | -0.010 | 1 | Per flow: Eurostat production index in France of the flow's own material sector (NACE code from the materials master data, e.g. dairy for milk powder, grain milling for flour) - French demand-side activity for that material |
| `matched_sector_origin` | dropped | past | yes |  | -0.0084 | -0.0006 | -0.018 | 1 | Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country (supply-side activity where the goods come from); missing (masked) when Eurostat does not cover that country |
| `uv_180500_all@fat_reduced_cocoa` | dropped | past | yes |  | -0.0084 | -0.0021 | -0.011 | 3 | Unit value of French imports of Cocoa powder, not containing added sugar or other sweetening matter (HS6 180500) from all origin countries, EUR/kg (Comext) [only for the fat_reduced_cocoa series] |
| `uv_110811_be` | dropped | past |  | -0.0024 | -0.0082 | -0.0021 | -0.010 | 3 | Unit value of French imports of Wheat starch (HS6 110811) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_170199_all` | dropped | past |  |  | -0.0081 | -0.0020 | -0.009 | 10 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from all origin countries, EUR/kg (Comext) |
| `palm_oil_supply_constraints_2025` | dropped | known |  |  | -0.0080 | -0.0022 | -0.015 | 3 | MARC Ratings forecast crude palm oil prices to rise to RM4,600/tonne in 2025 due to supply-side challenges including weather disruptions in Malaysia and reduced exports from Indonesia, affecting palm oil and palm kernel oil costs for European manufacturers. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2024-12-20, source: h-agent) |
| `dv_self_uv_lag` | dropped | past |  | -0.0012 | -0.0079 | -0.0017 | -0.013 | 32 | Derived: per_flow(uv_{hs6}_{country}) (each flow's own public import unit value from its own origin (lagged by publication delay) as autoregressive anchor) |
| `uv_151190_se` | dropped | past |  | -0.0030 | -0.0078 | -0.0024 | -0.009 | 2 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Sweden, EUR/kg (Comext) |
| `uv_170199_be` | dropped | past |  |  | -0.0078 | -0.0014 | -0.005 | 1 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_040510_de` | dropped | past |  | -0.0002 | -0.0076 | -0.0001 | -0.018 | 2 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `uv_151110_my` | dropped | past |  | -0.0025 | -0.0076 | -0.0017 | -0.012 | 2 | Unit value of French imports of Crude palm oil (HS6 151110) from Malaysia, EUR/kg (Comext) |
| `dv_own_uv_rm3` | dropped | past |  | -0.0009 | -0.0075 | -0.0003 | -0.011 | 5 | Derived: rolling_mean(per_flow(uv_{hs6}_all), 3) (smoothed own-market UV per flow) |
| `uv_040900_ua` | dropped | past |  | -0.0008 | -0.0073 | -0.0008 | -0.020 | 2 | Unit value of French imports of Natural honey (HS6 040900) from Ukraine, EUR/kg (Comext) |
| `dv_own_uv` | dropped | past |  | -0.0020 | -0.0071 | -0.0032 | -0.013 | 35 | Derived: per_flow(uv_{hs6}_all) (each flow gets the all-origin unit value of its own HS6 product: own-market price level for every material) |
| `uv_040210_de` | dropped | past |  | -0.0013 | -0.0071 | -0.0023 | -0.014 | 2 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `uv_151190_all` | dropped | past |  | -0.0008 | -0.0071 | -0.0028 | -0.007 | 6 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from all origin countries, EUR/kg (Comext) |
| `uv_110811_de` | dropped | past |  | -0.0023 | -0.0069 | -0.0018 | -0.011 | 2 | Unit value of French imports of Wheat starch (HS6 110811) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `uv_180620_ci` | dropped | past |  |  | -0.0067 | -0.0011 | -0.025 | 1 | Unit value of French imports of Chocolate and other food preparations containing cocoa, in blocks,... (HS6 180620) from Côte d’Ivoire (Ivory Coast), EUR/kg (Comext) |
| `uv_151110_be` | dropped | past |  | -0.0009 | -0.0066 | -0.0016 | -0.015 | 6 | Unit value of French imports of Crude palm oil (HS6 151110) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_180620_all` | dropped | past |  |  | -0.0065 | -0.0004 | -0.018 | 2 | Unit value of French imports of Chocolate and other food preparations containing cocoa, in blocks,... (HS6 180620) from all origin countries, EUR/kg (Comext) |
| `uv_040210_nl` | dropped | past |  | -0.0014 | -0.0064 | -0.0026 | -0.016 | 2 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Netherlands, EUR/kg (Comext) |
| `hs6_total_imports` | dropped | past | yes |  | -0.0063 | -0.0016 | -0.008 | 2 | Per flow: total French imports of the flow's product (HS6 code) from all origin countries, tonnes (market size and substitution between origins; Comext) |
| `uv_110811_it` | dropped | past |  | -0.0009 | -0.0063 | -0.0003 | -0.015 | 2 | Unit value of French imports of Wheat starch (HS6 110811) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) |
| `uv_040510_all` | dropped | past |  | +0.0023 | -0.0062 | +0.0009 | -0.021 | 3 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from all origin countries, EUR/kg (Comext) |
| `uv_040510_es` | dropped | past |  | -0.0009 | -0.0061 | -0.0001 | -0.023 | 2 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) |
| `uv_040510_nl` | dropped | past |  | +0.0023 | -0.0060 | +0.0004 | -0.016 | 2 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Netherlands, EUR/kg (Comext) |
| `uv_110811_all` | dropped | past |  | -0.0019 | -0.0059 | -0.0012 | -0.012 | 7 | Unit value of French imports of Wheat starch (HS6 110811) from all origin countries, EUR/kg (Comext) |
| `uv_180100_all` | dropped | past |  |  | -0.0059 | +0.0019 | -0.007 | 2 | Unit value of French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from all origin countries, EUR/kg (Comext) |
| `uv_151110_all` | dropped | past |  | +0.0011 | -0.0055 | -0.0011 | -0.018 | 8 | Unit value of French imports of Crude palm oil (HS6 151110) from all origin countries, EUR/kg (Comext) |
| `cocoa_price` | dropped | past |  |  | -0.0052 | +0.0004 | -0.006 | 2 | Global cocoa price, USD/t (FRED PCOCOUSDM) |
| `fr_dairy_index` | dropped | past |  |  | -0.0047 | +0.0006 | -0.006 | 1 | Eurostat production index, France, dairy products (C105) |
| `uv_040510_ie` | dropped | past |  | +0.0029 | -0.0046 | +0.0007 | -0.014 | 5 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Ireland (Eire), EUR/kg (Comext) |
| `uv_151190_es` | dropped | past |  | -0.0019 | -0.0045 | +0.0002 | -0.020 | 5 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) |
| `uv_180500_all` | dropped | past |  |  | -0.0043 | -0.0001 | -0.009 | 2 | Unit value of French imports of Cocoa powder, not containing added sugar or other sweetening matter (HS6 180500) from all origin countries, EUR/kg (Comext) |
| `uv_040510_be` | dropped | past |  | +0.0044 | -0.0039 | +0.0011 | -0.015 | 2 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Belgium (incl. Luxembourg 'LU' -> 1998), EUR/kg (Comext) |
| `uv_040510_pl` | dropped | past |  | +0.0036 | -0.0039 | +0.0013 | -0.020 | 2 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Poland, EUR/kg (Comext) |
| `dv_cocoa_eur` | dropped | past |  |  | -0.0037 | +0.0016 | +0.000 | 1 | Derived: ratio(cocoa_price, fred_exuseu) (cocoa price in EUR/t (USD price / USD-per-EUR) is the direct EUR input cost for cocoa flows) |
| `dv_hazel_lvl@hazelnuts` | dropped | past | yes | -0.0015 | -0.0030 | +0.0002 | +0.012 | 2 | Derived: mean(uv_080222_ge, uv_080222_tr, uv_080222_all) (raw-level composite of hazelnut import UVs by origin) [only for the hazelnuts series] |
| `dv_other_big@hazelnuts` | dropped | past | yes | -0.0026 | -0.0030 | -0.0007 | +0.012 | 7 | Derived: mean(uv_080222_ge, uv_080222_tr, uv_080222_all, uv_151110_all, zscore(imp_151110_all), zscore(imp_170199_all)) (non-cocoa composite: hazelnut UVs by origin, palm oil UV, normalized palm/sugar import tonnage) [only for the hazelnuts series] |
| `dv_x8@hazelnuts` | dropped | past | yes | -0.0024 | -0.0026 | -0.0003 | +0.013 | 2 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_080222_ge, uv_080222_tr, uv_151110_all, zscore(imp_170199_all), zscore(imp_151110_all)) (market composite with hazelnut origins and palm/sugar tonnage) [only for the hazelnuts series] |
| `dv_try_z` | dropped | past |  |  | -0.0024 | -0.0017 | -0.004 | 1 | Derived: zscore(ext_frankfurter_eur_try_exchange_rates) (lira deviation from its own past) |
| `dv_x7@hazelnuts` | dropped | past | yes | -0.0012 | -0.0022 | +0.0008 | +0.014 | 2 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all, zscore(imp_170199_all)) (market composite incl sugar tonnage to complement own UV) [only for the hazelnuts series] |
| `dv_mega_mix@hazelnuts` | dropped | past | yes | -0.0018 | -0.0018 | +0.0002 | +0.015 | 1 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_180310_all, uv_180620_all, uv_080222_all, uv_151110_all, zscore(imp_151110_all), zscore(imp_170199_all)) (single composite: own market UV plus cocoa/hazel/palm UVs plus normalized import tonnage of palm oil and sugar) [only for the hazelnuts series] |
| `dv_mkt_uv@hazelnuts` | dropped | past | yes | -0.0001 | -0.0014 | +0.0011 | +0.016 | 2 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all) (market UV composite of cocoa products, hazelnuts, palm oil (no own-flow term) to complement dv_own_uv) [only for the hazelnuts series] |
| `dv_mega_uv@hazelnuts` | dropped | past | yes | +0.0002 | -0.0013 | +0.0008 | +0.016 | 2 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all) (single composite: each flow's own market UV plus all-origin UVs of cocoa products, hazelnuts and palm oil, one input-cost signal) [only for the hazelnuts series] |
| `dv_own_uv@hazelnuts` | dropped | past | yes | -0.0013 | -0.0013 | +0.0005 | +0.015 | 1 | Derived: per_flow(uv_{hs6}_all) (each flow gets the all-origin unit value of its own HS6 product: own-market price level for every material) [only for the hazelnuts series] |
| `uv_080222_all@hazelnuts` | dropped | past | yes | -0.0013 | -0.0013 | +0.0005 | +0.015 | 1 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from all origin countries, EUR/kg (Comext) [only for the hazelnuts series] |
| `dv_w_uv3@hazelnuts` | dropped | past | yes | -0.0012 | -0.0012 | +0.0009 | +0.016 | 1 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_080222_ge, uv_151110_all) (compact composite: own UV + cocoa beans + hazelnut + palm UV) [only for the hazelnuts series] |
| `dv_mkt_uv2@hazelnuts` | dropped | past | yes | +0.0002 | -0.0006 | +0.0016 | +0.018 | 2 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_tr, uv_151110_all) (same with Turkey hazelnut UV instead of Germany) [only for the hazelnuts series] |
| `dv_self_uv_lag@hazelnuts` | dropped | past | yes | -0.0006 | -0.0006 | +0.0006 | +0.018 | 1 | Derived: per_flow(uv_{hs6}_{country}) (each flow's own public import unit value from its own origin (lagged by publication delay) as autoregressive anchor) [only for the hazelnuts series] |
| `dv_wheat_yoy@hazelnuts` | dropped | past | yes | -0.0001 | -0.0001 | +0.0003 | +0.019 | 1 | Derived: yoy(fred_pwheamtusdm) (wheat price momentum leads wheat product flows) [only for the hazelnuts series] |
| `dv_own_uv_rm3@hazelnuts` | dropped | past | yes | +0.0001 | +0.0001 | +0.0012 | +0.019 | 1 | Derived: rolling_mean(per_flow(uv_{hs6}_all), 3) (smoothed own-market UV per flow) [only for the hazelnuts series] |
| `ext_fao_food_price_index_nominal_indices_fro` | dropped | past |  | +0.0037 | +0.0001 | +0.0019 | -0.010 | 4 | FAO Food Price Index (Nominal indices from 1990 onwards, monthly) (Food and Agriculture Organization of the United...); Index (2014-2016=100 baseline); monthly; fetched by the web agent from www.fao.org |
| `uv_080222_ge@hazelnuts` | dropped | past | yes | +0.0006 | +0.0006 | +0.0011 | +0.021 | 1 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Georgia, EUR/kg (Comext) [only for the hazelnuts series] |
| `palm_oil_price` | dropped | past |  |  | +0.0033 | +0.0060 | +0.012 | 1 | Global palm oil price, USD/t (FRED PPOILUSDM) |
| `sugar_price` | dropped | past |  |  | +0.0033 | +0.0060 | +0.012 | 1 | Global sugar price, USD/lb (FRED PSUGAISAUSDM) |
| `wheat_price` | dropped | past |  |  | +0.0033 | +0.0060 | +0.012 | 1 | Global wheat price, USD/t (FRED PWHEAMTUSDM) |
| `cocoa_price_shock_2024_25` | discovered | known |  |  |  |  |  | 0 | Cocoa futures surged to record levels above US$10,000–12,000/tonne in 2024–25 due to poor West African harvests, crop diseases (black pod, swollen shoot) and El Niño; manufacturers (Hershey, Mondelez, Barry Callebaut) cut cocoa content and reformulated products, with prices remaining historically elevated through 2026. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2026-06-01, source: h-agent) |
| `eu_wheat_production_decline_2024` | discovered | known |  |  |  |  |  | 0 | Copa-Cogeca forecast a 4.7% drop in EU cereals production for 2024, with wheat down 6.3%, due to adverse weather affecting the harvest. (external signal, 1 occurrence(s), scope=wheat_flour, announced from 2024-07-13, source: h-agent) |
| `france_honey_production_plummet_2024` | discovered | known |  |  |  |  |  | 0 | France's 2024 honey production fell 20–80% depending on region; the spring harvest fell by as much as 80% in some parts due to cold temperatures and relentless rain that prevented foraging. (external signal, 1 occurrence(s), scope=honey, announced from 2024-09-09, source: h-agent) |
| `georgian_hazelnut_crop_damage` | discovered | known |  |  |  |  |  | 0 | Heavy August rainfall and brown marmorated stink bug damage cut Georgia's 2026 hazelnut crop by ~18–20% (below 40,000 t vs 49,300 t in 2025); kernel exports forecast at 10,000–12,000 t vs 18,500 t last season, tightening premium Georgian-origin supply for EU confectionery buyers. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2026-10-29, source: h-agent) |
| `indonesia_palm_oil_b50_biodiesel_2027_supply_tightness` | discovered | known |  |  |  |  |  | 0 | Indonesia's B50 biodiesel mandate (from July 2026) is absorbing domestic palm oil supply, while El Niño-related yield losses are projected to cut 2027 production by 4–5 million tonnes (8.7% drop), tightening global palm oil availability from 2027. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-10-06, source: h-agent) |
| `palm_oil_el_nino_2027` | discovered | known |  |  |  |  |  | 0 | El Niño-driven prolonged dry weather is projected to cut Indonesia and Malaysia palm oil production by ~3% in 2027; Indonesia's mandatory B50 biodiesel mandate (effective July 2026) further tightens available supply for food-grade palm oil imports into the EU. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-09-28, source: h-agent) |
| `ukrainian_honey_shortage` | discovered | known |  |  |  |  |  | 0 | Ukraine faces a honey shortage due to spring frosts, war-related apiary losses, and the harsh winter of 2025–26, with exports expected to drop 10–20% in 2026 and procurement prices nearly doubling from 65–70 to 130 UAH/kg. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-18, source: h-agent) |
| `ukrainian_honey_supply_disruption` | discovered | known |  |  |  |  |  | 0 | Harsh winter wiped out ~50% of bee colonies and ongoing hostilities disrupted acacia honey harvests; rising fuel costs and Middle East shipping disruptions (Strait of Hormuz) pushed Ukrainian honey export prices from €1.90/kg to nearly €3.20/kg, with exports down 10–20% in 2026. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-15, source: h-agent) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-05, final holdout). 3 backtest run(s) in this context, 2 distinct frozen config(s); latest run 2026-12-05 14:43 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b08ff669e64eac8874bb30ee6b88ede5).

Note: this backtest predates the current frozen config (frozen 2026-12-08 14:13 UTC); its `timestral_vibe` row used the variables listed below, not the current ones. It has not been re-run.

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.324 | 0.324 | 1.259 | -0.101 | 0.00 | - |
| timestral_history_only | 0.218 | 0.142 | 0.943 | -0.049 | 0.79 | - |
| timestral_vibe | 0.216 | 0.140 | 0.941 | -0.058 | 0.80 | cocoa_price, hs6_total_imports, uv_151110_all@palm_oil, uv_180500_all@fat_reduced_cocoa, uv_040210_all@milk_powder |
| timestral_enriched | 0.216 | 0.142 | 0.953 | -0.087 | 0.82 | cocoa_price, hs6_total_imports, uv_151110_all@palm_oil, uv_180500_all@fat_reduced_cocoa, uv_040210_all@milk_powder, cocoa_price_record_surge, eu_wheat_production_decline_2024, france_honey_production_plummet_2024, palm_oil_supply_constraints_2025, turkey_april_frost_hazelnut_crop_damage |


#### Frozen configs of this context (validation folds; the latest is the current one)

| config | frozen | criterion | variables | experiments | web-agent calls | WAPE | WQL | MASE | Vibe trace |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| history only | - | - | - | - | - | 0.2104 | 0.1422 | 0.924 | |
| current | 2026-12-08 14:13 | wape | (history only) | 190 | 1 | 0.2104 | 0.1422 | 0.924 | [trace](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/7c7f736e441ffd273d382e504dc2cf86) |

#### Candidate catalogue and pre-screening

Catalogue: 749 series (imp 277, prod 247, uv 207, fred 13, ext 5; prod = production indices, imp = imports in tonnes, uv = import unit values, fred = commodity prices / FX, ext = fetched by the web agent).
Screening (`bp screen-vars`, 2026-12-08 13:26 UTC): 812 candidates x 19 scope(s), YoY rank correlation at usable lags, data before 2024-09 only (earliest validation fold); top 15 kept per scope. With this many comparisons the top of the list holds chance correlations: only validation decides.

| rank | candidate (scope all) | score | r | lag | n | status |
|---:|---|---:|---:|---:|---:|---|
| 1 | `dv_self_uv_lag` | 0.455 | +0.451 | 3 | 99 | dropped |
| 2 | `dv_own_uv` | 0.406 | +0.389 | 3 | 99 | dropped |
| 3 | `dv_own_price_yoy` | 0.397 | +0.387 | 3 | 87 | dropped |
| 4 | `dv_own_uv_rm3` | 0.384 | +0.369 | 3 | 97 | dropped |
| 5 | `dv_own_uv_yoy` | 0.345 | +0.328 | 3 | 87 | dropped |
| 6 | `dv_own_uv_z` | 0.338 | +0.326 | 3 | 88 | dropped |
| 7 | `uv_040210_all` | 0.319 | +0.286 | 3 | 99 | dropped |
| 8 | `uv_151110_all` | 0.317 | +0.270 | 5 | 97 | dropped |
| 9 | `ext_fao_food_price_index_nominal_indices_fro` | 0.315 | +0.251 | 5 | 97 | dropped |
| 10 | `uv_151110_be` | 0.309 | +0.278 | 5 | 94 | dropped |
| 11 | `uv_151190_all` | 0.307 | +0.272 | 3 | 99 | dropped |
| 12 | `uv_110811_nl` | 0.305 | +0.216 | 5 | 97 | dropped |
| 13 | `uv_110811_all` | 0.303 | +0.223 | 3 | 99 | dropped |
| 14 | `uv_151190_es` | 0.303 | +0.275 | 5 | 97 | dropped |
| 15 | `uv_040510_ie` | 0.302 | +0.209 | 4 | 98 | dropped |

Top 3 per material (full top list in `screening.csv`; status of the scoped name `<candidate>@<material>`):

| material | top candidates (score, lag, status) |
|---|---|
| cane_sugar | `uv_170199_mu` 0.59 L3 not tried; `ext_producer_price_index_by_commodity_proces` 0.57 L3 not tried; `dv_self_uv_lag` 0.55 L3 not tried |
| fat_reduced_cocoa | `dv_own_uv_z` 0.40 L4 not tried; `dv_own_uv_rm3` 0.40 L3 not tried; `dv_own_uv` 0.38 L4 not tried |
| hazelnuts | `dv_mega_uv` 0.57 L3 dropped; `dv_mkt_uv` 0.57 L3 dropped; `dv_mkt_uv2` 0.56 L3 dropped |
| honey | `ext_fao_food_price_index_nominal_indices_fro` 0.50 L5 not tried; `fred_pngaseuusdm` 0.47 L4 not tried; `uv_040510_pt` 0.46 L4 not tried |
| lactose | `dv_self_uv_lag` 0.47 L3 not tried; `fred_exuseu` 0.46 L3 not tried; `uv_040210_de` 0.44 L3 not tried |
| malted_barley_flour | `uv_292320_es` 0.43 L3 not tried; `dv_suno_yoy` 0.43 L3 not tried; `uv_110811_de` 0.43 L3 not tried |
| milk_powder | `uv_040210_all` 0.47 L3 not tried; `dv_own_price_yoy` 0.47 L3 not tried; `dv_self_uv_lag` 0.45 L3 not tried |
| palm_kernel_oil | `uv_151110_all` 0.65 L3 not tried; `fred_psoybusdm` 0.63 L4 not tried; `fred_pfoodindexm` 0.62 L4 not tried |
| palm_oil | `dv_self_uv_lag` 0.62 L3 not tried; `uv_151110_all` 0.55 L3 not tried; `dv_own_uv` 0.54 L3 not tried |
| raising_agents | `uv_110811_it` 0.48 L4 not tried; `uv_110100_de` 0.47 L4 not tried; `uv_110100_mu` 0.47 L5 not tried |
| salt | `uv_110100_de` 0.34 L3 not tried; `prod_lt_c106` 0.34 L5 not tried; `uv_110811_de` 0.33 L4 not tried |
| skimmed_milk_powder | `fred_pbarlusdm` 0.57 L5 not tried; `dv_own_uv_yoy` 0.56 L3 not tried; `dv_own_price_yoy` 0.55 L3 not tried |
| soy_lecithin | `uv_040210_pt` 0.35 L3 not tried; `fred_exuseu` 0.32 L4 not tried; `prod_lv_c11` 0.32 L4 not tried |
| sugar | `uv_170199_mu` 0.59 L3 dropped; `ext_producer_price_index_by_commodity_proces` 0.57 L3 not tried; `dv_self_uv_lag` 0.55 L3 not tried |
| vanillin | `uv_040900_ua` 0.43 L5 not tried; `uv_151190_se` 0.40 L5 not tried; `imp_291241_de` 0.37 L5 not tried |
| wheat_bran | `dv_wheat_yoy` 0.34 L5 not tried; `dv_hazel_yoy_idx` 0.34 L4 not tried; `prod_lt_c104` 0.31 L3 not tried |
| wheat_flour | `uv_110811_be` 0.56 L4 not tried; `uv_110811_all` 0.56 L4 not tried; `uv_110811_it` 0.54 L3 not tried |
| wheat_starch | `uv_110811_nl` 0.81 L5 not tried; `fred_pngaseuusdm` 0.78 L5 not tried; `dv_own_uv_yoy` 0.78 L5 not tried |

Catalogue series tested by the tuner: 62 (0 retained).

#### Web agent (H) calls by the tuner (latest tuning run)

1 call(s): discover 1

| tool | status | request | result |
|---|---|---|---|
| discover | ok | dated events announced between June 2025 and December 2025 that raise or lower commodity prices or supply for hazelnuts (esp. Turkey), cocoa, palm oil, sugar, d | 6 signal(s) |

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
| 2026-03..2026-05 | final holdout | 3 |
| 2026-06..2026-08 | final holdout | 0 |

### Current context: history from 2015-01

- **Retained variables**: (none: history only)
- **Tuning criterion**: `mase` (mean over the validation folds 2024-09, 2024-12, 2025-03, 2025-06, 2025-09, 2025-12), min gain 0.01
- **Frozen on**: 2026-12-08 13:57 UTC
- **Models**: tuner agent Mistral Vibe with `mistral-large-4-0`; forecasts while tuning `mistralai/Timestral-209M`, backtests `mistralai/Timestral-209M`
- **Experiments**: 134 complete runs on the validation folds
- **History-only baseline (validation)**: WAPE 0.2786, WQL 0.1937, MASE 1.093
- **Langfuse**: [frozen config](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/7dc0975c7a7c83e27d3dcf05a36e0c4f) · [tuner run (Vibe)](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/d88b3ef7c2f0613d73791d3fc1ec9221)

**Rationale (frozen)**

> [source=auto] Vibe stopped (error) without freezing; automatic freeze of history only: no set of the session passes the margin rule: kept nothing; validation mase 1.0928 vs history only 1.0928. Best set seen (not compliant): weekdays,hs6_total_imports,matched_sector_fr,dv_self_uv_lag,uv_040210_de (1.069).

#### Variables studied (99)

Δ alone = the variable as the only covariate, on the tuning criterion `mase` (all three metrics in variables.csv).

| variable | status | kind | per series | Δ alone (mase) | best Δ WAPE | best Δ WQL | best Δ MASE | experiments | description |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| `dv_self_uv_lag` | dropped | past |  | -0.002 | -0.0051 | -0.0082 | -0.024 | 17 | Derived: per_flow(uv_{hs6}_{country}) (each flow's own public import unit value from its own origin (lagged by publication delay) as autoregressive anchor) |
| `hs6_total_imports` | dropped | past | yes | -0.015 | -0.0051 | -0.0086 | -0.024 | 39 | Per flow: total French imports of the flow's product (HS6 code) from all origin countries, tonnes (market size and substitution between origins; Comext) |
| `matched_sector_fr` | dropped | past | yes | -0.013 | -0.0051 | -0.0086 | -0.024 | 31 | Per flow: Eurostat production index in France of the flow's own material sector (NACE code from the materials master data, e.g. dairy for milk powder, grain milling for flour) - French demand-side activity for that material |
| `uv_040210_de` | dropped | past |  | -0.014 | -0.0037 | -0.0077 | -0.024 | 11 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) |
| `weekdays` | dropped | known |  | -0.011 | -0.0051 | -0.0098 | -0.024 | 30 | Number of weekdays (Mon-Fri) in the month |
| `dv_self_imp` | dropped | past |  | +0.001 | -0.0034 | -0.0082 | -0.023 | 4 | Derived: per_flow(imp_{hs6}_{country}) (each flow's own lagged import volume from its origin: supply tightness of that flow) |
| `uv_040210_all` | dropped | past |  | -0.011 | -0.0033 | -0.0078 | -0.023 | 3 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from all origin countries, EUR/kg (Comext) |
| `uv_040221_pt` | dropped | past |  |  | -0.0027 | -0.0072 | -0.021 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from Portugal, EUR/kg (Comext) |
| `uv_151190_se` | dropped | past |  | -0.011 | -0.0028 | -0.0069 | -0.021 | 3 | Unit value of French imports of Palm oil and its fractions, whether or not refined (excl. chemicall... (HS6 151190) from Sweden, EUR/kg (Comext) |
| `dv_hazel_yoy_idx` | dropped | past |  | +0.006 | -0.0042 | -0.0076 | -0.019 | 3 | Derived: mean(yoy(uv_080222_ge), yoy(uv_080222_tr), yoy(uv_080222_all)) (yoy composite of hazelnut import UVs) |
| `uv_040210_nl` | dropped | past |  |  | -0.0023 | -0.0086 | -0.019 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Netherlands, EUR/kg (Comext) |
| `fred_exuseu` | dropped | past |  | +0.008 | -0.0051 | -0.0075 | -0.018 | 3 | Exchange rate, US dollars per euro (FRED EXUSEU) |
| `dv_haz_uv_yoy` | dropped | past |  |  | -0.0030 | -0.0076 | -0.017 | 1 | Derived: yoy(uv_080222_tr) (Hazelnut import unit-value growth signals cost shock pass-through to production) |
| `dv_meta2` | dropped | past |  | +0.006 | -0.0030 | -0.0076 | -0.017 | 2 | Derived: mean(zscore(dv_eu_prod_comp), zscore(dv_haz_uv_yoy), zscore(dv_cocoa_yoy)) (momentum composite plus hazelnut/cocoa cost-shock signals) |
| `dv_own_price_yoy` | dropped | past |  | +0.022 | -0.0023 | -0.0064 | -0.017 | 2 | Derived: yoy(own_unit_price) |
| `dv_sugar_yoy` | dropped | past |  | +0.006 | -0.0030 | -0.0076 | -0.017 | 2 | Derived: yoy(fred_psugaisausdm) (sugar price momentum signals sugar-flow volume shifts) |
| `dv_try_yoy_lag` | dropped | past |  | +0.006 | -0.0030 | -0.0076 | -0.017 | 2 | Derived: lag(yoy(ext_frankfurter_eur_try_exchange_rates), 3) (EUR/TRY depreciation 3 months earlier makes Turkish-origin goods cheaper, raising TR flow volumes) |
| `dv_rel_price` | dropped | past |  | -0.006 | -0.0018 | -0.0030 | -0.016 | 2 | Derived: ratio(own_unit_price, per_flow(uv_{hs6}_all)) (hypothesis: a supplier's volume depends on its price relative to the average import price of the same product (origin competitiveness)) |
| `ext_gistemp_v4_global_mean_surface_temperatu` | dropped | past |  |  | -0.0010 | -0.0078 | -0.016 | 1 | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-Ocean Temperature Index) (NASA Goddard Institute for Space Studies (GISS)); Degrees Celsius (°C) — deviations fro...; monthly; fetched by the web agent from data.giss.nasa.gov |
| `fr_grain_mill_index` | dropped | past |  | -0.014 | -0.0012 | -0.0047 | -0.016 | 2 | Eurostat production index, France, grain mill and starch products (C106) |
| `fr_oils_fats_index` | dropped | past |  | -0.013 | -0.0025 | -0.0060 | -0.015 | 2 | Eurostat production index, France, vegetable and animal oils and fats (C104) |
| `fr_dairy_index` | dropped | past |  | -0.010 | -0.0029 | -0.0047 | -0.013 | 2 | Eurostat production index, France, dairy products (C105) |
| `dv_own_uv` | dropped | past |  | -0.003 | -0.0010 | -0.0052 | -0.011 | 2 | Derived: per_flow(uv_{hs6}_all) (each flow gets the all-origin unit value of its own HS6 product: own-market price level for every material) |
| `working_days_fr` | dropped | known |  | -0.006 | -0.0033 | -0.0098 | -0.011 | 3 | Weekdays minus French public holidays in the month |
| `matched_sector_origin` | dropped | past | yes | +0.006 | -0.0021 | -0.0039 | -0.010 | 2 | Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country (supply-side activity where the goods come from); missing (masked) when Eurostat does not cover that country |
| `own_unit_price` | dropped | past | yes | +0.004 | -0.0013 | -0.0019 | -0.010 | 2 | Per flow: the flow's own import unit value, EUR/kg (price signal for the volume of that same flow; Comext) |
| `dv_market_yoy` | dropped | past |  | +0.022 | -0.0002 | -0.0007 | -0.002 | 2 | Derived: yoy(hs6_total_imports) |
| `dv_own_uv_yoy` | dropped | past |  | +0.022 | -0.0002 | -0.0007 | -0.002 | 2 | Derived: yoy(per_flow(uv_{hs6}_all)) (yoy growth of each flow's own all-origin import UV: momentum of its own market) |
| `imp_110811_at@hazelnuts` | dropped | past | yes | +0.009 | +0.0021 | +0.0033 | +0.009 | 1 | French imports of Wheat starch (HS6 110811) from Austria, t (Comext) [only for the hazelnuts series] |
| `ext_gistemp_v4_global_mean_surface_temperatu@hazelnuts` | dropped | past | yes | +0.010 | +0.0021 | +0.0033 | +0.010 | 1 | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-Ocean Temperature Index) (NASA Goddard Institute for Space Studies (GISS)); Degrees Celsius (°C) — deviations fro...; monthly; fetched by the web agent from data.giss.nasa.gov [only for the hazelnuts series] |
| `imp_180400_be@hazelnuts` | dropped | past | yes | +0.010 | +0.0021 | +0.0033 | +0.010 | 1 | French imports of Cocoa butter, fat and oil (HS6 180400) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) [only for the hazelnuts series] |
| `imp_180620_pl@hazelnuts` | dropped | past | yes | +0.010 | +0.0021 | +0.0033 | +0.010 | 1 | French imports of Chocolate and other food preparations containing cocoa, in blocks,... (HS6 180620) from Poland, t (Comext) [only for the hazelnuts series] |
| `imp_250100_in@hazelnuts` | dropped | past | yes | +0.010 | +0.0021 | +0.0032 | +0.010 | 1 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from India, t (Comext) [only for the hazelnuts series] |
| `uv_170219_nl@hazelnuts` | dropped | past | yes | +0.010 | +0.0020 | +0.0033 | +0.010 | 1 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170219) from Netherlands, EUR/kg (Comext) [only for the hazelnuts series] |
| `imp_180100_ec@hazelnuts` | dropped | past | yes | +0.011 | +0.0021 | +0.0033 | +0.011 | 1 | French imports of Cocoa beans, whole or broken, raw or roasted (HS6 180100) from Ecuador, t (Comext) [only for the hazelnuts series] |
| `prod_de_c102@hazelnuts` | dropped | past | yes | +0.011 | +0.0021 | +0.0033 | +0.011 | 1 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Processing and preserving of fish, crustaceans and molluscs (C102); 2021 = 100 [only for the hazelnuts series] |
| `uv_170211_ie@hazelnuts` | dropped | past | yes | +0.011 | +0.0021 | +0.0032 | +0.011 | 1 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Ireland (Eire), EUR/kg (Comext) [only for the hazelnuts series] |
| `imp_230230_all@hazelnuts` | dropped | past | yes | +0.012 | +0.0021 | +0.0033 | +0.012 | 1 | French imports of Bran, sharps and other residues of wheat, whether or not in the for... (HS6 230230) from all origin countries, t (Comext) [only for the hazelnuts series] |
| `imp_283630_lu@hazelnuts` | dropped | past | yes | +0.012 | +0.0021 | +0.0033 | +0.012 | 1 | French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Luxembourg, t (Comext) [only for the hazelnuts series] |
| `prod_it_c2014@hazelnuts` | dropped | past | yes | +0.012 | +0.0022 | +0.0034 | +0.012 | 1 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Manufacture of other organic basic chemicals (C2014); 2021 = 100 [only for the hazelnuts series] |
| `uv_080222_ge@hazelnuts` | dropped | past | yes | +0.012 | +0.0021 | +0.0032 | +0.012 | 1 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Georgia, EUR/kg (Comext) [only for the hazelnuts series] |
| `uv_170211_at@hazelnuts` | dropped | past | yes | +0.012 | +0.0021 | +0.0033 | +0.012 | 1 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Austria, EUR/kg (Comext) [only for the hazelnuts series] |
| `cocoa_price_record_surge` | dropped | known |  |  | -0.0005 | +0.0009 | +0.013 | 1 | Cocoa prices surged to a record $10.75/kg in January 2025, the largest increase in over six decades, driven by poor weather in West Africa and Cacao swollen shoot virus, raising costs for European fat-reduced cocoa powder producers. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2025-02-06, source: h-agent) |
| `eu_wheat_production_decline_2024` | dropped | known |  |  | -0.0005 | +0.0009 | +0.013 | 1 | Copa-Cogeca forecast a 4.7% drop in EU cereals production for 2024, with wheat down 6.3%, due to adverse weather affecting the harvest. (external signal, 1 occurrence(s), scope=wheat_flour, announced from 2024-07-13, source: h-agent) |
| `france_honey_production_plummet_2024` | dropped | known |  |  | -0.0005 | +0.0009 | +0.013 | 1 | France's 2024 honey production fell 20–80% depending on region; the spring harvest fell by as much as 80% in some parts due to cold temperatures and relentless rain that prevented foraging. (external signal, 1 occurrence(s), scope=honey, announced from 2024-09-09, source: h-agent) |
| `palm_oil_supply_constraints_2025` | dropped | known |  |  | -0.0005 | +0.0009 | +0.013 | 1 | MARC Ratings forecast crude palm oil prices to rise to RM4,600/tonne in 2025 due to supply-side challenges including weather disruptions in Malaysia and reduced exports from Indonesia, affecting palm oil and palm kernel oil costs for European manufacturers. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2024-12-20, source: h-agent) |
| `prod_ro_c20@hazelnuts` | dropped | past | yes | +0.013 | +0.0022 | +0.0033 | +0.013 | 1 | Eurostat production index, Romania, Manufacture of chemicals and chemical products (C20); 2021 = 100 [only for the hazelnuts series] |
| `turkey_april_frost_hazelnut_crop_damage` | dropped | known |  |  | -0.0005 | +0.0009 | +0.013 | 1 | Severe frost in April 2025 devastated Turkey's hazelnut crops across 36 provinces, driving wholesale prices up 34% and disrupting global confectionery supply chains. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2025-08-10, source: h-agent) |
| `imp_170199_us@vanillin` | dropped | past | yes | +0.014 | +0.0025 | +0.0036 | +0.014 | 1 | French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from United States (incl. Navassa Island (part of 'UM') from 1995 -> 2000), t (Comext) [only for the vanillin series] |
| `imp_170211_be@vanillin` | dropped | past | yes | +0.015 | +0.0025 | +0.0036 | +0.015 | 1 | French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Belgium (incl. Luxembourg 'LU' -> 1998), t (Comext) [only for the vanillin series] |
| `uv_040210_es@vanillin` | dropped | past | yes | +0.015 | +0.0026 | +0.0036 | +0.015 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) [only for the vanillin series] |
| `imp_250100_il@vanillin` | dropped | past | yes | +0.016 | +0.0026 | +0.0036 | +0.016 | 1 | French imports of Salts, incl. table salt and denatured salt, and pure sodium chlorid... (HS6 250100) from Israel (incl. West Bank and Gaza Strip 'XP' -> 1994), t (Comext) [only for the vanillin series] |
| `uv_040210_gb@vanillin` | dropped | past | yes | +0.016 | +0.0025 | +0.0036 | +0.016 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from United Kingdom, EUR/kg (Comext) [only for the vanillin series] |
| `uv_080222_it@vanillin` | dropped | past | yes | +0.016 | +0.0025 | +0.0036 | +0.016 | 1 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) [only for the vanillin series] |
| `imp_080222_nl@vanillin` | dropped | past | yes | +0.017 | +0.0026 | +0.0036 | +0.017 | 1 | French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Netherlands, t (Comext) [only for the vanillin series] |
| `imp_292320_es@vanillin` | dropped | past | yes | +0.017 | +0.0026 | +0.0036 | +0.017 | 1 | French imports of Lecithins and other phosphoaminolipids, whether or not chemically d... (HS6 292320) from Spain (incl. Canary Islands 'XB' from 1997), t (Comext) [only for the vanillin series] |
| `prod_it_b089@vanillin` | dropped | past | yes | +0.017 | +0.0026 | +0.0036 | +0.017 | 1 | Eurostat production index, Italy (incl. San Marino 'SM' -> 1993), Mining and quarrying n.e.c. (B089); 2021 = 100 [only for the vanillin series] |
| `prod_gr_c1041@vanillin` | dropped | past | yes | +0.018 | +0.0026 | +0.0036 | +0.018 | 1 | Eurostat production index, Greece, Manufacture of oils and fats (C1041); 2021 = 100 [only for the vanillin series] |
| `prod_gr_c104@vanillin` | dropped | past | yes | +0.018 | +0.0026 | +0.0036 | +0.018 | 1 | Eurostat production index, Greece, Manufacture of vegetable and animal oils and fats (C104); 2021 = 100 [only for the vanillin series] |
| `uv_283630_pl@vanillin` | dropped | past | yes | +0.018 | +0.0026 | +0.0036 | +0.018 | 1 | Unit value of French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from Poland, EUR/kg (Comext) [only for the vanillin series] |
| `dv_mega_uv@wheat_flour` | dropped | past | yes | +0.019 | +0.0009 | +0.0029 | +0.019 | 1 | Derived: mean(per_flow(uv_{hs6}_all), uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all) (single composite: each flow's own market UV plus all-origin UVs of cocoa products, hazelnuts and palm oil, one input-cost signal) [only for the wheat_flour series] |
| `dv_mkt_uv2@wheat_flour` | dropped | past | yes | +0.019 | +0.0013 | +0.0031 | +0.019 | 1 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_tr, uv_151110_all) (same with Turkey hazelnut UV instead of Germany) [only for the wheat_flour series] |
| `dv_mkt_uv@wheat_flour` | dropped | past | yes | +0.019 | +0.0011 | +0.0029 | +0.019 | 1 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_180500_all, uv_080222_all, uv_080222_ge, uv_151110_all) (market UV composite of cocoa products, hazelnuts, palm oil (no own-flow term) to complement dv_own_uv) [only for the wheat_flour series] |
| `dv_rel_price@vanillin` | dropped | past | yes | +0.019 | +0.0025 | +0.0036 | +0.019 | 1 | Derived: ratio(own_unit_price, per_flow(uv_{hs6}_all)) (hypothesis: a supplier's volume depends on its price relative to the average import price of the same product (origin competitiveness)) [only for the vanillin series] |
| `uv_040510_fi@wheat_flour` | dropped | past | yes | +0.019 | +0.0011 | +0.0030 | +0.019 | 1 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Finland, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_180310_cm@wheat_flour` | dropped | past | yes | +0.019 | +0.0013 | +0.0033 | +0.019 | 1 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from Cameroon, EUR/kg (Comext) [only for the wheat_flour series] |
| `dv_self_imp@vanillin` | dropped | past | yes | +0.020 | +0.0026 | +0.0036 | +0.020 | 1 | Derived: per_flow(imp_{hs6}_{country}) (each flow's own lagged import volume from its origin: supply tightness of that flow) [only for the vanillin series] |
| `dv_self_imp@wheat_flour` | dropped | past | yes | +0.020 | +0.0015 | +0.0030 | +0.020 | 1 | Derived: per_flow(imp_{hs6}_{country}) (each flow's own lagged import volume from its origin: supply tightness of that flow) [only for the wheat_flour series] |
| `prod_de_c2014@palm_oil` | dropped | past | yes | +0.020 | +0.0021 | +0.0034 | +0.020 | 1 | Eurostat production index, Germany (incl. German Democratic Republic 'DD' from 1991), Manufacture of other organic basic chemicals (C2014); 2021 = 100 [only for the palm_oil series] |
| `prod_tr_b089@palm_oil` | dropped | past | yes | +0.020 | +0.0023 | +0.0034 | +0.020 | 1 | Eurostat production index, Türkiye, Mining and quarrying n.e.c. (B089); 2021 = 100 [only for the palm_oil series] |
| `prod_tr_b08@palm_oil` | dropped | past | yes | +0.020 | +0.0022 | +0.0034 | +0.020 | 1 | Eurostat production index, Türkiye, Other mining and quarrying (B08); 2021 = 100 [only for the palm_oil series] |
| `uv_040221_all@palm_oil` | dropped | past | yes | +0.020 | +0.0023 | +0.0034 | +0.020 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from all origin countries, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_080222_ge@palm_oil` | dropped | past | yes | +0.020 | +0.0020 | +0.0035 | +0.020 | 1 | Unit value of French imports of Fresh or dried hazelnuts or filberts "Corylus spp.", shelled (HS6 080222) from Georgia, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_170211_all@palm_oil` | dropped | past | yes | +0.020 | +0.0019 | +0.0032 | +0.020 | 1 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from all origin countries, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_180310_es@wheat_flour` | dropped | past | yes | +0.020 | +0.0018 | +0.0033 | +0.020 | 1 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_180620_ci@wheat_flour` | dropped | past | yes | +0.020 | +0.0012 | +0.0029 | +0.020 | 1 | Unit value of French imports of Chocolate and other food preparations containing cocoa, in blocks,... (HS6 180620) from Côte d’Ivoire (Ivory Coast), EUR/kg (Comext) [only for the wheat_flour series] |
| `dv_x8@wheat_flour` | dropped | past | yes | +0.021 | +0.0013 | +0.0033 | +0.021 | 1 | Derived: mean(uv_180100_all, uv_180310_all, uv_180620_all, uv_080222_ge, uv_080222_tr, uv_151110_all, zscore(imp_170199_all), zscore(imp_151110_all)) (market composite with hazelnut origins and palm/sugar tonnage) [only for the wheat_flour series] |
| `imp_110811_at@palm_oil` | dropped | past | yes | +0.021 | +0.0022 | +0.0034 | +0.021 | 1 | French imports of Wheat starch (HS6 110811) from Austria, t (Comext) [only for the palm_oil series] |
| `prod_es_c1039@palm_oil` | dropped | past | yes | +0.021 | +0.0022 | +0.0034 | +0.021 | 1 | Eurostat production index, Spain (incl. Canary Islands 'XB' from 1997), Other processing and preserving of fruit and vegetables (C1039); 2021 = 100 [only for the palm_oil series] |
| `uv_040210_dk@palm_oil` | dropped | past | yes | +0.021 | +0.0020 | +0.0032 | +0.021 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of <= 1,5% (HS6 040210) from Denmark, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_040221_de@palm_oil` | dropped | past | yes | +0.021 | +0.0024 | +0.0033 | +0.021 | 1 | Unit value of French imports of Milk and cream in solid forms, of a fat content by weight of > 1,5%... (HS6 040221) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) [only for the palm_oil series] |
| `uv_040510_pt@palm_oil` | dropped | past | yes | +0.021 | +0.0027 | +0.0036 | +0.021 | 1 | Unit value of French imports of Butter (excl. dehydrated butter and ghee) (HS6 040510) from Portugal, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_040900_es@palm_oil` | dropped | past | yes | +0.021 | +0.0028 | +0.0035 | +0.021 | 1 | Unit value of French imports of Natural honey (HS6 040900) from Spain (incl. Canary Islands 'XB' from 1997), EUR/kg (Comext) [only for the palm_oil series] |
| `uv_170114_mu@wheat_flour` | dropped | past | yes | +0.021 | +0.0015 | +0.0029 | +0.021 | 1 | Unit value of French imports of Raw cane sugar, in solid form, not containing added flavouring or c... (HS6 170114) from Mauritius, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_170211_it@wheat_flour` | dropped | past | yes | +0.021 | +0.0017 | +0.0034 | +0.021 | 1 | Unit value of French imports of Lactose in solid form and lactose syrup, not containing added flavo... (HS6 170211) from Italy (incl. San Marino 'SM' -> 1993), EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_180310_gh@palm_oil` | dropped | past | yes | +0.021 | +0.0021 | +0.0033 | +0.021 | 1 | Unit value of French imports of Cocoa paste (excl. defatted) (HS6 180310) from Ghana, EUR/kg (Comext) [only for the palm_oil series] |
| `uv_180400_gb@palm_oil` | dropped | past | yes | +0.021 | +0.0022 | +0.0034 | +0.021 | 1 | Unit value of French imports of Cocoa butter, fat and oil (HS6 180400) from United Kingdom, EUR/kg (Comext) [only for the palm_oil series] |
| `dv_clag@vanillin` | dropped | past | yes | +0.022 | +0.0026 | +0.0036 | +0.022 | 1 | Derived: mean(zscore(lag(prod_es_c107, 3)), zscore(lag(prod_it_c1073, 3)), zscore(lag(prod_tr_c1041, 3)), zscore(lag(prod_de_c108, 3)), zscore(lag(prod_lv_c102, 3)), zscore(lag(prod_mk_c10, 3))) (lag-3 aligned composite of best prod indices) [only for the vanillin series] |
| `dv_sugar_yoy@palm_oil` | dropped | past | yes | +0.022 | +0.0026 | +0.0036 | +0.022 | 1 | Derived: yoy(fred_psugaisausdm) (sugar price momentum signals sugar-flow volume shifts) [only for the palm_oil series] |
| `uv_170199_se@wheat_flour` | dropped | past | yes | +0.022 | +0.0020 | +0.0035 | +0.022 | 1 | Unit value of French imports of Cane or beet sugar and chemically pure sucrose, in solid form (excl... (HS6 170199) from Sweden, EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_180400_de@wheat_flour` | dropped | past | yes | +0.022 | +0.0018 | +0.0030 | +0.022 | 1 | Unit value of French imports of Cocoa butter, fat and oil (HS6 180400) from Germany (incl. German Democratic Republic 'DD' from 1991), EUR/kg (Comext) [only for the wheat_flour series] |
| `uv_283630_all@wheat_flour` | dropped | past | yes | +0.022 | +0.0017 | +0.0029 | +0.022 | 1 | Unit value of French imports of Sodium hydrogencarbonate "sodium bicarbonate" (HS6 283630) from all origin countries, EUR/kg (Comext) [only for the wheat_flour series] |
| `ext_frankfurter_eur_try_exchange_rates@wheat_flour` | dropped | past | yes | +0.023 | +0.0033 | +0.0044 | +0.023 | 1 | Frankfurter — EUR/TRY exchange rates (Frankfurter (open-source project by Hakan Ensar...); Turkish lira per euro (TRY per EUR); daily; fetched by the web agent from frankfurter.dev [only for the wheat_flour series] |
| `cocoa_price_shock_2024_25` | discovered | known |  |  |  |  |  | 0 | Cocoa futures surged to record levels above US$10,000–12,000/tonne in 2024–25 due to poor West African harvests, crop diseases (black pod, swollen shoot) and El Niño; manufacturers (Hershey, Mondelez, Barry Callebaut) cut cocoa content and reformulated products, with prices remaining historically elevated through 2026. (external signal, 1 occurrence(s), scope=fat_reduced_cocoa, announced from 2026-06-01, source: h-agent) |
| `georgian_hazelnut_crop_damage` | discovered | known |  |  |  |  |  | 0 | Heavy August rainfall and brown marmorated stink bug damage cut Georgia's 2026 hazelnut crop by ~18–20% (below 40,000 t vs 49,300 t in 2025); kernel exports forecast at 10,000–12,000 t vs 18,500 t last season, tightening premium Georgian-origin supply for EU confectionery buyers. (external signal, 1 occurrence(s), scope=hazelnuts, announced from 2026-10-29, source: h-agent) |
| `indonesia_palm_oil_b50_biodiesel_2027_supply_tightness` | discovered | known |  |  |  |  |  | 0 | Indonesia's B50 biodiesel mandate (from July 2026) is absorbing domestic palm oil supply, while El Niño-related yield losses are projected to cut 2027 production by 4–5 million tonnes (8.7% drop), tightening global palm oil availability from 2027. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-10-06, source: h-agent) |
| `palm_oil_el_nino_2027` | discovered | known |  |  |  |  |  | 0 | El Niño-driven prolonged dry weather is projected to cut Indonesia and Malaysia palm oil production by ~3% in 2027; Indonesia's mandatory B50 biodiesel mandate (effective July 2026) further tightens available supply for food-grade palm oil imports into the EU. (external signal, 1 occurrence(s), scope=palm_oil, announced from 2026-09-28, source: h-agent) |
| `ukrainian_honey_shortage` | discovered | known |  |  |  |  |  | 0 | Ukraine faces a honey shortage due to spring frosts, war-related apiary losses, and the harsh winter of 2025–26, with exports expected to drop 10–20% in 2026 and procurement prices nearly doubling from 65–70 to 130 UAH/kg. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-18, source: h-agent) |
| `ukrainian_honey_supply_disruption` | discovered | known |  |  |  |  |  | 0 | Harsh winter wiped out ~50% of bee colonies and ongoing hostilities disrupted acacia honey harvests; rising fuel costs and Middle East shipping disruptions (Strait of Hormuz) pushed Ukrainian honey export prices from €1.90/kg to nearly €3.20/kg, with exports down 10–20% in 2026. (external signal, 1 occurrence(s), scope=honey, announced from 2026-04-15, source: h-agent) |

#### Backtest (final holdout, never scored while tuning)

**Decision 2026-03** (window 2026-03..2026-05, final holdout). 3 backtest run(s) in this context, 1 distinct frozen config(s); latest run 2026-12-05 14:44 UTC, [Langfuse](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b08ff669e64eac8874bb30ee6b88ede5).

Note: this backtest predates the current frozen config (frozen 2026-12-08 13:57 UTC); its `timestral_vibe` row used the variables listed below, not the current ones. It has not been re-run.

| method | WAPE | WQL | MASE | bias | coverage P10-P90 | variables |
|---|---:|---:|---:|---:|---:|---|
| seasonal_naive | 0.409 | 0.409 | 1.283 | +0.112 | 0.01 | - |
| timestral_history_only | 0.271 | 0.177 | 0.932 | -0.010 | 0.76 | - |
| timestral_vibe | 0.271 | 0.177 | 0.932 | -0.010 | 0.76 | - |
| timestral_enriched | 0.268 | 0.175 | 0.933 | -0.007 | 0.81 | cocoa_price_record_surge, eu_wheat_production_decline_2024, france_honey_production_plummet_2024, palm_oil_supply_constraints_2025, turkey_april_frost_hazelnut_crop_damage |


#### Candidate catalogue and pre-screening

Catalogue: 749 series (imp 277, prod 247, uv 207, fred 13, ext 5; prod = production indices, imp = imports in tonnes, uv = import unit values, fred = commodity prices / FX, ext = fetched by the web agent).
Screening (`bp screen-vars`, 2026-12-08 13:26 UTC): 811 candidates x 19 scope(s), YoY rank correlation at usable lags, data before 2024-09 only (earliest validation fold); top 15 kept per scope. With this many comparisons the top of the list holds chance correlations: only validation decides.

| rank | candidate (scope all) | score | r | lag | n | status |
|---:|---|---:|---:|---:|---:|---|
| 1 | `dv_self_imp` | 0.190 | +0.171 | 3 | 99 | dropped |
| 2 | `uv_040210_all` | 0.168 | -0.001 | 5 | 97 | dropped |
| 3 | `dv_hazel_yoy_idx` | 0.168 | -0.057 | 5 | 85 | dropped |
| 4 | `uv_151190_se` | 0.167 | -0.012 | 4 | 66 | dropped |
| 5 | `uv_040210_de` | 0.166 | +0.008 | 5 | 97 | dropped |
| 6 | `fred_exuseu` | 0.164 | -0.007 | 5 | 97 | dropped |
| 7 | `dv_haz_uv_yoy` | 0.162 | -0.048 | 3 | 87 | dropped |
| 8 | `dv_sugar_yoy` | 0.159 | +0.022 | 4 | 86 | dropped |
| 9 | `dv_own_price_yoy` | 0.158 | -0.025 | 5 | 85 | dropped |
| 10 | `dv_meta2` | 0.158 | -0.041 | 5 | 75 | dropped |
| 11 | `ext_gistemp_v4_global_mean_surface_temperatu` | 0.157 | -0.024 | 5 | 97 | dropped |
| 12 | `dv_try_yoy_lag` | 0.157 | +0.040 | 5 | 82 | dropped |
| 13 | `dv_self_uv_lag` | 0.157 | -0.088 | 3 | 99 | dropped |
| 14 | `uv_040210_nl` | 0.156 | -0.005 | 5 | 97 | dropped |
| 15 | `uv_040221_pt` | 0.156 | -0.014 | 3 | 95 | dropped |

Top 3 per material (full top list in `screening.csv`; status of the scoped name `<candidate>@<material>`):

| material | top candidates (score, lag, status) |
|---|---|
| cane_sugar | `uv_170114_it` 0.29 L5 not tried; `uv_170211_dk` 0.28 L3 not tried; `uv_110100_jp` 0.26 L4 not tried |
| fat_reduced_cocoa | `dv_meta2` 0.31 L4 not tried; `imp_151110_nl` 0.28 L5 not tried; `imp_110100_pt` 0.27 L5 not tried |
| hazelnuts | `imp_283630_lu` 0.26 L5 dropped; `imp_250100_in` 0.25 L3 dropped; `uv_170211_at` 0.25 L3 dropped |
| honey | `uv_151190_se` 0.26 L3 not tried; `uv_040210_pt` 0.26 L5 not tried; `prod_tr_c102` 0.26 L3 not tried |
| lactose | `dv_meta2` 0.30 L5 not tried; `dv_food_yoy` 0.28 L5 not tried; `uv_151110_be` 0.27 L4 not tried |
| malted_barley_flour | `fred_psugaisausdm` 0.34 L5 not tried; `uv_170199_be` 0.33 L4 not tried; `dv_wheat_yoy` 0.33 L5 not tried |
| milk_powder | `fred_pmaizmtusdm` 0.29 L5 not tried; `prod_es_c1073` 0.29 L4 not tried; `dv_try_yoy_lag` 0.27 L4 not tried |
| palm_kernel_oil | `uv_180620_pl` 0.22 L4 not tried; `uv_151329_nl` 0.22 L5 not tried; `uv_040900_ro` 0.22 L3 not tried |
| palm_oil | `uv_180400_gb` 0.29 L4 dropped; `prod_tr_b089` 0.26 L5 dropped; `uv_040900_es` 0.26 L3 dropped |
| raising_agents | `dv_palm_yoy` 0.27 L5 not tried; `uv_151190_nl` 0.26 L3 not tried; `imp_151110_nl` 0.26 L3 not tried |
| salt | `uv_151190_se` 0.29 L4 not tried; `imp_180400_it` 0.27 L4 not tried; `dv_try_yoy_lag` 0.26 L4 not tried |
| skimmed_milk_powder | `uv_110811_nl` 0.26 L5 not tried; `uv_110710_be` 0.26 L5 not tried; `uv_151190_es` 0.25 L5 not tried |
| soy_lecithin | `prod_tr_c104` 0.28 L4 not tried; `prod_tr_c1041` 0.28 L4 not tried; `dv_self_imp` 0.28 L3 not tried |
| sugar | `uv_170114_it` 0.29 L5 not tried; `uv_170211_dk` 0.28 L3 not tried; `uv_110100_jp` 0.26 L4 not tried |
| vanillin | `prod_it_b089` 0.23 L5 dropped; `uv_283630_pl` 0.23 L4 dropped; `dv_rel_price` 0.23 L5 dropped |
| wheat_bran | `fred_exuseu` 0.36 L5 not tried; `prod_tr_c1051` 0.34 L3 not tried; `dv_own_price_yoy` 0.33 L3 not tried |
| wheat_flour | `uv_170211_it` 0.31 L5 dropped; `ext_frankfurter_eur_try_exchange_rates` 0.30 L4 dropped; `uv_040510_fi` 0.28 L3 dropped |
| wheat_starch | `uv_180310_all` 0.34 L3 not tried; `prod_de_c1106` 0.33 L5 not tried; `dv_cocoa_lvl` 0.32 L3 not tried |

Catalogue series tested by the tuner: 79 (0 retained).

**Series fetched by the web agent** (any session; status for this target):

| name | dataset | source | months | lag | status |
|---|---|---|---|---:|---|
| `ext_producer_price_index_by_commodity_proces` | Producer Price Index by Commodity: Processed Foods and Feeds (U.S. Bureau of Labor Statistic) | https://fred.stlouisfed.org/series/WPU0252 | 2015-01..2026-10 | 1 | not tried |
| `ext_gistemp_v4_global_mean_surface_temperatu` | GISTEMP v4 - Global Mean Surface Temperature Anomaly (Land-O (NASA Goddard Institute for Spa) | https://data.giss.nasa.gov/gistemp/ | 2015-01..2026-10 | 1 (default) | dropped |
| `ext_fao_food_price_index_nominal_indices_fro` | FAO Food Price Index (Nominal indices from 1990 onwards, mon (Food and Agriculture Organizat) | https://www.fao.org/worldfoodsituation/foodpricesindex | 2015-01..2026-11 | 1 | not tried |
| `ext_frankfurter_eur_try_exchange_rates` | Frankfurter — EUR/TRY exchange rates (Frankfurter (open-source proje) | https://frankfurter.dev/ | 2015-01..2026-12 | 1 (default) | dropped |
| `ext_consumers_confidence_indicator_and_surve` | Consumers confidence indicator and survey results - monthly  (Eurostat (European Commission)) |  | 2015-02..2026-11 | 1 (default) | not tried |
