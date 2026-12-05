# BiscuitPilot — contrats entre modules

Lis ce fichier avant de coder. Les noms ici font foi ; si tu dois les changer, documente-le dans
ta réponse finale (l'intégrateur fusionne les branches).

## Stockage
- `backend/biscuitpilot/db.py` est la seule porte d'accès aux données. Tables : voir `DDL` dans ce fichier.
- Backend par défaut : **chDB local** (`BP_STORAGE=local`, moteur ClickHouse embarqué, fichiers dans
  `backend/data/chdb/`). `BP_STORAGE=cloud` utilise ClickHouse Cloud (désactivé pour l'instant).
  Même SQL dans les deux cas.
- API : `db.init_schema()`, `db.query_df(sql, parameters)` (placeholder `{db}` = base active,
  paramètres `{name:Type}`), `db.insert_df(table, df)`, `db.command(sql)`.
- Pour tester sans toucher la base de dev : `BP_DATABASE=bp_test_<toi>`.
- Semaine = lundi (`Date`). Le simulateur écrit la vérité terrain dans `{db}_truth` : aucun autre
  module ne la lit (sauf les tests du simulateur).

## Config
`backend/biscuitpilot/config.py` : dates (`HISTORY_START/END`, `LIVE_DECISION`, `HOLDOUT_DECISION`,
`VALIDATION_DECISIONS`, `HORIZON_WEEKS=26`), `CHANNELS`, `MATERIALS`, `BOM`, `PRODUCTION_YIELD`,
`SUPPLIERS` (fictifs), `TARGETS`, `BASE_VARIABLES`, modèles (`TIMESTRAL_TUNING_MODEL`,
`TIMESTRAL_FINAL_MODEL`, `MISTRAL_MODEL`).

## Traçage
`backend/biscuitpilot/tracing.py` : `langfuse()`, `session(...)`, `trace_url(id)`, `vibe_run(...)`.
Tout appel LLM / agent (Vibe, agent H, Mistral Large 4) DOIT être tracé dans Langfuse.

## Séries de prévision (`forecasts.series_id`)
- `demand` : un `channel_id` (kg/semaine).
- `price` : un `supplier_id` (€/unité). `delay` : `supplier_id` (jours de retard moyen).
- `volume` : `supplier_id` (taux de service 0..1, i.e. part de la commande effectivement livrée).

## Interfaces Python (à respecter par les branches)
```python
# forecast/features.py
def available_variables(target: str, decision_week: date) -> list[dict]
    # [{name, kind, source, description}] base + external_signals annoncés avant decision_week
def build_inputs(target: str, variables: list[str], decision_week: date, horizon: int) -> dict
    # {"series_ids": [...], "context": np.ndarray (B,1,T), "past_covariates": (B,Cp,T) | None,
    #  "known_covariates": (B,Ck,T+H) | None, "history_index": DatetimeIndex, "future_index": DatetimeIndex,
    #  "actuals": np.ndarray (B,H) | None}
# forecast/runner.py
def forecast(target, variables, decision_week, horizon=26, model=None) -> pd.DataFrame
    # colonnes: series_id, week, p10, p50, p90 (+ actual si connu)
# forecast/folds.py
class HoldoutAccessError(Exception)
def assert_tuning_allowed(decision_week)            # lève si decision_week + horizon touche le holdout
# forecast/metrics.py
def wape(actual, pred) -> float; def bias(actual, pred) -> float; def coverage(actual, p10, p90) -> float
def weighted_quantile_loss(actual, p10, p50, p90) -> float   # WQL, pinball over P10/P50/P90 / sum|a|
def mase(actual, pred, history, season) -> float              # per series, scaled by seasonal naive
# bom.py — the BOM is data (tables items + bom: output_code, input_code, ratio)
def explode(demand: dict[item_code, qty|array], edges=None) -> dict[item_code, qty|array]  # back-propagation
# prescribe/needs.py
def material_needs(demand_forecast: pd.DataFrame) -> pd.DataFrame   # week, material_id, need_p50, need_p90
# prescribe/procurement.py
def propose(run_id: str, decision_week: date) -> pd.DataFrame       # lignes de procurement_proposals
# approvals.py
def decide(proposal_id, status, decided_by, comment="", qty_override=None) -> dict
def execute(proposal_id) -> dict    # lève NotApprovedError sans approbation ; écrit purchase_orders
```

## API HTTP (FastAPI, préfixe `/api`) — consommée par le frontend
Toutes les dates en ISO `YYYY-MM-DD`, montants en €, quantités dans l'unité de la matière.

```jsonc
GET /api/overview
{ "as_of": "2026-11-30", "decision_week": "2026-12-07", "horizon_weeks": 26,
  "site": {"site_id":"quimper","name":"...","city":"Quimper","lat":47.996,"lon":-4.102},
  "product": {"product_id":"petit_choco_noisette","name":"Petit biscuit chocolat-noisette"},
  "kpis": {"demand_next_horizon_kg": 0, "demand_vs_last_year_pct": 0, "purchase_budget_eur": 0,
           "proposals_pending": 0, "materials_at_risk": 0},
  "risks": [{"material_id":"noisettes","level":"high|medium|low","message":"..."}],
  "demand_total": [{"week":"...","p10":0,"p50":0,"p90":0,"actual":null,"last_year":0}],
  "disclaimer": "Données synthétiques — cas d'usage inspiré de la Biscuiterie de Quimper." }

GET /api/demand
{ "channels": [{"channel_id":"gms_ouest","name":"GMS Grand Ouest",
                "series":[{"week":"...","p10":0,"p50":0,"p90":0,"actual":null}]}] }

GET /api/materials
[{"material_id":"chocolat","name":"Chocolat noir 55%","unit":"kg","need_horizon_p50":0,"need_horizon_p90":0,
  "stock":0,"on_order":0,"cover_weeks":0,"risk":"low|medium|high","pending_proposals":0}]

GET /api/materials/{material_id}
{ "material": {...même forme que la liste...},
  "weekly": [{"week":"...","need_p50":0,"need_p90":0,"projected_stock":0,"incoming":0}],
  "suppliers": [{"supplier_id":"...","name":"...","nominal_lead_weeks":3,
                 "price":[{"week":"...","p10":0,"p50":0,"p90":0,"actual":null}],
                 "delay_days":[...même forme...], "fill_rate":[...même forme...]}],
  "proposals": [Proposal] }

GET /api/suppliers
{ "site": {...}, "suppliers": [{"supplier_id":"...","name":"...","material_id":"...","city":"...",
   "lat":0,"lon":0,"nominal_lead_weeks":0,"price_trend_pct":0,"delay_days_p50":0,"fill_rate_p50":0,
   "risk":"low|medium|high"}] }

GET /api/proposals?status=pending|approved|rejected|modified|all
[Proposal]
Proposal = {"proposal_id":"...","material_id":"...","material_name":"...","unit":"kg",
  "supplier_id":"...","supplier_name":"...","order_week":"...","delivery_week":"...","qty":0,
  "expected_unit_price":0,"expected_cost":0,
  "reason_code":"replenish|forward_buy|supplier_switch|safety_stock","explanation":"...",
  "status":"pending|approved|rejected|modified","qty_override":null,"langfuse_url":"https://..."}

POST /api/proposals/{id}/approve  body {"decided_by":"...","comment":""}            -> Proposal
POST /api/proposals/{id}/modify   body {"decided_by":"...","qty":0,"comment":""}   -> Proposal
POST /api/proposals/{id}/reject   body {"decided_by":"...","comment":""}            -> Proposal
POST /api/proposals/{id}/execute                                                     -> {"po_id":"...","status":"outbox"}

GET /api/backtest
{ "targets": [{"target":"demand","decision_week":"2025-09-01",
   "methods":[{"method":"seasonal_naive","wape":0,"bias":0,"coverage":0,"wql":0,"mase":0,"vars":[]}],
   "series":[{"week":"...","actual":0,"seasonal_naive":0,"timestral_history_only":0,
              "timestral_vibe":0,"timestral_enriched":0,"p10":0,"p90":0}] }] }

GET /api/experiments
{ "targets": [{"target":"demand",
   "frozen": {"vars":[],"rationale":"...","frozen_at":"...","langfuse_url":"..."} | null,
   "experiments": [{"run_id":"...","ts":"...","fold":"...","vars":[],"wape":0,"wql":0,"mase":0,"note":"...","langfuse_url":"..."}],
   "variables": [{"name":"...","description":"...","status":"kept|dropped|never_tried|discovered",
                  "delta_wape": 0, "note":"..."}] }] }

POST /api/variables   body {"target":"demand","name":"..."}   -> {"job_id":"..."}   (réintègre + re-tune)
POST /api/discover    body {"query": "..."}                    -> {"job_id":"..."}   (agent H)
GET  /api/jobs/{job_id} -> {"job_id":"...","kind":"...","status":"queued|running|done|failed","log":[...],"result":{}}
```
