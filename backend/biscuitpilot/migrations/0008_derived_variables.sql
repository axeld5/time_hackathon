-- 0008: variables derived by the tuning agent (`bp derive`) from catalogue series and base indices, e.g.
-- `yoy(fred_pcocousdm)` or `ratio(uv_151110_all, fred_ppoilusdm)` (grammar: forecast/derived.py).
-- Only the definition is stored: the values are computed point-in-time at each decision (every input read with
-- its own publication lag), so a derived variable never sees data a forecast could not have had.
-- name = dv_<slug>; inputs = the series the expression reads (catalogue names, base variables, other dv_*,
-- per_flow templates); publication_lag = the largest input lag; per_series = 1 when each import flow gets its
-- own row (per_flow(...) or a per-series base variable); first_period / n_points: the values at the last
-- validation fold (what `bp search-vars` shows). Latest version per name wins (ReplacingMergeTree on created_at).
CREATE TABLE IF NOT EXISTS {DB}.derived_variables (
    name String, expr String, inputs Array(String), publication_lag UInt8, per_series UInt8,
    target LowCardinality(String), description String, first_period Date, n_points UInt32,
    session_id String, agent String, created_at DateTime64(3, 'UTC')
) ENGINE = ReplacingMergeTree(created_at) ORDER BY name;
