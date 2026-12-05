-- Score one forecast run against the actuals that arrived after its cut,
-- next to a seasonal naive baseline (the last observed value of the same season position).
--
-- Parameters:
--   run          UUID    the forecast run to score
--   season       UInt32  season length in steps (7 for daily data with a weekly pattern)
--   step_seconds UInt32  spacing of the series (86400 for daily, 0 for monthly)
--
--   clickhouse-client --database biscuit --param_run=<run> --param_season=12 --param_step_seconds=0 < sql/backtest.sql

INSERT INTO backtests (run_id, model, features, cut_ts, horizon, series, points, metric, forecast_score, baseline, baseline_score, coverage_q10_q90)
SELECT
    {run:UUID},
    any(f.model),
    any(f.features),
    any(f.cut_ts),
    max(f.step),
    uniqExact(f.series_id),
    count(),
    'mae',
    avg(abs(f.q50 - a.value)),
    concat('seasonal_naive_', toString({season:UInt32})),
    avg(abs(n.value - a.value)),
    avg(a.value >= f.q10 AND a.value <= f.q90)
FROM forecasts AS f
INNER JOIN observations AS a
    ON a.series_id = f.series_id AND a.ts = f.target_ts
INNER JOIN observations AS n
    ON n.series_id = f.series_id
   AND n.ts = if({step_seconds:UInt32} = 0,
                 addMonths(f.target_ts, -toInt32((intDiv(f.step - 1, {season:UInt32}) + 1) * {season:UInt32})),
                 f.target_ts - (intDiv(f.step - 1, {season:UInt32}) + 1) * {season:UInt32} * {step_seconds:UInt32})
WHERE f.run_id = {run:UUID}
HAVING count() > 0;
