-- 0001: initial BiscuitPilot schema (every table as of the eurostat-model branch).
-- {DB} is replaced by the target database. Statements are separated by `;` + newline; full-line `--`
-- comments are dropped. Conventions:
-- - `period` columns are Date: the first day of the period (config.PERIOD_FREQ, monthly).
-- - Timestamps are DateTime64(3, 'UTC').
-- - Mutable tables use ReplacingMergeTree(version); read them with FINAL.
-- - history_start = config.HISTORY_START (first context period) of the run that wrote the row; the
--   default 2023-01-01 marks rows written before the column existed.
-- NEVER edit an applied migration (its checksum is recorded): add a new numbered file instead.
CREATE TABLE IF NOT EXISTS {DB}.sites (
    site_id String, name String, city String, lat Float64, lon Float64,
    region String DEFAULT '', country String DEFAULT 'France'
) ENGINE = ReplacingMergeTree ORDER BY site_id;

CREATE TABLE IF NOT EXISTS {DB}.channels (
    channel_id String, name String
) ENGINE = ReplacingMergeTree ORDER BY channel_id;

-- purchased materials (master data: biscuitpilot/master/materials.csv)
CREATE TABLE IF NOT EXISTS {DB}.materials (
    material_id String, name String, unit String, hs6 String, hs6_label String,
    shelf_life_months UInt16, holding_cost_pct_month Float64, min_order Float64, ref_price_eur_kg Float64,
    nace String DEFAULT ''
) ENGINE = ReplacingMergeTree ORDER BY material_id;

-- every item: finished goods, semi-finished goods and purchased materials (see biscuitpilot/master)
CREATE TABLE IF NOT EXISTS {DB}.items (
    item_code String, name String, unit String, item_type LowCardinality(String)
) ENGINE = ReplacingMergeTree ORDER BY item_code;

-- bill of materials as a tree (DAG): ratio = input quantity per 1 unit of output (mass fraction)
CREATE TABLE IF NOT EXISTS {DB}.bom (
    output_code String, input_code String, ratio Float64, comment String DEFAULT ''
) ENGINE = ReplacingMergeTree ORDER BY (output_code, input_code);

-- supplier = origin country of a material's import flow (supplier_id '<material_id>__<ISO2>');
-- lead time and minimum order are synthetic
CREATE TABLE IF NOT EXISTS {DB}.suppliers (
    supplier_id String, name String, material_id String, country String, city String,
    lat Float64, lon Float64, nominal_lead_days UInt16, min_order Float64, source String DEFAULT 'comext'
) ENGINE = ReplacingMergeTree ORDER BY supplier_id;

-- demand history of the company (SYNTHETIC, anchored on the real FR/C1072 index), tonnes per period
CREATE TABLE IF NOT EXISTS {DB}.sales (
    period Date, site_id LowCardinality(String), channel_id LowCardinality(String),
    product_id LowCardinality(String), qty_t Float64, list_price_eur_kg Float64, revenue_eur Float64
) ENGINE = MergeTree ORDER BY (site_id, channel_id, product_id, period);

-- calendar covariates per period, long format
CREATE TABLE IF NOT EXISTS {DB}.period_features (
    period Date, feature LowCardinality(String), value Float64
) ENGINE = ReplacingMergeTree ORDER BY (feature, period);

-- real monthly indices: Eurostat production indices ('FR/C1072', ...) and FRED prices ('FRED/PCOCOUSDM')
CREATE TABLE IF NOT EXISTS {DB}.real_indices (
    period Date, index_id LowCardinality(String), value Float64, source String
) ENGINE = ReplacingMergeTree ORDER BY (index_id, period);

-- REAL French imports per supplier (= origin country) and period (Comext): tonnes, euros and
-- unit value EUR/kg (NaN when the flow is too small for a meaningful price). Targets 'volume', 'price'.
CREATE TABLE IF NOT EXISTS {DB}.supply_flows (
    period Date, supplier_id LowCardinality(String), material_id LowCardinality(String),
    hs6 String, partner String, qty_t Float64, value_eur Float64, unit_price Float64
) ENGINE = MergeTree ORDER BY (supplier_id, period);

-- company stock (SYNTHETIC snapshot)
CREATE TABLE IF NOT EXISTS {DB}.material_stock (
    period Date, site_id LowCardinality(String), material_id LowCardinality(String), qty Float64
) ENGINE = MergeTree ORDER BY (site_id, material_id, period);

-- current snapshot of orders placed but not yet received (SYNTHETIC, as of HISTORY_END)
CREATE TABLE IF NOT EXISTS {DB}.open_orders (
    order_id String, supplier_id String, material_id String, qty Float64, expected_period Date
) ENGINE = ReplacingMergeTree ORDER BY order_id;

-- signals discovered by the H computer-use agent (or entered by a human)
CREATE TABLE IF NOT EXISTS {DB}.external_signals (
    signal_id String, name LowCardinality(String), kind LowCardinality(String),
    start_period Date, end_period Date, value Float64,
    scope LowCardinality(String),           -- 'all' | material_id | supplier_id | channel_id
    announced_on Date,                      -- leakage control: usable as known-future only after this
    source_url String, discovered_by String, description String,
    created_at DateTime64(3, 'UTC') DEFAULT now64(3)
) ENGINE = ReplacingMergeTree(created_at) ORDER BY (name, signal_id);

CREATE TABLE IF NOT EXISTS {DB}.forecast_experiments (
    run_id String, ts DateTime64(3, 'UTC'), target LowCardinality(String), fold Date,
    vars Array(String), wape Float64, bias Float64, coverage Float64,
    note String, agent String, langfuse_trace_id String,
    wql Float64 DEFAULT nan, mase Float64 DEFAULT nan,
    history_start Date DEFAULT toDate('2023-01-01')
) ENGINE = MergeTree ORDER BY (target, ts);

-- metric = the tuning criterion the config was chosen on ('wape' | 'wql' | 'mase')
CREATE TABLE IF NOT EXISTS {DB}.frozen_configs (
    target String, vars Array(String), rationale String, run_id String,
    langfuse_trace_id String, frozen_at DateTime64(3, 'UTC'), metric String DEFAULT '',
    history_start Date DEFAULT toDate('2023-01-01')
) ENGINE = ReplacingMergeTree(frozen_at) ORDER BY target;

-- one row per `bp tune` run (the Vibe trace), read by the variables report
CREATE TABLE IF NOT EXISTS {DB}.tuning_runs (
    session_id String, target LowCardinality(String), trace_id String, metric String, min_gain Float64,
    agent_model String, tuning_model String, frozen_vars Array(String), experiments UInt32,
    returncode Int32, started_at DateTime64(3, 'UTC'), finished_at DateTime64(3, 'UTC'),
    history_start Date DEFAULT toDate('2023-01-01'),
    rationale String DEFAULT ''
) ENGINE = MergeTree ORDER BY (target, started_at);

-- kind: 'live' | 'backtest', series_id follows config.TARGETS
CREATE TABLE IF NOT EXISTS {DB}.forecasts (
    run_id String, kind LowCardinality(String), target LowCardinality(String),
    series_id LowCardinality(String), decision_period Date, period Date,
    p10 Float64, p50 Float64, p90 Float64, model String, config_vars Array(String),
    method LowCardinality(String), created_at DateTime64(3, 'UTC')
) ENGINE = MergeTree ORDER BY (kind, target, series_id, decision_period, period, run_id);

-- method: 'seasonal_naive' | 'timestral_history_only' | 'timestral_vibe' | 'timestral_enriched'
CREATE TABLE IF NOT EXISTS {DB}.backtests (
    run_id String, target LowCardinality(String), method LowCardinality(String),
    decision_period Date, wape Float64, bias Float64, coverage Float64, vars Array(String),
    created_at DateTime64(3, 'UTC'), wql Float64 DEFAULT nan, mase Float64 DEFAULT nan,
    langfuse_trace_id String DEFAULT '',
    history_start Date DEFAULT toDate('2023-01-01')
) ENGINE = MergeTree ORDER BY (target, method, created_at);

CREATE TABLE IF NOT EXISTS {DB}.procurement_proposals (
    proposal_id String, run_id String, material_id LowCardinality(String),
    supplier_id LowCardinality(String), order_period Date, delivery_period Date, qty Float64,
    expected_unit_price Float64, expected_cost Float64,
    reason_code LowCardinality(String),     -- 'replenish' | 'forward_buy' | 'supplier_switch' | 'safety_stock'
    explanation String, langfuse_trace_id String, created_at DateTime64(3, 'UTC')
) ENGINE = ReplacingMergeTree(created_at) ORDER BY proposal_id;

-- human decisions, latest row per proposal wins
CREATE TABLE IF NOT EXISTS {DB}.approvals (
    proposal_id String, status LowCardinality(String),   -- 'approved' | 'rejected' | 'modified'
    qty_override Nullable(Float64), decided_by String, comment String,
    decided_at DateTime64(3, 'UTC')
) ENGINE = ReplacingMergeTree(decided_at) ORDER BY proposal_id;

-- outbox: the ONLY place a purchase order is written, by approvals.execute(), nothing is sent
CREATE TABLE IF NOT EXISTS {DB}.purchase_orders (
    po_id String, proposal_id String, supplier_id String, material_id String, qty Float64,
    order_period Date, status LowCardinality(String), created_at DateTime64(3, 'UTC')
) ENGINE = ReplacingMergeTree(created_at) ORDER BY po_id;
