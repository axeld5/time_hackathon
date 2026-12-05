# BiscuitPilot — contracts between modules

Read this file before coding. The names here are authoritative; if you change one, document it in your
final report (the integrator merges the branches).

## Time and data
- Time is bucketed in **periods** of `config.PERIOD_FREQ` (monthly: `"MS"`). A period is the `Date` of its
  first day (`2026-11-01`). Every time column / JSON key is `period` (never `week`).
- Horizon: `config.HORIZON = 6` months. Context starts at `config.HISTORY_START` (2023-01).
- Key dates (`config.py`), derived from the last published month (checked by `bp load-eurostat`):
  company history ends `HISTORY_END = 2026-10`, live plan from `LIVE_DECISION = 2026-11`, frozen holdout
  `HOLDOUT_DECISION = 2026-03` (2026-03..2026-08, the last 6 months observed for every target), validation
  folds `VALIDATION_DECISIONS = 2024-09, 2025-03, 2025-09`.
- Publication lag (`config.PUBLICATION_LAG`): at a decision on period d the latest value of a source is
  d − 1 − lag (company 0, Eurostat production 1, FRED 1, Comext imports 2). Targets published late are
  forecast from their last published month; the nowcast steps are dropped (see `forecast/features.py`).
- REAL (public): Eurostat production indices (`real_indices`, `FR/C1072` = French rusks & biscuits),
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
  name, unit, HS6 code, shelf life, holding cost, default min order, synthetic reference price),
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
models (`TIMESTRAL_TUNING_MODEL`, `TIMESTRAL_FINAL_MODEL`, `MISTRAL_MODEL`).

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
# forecast/runner.py
def forecast(target, variables, decision, horizon=6, model=None) -> pd.DataFrame
    # columns: series_id, period, p10, p50, p90, actual (periods from the decision on)
# forecast/folds.py
class HoldoutAccessError(Exception)
def assert_tuning_allowed(decision)                 # raises if decision + horizon touches the holdout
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

GET /api/backtest
{ "targets": [{"target":"demand","decision_period":"2026-03-01",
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
