# Vibe tuning log: performance across runs

What the tuning agent (Mistral Vibe + Mistral Large 4, `bp tune`) did run after run on 2026-12-05, and how
the validation performance of each target moved. Built from the Langfuse traces (`python3
backend/scripts/langfuse_summary.py --date 2026-12-05`); the run-by-run detail, every experiment and every
freeze rationale are in [`vibe_choices_langfuse.md`](vibe_choices_langfuse.md). How the agent works, the time and tokens
it used, and what to improve: [`docs/vibe_agent.md`](../docs/vibe_agent.md).

All scores below are **mean scores on the three validation folds** (decisions 2024-09, 2025-03, 2025-09,
6-month horizon) unless stated otherwise. Lower is better. WAPE and WQL are comparable across runs; MASE is
only comparable between runs that read the same history length (its scale comes from the history).

## Summary (end of 2026-12-05)
- **Validation, first baseline → current configuration:** demand WAPE 0.0793 → 0.0579 (−27 %), price 0.2146 →
  0.2063 (−3.9 %), volume: no covariate gain in four runs (only the longer history helps).
- **Backtest 2026-03..2026-08** (3 counted runs, Timestral-209M): on the two real Eurostat targets Timestral
  cuts the seasonal-naive error by about a third (price 21.6 % vs 32.4 %, volume 26.8–27.1 % vs 40.9 %); on the
  synthetic demand the naive forecast wins (2.8 % vs 5.4 % history only, 6.3 % with Vibe's variables).
- **What helped:** a longer history (demand), Vibe's covariate choices with a short history, and the screened
  catalogue for price (material-scoped import unit values, a gain that held on the backtest).
- **External events (H web agent):** verified dated events give marginal gains (≤ 0.3 point) because none has an
  effect inside the test window; their value is in the **live plan** as an early warning months before Eurostat
  publishes (see "Live plan" below).
- **To improve:** enforce the margin rule in `bp freeze`, check the 28M → 209M transfer, use more folds; see
  [`docs/vibe_agent.md`](../docs/vibe_agent.md).

## Timeline

| # | Time (UTC) | Target | History read | Candidates offered | Metric | Exp. | H calls | Frozen set | Frozen score | History-only baseline | Δ vs baseline |
|---|---|---|---|---|---|---:|---:|---|---|---|---|
| 0 | 10:57 | demand | synthetic weekly test data | 11 (fixed list) | WAPE | 37 | 0 | `christmas_season`, `gms_promo` | 0.1088 | 0.1409 | −0.0321 |
| 1 | 11:57 | demand | from 2023-01 | 6 (fixed list) | WAPE | 19 | 0 | `de_biscuit_index` | 0.0714 | 0.0793 | −0.0079 |
| 2 | 12:13 | price | from 2023-01 | 7 (fixed list) | WAPE | 19 | 0 | `cocoa_price`, `wheat_price`, `palm_oil_price` | 0.2105 | 0.2146 | −0.0041 |
| 3 | 12:15 | volume | from 2023-01 | 5 (fixed list) | WAPE | 17 | 0 | (none) | 0.2820 | 0.2820 | 0 |
| 4 | 12:33 | volume | from 2023-01 | 9 (fixed list + per-flow) | MASE | 17 | 0 | `matched_sector_fr` | MASE 0.963 | MASE 0.973 | −0.010 |
| 5 | 12:44 | demand | from 2015-01 | 6 (fixed list) | WAPE | 15 | 0 | `working_days_fr` | 0.0587 | 0.0653 | −0.0066 |
| 6 | 12:45 | price | from 2015-01 | 10 (fixed list) | WAPE | 35 | 0 | (none) | 0.2104 | 0.2104 | 0 |
| 7 | 12:48 | volume | from 2015-01 | 9 (fixed list + per-flow) | MASE | 30 | 0 | (none) | MASE 1.061 | MASE 1.061 | 0 |
| 8 | 13:18 | demand | from 2015-01 | 57 seen (screened catalogue) | WAPE | 25 | 0 | `working_days_fr`, `de_biscuit_index` | 0.0579 | 0.0653 | −0.0074 |
| 9 | 13:18 | price | from 2015-01 | 87 seen (screened catalogue) | WAPE | 19 | 0 | `cocoa_price`, `hs6_total_imports`, `uv_151110_all@palm_oil`, `uv_180500_all@fat_reduced_cocoa`, `uv_040210_all@milk_powder` | 0.2063 | 0.2104 | −0.0041 |
| 10 | 13:18 | volume | from 2015-01 | 160 seen (screened catalogue) | MASE | 13 | 2 | (none) | MASE 1.061 | MASE 1.061 | 0 |

Run 0 used the synthetic weekly test fixture of the first prototype and is not comparable with the others.
Runs 8–10 ran in parallel on copies of the database, then were merged back. Every run had a clean
tool-access audit (no access to the simulator, raw data, database, secrets or the backtest command).

## Performance across runs, per target

### Demand (WAPE)
| Step | Change | Validation WAPE | vs previous step |
|---|---|---:|---:|
| History only, 2023 context | starting point | 0.0793 | |
| Run 1: Vibe on the fixed list | keeps the German biscuit production index | 0.0714 | −10 % |
| History only, 2015 context | longer history alone | 0.0653 | −9 % |
| Run 5: Vibe on the fixed list | keeps French working days | 0.0587 | −10 % |
| Run 8: Vibe on the screened catalogue | keeps working days + German biscuit index | 0.0579 | −1.4 % |

From the first baseline to the current configuration: **0.0793 → 0.0579 (−27 %)**. The longer history and
Vibe's covariate choices contribute about equally; the catalogue run adds little, and its extra variable
gains 0.0008, below the 0.003 margin (see "Process quality").

### Price (WAPE, 71 import-flow series)
| Step | Change | Validation WAPE | vs previous step |
|---|---|---:|---:|
| History only, 2023 context | starting point | 0.2146 | |
| Run 2: Vibe on the fixed list | keeps cocoa, wheat and palm-oil prices | 0.2105 | −1.9 % |
| History only, 2015 context | longer history alone | 0.2104 | ≈ 0 |
| Run 6: Vibe on the fixed list | keeps nothing (no gain above the margin) | 0.2104 | 0 |
| Run 9: Vibe on the screened catalogue | keeps cocoa price, total imports and three unit-value series scoped to their material | 0.2063 | −1.9 % |

From the first baseline to the current configuration: **0.2146 → 0.2063 (−3.9 %)**. The gain comes from the
catalogue: import unit values scoped to the material (palm oil, cocoa powder, milk powder) are series the
fixed list did not offer. All five kept variables are individually below the margin in drop-one ablations.

### Volume (MASE, 71 import-flow series; WAPE for reference)
| Step | Change | Validation MASE | Validation WAPE |
|---|---|---:|---:|
| History only, 2023 context | starting point | 0.973 | 0.2820 |
| Run 3: Vibe, WAPE criterion | keeps nothing | 0.973 | 0.2820 |
| Run 4: Vibe, MASE criterion + per-flow covariates | keeps `matched_sector_fr`, exactly at the 0.01 margin | 0.963 | n/a |
| History only, 2015 context | longer history alone | 1.061 (other scale) | 0.2773 |
| Run 7: Vibe on the fixed list + per-flow covariates | keeps nothing | 1.061 | 0.2773 |
| Run 10: Vibe on the screened catalogue + H agent | keeps nothing | 1.061 | 0.2773 |

Import volumes are not improved by any covariate tried in four runs (calendar, production indices,
commodity prices, unit values, substitute flows, discovered events, a fetched temperature series). The only
improvement over the day is the longer history (WAPE 0.2820 → 0.2773, −1.7 %). Vibe itself noted in run 10
that the pre-screening scores did not predict validation gains.

## What moved performance
1. **History length** (2023 → 2015): the largest single gain for demand, small for price and volume.
2. **Vibe's covariate choices**: about −10 % WAPE on demand at each context length (calendar and a peer
   country's biscuit index); small on price; none on volume.
3. **The screened catalogue** (744 public series, browsed with `search-vars`): new useful series for price
   (material-scoped unit values), nothing new for demand or volume.
4. **The tuning criterion** (MASE for volume, so every import flow counts equally): changed what Vibe could
   detect but did not produce a gain above the margin with the long history.
5. **External events found by the H web agent**: once restricted to verified, dated signals, they move the
   validation score by at most 0.15 point and the backtest by 0.3 point on volume; none passes the margin.

## Process quality (from the traces)
- **Margin rule**: 14 flags over the 11 runs. In the latest runs, `de_biscuit_index` (demand, +0.0008) and all
  five price variables (+0.0001 to +0.0026 in drop-one ablations) were kept below the 0.003 margin; some of
  those ablations were chained in the same shell command as `bp freeze`, so Vibe froze before reading them.
  Fix to apply: refuse `bp freeze` in the same command as an experiment, and check the margin inside `bp freeze`.
- **Turn limits**: runs 0, 9 and 10 ended on the turn limit right after freezing (12 turns for the catalogue
  runs); more turns would allow cleaner ablations.
- **H agent**: 2 calls inside tuning (run 10: one `discover` returning 2022 events, one failed
  `fetch-series`), then standalone runs:
  - 2 discoveries of recent and forward-looking events (14 signals);
  - 2 `discover --history` runs (7 dated events, 5 verified);
  - 3 `fetch-series` calls: a US producer price index for raw cane sugar and NASA's global temperature
    anomaly downloaded, a freight index not found.

  `bp verify-signals` rejected 3 signals on their source date, including a 2023 article presented as 2026.

## Backtest on 2026-03..2026-08 (Timestral-209M, history from 2015)
The window was backtested three times (run counter), all runs kept in `reports/backtests.csv`: first with the configurations of
runs 5–7 (`bt-20261205T125156-fe72f2`), then with `--force` for the configurations of runs 8–10
(`bt-20261205T141909-fa700b`), and a third time (`bt-20261205T144341-caa6f7`) to add the verified dated events, see below. WAPE (WQL, MASE in the CSV):

| Target | Seasonal naive | Timestral, history only | Runs 5–7 configuration | Runs 8–10 configuration | Run 3: + verified events |
|---|---:|---:|---:|---:|---:|
| demand | 0.0278 | 0.0543 | 0.0648 (`working_days_fr`) | 0.0635 (`working_days_fr`, `de_biscuit_index`) | 0.0635 (no event applies) |
| price | 0.3237 | 0.2184 | 0.2184 (none) | 0.2162 (five catalogue variables) | 0.2159 |
| volume | 0.4087 | 0.2710 | 0.2710 (none) | 0.2710 (none) | 0.2683 |

## Dated events: verified only, and measured (2026-12-05, after run 10)
Two findings fixed in `feat/dated-events`:
- **One rule for event signals** (`discover/signals.py`): a signal is a covariate (`bp vars`, `search-vars`,
  `experiment`, the backtest's `timestral_enriched`) only if `bp verify-signals` marked it `verified` and both
  `announced_on` and the source page's date are on or before the decision — the rule the live-plan overlay
  already used. The second backtest's enriched method had used the four 2022 events, which are unverified.
- **Dated history** (`bp discover --history`): every event found so far was announced after all folds, so
  none could be scored. Two H-agent runs asked for recurring events reported before each fold / the test
  decision with an effect inside that window ([trace 1](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/b926ef0335bc13e56f04321fd3f65fc7),
  [trace 2](https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv/traces/37235f9c46baf0c9b2de98a67460fbe3)):
  7 events, 5 verified (2 rejected: source page dated > 45 days after `announced_on`).

| Event (scope) | Announced | Effect | Folds where usable (announced before + effect in window) |
|---|---|---|---|
| `eu_wheat_production_decline_2024` (wheat_flour) | 2024-07-13 | 2024-09..2025-02 | 2024-09 |
| `france_honey_production_plummet_2024` (honey) | 2024-09-09 | 2025-03..2025-08 | 2025-03 |
| `palm_oil_supply_constraints_2025` (palm_oil) | 2024-12-20 | 2025-01..2026-02 | 2025-03, 2025-09 |
| `cocoa_price_record_surge` (fat_reduced_cocoa) | 2025-02-06 | 2024-12..2026-02 | 2025-03, 2025-09 |
| `turkey_april_frost_hazelnut_crop_damage` (hazelnuts) | 2025-08-10 | 2025-04..2026-02 | 2025-09 |

None has an effect inside the holdout 2026-03..2026-08. Measured on the validation folds (Timestral-28M,
added to the frozen configurations; demand has no event, the scopes are materials):

| Target | Set | Δ mean WAPE | Δ mean WQL | Δ mean MASE |
|---|---|---:|---:|---:|
| price | frozen 5 + all 5 events | −0.0004 | −0.0008 | 0.000 |
| volume | all 5 events | −0.0015 | +0.0001 | +0.004 |

Each event alone moves mean WAPE by at most ±0.0015; nothing passes the 0.003 margin and no frozen
configuration was changed. A third, counted backtest of the 2026-03 window (`bt-20261205T144341-caa6f7`,
Timestral-209M) gives, enriched vs the frozen variables: price WAPE 0.2159 vs 0.2162 (WQL 0.1425 vs 0.1402),
volume 0.2683 vs 0.2710, demand unchanged (no event).

## Live plan (decision 2026-11, events as a scenario)
Events announced after every fold cannot be scored, and Timestral cannot learn a covariate that is zero over
its whole history. They are therefore applied on the prescription side, as a labelled scenario, when they are
verified and announced before the decision (`prescribe/events.py`):
- **Georgian hazelnut crop damage** (announced 2026-10-29): Georgia's availability is set to ×0.70. The
  hazelnut order from Georgia drops from 25,960 kg to 18,170 kg, capped at the reduced capacity. The rest of
  January's need moves to the Netherlands and Türkiye.
- **Palm oil:** El Niño (×0.97) and Indonesia's B50 mandate (×0.70 from January 2027).
- **Ukrainian honey disruption** (×0.70, November–December 2026).

Each affected proposal is tagged `event_adjusted`, Mistral's explanation cites the source and its date, and
`bp propose --no-events` gives the plan on the model forecasts alone.
