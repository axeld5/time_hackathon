-- 0007: holdout scores of the tuner's choices (`bp eval`, run automatically after each `bp tune` freeze; the
-- tuning agent never sees them) and the cost / outcome of each `bp tune` run (leaderboard, GET tuning-runs).

-- one row per (eval run, target, method) on the holdout window (config.HOLDOUT_DECISION):
-- method: seasonal_naive | timestral_history_only | timestral_config (the evaluated variable set)
-- source: auto (after a `bp tune` freeze) | manual (`bp eval`) | backfill (`bp eval --backfill`)
-- tuning_session_id: the `bp tune` run whose frozen set is scored ('' for a manual set)
CREATE TABLE IF NOT EXISTS {DB}.holdout_evals (
    eval_id String, target LowCardinality(String), method LowCardinality(String), decision_period Date,
    history_start Date, model String, vars Array(String), wape Float64, wql Float64, mase Float64,
    bias Float64, coverage Float64, source LowCardinality(String), tuning_session_id String,
    langfuse_trace_id String, created_at DateTime64(3, 'UTC')
) ENGINE = MergeTree ORDER BY (target, created_at, eval_id, method);

-- `bp tune` run outcome: wall time, LLM cost (USD, from Vibe's token usage), assistant turns, why Vibe
-- stopped (exit_reason: finished | turn_limit | time_limit | price_limit | error | ...), the validation
-- score of the frozen set and of the history-only baseline on the run's metric, the number of kept variables
-- below the margin rule (-1 = not checked) and whether the row was rebuilt from traces (source: live | backfill)
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS duration_s Float64 DEFAULT nan;
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS cost_usd Float64 DEFAULT nan;
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS turns UInt32 DEFAULT 0;
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS exit_reason LowCardinality(String) DEFAULT '';
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS val_score Float64 DEFAULT nan;
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS val_baseline Float64 DEFAULT nan;
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS margin_flags Int32 DEFAULT -1;
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS source LowCardinality(String) DEFAULT 'live';
