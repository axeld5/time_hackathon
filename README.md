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

## Backend architecture

```mermaid
flowchart LR
    subgraph SRC["Data sources"]
        EUP["Eurostat production indices<br/>(sts_inpr_m, all countries)"]
        EUC["Eurostat Comext imports<br/>(tonnes + EUR, HS6 x origin)"]
        FRED["FRED commodity prices"]
        CAL["Calendar<br/>(working days, holidays)"]
        MASTER["Master data<br/>master/*.csv: recipe (BOM tree),<br/>materials, countries"]
        SYN["Synthetic company layer<br/>simulate/company.py:<br/>sales, stock, open orders"]
    end

    subgraph STORE["ClickHouse (local chDB in dev / ClickHouse Cloud)"]
        DB[("biscuitpilot DB<br/>sales, supply_flows, real_indices,<br/>catalogue, screening, experiments,<br/>frozen_configs, forecasts, backtests,<br/>proposals, approvals, purchase_orders")]
    end

    subgraph FC["Forecasting"]
        CATA["Candidate catalogue<br/>catalogue.py: prod_, imp_, uv_, fred_, ext_<br/>(scope @material)"]
        SCREEN["Pre-screening<br/>screening.py: bp screen-vars<br/>(pre-fold data only)"]
        FEAT["Features<br/>forecast/features.py:<br/>publication lags, SQL cutoffs,<br/>per-flow scoping, announced_on"]
        TS["Timestral<br/>forecast/runner.py<br/>28M for tuning, 209M final"]
        MET["Metrics + guards<br/>metrics.py: WAPE, WQL, MASE<br/>folds.py: validation folds, holdout guard"]
        BT["Backtest<br/>backtest.py: final holdout,<br/>run once (run counter)"]
    end

    subgraph AG["Agents"]
        VIBE["Mistral Vibe + Mistral Large 4<br/>tuner/run.py: bp tune<br/>tools: vars, search-vars, experiment,<br/>history, freeze, fetch-series, discover"]
        HAG["H Company computer-use agent<br/>discover/: events (signals)<br/>+ fetch-series (download datasets)"]
        WEB(("Public web"))
    end

    subgraph PRES["Prescription (human in the loop)"]
        NEEDS["Material needs<br/>prescribe/needs.py + bom.py<br/>(back-propagation through the BOM tree)"]
        PROC["Purchase plan<br/>prescribe/procurement.py:<br/>lead time, safety stock,<br/>supplier switch, forward buy"]
        EXPL["Explanations<br/>prescribe/explain.py:<br/>Mistral Large 4"]
        APPR["Approval gate<br/>approvals.py: approve / modify /<br/>reject, then execute"]
        OUTBOX[["purchase_orders outbox<br/>(nothing is sent)"]]
    end

    subgraph SERVE["Serving"]
        API["FastAPI<br/>api/: overview, demand, materials,<br/>suppliers, proposals, backtest,<br/>experiments, jobs"]
        UI["Next.js frontend"]
        REP["reports/<br/>variables.md, screening.csv,<br/>frozen_configs.csv"]
    end

    LF[["Langfuse<br/>every agent / LLM / tool call,<br/>business context as metadata<br/>(context.py)"]]

    EUP & EUC & FRED & CAL & MASTER -->|bp load-eurostat| DB
    SYN -->|bp generate| DB
    DB --> CATA --> SCREEN --> VIBE
    VIBE -->|bp experiment| FEAT --> TS --> MET
    MET -->|scores| VIBE
    VIBE -->|bp freeze| DB
    VIBE -->|discover / fetch-series| HAG <--> WEB
    HAG -->|signals + ext_ series| DB
    DB --> BT --> TS
    TS -->|bp forecast: live| DB
    DB --> NEEDS --> PROC --> EXPL --> DB
    DB --> API --> UI
    UI -->|human decision| APPR --> OUTBOX
    BT & VIBE -->|bp variables-report| REP
    VIBE -.-> LF
    HAG -.-> LF
    EXPL -.-> LF
    APPR -.-> LF
```

A planning run, end to end:
1. `bp load-eurostat` and `bp generate` load the public data, the master data and the synthetic company layer.
2. `bp screen-vars` ranks the candidate catalogue for each target, on data before the first validation fold.
3. `bp tune`: Mistral Vibe explores the catalogue (`search-vars`), can ask the H agent for recent events
   or extra datasets (`discover`, `fetch-series`), tests hypotheses with `bp experiment` (Timestral on the
   validation folds), then freezes a configuration with its rationale.
4. `bp backtest` scores the frozen configurations once on the final holdout; `bp forecast` produces the
   live 6-month forecast.
5. `bp propose` turns the demand forecast into material needs (BOM back-propagation), purchase proposals
   and Mistral explanations; a human approves, modifies or rejects each one before `execute` writes it
   to the outbox.
6. Every agent, LLM and tool call is traced in Langfuse; `reports/` keeps the list of variables studied
   and retained.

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
