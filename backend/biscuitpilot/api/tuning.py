"""
Tuning runs (docs/API_CONTRACT.md "Evaluations and experiments"): GET /api/companies/{company_id}/tuning-runs.

One item per `bp tune` run: what the Vibe tuner froze, its validation score (the only score the agent saw)
next to the holdout score of that set (`bp eval`, run after the freeze), the baselines, and the run's cost.
Read from `tuning_runs` and `holdout_evals` through tuner/leaderboard.py (the same rows as
reports/leaderboard.md). Like experiments and backtests, tuning runs belong to the company the database was
seeded for. The rows are newest first; `ranked=true` orders them per target by holdout score instead.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from fastapi import APIRouter
from pydantic import Field

from ..tracing import ExitReason
from ..tuner import leaderboard
from . import schemas as s
from .resources import DEFAULT_LIMIT, Company, Limit, page

router = APIRouter(prefix="/companies")


class TuningMetric(StrEnum):
    WAPE = "wape"
    WQL = "wql"
    MASE = "mase"


class TuningRunSource(StrEnum):
    LIVE = "live"
    BACKFILL = "backfill"


class TuningRun(s.Response):
    session_id: str = Field(description="the `bp tune` run (Langfuse session)")
    target: s.ForecastTarget
    started_at: str = Field(description="UTC, YYYY-MM-DD HH:MM:SS")
    source: TuningRunSource = Field(description="live = recorded by `bp tune`; backfill = rebuilt from traces")
    history_start: date = Field(description="first context month the models read")
    metric: TuningMetric = Field(description="the run's tuning criterion; every score below is on it")
    min_gain: float = Field(description="margin a kept variable must gain")
    frozen_vars: list[str] = Field(description="variables frozen by the run (empty = history only)")
    val_score: float | None = Field(description="frozen set, mean over the validation folds (Timestral-28M)")
    val_baseline: float | None = Field(description="history only, same folds")
    val_gain: float | None = Field(description="val_baseline - val_score (positive = covariates help)")
    holdout_model: str | None = Field(description="model of the holdout eval (Timestral-209M by default)")
    holdout_score: float | None = Field(description="frozen set on the holdout window (never shown to the tuner)")
    holdout_history_only: float | None
    holdout_naive: float | None = Field(description="seasonal naive (same month last year) on the holdout")
    holdout_gain: float | None = Field(description="holdout_history_only - holdout_score")
    holdout_wape: float | None = Field(description="frozen set's holdout WAPE, whatever the run's metric")
    experiments: int
    turns: int | None = Field(description="Vibe assistant turns")
    duration_s: float | None
    cost_usd: float | None = Field(description="Mistral Large 4 cost of the run (token usage x list prices)")
    exit_reason: ExitReason
    margin_flags: int = Field(description="margin-rule violations at the freeze; -1 = not checked")
    margin_override: bool = Field(description="frozen with `bp freeze --override`")
    langfuse_url: str | None


class TuningRunCollection(s.Response):
    items: list[TuningRun]
    next_cursor: str | None


@router.get("/{company_id}/tuning-runs", response_model=TuningRunCollection)
def list_tuning_runs(
    company_id: Company,
    target: s.ForecastTarget | None = None,
    ranked: bool = False,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    items = leaderboard.rows(target.value if target else None)
    if ranked:
        items = leaderboard.ranked(items)
    return page(items, limit, cursor, target=target, ranked=ranked)
