-- 0003: candidate covariate catalogue, variable screening and the H web-agent audit trail
-- (feat/eurostat-model: `bp search-vars` / `bp screen-vars` / `bp fetch-series`), plus tuning_runs.h_calls.

-- candidate covariate series (values in real_indices), loaded by `bp load-eurostat` (biscuitpilot/catalogue.py).
-- name = stable covariate name (prod_<iso2>_<nace>, imp_<hs6>_<iso2>, uv_<hs6>_<iso2>, fred_<id>);
-- materials = material ids it relates to (same HS6 code, or NACE code in the material's chain)
CREATE TABLE IF NOT EXISTS {DB}.catalogue (
    name String, index_id String, dataset LowCardinality(String), country String, code String,
    label String, unit String, first_period Date, last_period Date, n_points UInt32,
    publication_lag UInt8, materials Array(String), description String
) ENGINE = ReplacingMergeTree ORDER BY name;

-- `bp screen-vars`: one row per run x target x scope ('all' or a material id) x catalogue entry.
-- score = mean |rank correlation| of YoY growth over the scope's series at best_lag, data < cutoff only
CREATE TABLE IF NOT EXISTS {DB}.screening (
    run_id String, target LowCardinality(String), scope LowCardinality(String), name String,
    score Float64, mean_r Float64, best_lag UInt8, n_points UInt32, n_series UInt32, rank UInt32,
    top UInt8, cutoff Date, screened_at DateTime64(3, 'UTC'), history_start Date
) ENGINE = MergeTree ORDER BY (target, run_id, scope, rank);

-- every call of an H web-agent tool (bp discover, bp fetch-series), by Langfuse session (a `bp tune` run)
CREATE TABLE IF NOT EXISTS {DB}.agent_calls (
    call_id String, ts DateTime64(3, 'UTC'), session_id String, agent String, tool LowCardinality(String),
    query String, status LowCardinality(String), result String, trace_id String
) ENGINE = MergeTree ORDER BY (session_id, ts);

-- series found and downloaded by `bp fetch-series` (H agent), registered in the catalogue as ext_<slug>
CREATE TABLE IF NOT EXISTS {DB}.fetched_series (
    fetch_id String, ts DateTime64(3, 'UTC'), session_id String, agent String, query String, name String,
    index_id String, dataset_name String, publisher String, source_url String, download_url String,
    licence String, frequency String, unit String, publication_lag UInt8, lag_stated UInt8,
    first_period Date, last_period Date, n_points UInt32, file_path String, sha256 String, trace_id String
) ENGINE = MergeTree ORDER BY ts;

ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS h_calls UInt32 DEFAULT 0;
