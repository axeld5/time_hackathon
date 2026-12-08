# Operations

## Environment (`.env` at the repo root, never committed)

| Variable | Default | Role |
|---|---|---|
| `BP_STORAGE` | `local` | `local` = embedded chDB (`backend/data/chdb/`, dev and tests); `cloud` = ClickHouse Cloud, the single shared database |
| `BP_DATABASE` | `biscuitpilot` | database name, the same in both storages (`biscuitpilot` on Cloud is prod; `biscuitpilot_staging` for rehearsals) |
| `CLICKHOUSE_HOST`, `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD` | | ClickHouse Cloud service |
| `CLICKHOUSE_PORT` | `443` | HTTPS port; 8443 also works, unless the network blocks it |
| `CLICKHOUSE_API_KEY_ID`, `CLICKHOUSE_API_KEY_SECRET` | | optional, not read by the code: a ClickHouse Cloud control-plane key, for the Cloud console API (service state, scaling) |
| `BP_CORS_ORIGINS` | `http://localhost:3000` | comma-separated UI origins allowed by the API (`*.vercel.app` always allowed); unused when the UI goes through its proxy |
| `PORT`, `WEB_CONCURRENCY` | `8000`, `1` | `bp serve` port and uvicorn worker processes (Railway sets `PORT`) |
| `BP_SNAPSHOT_FRESH_S` | `5` on Cloud, `0` locally | seconds the API serves its cached dashboard snapshot without re-checking the data version (`0` = no cache) |
| `MISTRAL_API_KEY`, `HAI_API_KEY` | | Mistral (Vibe, Large 4), H agent |
| `MISTRAL_PRICE_INPUT_PER_MTOK`, `MISTRAL_PRICE_CACHED_INPUT_PER_MTOK`, `MISTRAL_PRICE_OUTPUT_PER_MTOK` | `0.7`, `0.07`, `2.1` | Mistral Large 4 list prices in USD per million tokens, used for the cost recorded on Langfuse generations |
| `LANGFUSE_*` | | tracing |

`.env` values may carry an inline comment after a blank (`CLICKHOUSE_PORT=443   # note`); quote a value
that contains ` #`.

## One database: ClickHouse Cloud

ClickHouse Cloud is the single source of truth. The API reads it, and the writers run against it with
`BP_STORAGE=cloud`, so planning sees what prod decided:

```bash
make pipeline-cloud                    # bp forecast + bp propose on Cloud: committed_orders() sees prod orders
make cloud ARGS="propose --no-llm"     # any bp command on Cloud (tune, backtest, approve list, ...)
BP_DATABASE=biscuitpilot_staging make pipeline-cloud   # rehearse on the staging database first
make serve-cloud ARGS="--port 8010"    # a local API on the Cloud data
```

- Writers migrate the database they write to (`db.init_schema()`), so a new migration reaches Cloud with the
  first writer run after it is merged: run `make db-migrate ARGS="--cloud"` deliberately first.
- Decisions and purchase orders are written by the API only (the human gate). `bp propose` on Cloud plans
  around the orders already placed; on a local copy it only sees the orders pulled with it.
- `bp db push` is for bootstrapping a new Cloud database and for staging rehearsals, not for publishing
  day-to-day results (see below).
- Local chDB is for dev and tests: `make pull-cloud` gives it the real data.

## Dev: local chDB

```bash
make pull-cloud  # Cloud -> local chDB (or make load: the public APIs + bp generate)
make pipeline    # bp forecast + bp propose, locally
make serve       # API on :8000
```

A chDB directory can be held by only one process at a time. A running `bp serve` blocks other `bp`
commands on the same directory. Use another `BP_CHDB_PATH`, or stop the API.

## Data is not versioned

ClickHouse is the source of truth, and the repo holds code, master seed data (`backend/biscuitpilot/master/`)
and generated contracts only:
- `make load` downloads the public data (Eurostat, FRED; raw answers cached in `backend/data/raw/`).
  `--offline` uses that cache only, and stops with a hint if it is empty: no data is ever invented.
- `make pull-cloud` (`bp db pull`) copies the prod database from ClickHouse Cloud into your local chDB,
  using the push rules in reverse: prod decisions (`approvals`, `purchase_orders`) stay in prod.
- `make data-snapshot` restores the exploration CSVs that used to be versioned in `real_data/`, byte
  for byte, from git history (`DATA_REF` in the Makefile), into `analysis/eurostat_exploration/`. Git
  ignores them there, along with `real_data/` and `datasets/`.

## Bootstrap and staging: `bp db push`

`bp db push` copies local chDB to a Cloud database. Use it to bootstrap one, or to fill the staging database
from a fresh pull:

```bash
make pull-cloud                                     # cloud biscuitpilot -> local
uv run --project backend bp db push --database biscuitpilot_staging   # local -> cloud staging
make push-cloud-dry                                 # what a push to prod would write, per table
make db-status ARGS=--cloud                         # schema version + row counts, local and cloud
```

Tables are pushed in `PUSH_POLICY` order: a plan (`plans`) lands after its proposals and results, so the API
never lists a plan whose rows are missing. Each table has one push rule (`PUSH_POLICY` in
`backend/biscuitpilot/dbadmin.py`):

| Rule | Tables | Effect on Cloud |
|---|---|---|
| `replace` | `sites`, `channels`, `materials`, `items`, `bom`, `suppliers`, `real_indices`, `supply_flows`, `period_features`, `sales`, `material_stock`, `open_orders` | The table becomes a copy of the local one. Rows load into `<table>__staging`, then `EXCHANGE TABLES` swaps it in, so the API never reads a half-loaded table. |
| `append` | `forecast_experiments`, `tuning_runs`, `frozen_configs`, `forecasts`, `backtests`, `procurement_proposals`, `plan_*`, `plans`, `external_signals`, `screening`, `agent_calls`, `fetched_series` | Only rows whose key is new are inserted. Nothing in the Cloud is deleted, so rows written by prod jobs are kept. |
| `skip` | `approvals`, `decisions`, `purchase_orders` | Never pushed. These are human decisions and the order outbox, written in prod only. |

A new table needs a rule: `bp db push` refuses a table that has none, and a test checks the list.
Pushing twice writes nothing new.

### Checking a push

After the first publication, two checks compared local and Cloud. Re-run them after any change to the
push or to the drivers:
- **Data:** per table, `count()` and `groupBitXor(cityHash64(*))` on both sides (`FINAL` for
  ReplacingMergeTree). Every table matched.
- **API:** every GET route served from Cloud (`BP_STORAGE=cloud`) returned the same JSON as from local
  chDB. Timestamps are always serialised with an explicit UTC offset (`views.utc_iso`), because
  clickhouse-connect returns naive UTC datetimes while chDB returns tz-aware ones.

## Schema migrations

- The schema lives in `backend/biscuitpilot/migrations/NNNN_name.sql`, where `{DB}` stands for the target
  database. Files are applied in order by `bp db migrate`, and by every writer through `db.init_schema()`.
  Each file is recorded with its checksum in `<db>.schema_migrations`.
- To change the schema, add a new numbered file. Never edit an applied one: `migrate` refuses it. Then run
  `make schema` and commit the regenerated `schemas/clickhouse.sql`.
- `bp db push` migrates the Cloud database before writing, and so does every writer run on Cloud. `bp serve`
  with `BP_STORAGE=cloud` migrates at startup, and exits if ClickHouse Cloud is unreachable.
- Databases created before the migrations existed upgrade in place. Files 0001 and 0002 are idempotent,
  and the result is identical to a fresh schema; this was checked on the real dev database.

## API serving and speed

- The API holds no lock on Cloud: requests and the queries inside one request run in parallel. The chDB lock
  (`db.LOCK`) and the 503 "database released" answers only exist on local chDB.
- The dashboard routes (`/api/overview`, `/demand`, `/materials`, `/materials/{id}`, `/suppliers`, `/proposals`,
  `/live-signals`) share one in-process snapshot (`views.SNAPSHOTS`), built with its ~15 queries in parallel.
  It is reused for `BP_SNAPSHOT_FRESH_S` seconds, then kept as long as a metadata query (`system.parts` of
  the tables it reads) says nothing changed, up to 5 minutes. Every write route and job rebuilds it.
- Read-your-writes: every read of decisions and orders (`approvals.get_row`, `approvals.proposals_df`, the
  company-scoped decision and purchase-order reads, snapshot rebuilds) runs with `select_sequential_consistency=1`
  (`db.fresh_reads()`, about 30 ms more per query). The POST response, an immediate execute and the GET that
  refreshes the UI all see the decision, whichever Cloud replica answers.
- `bp serve` listens on `$PORT` with `$WEB_CONCURRENCY` worker processes. Keep 1 worker unless the API is
  CPU-bound: jobs (`POST /api/variables`, `/api/discover`) live in one process, and their polling route may
  land on another worker. A write rebuilds the snapshot of its own worker only: the others see it after their
  next version check, within `BP_SNAPSHOT_FRESH_S` seconds.
- `make prod-check BASE=<url>` checks a deployed API with GET requests only: health (storage, schema version),
  every GET route with its time, and the Control Tower page-load burst in parallel, cold then warm.
- Latency is dominated by round trips to ClickHouse Cloud (region `europe-west2`, London): run the API in a
  European region.

## Deploy: Railway (API) and Vercel (UI)

The API service (Railway project `biscuitpilot-api`) is configured by `railway.json` at the repo root: build
`docker/backend.Dockerfile`, start `bp serve --host 0.0.0.0` (port from `$PORT`), health check
`/api/health`, restart on failure. It deploys with `railway up` from the repo root.

Railway variables: `BP_STORAGE=cloud`, `BP_DATABASE=biscuitpilot`, `CLICKHOUSE_*`, `MISTRAL_API_KEY`,
`HAI_API_KEY`, `LANGFUSE_*`, `PORT`, optionally `WEB_CONCURRENCY` and `BP_CORS_ORIGINS`. Region: EU West
(`railway scale eu-west=1 us-east=0`), next to ClickHouse Cloud.

The UI has two Vercel projects (team `axel-darmouni-s-projects`):

| Project | Env (Production) | Effect |
| --- | --- | --- |
| `biscuitpilot` | `API_ORIGIN=https://biscuitpilot-api-production.up.railway.app` | the browser calls the UI's own `/api`; `app/api/[...path]/route.ts` forwards to `API_ORIGIN` (no CORS) |
| `biscuitpilot-demo` | `NEXT_PUBLIC_USE_MOCKS=1` | in-memory mocks, no API |

`NEXT_PUBLIC_API_URL` (the browser calls the API directly) still works as a fallback when `API_ORIGIN` is
not set. All three are read at build time (`API_ORIGIN` also at run time by the proxy): redeploy after a
change. Put the Vercel functions in a European region too (Project Settings, Functions, e.g. `lhr1`).

## Docker

```bash
make docker-build   # docker/backend.Dockerfile + docker/frontend.Dockerfile
make up             # compose: API :8000 (reads ClickHouse Cloud), UI :3000
make down
```

- The backend image defaults to `BP_STORAGE=cloud`. Set `DOCKER_BP_STORAGE=local` to use an empty chDB
  volume instead.
- The UI image is built and run with `API_ORIGIN=http://backend:8000`: the browser only talks to the UI,
  whose `/api` proxies to the backend container.
- On Linux, torch comes from the PyTorch CPU index, so the image carries no CUDA libraries.

## CI (`.github/workflows/ci.yml`)

CI uses no secrets and never calls ClickHouse Cloud, Mistral or Langfuse. Jobs:
- backend: ruff and pytest, on a temporary chDB
- schema drift: `make schema-check`
- frontend: lint and build
- both Docker builds
- a report-only check of `frontend/lib/types.ts` against the API contract
