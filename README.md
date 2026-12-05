# BiscuitPilot — forecast, then prescribe

Raw-material procurement for an artisanal-industrial biscuit maker.
Supply and national production data: **Eurostat (public)**. Company sales, stocks and supplier terms are
**synthetic**. Use case inspired by the Biscuiterie de Quimper.
Demo product: a chocolate-hazelnut biscuit (600 kg of shell + 400 kg of filling per tonne).

**Live:**
- Deployed app: <https://riskstral.vercel.app/experiments>
- Demo: <https://riskstral-demo.vercel.app>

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

## Where to look, by stack

| If you work on | Start here |
|---|---|
| **Mistral** (Timestral, Vibe, Large 4) | [`forecast/runner.py`](backend/biscuitpilot/forecast/runner.py) (Timestral-28M for tuning, 209M final); [`tuner/run.py`](backend/biscuitpilot/tuner/run.py) and the agent's instructions in [`backend/agent_workspace/README.md`](backend/agent_workspace/README.md); [`reports/vibe_tuning_log.md`](reports/vibe_tuning_log.md) (11 Vibe runs, score by score); [`prescribe/explain.py`](backend/biscuitpilot/prescribe/explain.py) (Large 4 explanations) |
| **Langfuse** | [`tracing.py`](backend/biscuitpilot/tracing.py); [`reports/vibe_choices_langfuse.md`](reports/vibe_choices_langfuse.md), rebuilt from the Langfuse API alone by [`backend/scripts/langfuse_summary.py`](backend/scripts/langfuse_summary.py); the `tuner_audit_clean` score; human decisions attached to the trace of the explanation they answer |
| **ClickHouse** | [`migrations/`](backend/biscuitpilot/migrations) (31 tables, chDB in dev, ClickHouse Cloud in prod); point-in-time cut-offs in SQL in [`forecast/features.py`](backend/biscuitpilot/forecast/features.py); the verified append-only push in [`docs/operations.md`](docs/operations.md) |

## What happened during the hackathon

All on 5 December 2026, in roughly this order:

1. **Prototype on synthetic weekly data**: simulator with hidden mechanisms, Timestral forecasts, the Vibe
   tuner with folds and a holdout guard, the H agent, purchase proposals, the approval gate, FastAPI and a
   Next.js frontend.
2. **Switch to real, monthly data**: Eurostat production indices and Comext imports per ingredient and
   origin country, FRED commodity prices, a new recipe as master data (BOM tree), English UI. Only the
   company layer (sales, stock, open orders) stays synthetic; suppliers are fictional companies placed on
   real import flows.
3. **Metrics**: WQL and MASE next to WAPE; `--metric` chooses the tuning criterion (MASE for volumes).
4. **Wider search space**: a catalogue of 746 public series, pre-screened on pre-fold data
   (`bp screen-vars`, `bp search-vars`). Vibe can ask the H agent for dated events (`discover`) or for a new
   series to download (`fetch-series`). History extended back to 2015.
5. **Re-tuning and the final backtest**: 11 Vibe runs, then the holdout 2026-03..08 scored twice (counted,
   the second with `--force`). Results, including where we lose, are below.
6. **Event overlay**: web-found events change the live plan only after `bp verify-signals` checks the
   source page; adjusted proposals are tagged and the UI shows the events behind them.
7. **Shippable**: versioned migrations, no data files in git (ClickHouse is the source of truth), push to
   ClickHouse Cloud, Docker/compose, CI, generated OpenAPI schema and TypeScript types.
8. **Company-scoped API** ([`docs/API_CONTRACT.md`](docs/API_CONTRACT.md)): companies, catalogue,
   forecasts, evaluations, plans, decisions, orders. `bp propose` now publishes a plan with its
   requirements, inventory projections and risks (migration 0006), and every human decision is kept.
9. **Control Tower** (`/control-tower`) on that API: the latest plan's risks, projections and proposals,
   with approve / modify / reject and order. Dark theme, design system page, narrow-screen layout, and a
   one-command offline demo (`npm run demo`, see [`frontend/DEMO.md`](frontend/DEMO.md)).

## How the project answers the judging criteria

The jury scores five things. For each one this section says what the repository contains, where to check
it, and what is still missing. The figures come from the files in `reports/`, generated on 5 December 2026.

| Criterion | Points | Check first | Still missing |
|---|---:|---|---|
| Forecast and prescription quality | 25 | The holdout backtest in [`reports/backtests.csv`](reports/backtests.csv), charted below | The naive forecast wins on demand; the agent's variables help price only slightly |
| Multi-agent design | 25 | The tuning agent's calls to the web agent in [`reports/variables.md`](reports/variables.md); the approval gate in [`approvals.py`](backend/biscuitpilot/prescribe/approvals.py) | An agent that plans the run |
| Observability and evaluation | 20 | [`reports/vibe_choices_langfuse.md`](reports/vibe_choices_langfuse.md), rebuilt from Langfuse alone | More than one Langfuse score |
| Using ClickHouse at scale | 15 | 31 tables, 746 candidate series, the Cloud push in [`docs/operations.md`](docs/operations.md) | Error metrics computed in SQL |
| Decision and impact | 15 | `/control-tower`, Decisions: each proposal with the need at the median and at P90; approve, modify, reject, order | A second order quantity at the median |

### Forecast and prescription quality (25 points)

The last six months of data, March to August 2026, were kept out of tuning. The tuning agent cannot score
on that window ([`forecast/folds.py`](backend/biscuitpilot/forecast/folds.py) refuses it), and `bp backtest`
runs once per window unless someone passes `--force`. The window was backtested three times: first with the
configurations frozen at 12:44–12:51, then, with `--force`, after the tuning agent re-selected its variables
on the screened catalogue, and a third time (same frozen configurations) to measure the verified dated
events found by the web agent (the `timestral_enriched` method). The run counter in `reports/variables.md`
reads 3 and every run is kept in `reports/backtests.csv`; the figures below are from the third run (the first
three methods give the same scores as in the second run).
On that window Timestral-209M was compared with a seasonal naive forecast, the value of the same month one
year earlier.

![Forecast error on the final holdout, by target and method](reports/holdout_backtest.png)

| WAPE on the holdout, lower is better | Seasonal naive | Timestral, history only | Timestral with the agent's variables | Same + verified dated events |
|---|---:|---:|---:|---:|
| Company demand (synthetic) | 2.8 % | 5.4 % | 6.3 % | 6.3 % (no event applies) |
| Import price per origin country (Eurostat) | 32.4 % | 21.8 % | 21.6 % | 21.6 % |
| Import volume per origin country (Eurostat) | 40.9 % | 27.1 % | 27.1 % | 26.8 % |

Source: `reports/backtests.csv`, run `bt-20261205T144341-caa6f7`. On the two real series Timestral cuts
the naive error by a third. Its P10–P90 band should contain 80 % of the actual values; with history only it
contained 83 % for demand, 79 % for price and 76 % for volume.

What the same backtest says against us:

- On demand, the naive forecast wins: 2.8 % against 5.4 %.
- On demand the tuning agent's variables (French working days, German biscuit production index) make the
  forecast worse: 6.3 % against 5.4 % with history only.
- On price its five variables help slightly, 21.6 % against 21.8 %, in line with the gain it measured on the
  validation folds (20.6 % against 21.0 %). On volume it kept none, so the two Timestral columns are equal.
- The verified dated events barely help. The web agent was asked for the dated history of recurring
  events reported before each validation fold and before the holdout (`bp discover --history`); five
  passed the source check (2024 EU wheat harvest forecast, 2024 French honey harvest, cocoa record prices,
  palm-oil supply outlook, the April 2025 hazelnut crop damage in Türkiye). None of them has an effect inside
  the holdout window, so they only describe the past. On the validation folds they changed WAPE by −0.0004
  on price and −0.0015 on volume (MASE, the volume criterion, +0.004), under the 0.003 margin; on the holdout
  they give 21.59 % against 21.62 % on price (WQL slightly worse) and 26.8 % against 27.1 % on volume.
  The 2022 events of the second run are no longer used: they never passed the source check.
- The first run on this window, with the configurations frozen earlier (`working_days_fr` alone for demand,
  nothing for price and volume), gave 6.5 % on demand and 21.8 % on price (run `bt-20261205T125156-fe72f2`).

Purchase proposals are computed by code, not by a language model
([`prescribe/procurement.py`](backend/biscuitpilot/prescribe/procurement.py)). The planner applies a lead
time per supplier and a safety stock sized on the gap between the P90 and the P50 need. It moves an order
away from the cheapest origin when that origin's forecast availability falls under 70 %, and it buys ahead
when the forecast price rise exceeds the holding cost by more than 1 %. Mistral Large 4 then writes the
explanation from the planner's numbers. If that call fails, a template is used and marked as such.

Missing: nobody outside the team has reviewed the proposals, and the plan has not been scored against a
simpler ordering rule.

### Multi-agent design (25 points)

Three agents, each with one job:

- **Tuning agent** (Mistral Vibe with Mistral Large 4, `tuner/`). It picks the covariates of each target by
  running experiments on three validation folds, then freezes a configuration with its reasons.
- **Web agent** (H Company `h/web-surfer-flash`, `discover/`). At the tuning agent's request it searches
  the web for dated events and for extra data series.
- **Explainer** (Mistral Large 4, `prescribe/explain.py`). It writes the reason for each proposal.

The planner between them is plain code, and the last step belongs to a person.

The handoff from the tuning agent to the web agent is recorded. In its latest run on import volumes the
tuning agent called the web agent twice (`reports/variables.md`, "Web agent (H) calls by the tuner"): a
search that returned four dated events, and a request for a French business-confidence series that failed
on answer validation. On import volumes it tested four discovered events (the 2022 drought, the 2022 energy
crisis, Indonesia's palm oil export ban, the war in Ukraine) and dropped them, because the validation
score did not improve. Two series fetched by the web agent, a US producer price index for raw cane sugar
and NASA's global temperature anomaly, were tested and dropped the same way. Every web-agent call is a row
in the `agent_calls` table with its Langfuse trace id.

Where the agents are stopped:

- Spending money needs a person. `approvals.execute` raises `NotApprovedError` unless the latest human
  decision is "approved" or "modified". Even then it writes one row to the `purchase_orders` outbox and
  sends nothing.
- The tuning agent cannot reach the holdout. After each run an audit reads its shell commands for five
  things it must not touch: the simulator source, the raw data, the backtest, the database files and `.env`.
- An event found on the web changes the live plan only after a source check (`bp verify-signals`: the page
  exists, it is about the event, its date matches), and every proposal it changes is tagged.

Missing: no agent plans the run. The order of the steps is fixed (see "A planning run" below) and only the
tuning agent chooses its own next action. Nothing the web agent found has entered a frozen configuration
so far.

### Observability and evaluation (20 points)

Each tuning run is one Langfuse trace, `vibe-tuner:<target>`, with the agent's reasoning, one span per tool
call and what the tool printed. Experiments, backtests, forecasts, explanations, web-agent calls and freezes
are traced too, and a human decision is attached to the trace of the explanation it answers. The API returns
the trace link with every proposal, experiment and frozen configuration (`langfuse_url`).

[`reports/vibe_choices_langfuse.md`](reports/vibe_choices_langfuse.md) is rebuilt from the Langfuse API
alone, without reading our database: 11 tuning runs on 5 December, 246 experiments and 2 web-agent calls,
each run with its trace link. The same script checks our own rule that a kept variable must improve the
score by a minimum margin. It found 14 cases over the 11 runs where the agent kept a variable under that
margin, and it lists them.

Scored evaluation: one Langfuse score per tuning run, `tuner_audit_clean`, true when the audit of the
agent's commands finds nothing. Forecast accuracy (WAPE, WQL, MASE, coverage) is stored in ClickHouse and
printed in the reports. It is not posted to Langfuse as scores.

Cost per run: each Vibe run and each explanation records its cost in US dollars on its Langfuse generation,
computed from the token counts and Mistral's list price for Mistral Large 4: $0.70 per million input tokens
($0.07 for cached input) and $2.10 per million output tokens, read from the
[model card](https://docs.mistral.ai/models/mistral-large-4-0) on 2026-12-05. Traces made before this
change show no cost.

### Using ClickHouse at scale (15 points)

Everything the pipeline reads or writes is in ClickHouse: 31 tables defined in
[`backend/biscuitpilot/migrations/`](backend/biscuitpilot/migrations), on embedded chDB in development and
on ClickHouse Cloud in production. The repository versions no data file.

- **Series.** The candidate catalogue holds 746 monthly series: 277 import volumes, 207 import unit values,
  247 production indices, 13 commodity prices and exchange rates, and 2 fetched by the web agent.
- **SQL.** What the model may see at a decision date is cut in the query, series by series, by publication
  lag: one month for Eurostat production indices, two for Comext imports
  ([`forecast/features.py`](backend/biscuitpilot/forecast/features.py)). The API reads the latest backtest
  of each target and method with `argMax` ([`api/views.py`](backend/biscuitpilot/api/views.py)).
- **Forecasts kept.** Each forecast row stores the run id, the decision month, P10, P50 and P90, the model
  and the variables it used (table `forecasts`). Experiments, frozen configurations, backtests,
  proposals, published plans (requirements, inventory projections, risks) and every human decision are
  kept too; a plan row is written last, so readers never see a half-written plan. The push to ClickHouse Cloud only adds rows to these tables, and it is checked
  table by table with `count()` and a hash of all rows on both sides
  ([`docs/operations.md`](docs/operations.md)).

Missing: the error metrics are computed in Python (`forecast/metrics.py`) once SQL has selected the data,
and the volume is modest, hundreds of monthly series.

### Decision and impact (15 points)

A proposal names a material, a supplier, a quantity, the month to order and the month of delivery, the
expected price and the total cost. It carries one of four reasons (`replenish`, `safety_stock`,
`supplier_switch`, `forward_buy`) and a paragraph of explanation. On `/procurement` the buyer approves it,
changes the quantity or rejects it, and an approved proposal is then executed into the `purchase_orders`
outbox. The Control Tower (`/control-tower`) does the same on the company API: it reads the latest
published plan (risks, inventory projections, proposals) and posts decisions and orders. Every decision
is kept as its own row in the `decisions` table, so the full history survives, not only the latest one.

The uncertainty feeds the decision. Every forecast is stored with its P10, P50 and P90, and the demand
chart draws the band. The safety stock grows with the gap between the P90 and the P50 need, and with the
gap between the P50 and the P10 of a supplier's availability.

On the Control Tower each proposal shows, under its quantity, the plan's need for the delivery month at the
median and at P90, and the safety stock. A forward buy shows no range, because it is bought for later
months.

Missing: a second order quantity. The planner computes one, so the proposal does not say "order 420 to
cover the P90, or 310 at the median". Some Control Tower columns the
backend does not produce yet (price paid vs market, supplier benchmark, market watch) still use sample
data from `frontend/lib/intel/` and are marked as demo.

## Backend architecture

Shorter diagrams (what the app does, front end and back end, the agent loop): [`docs/diagrams.md`](docs/diagrams.md).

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
4. `bp backtest` scores the frozen configurations on the final holdout (a re-run of the window needs `--force`
   and is counted); `bp forecast` produces the
   live 6-month forecast.
5. `bp propose` turns the demand forecast into material needs (BOM back-propagation), purchase proposals
   and Mistral explanations; a human approves, modifies or rejects each one before `execute` writes it
   to the outbox.
6. Every agent, LLM and tool call is traced in Langfuse; `reports/` keeps the list of variables studied
   and retained.

## Evaluation
Timestral reads history from 2015-01 (`config.HISTORY_START`). Mistral Vibe selects the covariates of each
target on three validation folds (`bp tune`, criterion `wape` for demand and price, `mase` for volume);
the final holdout 2026-03..2026-08 is never scored while tuning; every backtest run on it is counted
(`bp backtest`, run counter per window; a re-run needs `--force`). `reports/variables.md` lists every variable studied, retained or dropped.

Variables are selected by the tuner on validation folds only (2024-09, 2025-03, 2025-09). The tuner never
scores on the 2026-03 window (enforced in code). The final backtest uses frozen configurations; each run of it is counted (three runs so far, see above).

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

## Frontend
```bash
cd frontend && npm install
npm run demo                      # offline demo on sample data: http://localhost:3077/control-tower
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 npm run dev   # against the backend
```
See [`frontend/README.md`](frontend/README.md) and [`frontend/DEMO.md`](frontend/DEMO.md).
