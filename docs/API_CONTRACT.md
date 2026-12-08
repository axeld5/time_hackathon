# BiscuitPilot REST endpoints

Endpoint contract. Implemented in [`api/resources.py`](../backend/biscuitpilot/api/resources.py) under `/api/companies/{company_id}`. `bp propose` publishes a plan (`plan_id` = its run id) with its requirements, inventory projections and risks ([`prescribe/publish.py`](../backend/biscuitpilot/prescribe/publish.py), migration 0006); every human decision is kept in the `decisions` table. The legacy dashboard routes in [FastAPI handlers](../backend/biscuitpilot/api/main.py) stay until the frontend has moved. Pydantic models and enums in the backend code are the sole source of truth for payload schemas and allowed values. Companies live in the `companies` table (migration 0005, seed `master/companies.csv`); sites and suppliers carry a `company_id`. Plans carry a `company_id` too. The catalogue, forecasts, evaluations and proposals have no company column yet and belong to the company the database was seeded for. Further data-model changes need human approval before implementation.

## Companies and sites

| Method | Path | Purpose and parameters | Success |
| --- | --- | --- | --- |
| GET | `/api/companies` | List companies accessible to the caller. Supports `limit` and `cursor`. The frontend selects a company from this collection. | 200 company collection |
| GET | `/api/companies/{company_id}` | Get the selected company's identity and profile. Every scoped resource below belongs to this company. | 200 company |
| GET | `/api/companies/{company_id}/sites` | List the company's operating sites. Supports `limit` and `cursor`. | 200 site collection |
| GET | `/api/companies/{company_id}/sites/{site_id}` | Get one site's identity, location and operational context. | 200 site |

Resolve company and site identity from persisted records. Seed data supplies the demo factory and its sites.

## Products and recipes

Products cover finished goods, intermediates and purchased materials. The product kind and units are defined by the backend models and enums.

| Method | Path | Purpose and parameters | Success |
| --- | --- | --- | --- |
| GET | `/api/companies/{company_id}/products` | List the company's product catalog. Optional `kind` and `q` filters select product kind and search names or identifiers. Supports `limit` and `cursor`. | 200 product collection |
| GET | `/api/companies/{company_id}/products/{product_id}` | Get one catalog product, including its identity, kind and base unit. | 200 product |
| GET | `/api/companies/{company_id}/products/{product_id}/recipe` | Get the stored recipe for this output product, including its output quantity and unit, direct input products, input quantities and units. Each intermediate input links to its own product and recipe. | 200 recipe |

The recipe is a subresource of its output product. A purchased material has no manufacturing recipe and returns 404 on the recipe route. A known manufactured product with no stored recipe also returns 404. Fetching a product still succeeds in either case.

Recipe reads expose the stored composition. Finished-product demand expansion and procurement requirements are computed by the planning workflow and retrieved through the plan endpoints below. The existing BOM representation and calculation are in `prescribe/bom.py`. [Implementation reference](../backend/biscuitpilot/prescribe/bom.py)

## Suppliers and inventory

| Method | Path | Purpose and parameters | Success |
| --- | --- | --- | --- |
| GET | `/api/companies/{company_id}/suppliers` | List suppliers associated with the company. Optional `product_id` filters suppliers for a purchased product. Supports `limit` and `cursor`. | 200 supplier collection |
| GET | `/api/companies/{company_id}/suppliers/{supplier_id}` | Get supplier identity, location and commercial information available in the stored dataset. | 200 supplier |
| GET | `/api/companies/{company_id}/sites/{site_id}/inventory` | Read a stored site inventory snapshot. Optional `as_of` selects the latest snapshot at or before that date, otherwise use the latest snapshot. Optional `product_id` filters the result. Supports `limit` and `cursor`. Return the snapshot time with the inventory. | 200 inventory collection |

Supplier forecast evidence is retrieved through forecast runs. Product needs and projected inventory belong to a selected plan.

## Forecast runs

A forecast predicts a measured quantity for an identified subject. Sales-demand forecasts concern a finished product, with site and sales-channel scope where applicable. Supplier forecasts concern a purchased product, such as an ingredient or packaging, and its supplier relationship. They predict purchase price, delivery delay or delivery fill rate. The current target meanings and series keys are defined in `config.TARGETS`. [Target definitions](../backend/biscuitpilot/config.py)

Required ingredient quantities come from applying the recipe to forecast finished-product demand in the planning workflow. Retrieve those persisted quantities through the plan's requirements endpoint.

A run records one forecasting execution and can contain multiple targets and series, as the existing forecast CLI already does. Identify a series within a run by both its target and series ID. Each series identifies its product and applicable site, channel or supplier, together with the measured quantity and unit. The run records the cutoff and model configuration used for each target. Its ID provides reproducibility and links a plan to the predictions it used.

| Method | Path | Purpose and parameters | Success |
| --- | --- | --- | --- |
| GET | `/api/companies/{company_id}/forecast-runs` | List persisted forecast runs. Optional `target`, `product_id`, `site_id` and `supplier_id` filters select runs containing matching series. Supports `limit` and `cursor`; newest runs first. | 200 forecast-run collection |
| GET | `/api/companies/{company_id}/forecast-runs/{run_id}` | Get one run's model, training cutoff, forecast horizon, source context, available trace reference and series identities, including each series' product and applicable site, channel or supplier. | 200 forecast run |
| GET | `/api/companies/{company_id}/forecast-runs/{run_id}/points` | Read stored forecast points for the required `target` and `series_id`, whose combination must belong to this run. The series identifies the product, measured quantity and applicable channel or supplier. Optional `from` and `to` bound the periods. Supports `limit` and `cursor`. Quantiles, units and period granularity come from the backend model. | 200 forecast-point collection |

Read an exact run so charts and their supporting plan use the same forecast. Forecast generation runs in a separate backend workflow. Missing forecast data is returned as missing data.

## Plans and procurement risk

A plan identifies a published, precomputed analysis and its supporting forecast runs, recipe inputs and inventory snapshot. The frontend keeps the same `plan_id` across requirements, inventory projections, risks and proposals.

| Method | Path | Purpose and parameters | Success |
| --- | --- | --- | --- |
| GET | `/api/companies/{company_id}/plans` | List published plans. Optional `site_id` and `product_id` filters. Supports `limit` and `cursor`; newest plans first. | 200 plan collection |
| GET | `/api/companies/{company_id}/plans/{plan_id}` | Get one plan's scope, decision period, horizon, summary and references to its supporting inputs. | 200 plan |
| GET | `/api/companies/{company_id}/plans/{plan_id}/requirements` | Read persisted material requirements by product and period, including the contribution from finished goods and intermediates. Optional `product_id` selects the output product whose requirements are requested. Supports `limit` and `cursor`. | 200 requirement collection |
| GET | `/api/companies/{company_id}/plans/{plan_id}/inventory-projections` | Read persisted inventory projections, incoming quantities and coverage for the plan. Optional `product_id` selects the stocked product. Supports `limit` and `cursor`. | 200 inventory-projection collection |
| GET | `/api/companies/{company_id}/plans/{plan_id}/risks` | Read persisted procurement risks and their explanations. Optional `product_id`, `supplier_id` and `level` filters. Supports `limit` and `cursor`. | 200 risk collection |

The backend computes and persists these results before publishing the plan. GET handlers read, filter, join and format stored results. The frontend renders the supplied values.

## Proposals, decisions and purchase orders

| Method | Path | Purpose and parameters | Success |
| --- | --- | --- | --- |
| GET | `/api/companies/{company_id}/proposals` | List proposals for the required `plan_id`. Optional `product_id`, `supplier_id` and `status` filters. Supports `limit` and `cursor`. Includes each proposal's current human decision and persisted order reference. | 200 proposal collection |
| GET | `/api/companies/{company_id}/proposals/{proposal_id}` | Get one proposal, its plan and forecast references, sourcing explanation, current decision and order reference. | 200 proposal |
| GET | `/api/companies/{company_id}/proposals/{proposal_id}/decisions` | List the proposal's human decision history in chronological order. Supports `limit` and `cursor`. | 200 decision collection |
| POST | `/api/companies/{company_id}/proposals/{proposal_id}/decisions` | Create a human decision using the backend decision model. The model defines approval, rejection and quantity modification. Record the decision and expose the resulting state through the proposal resource. | 201 decision, with its resource URL in `Location` |
| GET | `/api/companies/{company_id}/proposals/{proposal_id}/decisions/{decision_id}` | Get one recorded decision for this proposal. | 200 decision |
| GET | `/api/companies/{company_id}/purchase-orders` | List sandbox purchase orders. Optional `proposal_id`, `supplier_id` and `product_id` filters. Supports `limit` and `cursor`. | 200 purchase-order collection |
| POST | `/api/companies/{company_id}/purchase-orders` | Create a sandbox order from an approved or modified proposal using the backend order-creation model. Use the approved quantity. A retry for an already ordered proposal returns the existing order. | 201 order with `Location`; 200 for an existing order |
| GET | `/api/companies/{company_id}/purchase-orders/{purchase_order_id}` | Get the persisted sandbox order and its source proposal. | 200 purchase order |

A decision on an executed proposal returns 409. Order creation for a proposal awaiting approval or rejected returns 409. The backend enforces one order per proposal, including concurrent requests. Execution state comes from the persisted order reference. Orders stay in the sandbox outbox.

## Evaluations and experiments

| Method | Path | Purpose and parameters | Success |
| --- | --- | --- | --- |
| GET | `/api/companies/{company_id}/backtests` | List stored forecast evaluations. Optional `run_id` and `target` filters. Supports `limit` and `cursor`. | 200 backtest collection |
| GET | `/api/companies/{company_id}/backtests/{backtest_id}` | Get one evaluation's test period, methods, scores, baseline comparison and source context. | 200 backtest |
| GET | `/api/companies/{company_id}/backtests/{backtest_id}/points` | Read stored predictions and matched actuals for the required `series_id`. Optional `from` and `to` bound the periods. Supports `limit` and `cursor`. | 200 evaluation-point collection |
| GET | `/api/companies/{company_id}/experiments` | List stored forecast experiments. Optional `target` filter. Supports `limit` and `cursor`. | 200 experiment collection |
| GET | `/api/companies/{company_id}/experiments/{experiment_id}` | Get one experiment's configuration, evaluation results and available trace reference. | 200 experiment |
| GET | `/api/companies/{company_id}/tuning-runs` | List the Vibe tuning runs (`bp tune`): frozen variables, validation score and history-only baseline on the run's metric, holdout score of the frozen set (scored after the freeze, never shown to the tuning agent) with its history-only and seasonal-naive baselines, turns, duration, cost, exit reason, margin-rule flags and trace reference. Optional `target` filter; `ranked=true` orders runs per target and metric by holdout score instead of newest first. Supports `limit` and `cursor`. | 200 tuning-run collection |

These endpoints retrieve completed results. Forecasting, tuning and discovery execute through separate backend workflows.

## Dashboard routes

The legacy dashboard routes (`/api/overview`, `/api/demand`, `/api/materials`, `/api/materials/{material_id}`, `/api/suppliers`, `/api/proposals`, `/api/backtest`, `/api/experiments`) stay until the frontend has moved to the company-scoped routes. Their models are in [`api/schemas.py`](../backend/biscuitpilot/api/schemas.py).

| Method | Path | Purpose and parameters | Success |
| --- | --- | --- | --- |
| GET | `/api/live-signals` | List the external events applied to the live plan, one item per material and event, most recently announced first. Each item is a material event (signal, effect, months, factor, `status` = `applied`) with its `material_id` and `material_name`. Replaces reading `/api/materials/{material_id}` for every at-risk material. | 200 list, empty when no event applies |

The overview, demand, materials, suppliers, proposals and live-signals routes read one shared snapshot of the live plan. The API rebuilds it after any write it serves, and within seconds of a write made elsewhere (another API process, or a `bp` command on the same database).

## Service status and HTTP behavior

| Method | Path | Purpose and parameters | Success |
| --- | --- | --- | --- |
| GET | `/api/health` | Check API readiness and database availability. Takes no parameters. | 200 ready; 503 unavailable |

- Company scope applies to every nested identifier, filter and write. Return 404 for an unknown resource or one outside the selected company. Access to the company is checked server-side.
- Collection reads return 200 when empty. Resource reads return 404 when absent. Collection pagination uses a stable order and a cursor tied to its filters. Default `limit` is 50; maximum is 200.
- `from` is inclusive and `to` is exclusive. Period granularity and units follow the backend models and stored series.
- Return 422 for invalid request values, 409 for conflicting state and 503 for temporary service unavailability.
- POST creates the resource named by the collection URL. The created resource is retrievable at the URL returned in `Location`.
- Read-your-writes: the response of a POST, and any read after it, show the write, whichever database replica answers.
