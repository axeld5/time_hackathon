-- Turn the forecast of a production index into tonnes of each ingredient per month.
-- The factory size is INVENTED: its best month of the last `peak_window` months before the cut
-- is set to `peak_tonnes` of finished product, and every other month scales with the index.
--
-- Parameters:
--   run          UUID     forecast run of the production series
--   series       String   the production series, for example FR/C1072
--   peak_tonnes  Float64  tonnes of finished product in the best month
--   peak_window  UInt32   months before the cut in which the best month is looked for
--
--   clickhouse-client --database biscuit --param_run=<run> --param_series=FR/C1072 \
--     --param_peak_tonnes=1000 --param_peak_window=60 < sql/plan_recipe.sql

INSERT INTO ingredient_need
WITH
    (SELECT any(cut_ts) FROM forecasts WHERE run_id = {run:UUID}) AS cut,
    (
        SELECT max(value)
        FROM observations
        WHERE series_id = {series:String} AND ts <= cut AND ts > cut - INTERVAL {peak_window:UInt32} MONTH
    ) AS peak
SELECT
    {run:UUID},
    toDate(f.target_ts),
    b.ingredient,
    b.hs6,
    b.kg,
    f.q10 / peak * {peak_tonnes:Float64} AS biscuit_q10,
    f.q50 / peak * {peak_tonnes:Float64} AS biscuit_q50,
    f.q90 / peak * {peak_tonnes:Float64} AS biscuit_q90,
    biscuit_q10 * b.kg / 1000,
    biscuit_q50 * b.kg / 1000,
    biscuit_q90 * b.kg / 1000
FROM forecasts AS f
CROSS JOIN
(
    SELECT hs6, arrayStringConcat(arraySort(groupUniqArray(ingredient)), ' + ') AS ingredient, sum(kg_per_tonne) AS kg
    FROM bom
    GROUP BY hs6
) AS b
WHERE f.run_id = {run:UUID} AND f.series_id = {series:String};
