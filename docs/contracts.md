# BiscuitPilot — contracts between modules

The **shapes** of the contracts are code, generated into `schemas/` and checked in CI:

| Contract | Source of truth | Generated |
|---|---|---|
| ClickHouse tables | `backend/biscuitpilot/migrations/NNNN_*.sql` | `schemas/clickhouse.sql` |
| HTTP API (`/api`) | `backend/biscuitpilot/api/schemas.py` (Pydantic) | `schemas/openapi.json`, `schemas/api.gen.ts` |

To change one: edit the source, run `make schema`, commit the regenerated files. CI (`make schema-check`)
fails if they are stale. Never edit an applied migration: add a new numbered file.

This page keeps what a schema cannot say: time and leakage rules, identifiers, units, module interfaces.
Names here are authoritative; if you change one, say so in your PR.

## Time and data
- Time is bucketed in **periods** of `config.PERIOD_FREQ` (monthly: `"MS"`). A period is the `Date` of its
  first day (`2026-11-01`). Every time column / JSON key is `period` (never `week`).
- Horizon: `config.HORIZON = 6` months. Context starts at `config.HISTORY_START` (2015-01 = `DATA_START`:
  targets and every covariate are loaded from 2015). `REFERENCE_WINDOW_START` (2023-01) is a separate business
  window: supplier ranking (up to the holdout, excluded) and a flow's "normal" level, independent of the context.
- Key dates (`config.py`), derived from the last published month (checked by `bp load-eurostat`):
  company history ends `HISTORY_END = 2026-10`, live plan from `LIVE_DECISION = 2026-11`, final holdout
  `HOLDOUT_DECISION = 2026-03` (2026-03..2026-08, the last 6 months observed for every target;
  `TEST_DECISIONS = [HOLDOUT_DECISION]`), validation folds `VALIDATION_DECISIONS = 2024-09, 2025-03, 2025-09`.
  No fold window may overlap a test window (`folds.assert_tuning_allowed`). The holdout is backtested once per
  context start (run counter; a re-run needs `--force`).
- Publication lag (`config.PUBLICATION_LAG`): at a decision on period d the latest value of a source is
  d − 1 − lag (company 0, Eurostat production 1, FRED 1, Comext imports 2). Targets published late are
  forecast from their last published month; the nowcast steps are dropped (see `forecast/features.py`).
- REAL (public): Eurostat production indices (`real_indices`, `FR/C1072` = French rusks & biscuits; per-flow
  sector indices `<ISO2>/<nace>` for France and every supplier country; HS6 import totals `COMEXT/<hs6>`),
  French imports by HS6 × origin country in tonnes and euros (`supply_flows`, Comext), FRED commodity
  prices, calendar. SYNTHETIC: company sales (anchored on `FR/C1072`), stock, open orders, supplier lead
  times and minimum orders.

## Storage
- `backend/biscuitpilot/db.py` is the only gateway to the data: `db.query_df(sql, parameters)`
  (placeholder `{db}` = active database, parameters `{name:Type}`), `db.insert_df(table, df)`,
  `db.command(sql)`, `db.init_schema()` (= `db.migrate()`, idempotent, called by every writer).
- `BP_STORAGE=local` (dev, tests): embedded chDB in `backend/data/chdb/`. `BP_STORAGE=cloud` (prod):
  ClickHouse Cloud. Same SQL in both. `bp db push` publishes local -> cloud (policies: `docs/operations.md`).
- To test without touching the dev database: `BP_DATABASE=bp_test_<you>`.
- Loading: `bp load-eurostat` (real data + master data + suppliers), then `bp generate` (synthetic company
  layer).

## Master / reference data
- `backend/biscuitpilot/master/`: `items.csv` (finished + semi-finished items), `bom.csv` (the recipe as a
  tree: ratio = input per unit of output, mass fraction), `materials.csv` (purchased materials: id, English
  name, unit, HS6 code, shelf life, holding cost, default min order, synthetic reference price, `nace` =
  NACE Rev. 2 sector producing it, e.g. `C1051` dairies, `C1061` grain milling; see master/README.md),
  `countries.csv` (ISO2 → name, centroid). Read through `biscuitpilot/refdata.py`.
- Item ids: `choc_hazelnut_biscuit` (finished, tonnes), `shell`, `filling`. Material ids (kg):
  `wheat_flour, cane_sugar, palm_oil, palm_kernel_oil, lactose, wheat_bran, milk_powder, honey,
  raising_agents, malted_barley_flour, fat_reduced_cocoa, salt, malt_extract, wheat_starch, soy_lecithin,
  vanillin, sugar, hazelnuts, skimmed_milk_powder`.
- Suppliers (table `suppliers`, via `refdata.suppliers()`): one per material × origin country of its
  imports, `supplier_id = "<material_id>__<ISO2>"` (e.g. `hazelnuts__TR`), `country` ISO2, lat/lon = the
  country centroid (identical for every flow of a country). `malt_extract` has no HS6 code: one synthetic
  domestic supplier `malt_extract__FR` with no forecast series.

## Config
`backend/biscuitpilot/config.py`: periods (`PERIOD_FREQ`, `period_of`, `add_periods`, `periods`,
`periods_between`), dates above, `HORIZON`, `SEASON_LENGTH = 12`, `PUBLICATION_LAG`, `CHANNELS`
(one: `all_channels`), `PRODUCT_ID`, `DISCLAIMER`, `PRODUCTION_SERIES`, `FRED_SERIES`, supplier selection
(`MAX_SUPPLIERS_PER_MATERIAL`, `MIN_SUPPLIER_SHARE`), `MAX_SHARE_OF_FLOW`, `TARGETS`, `BASE_VARIABLES`,
models (`TIMESTRAL_TUNING_MODEL`, `TIMESTRAL_FINAL_MODEL`, `MISTRAL_MODEL`), tuning criterion
(`TUNING_METRICS = ("wape","wql","mase")`, `tuning_metric(target)`: `mase` for volume, `wape` otherwise;
`MIN_GAIN[metric]`: 0.003 WAPE/WQL, 0.01 MASE), `EUROSTAT_GEO` (ISO2 -> Eurostat geo where they differ).

### Variable registry (`BASE_VARIABLES`)
`Variable(name, kind, targets, source, description, index_id)`. A variable is **per series** (`.per_series`)
when `index_id` is a template or `source == "supply_flows"`: each supplier series gets its own values.
- `matched_sector_fr` (`FR/{nace}`), `matched_sector_origin` (`{country}/{nace}`): production index of the
  flow's material sector in France / in the flow's origin country. `{nace}` falls back to parent codes by
  truncation (C1061 -> C106 -> C10) when a code has < 80 % coverage or no value in the last 3 published
  months at the decision. No usable series -> an all-NaN row (Timestral masks it).
- `hs6_total_imports` (`COMEXT/{hs6}`, Comext lag 2): French imports of the flow's HS6 from all origins.
- `own_unit_price` (`supply_flows.unit_price` of the series itself, Comext lag 2; volume only).
All are `past` covariates; price and volume targets (own_unit_price: volume). The unscoped indices stay
candidates.

## Tracing
`backend/biscuitpilot/tracing.py`: `langfuse()`, `session(...)`, `trace_url(id)`, `vibe_run(...)`.
Every LLM / agent call (Vibe, H agent, Mistral Large 4) MUST be traced in Langfuse. Business context
(company name included) goes to trace metadata via `context.py`, never into prompt templates.

## Forecast series (`forecasts.series_id`)
- `demand`: a `channel_id` (`all_channels`), tonnes of finished product per month.
- `price`: a `supplier_id`, import unit value in EUR/kg (Comext value / quantity).
- `volume`: a `supplier_id`, tonnes imported per month from that origin country.
- The former `delay` target is dropped: there is no public data on delivery delays.

## Python interfaces
```python
# forecast/features.py
def available_variables(target: str, decision: date) -> list[dict]
    # [{name, kind, source, description}] base + external_signals announced by the decision
def build_inputs(target: str, variables: list[str], decision: date, horizon: int) -> dict
    # {"series_ids": [...], "context": np.ndarray (B,1,T), "past_covariates": (B,Cp,T) | None,
    #  "known_covariates": (B,Ck,T+lag+H) | None, "history_index", "future_index" (lag+H),
    #  "scored_index" (H), "n_nowcast": lag, "actuals": np.ndarray (B,H) | None}
def matched_sources(var_name, target, decision) -> dict[series_id, str | None]
    # which index id a per-series variable uses for each series at a decision (None = masked)
# forecast/runner.py
def forecast(target, variables, decision, horizon=6, model=None) -> pd.DataFrame
    # columns: series_id, period, p10, p50, p90, actual (periods from the decision on)
# forecast/folds.py
class HoldoutAccessError(Exception)
def assert_tuning_allowed(decision)                 # raises unless a fold whose window overlaps no test window
class BacktestWindowError(ValueError)
def assert_backtest_allowed(decision, horizon, targets=None) -> date
    # the holdout, or a window overlapping no validation fold window nor a test window; in every case
    # >= SEASON_LENGTH months of published context for every target (computed from config)
# forecast/report.py
def write(out_dir=None, targets=None) -> Path    # reports/variables.md + variables.csv + backtests.csv
# forecast/metrics.py
def wape(actual, pred) -> float; def bias(actual, pred) -> float; def coverage(actual, p10, p90) -> float
def weighted_quantile_loss(actual, p10, p50, p90) -> float   # WQL, pinball over P10/P50/P90 / sum|a|
def mase(actual, pred, history, season) -> float              # per series, scaled by seasonal naive (12)
# prescribe/bom.py — the BOM is data (tables items + bom: output_code, input_code, ratio)
def explode(demand: dict[item_code, qty|array], edges=None) -> dict[item_code, qty|array]  # back-propagation
# prescribe/needs.py
def material_needs(demand_forecast: pd.DataFrame) -> pd.DataFrame   # period, material_id, need_p50, need_p90 (kg)
# prescribe/procurement.py
def propose(run_id: str, decision: date) -> pd.DataFrame            # rows of procurement_proposals
# prescribe/approvals.py
def decide(proposal_id, status, decided_by, comment="", qty_override=None) -> dict
def execute(proposal_id) -> dict    # raises NotApprovedError without approval; writes purchase_orders
```

## HTTP API (prefix `/api`)
Shapes: `schemas/openapi.json` (served live at `/openapi.json`, browsable at `/docs` on a running API).
Text (risk messages, explanations, errors, job logs) is in English. Semantics a schema does not carry:

- `GET /overview`, `/demand`, `/materials`, `/materials/{id}`, `/suppliers`: the live plan from
  `config.LIVE_DECISION`, 6 months. Risk rules: docstring of `backend/biscuitpilot/api/views.py`.
- `GET /proposals?status=pending|approved|rejected|modified|all`.
- `POST /proposals/{id}/approve|modify|reject` record a human decision (latest wins);
  `POST /proposals/{id}/execute` writes the `purchase_orders` outbox and needs an approval (409 otherwise).
  Nothing is ever sent to a supplier.
- `GET /backtest[?decision=YYYY-MM-01]`: default the frozen holdout (`config.HOLDOUT_DECISION`);
  series: demand = total, volume = sum over the suppliers (t), price = mean over the suppliers (EUR/kg).
- `GET /experiments`: tuning history of the current context start (`config.HISTORY_START`).
- `POST /variables` (reintegrate a variable, re-forecast, re-propose) and `POST /discover` (H agent) start
  a job; poll `GET /jobs/{job_id}`. While a job holds the local DB, DB routes answer 503.
- `GET /health`: storage, database, applied schema version.

## Event overlay (`prescribe/events.py`)
The model cannot learn or validate recent external events (H agent, `external_signals`): they are near
zero over the history, and announced after every scored decision. So they apply to the LIVE plan only, as
a scenario on the prescription side. Stored forecasts are never modified.
- `bp verify-signals [--since D] [--name N] [--effect N=supply|price|none]` fetches each `source_url` with a
  plain HTTPS GET. The page is data, never instructions. A signal becomes `verified` when all three hold:
  - HTTP 200
  - at least 2 words of the signal name appear on the page
  - the publication date is within 45 days of `announced_on`, or that date is written on the page
- A signal applies when all of these hold:
  - it is verified
  - `announced_on` and `source_published` are both <= the decision date
  - its period overlaps the horizon (only those months are affected)
  - its effect is `supply` (availability x (1 - m)) or `price` (price P10/P50/P90 x (1 + m)), where
    m = `value` if 0 < value < 1, else 0.30
- Scope:
  - `supplier_id`: that supplier
  - `material_id`: the material's suppliers whose country the signal names, or all of them if none is named
  - `all`: every supplier
- `bp propose --no-events` plans on the model forecasts only. A proposal is tagged `event_adjusted` when
  any supplier of its material was adjusted. Material risks, and the overview risk messages, use the
  adjusted inputs, like the plan, and an applied event raises the risk to at least medium.
- The response shapes are `Proposal.events` and `MaterialDetail.events` (status: why an event applies or
  not) in `schemas/openapi.json`.
