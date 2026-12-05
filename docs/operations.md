# Operations

## Environment (`.env` at the repo root, never committed)

| Variable | Default | Role |
|---|---|---|
| `BP_STORAGE` | `local` | `local` = embedded chDB (`backend/data/chdb/`, dev and tests); `cloud` = ClickHouse Cloud (prod) |
| `BP_DATABASE` | `biscuitpilot` | database name, the same in both storages |
| `CLICKHOUSE_HOST`, `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD` | | ClickHouse Cloud service |
| `CLICKHOUSE_PORT` | `443` | HTTPS port; 8443 also works, unless the network blocks it |
| `BP_CORS_ORIGINS` | `http://localhost:3000` | comma-separated UI origins allowed by the API (`*.vercel.app` always allowed) |
| `MISTRAL_API_KEY`, `HAI_API_KEY` | | Mistral (Vibe, Large 4), H agent |
| `MISTRAL_PRICE_INPUT_PER_MTOK`, `MISTRAL_PRICE_CACHED_INPUT_PER_MTOK`, `MISTRAL_PRICE_OUTPUT_PER_MTOK` | `0.7`, `0.07`, `2.1` | Mistral Large 4 list prices in USD per million tokens, used for the cost recorded on Langfuse generations |
| `LANGFUSE_*` | | tracing |

## Dev: local chDB

```bash
make load        # bp load-eurostat + bp generate
make pipeline    # bp forecast + bp propose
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

## Prod: ClickHouse Cloud

Prod reads ClickHouse Cloud. Data is computed locally, then published:

```bash
make push-cloud-dry                        # what would be written, per table
make push-cloud                            # bp db push: local biscuitpilot -> cloud biscuitpilot
make db-status ARGS=--cloud                # schema version + row counts, local and cloud
make pull-cloud                            # the other way: cloud -> local (dev setup)
bp db push --database biscuitpilot_staging # rehearse on a scratch database first
```

Each table has one push rule (`PUSH_POLICY` in `backend/biscuitpilot/dbadmin.py`):

| Rule | Tables | Effect on Cloud |
|---|---|---|
| `replace` | `sites`, `channels`, `materials`, `items`, `bom`, `suppliers`, `real_indices`, `supply_flows`, `period_features`, `sales`, `material_stock`, `open_orders` | The table becomes a copy of the local one. Rows load into `<table>__staging`, then `EXCHANGE TABLES` swaps it in, so the API never reads a half-loaded table. |
| `append` | `forecast_experiments`, `tuning_runs`, `frozen_configs`, `forecasts`, `backtests`, `procurement_proposals`, `external_signals` | Only rows whose key is new are inserted. Nothing in the Cloud is deleted, so rows written by prod jobs are kept. |
| `skip` | `approvals`, `purchase_orders` | Never pushed. These are human decisions and the order outbox, written in prod only. |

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
- `bp db push` migrates the Cloud database before writing. `bp serve` with `BP_STORAGE=cloud` migrates at
  startup, and exits if ClickHouse Cloud is unreachable.
- Databases created before the migrations existed upgrade in place. Files 0001 and 0002 are idempotent,
  and the result is identical to a fresh schema; this was checked on the real dev database.

## Docker

```bash
make docker-build   # docker/backend.Dockerfile + docker/frontend.Dockerfile
make up             # compose: API :8000 (reads ClickHouse Cloud), UI :3000
make down
```

- The backend image defaults to `BP_STORAGE=cloud`. Set `DOCKER_BP_STORAGE=local` to use an empty chDB
  volume instead.
- `NEXT_PUBLIC_API_URL` is baked into the UI at build time (`PUBLIC_API_URL`, default
  `http://localhost:8000`). It must be reachable from the user's browser.
- On Linux, torch comes from the PyTorch CPU index, so the image carries no CUDA libraries.

## CI (`.github/workflows/ci.yml`)

CI uses no secrets and never calls ClickHouse Cloud, Mistral or Langfuse. Jobs:
- backend: ruff and pytest, on a temporary chDB
- schema drift: `make schema-check`
- frontend: lint and build
- both Docker builds
- a report-only check of `frontend/lib/types.ts` against the API contract
