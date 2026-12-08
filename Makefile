# Riskstral: every day-to-day command. `make` (or `make help`) lists them.
# Backend commands run through uv from backend/; configuration comes from the repo-root .env.

SHELL := /bin/bash
.DEFAULT_GOAL := help

BP      := uv run --project backend bp
IN_BACK := cd backend &&
API_URL ?= http://127.0.0.1:8000
ARGS    ?=
CLOUD   := BP_STORAGE=cloud
# `make prod-check` target (read-only GETs): the prod API by default
BASE    ?= https://riskstral-api-production.up.railway.app
# last commit of main that versioned the data files (real_data/*.csv); they stay in git history
DATA_REF  ?= 195b38adead7f1f4840d1ca3b3feb482b9e6e3a9
DATA_DIR  ?= analysis/eurostat_exploration

.PHONY: help install lint format test check schema schema-check contract-frontend \
        db-migrate db-status load pipeline pipeline-cloud cloud push-cloud-dry push-cloud pull-cloud data-snapshot \
        serve serve-cloud prod-check frontend-dev dev loop eval leaderboard docker-build up down clean

help: ## List the targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# ---------------------------------------------------------------- setup and quality
install: ## Install backend (uv), contract tooling and frontend dependencies
	$(IN_BACK) uv sync
	npm --prefix schemas ci
	npm --prefix frontend ci
	@test -f .env || (cp .env.example .env && echo "created .env from .env.example: fill in the keys")

lint: ## Ruff lint + format check
	$(IN_BACK) uv run ruff check . && uv run ruff format --check .

format: ## Ruff autofix + format
	$(IN_BACK) uv run ruff check --fix . && uv run ruff format .

test: ## Backend tests (local chDB in a temp dir; no Mistral or Langfuse calls)
	$(IN_BACK) uv run pytest -q

check: lint test schema-check ## Everything CI blocks on

# ---------------------------------------------------------------- contracts
schema: ## Regenerate schemas/: clickhouse.sql, openapi.json, api.gen.ts
	$(BP) db dump-schema
	$(BP) openapi
	npm --prefix schemas run -s gen
	cp schemas/api.gen.ts frontend/lib/contract/api.gen.ts

schema-check: ## Fail if anything in schemas/ is stale
	$(BP) db dump-schema --check
	$(BP) openapi --check
	npm --prefix schemas run -s gen
	@git diff --exit-code -- schemas/api.gen.ts || (echo "schemas/api.gen.ts is stale: run make schema" && exit 1)
	@cmp -s schemas/api.gen.ts frontend/lib/contract/api.gen.ts || (echo "frontend/lib/contract/api.gen.ts is stale: run make schema" && exit 1)

contract-frontend: ## Type-check frontend/lib/types.ts against the generated API types
	npm --prefix schemas run -s check-frontend

# ---------------------------------------------------------------- database
db-migrate: ## Apply pending migrations to local chDB (ARGS=--cloud for ClickHouse Cloud)
	$(BP) db migrate $(ARGS)

db-status: ## Schema version and row counts (ARGS=--cloud to compare with ClickHouse Cloud)
	$(BP) db status $(ARGS)

# ---------------------------------------------------------------- data and pipeline
# ClickHouse Cloud is the single shared database: the *-cloud targets write to it (BP_DATABASE, default
# biscuitpilot = prod; BP_DATABASE=biscuitpilot_staging to rehearse). Local chDB is for dev and tests.
load: ## Load the real public data (Eurostat, FRED) then generate the synthetic company layer (local chDB)
	$(BP) load-eurostat $(ARGS)
	$(BP) generate

pipeline: ## Live forecast + purchase proposals on local chDB (dev; tuning stays manual: `make loop` costs LLM calls)
	$(BP) forecast
	$(BP) propose $(ARGS)

pipeline-cloud: ## Live forecast + purchase proposals on ClickHouse Cloud: planning sees prod decisions and orders
	$(CLOUD) $(BP) forecast
	$(CLOUD) $(BP) propose $(ARGS)

cloud: ## Any bp command on ClickHouse Cloud, e.g. make cloud ARGS="approve list" or ARGS="propose --no-llm"
	$(CLOUD) $(BP) $(ARGS)

# ---------------------------------------------------------------- tuning loop (Vibe + Mistral Large 4)
LOOP_ARGS ?= --targets demand,price,volume --parallel --max-turns 45 --time-limit 1500 --max-price 1

loop: ## Tuning loop (LLM cost!): screen-vars if stale, Vibe tune per target, holdout eval, reports (LOOP_ARGS=...)
	$(BP) loop $(LOOP_ARGS)

H ?= 6
M ?= 28M
C ?=
PROTOCOL = h$(H)-$(M)$(if $(C),-c$(C))
protocol-loop: ## Tuning loop under another protocol on its own chDB copy (LLM cost!): make protocol-loop H=3 M=209M [C=12] LOOP_ARGS=...
	cd backend && export BP_HORIZON=$(H) BP_TUNING_MODEL=$(M) BP_CONTEXT=$(C) BP_CHDB_PATH=$(CURDIR)/backend/data/chdb-$(PROTOCOL) && \
	  { test -d data/chdb-$(PROTOCOL) || uv run bp db protocol-copy; } && uv run bp loop $(LOOP_ARGS)

eval: ## Holdout score of the frozen configs with Timestral-209M (ARGS="--target T --vars a,b --model 28M")
	$(BP) eval $(ARGS)

leaderboard: ## reports/leaderboard.md + .csv: every tuning run, validation vs holdout, cost
	$(BP) leaderboard $(ARGS)

push-cloud-dry: ## Show what `make push-cloud` would write
	$(BP) db push --dry-run $(ARGS)

push-cloud: ## Copy local chDB to ClickHouse Cloud (bootstrap / staging only); decisions and POs are never touched
	$(BP) db push $(ARGS)

pull-cloud: ## Copy ClickHouse Cloud into the local database (dev setup: real data without the public APIs)
	$(BP) db pull $(ARGS)

data-snapshot: ## Restore the data CSVs removed from git (real_data/*.csv at DATA_REF) into DATA_DIR (ignored)
	@git cat-file -e $(DATA_REF) 2>/dev/null || git fetch origin $(DATA_REF)
	@mkdir -p $(DATA_DIR)
	@for f in $$(git ls-tree --name-only $(DATA_REF) real_data/ | grep '\.csv$$'); do \
		git show $(DATA_REF):$$f > $(DATA_DIR)/$$(basename $$f) && echo "restored $(DATA_DIR)/$$(basename $$f)"; \
	done

# ---------------------------------------------------------------- run
serve: ## API on http://127.0.0.1:8000/api (local chDB)
	$(BP) serve $(ARGS)

serve-cloud: ## API on http://127.0.0.1:8000/api, reading ClickHouse Cloud (ARGS="--port 8010" etc.)
	$(CLOUD) $(BP) serve $(ARGS)

prod-check: ## Read-only smoke + latency check of a deployed API: make prod-check BASE=<url> (default: prod)
	python3 scripts/prod_check.py --base $(BASE) $(ARGS)

frontend-dev: ## Next.js dev server on :3000; its /api proxies to API_URL (default the local API)
	API_ORIGIN=$(API_URL) npm --prefix frontend run dev

dev: ## API + frontend together (Ctrl-C stops both)
	@trap 'kill 0' EXIT; $(BP) serve & API_ORIGIN=$(API_URL) npm --prefix frontend run dev; wait

# ---------------------------------------------------------------- docker
docker-build: ## Build the backend and frontend images
	docker compose build

up: ## Start backend + frontend containers (reads .env)
	docker compose up -d
	@echo "API http://localhost:8000/api/health   UI http://localhost:3000"

down: ## Stop the containers
	docker compose down

clean: ## Remove caches (keeps backend/data: the local database and raw downloads)
	find backend -name __pycache__ -type d -prune -exec rm -rf {} +
	rm -rf backend/.pytest_cache backend/.ruff_cache
