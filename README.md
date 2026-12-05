# BiscuitPilot — forecast, then prescribe

Raw-material procurement for an artisanal-industrial biscuit maker.
Supply and national production data: **Eurostat (public)**. Company sales, stocks and supplier terms are
**synthetic**. Use case inspired by the Biscuiterie de Quimper.
Demo product: a chocolate-hazelnut biscuit (600 kg of shell + 400 kg of filling per tonne).

- **Timestral** forecasts, monthly and 6 months ahead, the company's demand (anchored on the real French
  biscuit production index) and, per ingredient and origin country, the real import volumes and unit
  prices (Eurostat Comext).
- **Mistral Vibe + Mistral Large 4** choose the covariates (validation folds only), then explain the
  proposed purchases in English.
- **H agent (computer use)** discovers external signals (harvests, logistics, prices) with their
  announcement dates (leakage control).
- **ClickHouse** stores everything (local chDB in dev, ClickHouse Cloud in prod).
- **Langfuse** traces every agent run.
- **Nothing is ordered without a human approval** (`purchase_orders` outbox).

See `docs/contracts.md` (rules and interfaces; the generated table and API schemas are in `schemas/`),
`backend/biscuitpilot/config.py` (parameters and dates), `backend/biscuitpilot/master/README.md` (recipe),
`backend/biscuitpilot/simulate/README.md` (what is synthetic), `docs/data_sources.md` (the public datasets)
and `analysis/eurostat_exploration/` (the first exploration of that data).

**No data files are versioned.** ClickHouse is the source of truth: `make load` downloads the public data,
`make pull-cloud` copies the prod database (ClickHouse Cloud) into your local one. The exploration CSVs that
used to live in `real_data/` stay in git history: `make data-snapshot` restores them, git-ignored.

`make` lists every command (install, load, pipeline, serve, schema, push-cloud, docker, ...).

## Evaluation
Timestral reads history from 2015-01 (`config.HISTORY_START`). Mistral Vibe selects the covariates of each
target on three validation folds (`bp tune`, criterion `wape` for demand and price, `mase` for volume);
the final holdout 2026-03..2026-08 is never scored while tuning and is backtested once (`bp backtest`,
run counter per window). `reports/variables.md` lists every variable studied, retained or dropped.

Variables are selected by the tuner on validation folds only (2024-09, 2025-03, 2025-09). The tuner never
scores on the 2026-03 window (enforced in code). The final backtest uses frozen configurations and is run once.

## Backend
```bash
cp .env.example .env              # fill in the keys
cd backend && uv sync
uv run bp load-eurostat           # real data: Eurostat production + imports, FRED, calendar, suppliers
uv run bp generate                # synthetic company layer: sales, stock, open orders
uv run bp tune --target demand    # Vibe picks covariates on the validation folds (traced); --metric wape|wql|mase
uv run bp backtest                # once, on the final holdout (2026-03..2026-08); a re-run needs --force
uv run bp variables-report        # reports/variables.md: variables studied and retained (also run by tune/backtest)
uv run bp forecast                # live forecast from 2026-11
uv run bp propose                 # purchase proposals + Mistral explanations (traced)
uv run bp serve                   # API on http://127.0.0.1:8000/api
uv run pytest -q
```
