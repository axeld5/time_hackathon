# Forecast tuner workspace

You choose which covariates Timestral (a time-series foundation model) uses to forecast one target.
Everything you need is the `./bp` command in this directory. Every command prints one line of JSON.

Time is monthly; forecasts cover the next 6 months. Targets:
- `demand`: tonnes of finished product made per month (one series);
- `price`: import unit value in EUR/kg, one series per supplier (a supplier is an origin country of a raw material);
- `volume`: tonnes imported per month, one series per supplier.

## Commands

```sh
./bp vars --target demand
```
Lists the candidate variables: `name`, `kind` (`known` = known over the forecast horizon, e.g. calendar;
`past` = only observed up to the decision, e.g. an industry index), `source`, `description`.

```sh
./bp experiment --target demand --vars weekdays,fr_bakery_index --note "hypothesis: ..."
```
Forecasts the 3 validation folds (6-month horizons) with exactly these variables and returns
`mean_wape` (lower is better), `per_fold`, `bias`, `coverage` (share of actuals inside P10–P90, ideal 0.8),
`mean_wql` (quantile loss), `mean_mase` (< 1 beats "same month last year"),
`baseline_wape_history_only` and `delta_vs_baseline`. `--vars ""` runs the history-only baseline.
Each call takes a few seconds; several calls can be chained in one shell command with `;`.

```sh
./bp history --target demand
```
All experiments run so far for the target (vars, mean WAPE, note), the best one, and the frozen config.

```sh
./bp freeze --target demand --vars weekdays,fr_bakery_index --why "kept: ...; dropped: ..."
```
Freezes the final variable set. It must be a set you already evaluated with `./bp experiment`.
`--why` must list the variables kept AND dropped, with their effect on mean validation WAPE.

## Rules
- Only use `./bp`. Do not read or modify files outside this directory, and do not query databases directly.
- There is no test-set command here: the held-out evaluation is run later by a human.
