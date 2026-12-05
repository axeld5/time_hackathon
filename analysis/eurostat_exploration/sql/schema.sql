-- STANDALONE EXPLORATION SCHEMA, not the application schema (that one is
-- backend/biscuitpilot/migrations/, dumped to schemas/clickhouse.sql).
-- Tables for the path: history -> forecast -> proposal -> human decision -> sandbox.
-- Apply to a database of your choice:
--   clickhouse-client --database biscuit --multiquery < sql/schema.sql

-- History, one row per series and time step. Load the track's data into this shape.
CREATE TABLE IF NOT EXISTS observations
(
    series_id String,
    ts        DateTime,
    value     Float64
)
ENGINE = MergeTree
ORDER BY (series_id, ts);

-- Every forecast, with when it was made and which model size (ground rule 2).
CREATE TABLE IF NOT EXISTS forecasts
(
    run_id    UUID,
    series_id String,
    made_at   DateTime DEFAULT now(),
    model     LowCardinality(String),
    features  Array(String),          -- outside variables given to the model; empty = history only
    cut_ts    DateTime,               -- last observation the model was given
    step      UInt16,                 -- 1 = first step after the cut
    target_ts DateTime,
    q10       Float64,
    q50       Float64,
    q90       Float64,
    quantiles Array(Tuple(level Float64, value Float64))
)
ENGINE = MergeTree
ORDER BY (series_id, cut_ts, step, run_id);

-- What an agent drafted. Nothing here has happened yet.
CREATE TABLE IF NOT EXISTS proposals
(
    proposal_id UUID DEFAULT generateUUIDv4(),
    run_id      UUID,
    created_at  DateTime64(3) DEFAULT now64(3),
    agent       LowCardinality(String),   -- which agent drafted it
    action      LowCardinality(String),   -- reorder, transfer, ...
    subject     String,                   -- the series or node the action is for
    source      String DEFAULT '',        -- where the quantity comes from, when it moves
    quantity    Float64,
    covers      LowCardinality(String),   -- the point of the range the quantity covers: q50, q90
    q50         Float64,                  -- the forecast behind it, shown next to the action
    q90         Float64,
    reason      String,
    trace_id    String DEFAULT ''         -- Langfuse trace of the run that wrote it
)
ENGINE = MergeTree
ORDER BY (created_at, proposal_id);

-- A person's yes or no. Append-only: changing your mind adds a row.
CREATE TABLE IF NOT EXISTS decisions
(
    proposal_id UUID,
    decided_at  DateTime64(3) DEFAULT now64(3),
    status      Enum8('accepted' = 1, 'rejected' = 2),
    decided_by  String,
    note        String DEFAULT ''
)
ENGINE = MergeTree
ORDER BY (proposal_id, decided_at);

-- The status of a proposal is its latest decision; without one it is 'proposed'.
CREATE OR REPLACE VIEW proposal_status AS
SELECT
    p.*,
    if(d.decision_count = 0, 'proposed', d.latest_status) AS status,
    d.decision_count,
    d.latest_by AS decided_by,
    d.latest_at AS decided_at
FROM proposals AS p
LEFT JOIN
(
    SELECT
        proposal_id,
        count() AS decision_count,
        toString(argMax(status, decided_at)) AS latest_status,
        argMax(decided_by, decided_at) AS latest_by,
        max(decided_at) AS latest_at
    FROM decisions
    GROUP BY proposal_id
) AS d USING (proposal_id);

-- The sandbox: the only place an action lands, and only from accepted proposals (sql/apply.sql).
CREATE TABLE IF NOT EXISTS sandbox_actions
(
    proposal_id UUID,
    applied_at  DateTime64(3) DEFAULT now64(3),
    action      LowCardinality(String),
    subject     String,
    source      String,
    quantity    Float64
)
ENGINE = MergeTree
ORDER BY (applied_at, proposal_id);

-- One row per scored run (sql/backtest.sql).
CREATE TABLE IF NOT EXISTS backtests
(
    run_id           UUID,
    scored_at        DateTime DEFAULT now(),
    model            LowCardinality(String),
    features         Array(String),
    cut_ts           DateTime,
    horizon          UInt16,
    series           UInt32,
    points           UInt64,
    metric           LowCardinality(String),
    forecast_score   Float64,
    baseline         LowCardinality(String),
    baseline_score   Float64,
    coverage_q10_q90 Float64               -- share of actuals inside the q10 to q90 range
)
ENGINE = MergeTree
ORDER BY (scored_at, run_id);

-- Outside variables known in advance (calendar events, promotions), one row per variable and time step.
-- A step without a row counts as 0. Used by sql/forecast_known.sql.
CREATE TABLE IF NOT EXISTS covariates
(
    name  LowCardinality(String),
    ts    DateTime,
    value Float64
)
ENGINE = MergeTree
ORDER BY (name, ts);
