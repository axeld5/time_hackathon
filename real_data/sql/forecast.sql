-- Forecast every series from its history up to a cut, inside SQL, and store the result.
-- aiForecast calls the Timestral server of the local stack (https://github.com/ClickHouse/clickhouse-timeseries-ai),
-- one request per series. Observations after the cut are never read.
-- max_threads = 1 keeps the requests one at a time: the model server answers 429 to a second
-- request while it is busy, and that fails the whole query.
-- step_seconds = 0 means monthly steps (series stamped on the first day of each month).
--
-- Parameters:
--   run          UUID      id of this forecast run
--   cut          DateTime  last observation the model may see
--   horizon      UInt32    steps to forecast
--   context      UInt32    how many of the latest observations to pass
--   step_seconds UInt32    spacing of the series (86400 for daily)
--   model        String    the stack's TIMESERIES_MODEL, for example timestral-209m
--
--   clickhouse-client --database biscuit --param_run=$(uuidgen) --param_cut='2025-10-01 00:00:00' \
--     --param_horizon=12 --param_context=512 --param_step_seconds=0 --param_model=timestral-209m \
--     < sql/forecast.sql

INSERT INTO forecasts (run_id, series_id, model, cut_ts, step, target_ts, q10, q50, q90, quantiles)
SELECT
    {run:UUID},
    series_id,
    {model:String},
    {cut:DateTime},
    step,
    if({step_seconds:UInt32} = 0, addMonths({cut:DateTime}, step), {cut:DateTime} + step * {step_seconds:UInt32}),
    f.lower_bound,
    f.expected,
    f.upper_bound,
    f.quantiles
FROM
(
    SELECT
        series_id,
        aiForecast(
            arrayReverse(arrayMap(x -> x.2, arraySlice(arrayReverseSort(x -> x.1, groupArray((ts, value))), 1, {context:UInt32}))),
            {horizon:UInt32}
        ) AS fc
    FROM observations
    WHERE ts <= {cut:DateTime}
    GROUP BY series_id
    HAVING max(ts) = {cut:DateTime}   -- a series that stops before the cut is skipped, not forecast from stale data
)
ARRAY JOIN fc AS f, arrayEnumerate(fc) AS step
SETTINGS max_threads = 1;
