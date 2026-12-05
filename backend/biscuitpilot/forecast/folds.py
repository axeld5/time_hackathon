"""
Validation folds and the holdout guard.

The tuner (Vibe) may only evaluate on `config.VALIDATION_DECISIONS`, and no forecast window of a
tuning fold may touch the holdout (`config.HOLDOUT_DECISION` onwards). Every tuning code path calls
`assert_tuning_allowed` before reading any data.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pandas as pd

from .. import config


class HoldoutAccessError(Exception):
    """Raised when a tuning/experiment code path tries to use a forbidden decision week."""


def as_date(d) -> date:
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    if isinstance(d, pd.Timestamp):
        return d.date()
    return date.fromisoformat(str(d)[:10])


def last_forecast_week(decision_week, horizon: int = config.HORIZON_WEEKS) -> date:
    return as_date(decision_week) + timedelta(weeks=horizon - 1)


def assert_tuning_allowed(decision_week, horizon: int = config.HORIZON_WEEKS) -> date:
    """Raise HoldoutAccessError unless `decision_week` is a validation fold whose whole forecast
    window (decision_week .. decision_week + horizon - 1 weeks) ends before the holdout."""
    d = as_date(decision_week)
    if horizon < 1:
        raise HoldoutAccessError(f"invalid horizon {horizon}")
    if d >= config.HOLDOUT_DECISION or last_forecast_week(d, horizon) >= config.HOLDOUT_DECISION:
        raise HoldoutAccessError(
            f"decision {d} + {horizon} weeks reaches the holdout ({config.HOLDOUT_DECISION}); "
            "tuning may only use the validation folds")
    if d not in config.VALIDATION_DECISIONS:
        raise HoldoutAccessError(
            f"decision {d} is not a validation fold {[str(x) for x in config.VALIDATION_DECISIONS]}")
    return d


def validation_folds(horizon: int = config.HORIZON_WEEKS) -> list[date]:
    """All validation decision weeks, each checked against the holdout guard."""
    return [assert_tuning_allowed(d, horizon) for d in config.VALIDATION_DECISIONS]


def earliest_fold() -> date:
    return min(config.VALIDATION_DECISIONS)


def fold_windows(horizon: int = config.HORIZON_WEEKS) -> list[dict]:
    return [{"fold": str(d), "first_week": str(d), "last_week": str(last_forecast_week(d, horizon))}
            for d in validation_folds(horizon)]
