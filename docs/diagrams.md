# BiscuitPilot in three diagrams

Short versions of the system for a first read. The full backend picture is the "Backend architecture"
diagram in the [README](../README.md#backend-architecture).

## 1. What the app does

```mermaid
flowchart LR
    PUB["Public data<br/>Eurostat production + imports,<br/>FRED prices, calendar"]
    CO["Company data<br/>recipe (BOM), sales, stock,<br/>suppliers (synthetic)"]
    HAG["H web agent<br/>dated events + extra series"]
    VIBE["Mistral Vibe<br/>picks the covariates"]
    TS["Timestral forecast<br/>demand, import volumes, prices<br/>6 months ahead"]
    NEEDS["Material needs<br/>via the recipe (BOM)"]
    PROP["Purchase proposals<br/>quantity, timing, supplier"]
    EXPL["Mistral Large 4<br/>explains each proposal"]
    HUMAN["Buyer in the web app<br/>approve / modify / reject"]
    OUT["Outbox: purchase_orders<br/>(nothing is sent)"]
    LF["Langfuse<br/>traces every agent and LLM call"]

    PUB --> TS
    CO --> TS
    HAG -->|signals, series| VIBE
    VIBE -->|chosen variables| TS
    TS --> NEEDS --> PROP --> EXPL --> HUMAN
    HUMAN -->|approved only| OUT
    VIBE -.-> LF
    HAG -.-> LF
    EXPL -.-> LF
```

Public and company data feed Timestral forecasts, agents choose what the model reads, and every purchase
proposal is explained by Mistral and waits for a human decision before anything reaches the outbox.

## 2. Front end and back end

```mermaid
flowchart LR
    subgraph FE["Next.js frontend (frontend/app)"]
        P_CT["Control Tower<br/>/control-tower"]
        P_PLAN["Overview, Procurement,<br/>Material, Suppliers<br/>/, /procurement, /procurement/[id], /suppliers"]
        P_MODEL["Backtest, Experiments<br/>/backtest, /experiments"]
    end

    MOCK["Mock mode<br/>no API_ORIGIN nor NEXT_PUBLIC_API_URL:<br/>in-memory data (lib/mocks)"]

    subgraph API["FastAPI (backend/biscuitpilot/api)"]
        R_CO["/api/companies/{id}/...<br/>plans, risks, proposals,<br/>decisions, purchase-orders"]
        R_VIEW["/api/overview, demand, materials,<br/>suppliers, proposals<br/>+ approve / modify / reject / execute"]
        R_MODEL["/api/backtest<br/>/api/experiments"]
        R_JOB["/api/variables, /api/discover<br/>/api/jobs/{id} (background jobs)"]
    end

    subgraph CORE["Backend modules (biscuitpilot/)"]
        M_PRES["prescribe/<br/>needs, procurement, approvals"]
        M_FC["tuner/ + forecast/<br/>Vibe checks, Timestral"]
        M_DISC["discover/<br/>H agent"]
    end

    DB[("ClickHouse<br/>chDB local / Cloud")]

    P_CT --> R_CO
    P_CT --> R_VIEW
    P_PLAN --> R_VIEW
    P_MODEL --> R_MODEL
    P_MODEL -->|add variable, ask H agent| R_JOB
    FE -.->|demo without backend| MOCK
    R_CO --> M_PRES
    R_VIEW --> M_PRES
    R_MODEL --> DB
    R_JOB --> M_FC
    R_JOB --> M_DISC
    M_PRES --> DB
    M_FC --> DB
    M_DISC --> DB
```

The pages call two route families through `frontend/lib/api.ts` and `frontend/lib/contract/client.ts`
(company-scoped resources for the Control Tower, view endpoints for the other pages), FastAPI reads
ClickHouse through the backend modules, and without `API_ORIGIN` or `NEXT_PUBLIC_API_URL` the same pages run on mocks.

## 3. The agent loop

```mermaid
flowchart TD
    CLI["bp tune --target T<br/>(tuner/run.py)"]
    VIBE["Mistral Vibe<br/>+ Mistral Large 4"]

    subgraph TOOLS["./bp tools allowed in agent_workspace"]
        T_SEARCH["vars, search-vars, history<br/>screened public catalogue"]
        T_EXP["experiment --vars --note<br/>Timestral-28M"]
        T_WEB["discover, fetch-series"]
        T_FREEZE["freeze --vars --why"]
    end

    GUARD["Guard: validation folds only<br/>forecast/folds.py refuses<br/>the 2026-03 test window"]
    HAG["H Company agent<br/>discover/"]
    WEB["Public web"]
    DB[("ClickHouse<br/>experiments, signals,<br/>frozen configs")]
    AUDIT["Tool-call audit<br/>after each run"]
    NEXT["bp backtest / forecast / propose<br/>Timestral-209M"]
    GATE["Human approval gate<br/>before any purchase order"]
    LF["Langfuse"]

    CLI --> VIBE
    VIBE --> T_SEARCH
    VIBE --> T_EXP
    VIBE --> T_WEB
    VIBE --> T_FREEZE
    T_EXP --> GUARD
    T_EXP -->|WAPE / WQL / MASE| VIBE
    T_WEB --> HAG
    HAG <--> WEB
    HAG -->|dated events, new series| DB
    T_FREEZE --> DB
    DB --> NEXT --> GATE
    VIBE -.-> AUDIT
    VIBE -.-> LF
    HAG -.-> LF
    AUDIT -.-> LF
```

Vibe tests one hypothesis at a time on validation folds only, can send the H agent to the web for events
(used only after their announcement date) or extra series, freezes a configuration with its rationale, and
everything it does is audited and traced before a human approves any purchase.
