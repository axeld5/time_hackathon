-- forecast.sql plus outside variables that are known in advance (calendar events, promotions).
-- Each named variable is read from `covariates` over the history window and the forecast window
-- and given to Timestral as a known-future covariate. Assumes series without gaps.
-- Run it next to forecast.sql with the same cut to compare "with" and "without" in `backtests`.
-- max_threads = 1 keeps the model requests one at a time (see forecast.sql).
--
-- Parameters: those of forecast.sql, plus
--   features  Array(String)  names in `covariates`, for example ['weekdays']
--
--   clickhouse-client --database biscuit --param_run=$(uuidgen) --param_cut='2025-10-01 00:00:00' \
--     --param_horizon=12 --param_context=512 --param_step_seconds=0 --param_model=timestral-209m \
--     --param_features="['weekdays']" < sql/forecast_known.sql

INSERT INTO forecasts (run_id, series_id, model, features, cut_ts, step, target_ts, q10, q50, q90, quantiles)
WITH
    (
        SELECT groupArray(arr)
        FROM
        (
            SELECT arrayMap(
                       k -> m[if({step_seconds:UInt32} = 0, addMonths({cut:DateTime}, k), {cut:DateTime} + k * {step_seconds:UInt32})],
                       range(1 - toInt32({context:UInt32}), toInt32({horizon:UInt32}) + 1)
                   ) AS arr
            FROM
            (
                SELECT name, mapFromArrays(groupArray(ts), groupArray(value)) AS m
                FROM covariates
                WHERE has({features:Array(String)}, name)
                GROUP BY name
                ORDER BY name
            )
        )
    ) AS known
SELECT
    {run:UUID},
    series_id,
    {model:String},
    arraySort({features:Array(String)}),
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
        aiForecastMultivariate(
            [history],
            {horizon:UInt32},
            CAST([], 'Array(Array(Float64))'),
            arrayMap(a -> arraySlice(a, {context:UInt32} - length(history) + 1), known)
        )[1] AS fc
    FROM
    (
        SELECT
            series_id,
            arrayReverse(arrayMap(x -> x.2, arraySlice(arrayReverseSort(x -> x.1, groupArray((ts, value))), 1, {context:UInt32}))) AS history
        FROM observations
        WHERE ts <= {cut:DateTime}
        GROUP BY series_id
        HAVING max(ts) = {cut:DateTime}
    )
)
ARRAY JOIN fc AS f, arrayEnumerate(fc) AS step
SETTINGS max_threads = 1;
