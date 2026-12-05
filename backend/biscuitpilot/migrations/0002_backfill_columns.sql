-- 0002: columns added after some databases were created. Idempotent (IF NOT EXISTS): a no-op on a database
-- created from 0001, which already has them.
ALTER TABLE {DB}.materials ADD COLUMN IF NOT EXISTS nace String DEFAULT '';
ALTER TABLE {DB}.frozen_configs ADD COLUMN IF NOT EXISTS metric String DEFAULT '';
ALTER TABLE {DB}.backtests ADD COLUMN IF NOT EXISTS langfuse_trace_id String DEFAULT '';
ALTER TABLE {DB}.forecast_experiments ADD COLUMN IF NOT EXISTS history_start Date DEFAULT toDate('2023-01-01');
ALTER TABLE {DB}.frozen_configs ADD COLUMN IF NOT EXISTS history_start Date DEFAULT toDate('2023-01-01');
ALTER TABLE {DB}.backtests ADD COLUMN IF NOT EXISTS history_start Date DEFAULT toDate('2023-01-01');
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS history_start Date DEFAULT toDate('2023-01-01');
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS rationale String DEFAULT '';
