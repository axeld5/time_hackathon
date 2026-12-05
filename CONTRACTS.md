# Contracts

Moved to [`docs/contracts.md`](docs/contracts.md). The shapes are now generated and checked in CI:

- ClickHouse tables: [`schemas/clickhouse.sql`](schemas/clickhouse.sql) (from `backend/biscuitpilot/migrations/`)
- HTTP API: [`schemas/openapi.json`](schemas/openapi.json) and TypeScript types
  [`schemas/api.gen.ts`](schemas/api.gen.ts) (from `backend/biscuitpilot/api/schemas.py`)
