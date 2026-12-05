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

See `CONTRACTS.md` (interfaces), `backend/biscuitpilot/config.py` (parameters and dates),
`backend/biscuitpilot/master/README.md` (recipe), `backend/biscuitpilot/simulate/README.md` (what is
synthetic) and `real_data/` (the public data and its sources).

## Backend
```bash
cp .env.example .env              # fill in the keys
cd backend && uv sync
uv run bp load-eurostat           # real data: Eurostat production + imports, FRED, calendar, suppliers
uv run bp generate                # synthetic company layer: sales, stock, open orders
uv run bp tune --target demand    # Vibe picks covariates on the validation folds (traced); --metric wape|wql|mase
uv run bp backtest                # once, on the holdout (2026-03..2026-08)
uv run bp backtest --decision 2024-03   # extra window before the validation folds (short context)
uv run bp variables-report        # reports/variables.md: variables studied and retained (also run by tune/backtest)
uv run bp forecast                # live forecast from 2026-11
uv run bp propose                 # purchase proposals + Mistral explanations (traced)
uv run bp serve                   # API on http://127.0.0.1:8000/api
uv run pytest -q
```
