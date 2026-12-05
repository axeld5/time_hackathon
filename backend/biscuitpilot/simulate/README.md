# Synthetic company layer

> **What is synthetic.** The company's sales, stocks, open orders and supplier commercial terms (lead
> times, minimum orders) are **invented**. The use case is *inspired* by the Biscuiterie de Quimper; no
> figure comes from the company. The supply side (import volumes and prices by origin country) and the
> national production indices are **real** public data (Eurostat), loaded by `bp load-eurostat`
> (`biscuitpilot/ingest/eurostat.py`).

```
uv run bp load-eurostat [--refresh] [--offline] [--reset]   # real data first (or `make pull-cloud`)
uv run bp generate                                          # then the company layer
```

`bp generate` (`company.py`) only replaces the tables it owns (`sales`, `material_stock`,
`open_orders`); forecasts, experiments, signals and proposals are kept. It is deterministic
(`config.SEED`).

## Demand (the assumption)

The company's monthly production need, in tonnes of finished biscuit:

    qty_t(m) = scale x I(m) x exp(e(m)),    e(m) = 0.3 e(m-1) + N(0, 3 %)

- `I` is the **real** Eurostat production index of French rusks and biscuits (`FR/C1072`, 2021 = 100,
  unadjusted): the company inherits the industry's seasonality (August and December dips), working-day
  effects and trend.
- `scale` sets the index's best month of the last five years to `config.COMPANY_PEAK_MONTH_T`
  (1,000 t, the size agreed by the team): about 10,000 t of biscuit a year.
- `e` is company-specific noise (AR(1), 3 %).
- One sales channel (`all_channels`); a synthetic list price (EUR 9/kg in 2023, +3 %/year) gives revenue.

## Stock and open orders

- `material_stock`: one snapshot at `config.HISTORY_END`, 0.8 to 2.2 months of average need per material.
- `open_orders`: about half of the materials have one order on its way (0.5 to 1 month of need) from one
  of their suppliers, due in `LIVE_DECISION` or the month after.

## Supplier terms (set by the loader, synthetic)

- Lead time from the distance between the site and the country centroid: road `3 + km/400` days within
  3,500 km, sea freight `18 + km/500` days beyond. The planner rounds it to whole months.
- Minimum order = the material's default (`master/materials.csv`), doubled beyond 21 days of lead time.
- There is no public data on delivery delays: delays are not simulated nor forecast.

## Retired

The weekly hidden-mechanism simulator (`_truth.py`, `realdata.py`, `generate.py`, the `{db}_truth`
database, synthetic channels, weather and events) is gone: supply shocks now come from the real data
(e.g. the 2025-26 collapse of Turkish hazelnut shipments to France is in the Comext flows).
