# Real data: French biscuit production and where the ingredients come from

The simulator invents the sales, the suppliers and the stocks. This folder holds the opposite: public
Eurostat series, downloaded on 5 December 2026, with Timestral forecasts scored against months the
model never saw. Nothing in the app reads these files yet. They are here so the team can decide what
to do with them.

Two datasets, both monthly:

- **Production index** of food and drink industries (2021 = 100, unadjusted), 144 series in 21 countries,
  January 2005 to October 2026. `FR/C1072` is French biscuit manufacturing.
- **Imports into France by country**, in tonnes, 191 flows, January 2010 to August 2026. One flow per
  ingredient of the recipe and per country, named `import/<HS6 code>/<country>`.

Exact dataset ids, filters and codes are in [docs/data_sources.md](../../docs/data_sources.md).

**The CSV files below are no longer versioned.** Run `make data-snapshot` from the repo root: it writes them
here, byte for byte as they were on main (commit `195b38a`, git history), and git ignores them. The app does
not read them: it loads the public data itself (`make load`) or copies it from ClickHouse Cloud
(`make pull-cloud`).

## What the data shows

### Biscuit production is forecastable, modestly

![French biscuit production index with two forecasts](img/biscuit_production_forecast.png)

On the 12 months from November 2025 to October 2026, Timestral-209M misses the French biscuit index
by 3.59 points on average from history alone, and by 2.81 once it is told how many weekdays each month
has. Repeating the same month of the previous year misses by 3.93. Ten of the twelve months fall
inside the q10 to q90 range. Twelve points is a small sample, so read the gap as a direction.

### Turkey stopped being the default hazelnut supplier

![Shelled hazelnuts arriving in France by country](img/hazelnuts_by_country.png)

France took about 16,500 tonnes of shelled hazelnuts a year from Turkey in 2022, 2023 and
2024. It took 12,624 in 2025 and 6,332 in the first nine months of 2026. Italy went the other way,
from 3,615 tonnes in 2024 to 7,031 in 2025. The simulator already has this event as
`gel_noisettes_turquie_2025`. The curve above is its real size.

### A forecast from history alone did not see it coming

![Forecast of Turkish hazelnut arrivals against what arrived](img/turkey_hazelnuts_forecast_miss.png)

Cut the data at August 2025 and ask for the next twelve months: the model expects 15,623 tonnes from
Turkey. 9,483 arrived, and eight months out of twelve fell below the forecast range. For Italy it
expected 3,792 tonnes and 8,077 arrived. This is the case for an outside signal and for a person in
the loop, shown on real numbers.

### The recipe, and where each ingredient is shipped from

![Recipe per tonne and country shares of French imports](img/recipe_and_sources.png)

`recipe_kg_per_tonne.csv` is the recipe posted in Discord: 600 kg of shell and 400 kg of filling per
tonne. Three of its figures come from a maker's label (flour, cane sugar, hazelnuts) and are flagged
`published = 1`. The rest are assumptions. Each ingredient carries the product code that links it to
its import flows.

### What the demo factory would need next quarter

![Ingredient need for the next three months with range](img/ingredient_need_next_quarter.png)

The production index has no unit of weight, so the factory needs a size. I set its best month of the
last five years to 1,000 tonnes of biscuit, the figure we agreed on, and let every other month follow
the index. That number is invented. The ranges come from the forecast.

## Scores

Timestral-209M, one forecast per series, 12 months ahead, scored on months after the cut.

| Series | Window | Timestral | Same month last year | Inside q10 to q90 |
|---|---|---:|---:|---:|
| French biscuits, history only | Nov 2025 to Oct 2026 | 3.59 | 3.93 | 10 of 12 |
| French biscuits, with weekdays | Nov 2025 to Oct 2026 | 2.81 | 3.93 | 10 of 12 |
| 144 production series, history only | Nov 2025 to Oct 2026 | 5.57 | 6.38 | 85% |
| 144 production series, with weekdays | Nov 2025 to Oct 2026 | 5.46 | 6.38 | 85% |
| 191 import flows | Sep 2025 to Aug 2026 | 328 t | 414 t | 79% |

The numbers are mean absolute error, in index points for production and tonnes for imports. Timestral
beats the naive baseline on 154 of the 191 flows. It loses on the ones that broke, Turkish hazelnuts
among them.

## Three things to decide

1. **Use the real hazelnut curve to size the frost event.** The simulator gives the Turkish supplier a
   service rate of about 45% and cuts the Piedmont supplier's by 15%. In the customs data, Turkish
   arrivals ran at about 60% of what was expected and Italian arrivals more than doubled. A country
   flow is not a supplier's service rate, but the direction for Italy is the opposite of ours.
2. **Show one backtest on real series in the pitch.** The jury scores a held-out backtest, and ours runs
   on data we generated. The table above is a backtest nobody can say we wrote the answer to. The
   import window starts in September 2025, the same month as `HOLDOUT_DECISION`.
3. **Pick one recipe.** `config.BOM` has butter, eggs and chocolate. The recipe in this folder has palm
   oil, milk powder and cocoa powder, and none of those three. I did not touch `config.py`.

One caution: this folder names the Turkish drop in plain words. If the discovery agent is meant to
find that event by itself, keep `analysis/` out of what it can read.

## Limits

- The production index describes a whole national industry. It says nothing about one factory.
- An import flow describes a country, never one supplier. For EU countries it is the country the goods
  were shipped from: palm oil "from the Netherlands" left a refinery there, not a plantation.
- There is no monthly production series for crops. Hazelnuts and honey only have yearly harvests.
- The app works in weeks, these series are monthly.
- September 2026 is left out of the import scores because trade with EU countries is not published
  for that month yet.
- Malt extract has no clean product code, so it has no flow.

## Files (restored by `make data-snapshot`, not versioned)

| File | Table | Content |
|---|---|---|
| `observations_production.csv` | `observations` | the 144 production series |
| `observations_imports.csv` | `observations` | the 191 import flows, in tonnes |
| `covariates.csv` | `covariates` | weekdays (Monday to Friday) per month |
| `forecasts.csv` | `forecasts` | q10, q50, q90 for five runs: three scored, two cut at the last month |
| `backtests.csv` | `backtests` | the scored runs |
| `recipe_kg_per_tonne.csv` | `bom` | the recipe, with product codes |
| `ingredient_need.csv` | `ingredient_need` | tonnes of each ingredient per month, with range |
| `proposals.csv` | `proposals` | two sourcing proposals drafted by a plain rule, not by an agent |
| `supply_watch.csv` | (a view) | per flow: arrived against forecast, months below range |
| `ingredient_supply_by_country.csv` | (reference) | tonnes and share per ingredient and country, Sep 2025 to Aug 2026 |
| `imports_all_partners.csv` | (none) | imports from every partner country, in tonnes and euros, from 2015 (not versioned: regenerate with `fetch_imports.py`) |

## The two import files

`observations_imports.csv` keeps the 191 flows that trade in almost every month, because a forecast
needs a regular series. Every import score and chart above uses that file.

`imports_all_partners.csv` keeps everything Comext reports for the same 26 products from January 2015
to August 2026: 1,966 flows, 63,012 rows, with the value in euros next to the tonnes. Use it to rank
origins or to compute a price per kilo. For hazelnuts it adds Georgia (1,089 tonnes in 2025) and Chile
(1,823 tonnes from January to August 2026), which the first file leaves out.

Where the two files overlap, the tonnes are identical. The second file has no row for a month
without declared trade, and 2,336 of its rows carry a value in euros with a quantity of zero, so
divide value by quantity only above a minimum tonnage. The CSV is not versioned (ClickHouse is the
source of truth); `fetch_imports.py` downloads it again next to itself:

```sh
uv run --no-project --with httpx --with pandas python analysis/eurostat_exploration/fetch_imports.py
```

## Load it into ClickHouse

Column names match the tables in `sql/schema.sql` and `sql/recipe.sql`. From this folder:

```sh
C="clickhouse client --host <host> --secure --user default --password <password> --database <db>"
$C --multiquery < sql/schema.sql
$C --multiquery < sql/recipe.sql
for t in observations_production:observations observations_imports:observations covariates:covariates \
         forecasts:forecasts backtests:backtests recipe_kg_per_tonne:bom ingredient_need:ingredient_need proposals:proposals; do
  $C --query "INSERT INTO ${t#*:} FORMAT CSVWithNames" < "${t%%:*}.csv"
done
```

These tables are separate from the ones in `backend/biscuitpilot/db.py`. Load them into their own
database.

## How the forecasts were made

The SQL in `sql/` calls Timestral from inside ClickHouse, through the `aiForecast` functions of
[ClickHouse/clickhouse-timeseries-ai](https://github.com/ClickHouse/clickhouse-timeseries-ai) running
locally with the 209M checkpoint. `forecast.sql` never reads an observation after its cut,
`backtest.sql` scores a run against what followed, `plan_recipe.sql` turns the biscuit forecast into
ingredient tonnes, and `draft_sourcing.sql` writes the two proposals. BiscuitPilot's own runner was
not used.

To redraw the charts from the CSV files:

```sh
uv run --no-project --with matplotlib --with pandas python analysis/eurostat_exploration/plot_data.py
```
