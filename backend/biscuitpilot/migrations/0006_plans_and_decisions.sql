-- 0006: published plans and their persisted results (written by `bp propose`), and the full history of
-- human decisions (docs/API_CONTRACT.md: plans/{plan_id}/requirements|inventory-projections|risks and
-- proposals/{proposal_id}/decisions).

-- one row per published plan; plan_id = the `bp propose` run id (procurement_proposals.run_id)
CREATE TABLE IF NOT EXISTS {DB}.plans (
    plan_id String, company_id String, site_id String, product_id String,
    decision_period Date, horizon_months UInt16, forecast_run_ids Array(String), inventory_as_of Date,
    proposal_count UInt32, expected_cost_eur Float64, created_at DateTime64(3, 'UTC')
) ENGINE = ReplacingMergeTree(created_at) ORDER BY plan_id;

-- gross requirement of `product_id` (input) caused by `output_product_id` per period, P50/P90, in the
-- input's unit: one row per BOM link reached by the planned demand (finished good and intermediates)
CREATE TABLE IF NOT EXISTS {DB}.plan_requirements (
    plan_id String, output_product_id LowCardinality(String), product_id LowCardinality(String),
    period Date, qty_p50 Float64, qty_p90 Float64, unit LowCardinality(String)
) ENGINE = MergeTree ORDER BY (plan_id, output_product_id, product_id, period);

-- projected stock per purchased material and period: incoming = open orders + executed POs,
-- planned = receipts the plan schedules (proposed now or later), projected floored at 0, shortfall = unmet
CREATE TABLE IF NOT EXISTS {DB}.plan_inventory_projections (
    plan_id String, product_id LowCardinality(String), period Date,
    need_p50 Float64, need_p90 Float64, incoming_qty Float64, planned_qty Float64, safety_stock Float64,
    projected_qty Float64, shortfall_qty Float64, cover_months Nullable(Float64), unit LowCardinality(String)
) ENGINE = MergeTree ORDER BY (plan_id, product_id, period);

-- kind: shortage | unmet_need | no_reliable_supplier | supplier_availability | price_increase |
--       late_delivery | event; level: low | medium | high; supplier_id '' when material-wide
CREATE TABLE IF NOT EXISTS {DB}.plan_risks (
    plan_id String, risk_id String, product_id LowCardinality(String), supplier_id String,
    kind LowCardinality(String), level LowCardinality(String), period Nullable(Date), message String
) ENGINE = MergeTree ORDER BY (plan_id, product_id, risk_id);

-- every human decision (the `approvals` table keeps only the latest per proposal after merges)
CREATE TABLE IF NOT EXISTS {DB}.decisions (
    decision_id String, proposal_id String, status LowCardinality(String),
    qty_override Nullable(Float64), decided_by String, comment String, decided_at DateTime64(3, 'UTC')
) ENGINE = MergeTree ORDER BY (proposal_id, decided_at, decision_id);

INSERT INTO {DB}.decisions (decision_id, proposal_id, status, qty_override, decided_by, comment, decided_at)
SELECT concat('D-', replaceAll(toString(generateUUIDv4()), '-', '')), proposal_id, status, qty_override,
       decided_by, comment, decided_at
FROM {DB}.approvals;
