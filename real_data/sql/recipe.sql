-- From a production forecast to ingredient need and a sourcing proposal.
-- Apply after schema.sql:
--   clickhouse-client --database biscuit --multiquery < sql/recipe.sql

-- The recipe, per tonne of finished product (export/recipe_kg_per_tonne.csv).
-- published = 1: figure from a maker's label; 0: our assumption. hs6 links to the import flows.
CREATE TABLE IF NOT EXISTS bom
(
    component     LowCardinality(String),
    ingredient    String,
    kg_per_tonne  Float64,
    hs6           String,
    published     UInt8
)
ENGINE = MergeTree
ORDER BY (component, ingredient);

-- Ingredient need per month of one production forecast run (sql/plan_recipe.sql).
CREATE TABLE IF NOT EXISTS ingredient_need
(
    run_id       UUID,
    month        Date,
    ingredient   String,
    hs6          String,
    kg_per_tonne Float64,
    biscuit_q10  Float64,   -- tonnes of finished product
    biscuit_q50  Float64,
    biscuit_q90  Float64,
    need_q10     Float64,   -- tonnes of the ingredient
    need_q50     Float64,
    need_q90     Float64
)
ENGINE = MergeTree
ORDER BY (run_id, month, ingredient);

-- How each import flow did against a forecast made before the window: who delivered less than expected.
-- share is the country's part of the ingredient's imports in that window, among the flows forecast.
CREATE OR REPLACE VIEW supply_watch AS
SELECT
    f.run_id                                   AS run_id,
    splitByChar('/', f.series_id)[2]           AS hs6,
    splitByChar('/', f.series_id)[3]           AS country,
    count()                                    AS months,
    sum(a.value)                               AS actual_t,
    sum(f.q50)                                 AS forecast_t,
    sum(a.value) / sum(f.q50)                  AS ratio,
    countIf(a.value < f.q10)                   AS months_below_range,
    countIf(a.value > f.q90)                   AS months_above_range,
    sum(a.value) / sum(sum(a.value)) OVER (PARTITION BY f.run_id, splitByChar('/', f.series_id)[2]) AS share
FROM forecasts AS f
INNER JOIN observations AS a ON a.series_id = f.series_id AND a.ts = f.target_ts
WHERE f.series_id LIKE 'import/%'
GROUP BY run_id, hs6, country;
