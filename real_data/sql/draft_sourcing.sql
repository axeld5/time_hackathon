-- Draft a sourcing proposal for every ingredient whose main supply country delivered below its
-- forecast range. A plain rule that stands in for the Drafter agent: same table, same columns.
-- Nothing is ordered; proposals wait for a person (decisions, then sql/apply.sql).
--
-- A country counts as weak when it holds at least `min_share` of the ingredient's regular import
-- flows and fell below the q10 of its forecast in at least `min_months` months of the watched window.
-- The quantity is the factory's q90 need for the next `months` months times the weak country's share,
-- which assumes the factory buys like the national mix. The proposed source is the largest other
-- country that delivered at least what was forecast.
--
-- Parameters:
--   need_run    UUID     production forecast run already planned with sql/plan_recipe.sql
--   watch_run   UUID     import forecast run whose window has actuals (see view supply_watch)
--   months      UInt32   how many months ahead to secure
--   min_share   Float64  for example 0.25
--   min_months  UInt32   for example 6
--
--   clickhouse-client --database biscuit --param_need_run=<run> --param_watch_run=<run> \
--     --param_months=3 --param_min_share=0.25 --param_min_months=6 < sql/draft_sourcing.sql

INSERT INTO proposals (run_id, agent, action, subject, source, quantity, covers, q50, q90, reason)
SELECT
    {need_run:UUID},
    'drafter (rule)',
    'secure_volume',
    n.ingredient,
    alt.alt_country,
    ceil(n.need_q90 * w.share),
    'q90',
    round(n.need_q50 * w.share, 1),
    round(n.need_q90 * w.share, 1),
    concat(
        w.country, ' holds ', toString(round(100 * w.share)), '% of the regular import flows of this ingredient into France and fell below its forecast range in ',
        toString(w.months_below_range), ' of ', toString(w.months), ' months (', toString(round(w.actual_t)), ' t arrived, ',
        toString(round(w.forecast_t)), ' t expected). Need for the next ', toString({months:UInt32}), ' months: ',
        toString(round(n.need_q50, 1)), ' t at the median, ', toString(round(n.need_q90, 1)), ' t at the q90. ',
        toString(ceil(n.need_q90 * w.share)), ' t from ', alt.alt_country, ' (', toString(round(100 * alt.alt_ratio)),
        '% of its forecast) covers the exposed share at the q90; ', toString(ceil(n.need_q50 * w.share)), ' t covers it at the median.'
    )
FROM
(
    SELECT hs6, any(ingredient) AS ingredient, sum(need_q50) AS need_q50, sum(need_q90) AS need_q90
    FROM ingredient_need
    WHERE run_id = {need_run:UUID}
      AND month <= addMonths((SELECT min(month) FROM ingredient_need WHERE run_id = {need_run:UUID}), {months:UInt32} - 1)
    GROUP BY hs6
) AS n
INNER JOIN
(
    SELECT * FROM supply_watch
    WHERE run_id = {watch_run:UUID} AND share >= {min_share:Float64} AND months_below_range >= {min_months:UInt32}
) AS w ON w.hs6 = n.hs6
INNER JOIN
(
    SELECT hs6, argMax(country, actual_t) AS alt_country, argMax(ratio, actual_t) AS alt_ratio
    FROM supply_watch
    WHERE run_id = {watch_run:UUID} AND ratio >= 1
    GROUP BY hs6
) AS alt ON alt.hs6 = n.hs6
ORDER BY n.ingredient;
