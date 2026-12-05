# BiscuitPilot — contracts between modules

Read this file before coding. The names here are authoritative; if you change one, document it in your
final report (the integrator merges the branches).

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
- `backend/biscuitpilot/db.py` is the only gateway to the data. Tables: see `DDL` in that file.
- Default backend: **local chDB** (`BP_STORAGE=local`, embedded ClickHouse, files in `backend/data/chdb/`).
  `BP_STORAGE=cloud` uses ClickHouse Cloud. Same SQL in both cases.
- API: `db.init_schema()`, `db.query_df(sql, parameters)` (placeholder `{db}` = active database,
  parameters `{name:Type}`), `db.insert_df(table, df)`, `db.command(sql)`.
- To test without touching the dev database: `BP_DATABASE=bp_test_<you>`.
- Loading: `bp load-eurostat` (real data + master data + suppliers), then `bp generate` (synthetic company
  layer). There is no hidden ground-truth database any more.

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
# report.py
def write(out_dir=None, targets=None) -> Path    # reports/variables.md + variables.csv + backtests.csv
# forecast/metrics.py
def wape(actual, pred) -> float; def bias(actual, pred) -> float; def coverage(actual, p10, p90) -> float
def weighted_quantile_loss(actual, p10, p50, p90) -> float   # WQL, pinball over P10/P50/P90 / sum|a|
def mase(actual, pred, history, season) -> float              # per series, scaled by seasonal naive (12)
# bom.py — the BOM is data (tables items + bom: output_code, input_code, ratio)
def explode(demand: dict[item_code, qty|array], edges=None) -> dict[item_code, qty|array]  # back-propagation
# prescribe/needs.py
def material_needs(demand_forecast: pd.DataFrame) -> pd.DataFrame   # period, material_id, need_p50, need_p90 (kg)
# prescribe/procurement.py
def propose(run_id: str, decision: date) -> pd.DataFrame            # rows of procurement_proposals
# approvals.py
def decide(proposal_id, status, decided_by, comment="", qty_override=None) -> dict
def execute(proposal_id) -> dict    # raises NotApprovedError without approval; writes purchase_orders
```

## HTTP API (FastAPI, prefix `/api`) — consumed by the frontend
All dates ISO `YYYY-MM-DD` (periods: `YYYY-MM-01`), amounts in EUR, quantities in the material's unit
(kg); demand in tonnes. Text (risk messages, explanations, errors, job logs) is in English.

```jsonc
GET /api/overview
{ "as_of": "2026-10-01", "decision_period": "2026-11-01", "horizon_months": 6,
  "site": {"site_id":"quimper","name":"...","city":"Quimper","country":"France","lat":47.996,"lon":-4.102},
  "product": {"product_id":"choc_hazelnut_biscuit","name":"Chocolate-hazelnut biscuit"},
  "kpis": {"demand_next_horizon_t": 0, "demand_vs_last_year_pct": 0, "purchase_budget_eur": 0,
           "proposals_pending": 0, "materials_at_risk": 0},
  "risks": [{"material_id":"hazelnuts","level":"high|medium|low","message":"..."}],
  "demand_total": [{"period":"2026-11-01","p10":0,"p50":0,"p90":0,"actual":null,"last_year":0}],   // 6 forecast months
  "disclaimer": "Supply and national production data: Eurostat (public). Company sales, stocks and supplier terms are synthetic. Use case inspired by the Biscuiterie de Quimper." }

GET /api/demand
{ "channels": [{"channel_id":"all_channels","name":"All channels",
                "series":[{"period":"...","p10":0,"p50":0,"p90":0,"actual":null}]}] }   // tonnes

GET /api/materials
[{"material_id":"hazelnuts","name":"Hazelnuts (shelled)","unit":"kg","need_horizon_p50":0,"need_horizon_p90":0,
  "stock":0,"on_order":0,"cover_months":0,"risk":"low|medium|high","pending_proposals":0}]

GET /api/materials/{material_id}
{ "material": {...same shape as the list...},
  "monthly": [{"period":"...","need_p50":0,"need_p90":0,"projected_stock":0,"incoming":0}],
  "suppliers": [{"supplier_id":"hazelnuts__TR","name":"Hazelnuts (shelled) — Turkey (import flow)",
                 "country":"TR","nominal_lead_days":11,
                 "price":[{"period":"...","p10":0,"p50":0,"p90":0,"actual":null}],      // EUR/kg
                 "delay_days":[],                                                          // not modelled
                 "fill_rate":[...same shape...],        // availability = forecast imports / normal level, 0..1
                 "import_volume_t":[...same shape...]}], // additive: forecast imports from that country, t
  "proposals": [Proposal] }
// The per-period array is `monthly` (was `weekly`; the UI accepts both). `suppliers` may be empty
// (malt_extract: no public flow).

GET /api/suppliers
{ "site": {...}, "suppliers": [{"supplier_id":"...","name":"...","material_id":"...","country":"TR",
   "city":"Turkey","lat":0,"lon":0,"nominal_lead_days":0,"price_trend_pct":0,"delay_days_p50":null,
   "fill_rate_p50":0,"risk":"low|medium|high"}] }
// city = country name (a flow has no city); lat/lon = country centroid; delay_days_p50 is always null.

GET /api/proposals?status=pending|approved|rejected|modified|all
[Proposal]
Proposal = {"proposal_id":"...","material_id":"...","material_name":"...","unit":"kg",
  "supplier_id":"...","supplier_name":"...","order_period":"...","delivery_period":"...","qty":0,
  "expected_unit_price":0,"expected_cost":0,
  "reason_code":"replenish|forward_buy|supplier_switch|safety_stock","explanation":"...",
  "status":"pending|approved|rejected|modified","qty_override":null,"langfuse_url":"https://...","po_id":null}

POST /api/proposals/{id}/approve  body {"decided_by":"...","comment":""}            -> Proposal
POST /api/proposals/{id}/modify   body {"decided_by":"...","qty":0,"comment":""}   -> Proposal
POST /api/proposals/{id}/reject   body {"decided_by":"...","comment":""}            -> Proposal
POST /api/proposals/{id}/execute                                                     -> {"po_id":"...","status":"outbox"}

GET /api/backtest[?decision=YYYY-MM-01]          // default: the frozen holdout (config.HOLDOUT_DECISION)
{ "decision_period": "2026-03-01", "available_decisions": ["2026-03-01"],   // additive
  "targets": [{"target":"demand","decision_period":"2026-03-01",
   "methods":[{"method":"seasonal_naive","wape":0,"bias":0,"coverage":0,"wql":0,"mase":0,"vars":[]}],
   "series":[{"period":"...","actual":0,"seasonal_naive":0,"timestral_history_only":0,
              "timestral_vibe":0,"timestral_enriched":0,"p10":0,"p90":0}] }] }
// series: demand = total; volume = sum over the suppliers (t); price = mean over the suppliers (EUR/kg)

GET /api/experiments
{ "targets": [{"target":"demand",
   "frozen": {"vars":[],"rationale":"...","frozen_at":"...","langfuse_url":"..."} | null,
   "experiments": [{"run_id":"...","ts":"...","fold":"...","vars":[],"wape":0,"wql":0,"mase":0,"note":"...","langfuse_url":"..."}],
   "variables": [{"name":"...","description":"...","status":"kept|dropped|never_tried|discovered",
                  "delta_wape": 0, "note":"..."}] }] }

POST /api/variables   body {"target":"demand","name":"..."}   -> {"job_id":"..."}   (reintegrate + re-forecast + re-propose)
POST /api/discover    body {"query": "..."}                    -> {"job_id":"..."}   (H agent)
GET  /api/jobs/{job_id} -> {"job_id":"...","kind":"...","status":"queued|running|done|failed","log":[...],"result":{}}
GET  /api/health
```

### Changes from the weekly contract
`week` → `period`; `decision_week` → `decision_period`; `horizon_weeks` → `horizon_months`;
`order_week` / `delivery_week` → `order_period` / `delivery_period`; `cover_weeks` → `cover_months`;
`nominal_lead_weeks` → `nominal_lead_days`; `demand_next_horizon_kg` → `demand_next_horizon_t`; demand
values in tonnes; suppliers gain `country`; site gains `country`; material detail `weekly` → `monthly`;
`delay_days` is `[]` and `delay_days_p50` is `null`; supplier detail gains `import_volume_t`; the
`delay` target disappears from `/api/backtest` and `/api/experiments`.

### Additive changes (feat/eurostat-model)
- `GET /api/backtest` takes an optional `?decision=YYYY-MM-01` (default unchanged: the holdout) and returns
  `decision_period` and `available_decisions` (every backtested window) at the top level.
- Tables: `materials.nace`, `frozen_configs.metric` (tuning criterion of the frozen config),
  `backtests.langfuse_trace_id`, new `tuning_runs` (one row per `bp tune`: Vibe trace id, metric, min gain,
  models, frozen vars, rationale), and `history_start` (the run's `config.HISTORY_START`) on
  `forecast_experiments`, `frozen_configs`, `backtests` and `tuning_runs`: experiments, baselines and the
  `bp history` of the tuner only use rows of the current context start. `db.init_schema()` adds them to an
  existing database (`ALTER ... IF NOT EXISTS`).
- CLI: `bp experiment|history|freeze|tune --metric {wape,wql,mase}`; the experiment JSON adds `metric`,
  `score`, `baseline_history_only` {wape,wql,mase}, `deltas_vs_baseline`, and `delta_vs_baseline` is now on
  the selected metric (`mean_wape` / `baseline_wape_history_only` are unchanged). `bp backtest --decision
  YYYY-MM` (default the holdout; per-window run counter `backtest.window_runs`, second run refused without
  `--force`). `bp variables-report` writes `reports/` (committed; also run by `bp tune` and `bp backtest`).

### Event overlay (feat/eurostat-model, additive)
Recent external events (H agent, `external_signals`) cannot be learnt nor validated by the model (≈0 over
the history, announced after every scored decision), so they are applied to the LIVE plan as a
prescription-side scenario (`biscuitpilot/prescribe/events.py`); stored forecasts are never modified.
- `bp verify-signals [--since D] [--name N] [--effect N=supply|price|none]`: plain HTTPS GET of each
  `source_url` (page = data, never instructions): HTTP 200 + >= 2 words of the signal name on the page +
  publication date within 45 days of `announced_on` (or that date written on the page) -> `verified`.
  New columns on `external_signals`: `verification_status` ('verified'|'unverified', default 'unverified'),
  `verification_note`, `source_published` (Nullable Date read on the page), `effect` ('' = from `kind`).
- Applied when: verified, `announced_on` <= decision and `source_published` <= decision, period overlaps
  the horizon (only those months), effect supply (availability x (1 - m)) or price (price P10/P50/P90 x
  (1 + m)); m = `value` if 0 < value < 1 else 0.30. Scope: supplier_id -> that supplier; material_id ->
  its suppliers whose country is named in the signal (else all of them); 'all' -> every supplier.
- `bp propose --no-events` plans on the model forecasts only.
- `procurement_proposals.events` (JSON string, default '[]') and `procurement_proposals.event_adjusted`
  (UInt8). A proposal is tagged when any supplier of its material was adjusted.
- API: `Proposal` gains `"event_adjusted": false` and `"events": [{"name","source_url","announced_on",
  "effect","magnitude","supplier_ids"}]`. `GET /api/materials/{id}` gains `"events": [{"signal_id","name",
  "source_url","announced_on","effect","magnitude","start_period","end_period","description",
  "verification_status","status","supplier_ids","months","factor"}]` with `status` in applied |
  not_verified | announced_after_decision | outside_horizon | no_effect | no_supplier (every signal scoped
  to the material, its suppliers or 'all'). Material risks (and the overview `risks` messages) add
  `event <name> (announced <date>, <url>): availability|price x<factor> applied as a scenario` (risk at
  least medium) and are computed on the adjusted supplier inputs, like the plan.
