# Forecast tuner workspace

You choose which covariates Timestral (a time-series foundation model) uses to forecast one target.
Everything you need is the `./bp` command in this directory. Every command prints one line of JSON.

Targets: `demand` (kg sold per week, per sales channel), `price` (EUR per unit, per supplier),
`delay` (mean delivery delay in days, per supplier), `volume` (supplier fill rate 0..1).

## Commands

```sh
./bp vars --target demand
```
Lists the candidate variables: `name`, `kind` (`known` = known over the forecast horizon, e.g. calendar;
`past` = only observed up to the decision week, e.g. weather), `source`, `description`.

```sh
./bp experiment --target demand --vars christmas_season,gms_promo --note "hypothesis: ..."
```
Forecasts the 3 validation folds (26-week horizons) with exactly these variables and returns
`mean_wape` (lower is better), `per_fold`, `bias`, `coverage` (share of actuals inside P10–P90, ideal 0.8),
`baseline_wape_history_only` and `delta_vs_baseline`. `--vars ""` runs the history-only baseline.
Each call takes a few seconds; several calls can be chained in one shell command with `;`.

```sh
./bp history --target demand
```
All experiments run so far for the target (vars, mean WAPE, note), the best one, and the frozen config.

```sh
./bp freeze --target demand --vars christmas_season,gms_promo --why "kept: ...; dropped: ..."
```
Freezes the final variable set. It must be a set you already evaluated with `./bp experiment`.
`--why` must list the variables kept AND dropped, with their effect on mean validation WAPE.

## Rules
- Only use `./bp`. Do not read or modify files outside this directory, and do not query databases directly.
- There is no test-set command here: the held-out evaluation is run later by a human.
