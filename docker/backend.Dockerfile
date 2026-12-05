# syntax=docker/dockerfile:1
# BiscuitPilot API. Build from the repo root:  docker build -f docker/backend.Dockerfile .
# Prod defaults to ClickHouse Cloud (BP_STORAGE=cloud): `bp serve` refuses to start without its settings.

FROM python:3.12-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app/backend
# dependencies first (cached layer), then the project
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev

FROM python:3.12-slim
RUN useradd --create-home --uid 1000 bp
WORKDIR /app
COPY --from=build /app/backend /app/backend
# offline fallback of `bp load-eurostat` and the committed variables report
COPY datasets/ /app/datasets/
COPY reports/ /app/reports/
ENV PATH=/app/backend/.venv/bin:$PATH \
    BP_STORAGE=cloud \
    HF_HOME=/app/.cache/huggingface \
    HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
    PYTHONUNBUFFERED=1
RUN mkdir -p /app/backend/data /app/.cache/huggingface && chown -R bp /app/backend/data /app/.cache /app/reports
USER bp
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import sys, urllib.request; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/api/health').status != 200)"
CMD ["bp", "serve", "--host", "0.0.0.0", "--port", "8000"]
