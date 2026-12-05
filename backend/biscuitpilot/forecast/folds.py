"""
Validation folds and the holdout guard.

The tuner (Vibe) may only evaluate on `config.VALIDATION_DECISIONS`, and no forecast window of a
tuning fold may touch the holdout (`config.HOLDOUT_DECISION` onwards). Every tuning code path calls
`assert_tuning_allowed` before reading any data.
"""

from __future__ import annotations

from datetime import date, datetime

import pandas as pd

from .. import config


class HoldoutAccessError(Exception):
    """Raised when a tuning/experiment code path tries to use a forbidden decision period."""


def as_date(d) -> date:
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    if isinstance(d, pd.Timestamp):
        return d.date()
    return date.fromisoformat(str(d)[:10])


def last_forecast_period(decision, horizon: int = config.HORIZON) -> date:
    return config.add_periods(as_date(decision), horizon - 1)


def assert_tuning_allowed(decision, horizon: int = config.HORIZON) -> date:
    """Raise HoldoutAccessError unless `decision` is a validation fold whose whole forecast window
    (decision .. decision + horizon - 1 periods) ends before the holdout."""
    d = as_date(decision)
    if horizon < 1:
        raise HoldoutAccessError(f"invalid horizon {horizon}")
    if d >= config.HOLDOUT_DECISION or last_forecast_period(d, horizon) >= config.HOLDOUT_DECISION:
        raise HoldoutAccessError(
            f"decision {d} + {horizon} {config.PERIOD_NAME}s reaches the holdout ({config.HOLDOUT_DECISION}); "
            "tuning may only use the validation folds")
    if d not in config.VALIDATION_DECISIONS:
        raise HoldoutAccessError(
            f"decision {d} is not a validation fold {[str(x) for x in config.VALIDATION_DECISIONS]}")
    return d


def validation_folds(horizon: int = config.HORIZON) -> list[date]:
    """All validation decision periods, each checked against the holdout guard."""
    return [assert_tuning_allowed(d, horizon) for d in config.VALIDATION_DECISIONS]


def earliest_fold() -> date:
    return min(config.VALIDATION_DECISIONS)


def fold_windows(horizon: int = config.HORIZON) -> list[dict]:
    return [{"fold": str(d), "first_period": str(d), "last_period": str(last_forecast_period(d, horizon))}
            for d in validation_folds(horizon)]


class BacktestWindowError(ValueError):
    """Raised when a backtest decision would score periods the tuner was scored on."""


def _overlaps(a: date, b: date, horizon: int) -> bool:
    return a <= last_forecast_period(b, horizon) and b <= last_forecast_period(a, horizon)


def assert_backtest_allowed(decision, horizon: int = config.HORIZON, targets=None) -> date:
    """A backtest decision is either the frozen holdout (config.HOLDOUT_DECISION) or an extra window that

    - scores no period of any validation fold window (those scores drove the tuner's choices) nor of the
      holdout window (kept for its own backtest);
    - leaves every target at least SEASON_LENGTH periods of published context after HISTORY_START (so the
      seasonal naive and the MASE scale exist), given each target's publication lag.
    Everything is computed from config, nothing is specific to a date."""
    d = as_date(decision)
    if d != config.period_of(d):
        raise BacktestWindowError(f"decision {d} is not the first day of a {config.PERIOD_NAME}")
    if d == config.HOLDOUT_DECISION:
        return d
    hit = [str(f) for f in config.VALIDATION_DECISIONS if _overlaps(d, f, horizon)]
    if hit:
        raise BacktestWindowError(f"window {d}..{last_forecast_period(d, horizon)} overlaps the validation "
                                  f"fold(s) {hit} used by the tuner")
    if _overlaps(d, config.HOLDOUT_DECISION, horizon):
        raise BacktestWindowError(f"window {d}..{last_forecast_period(d, horizon)} overlaps the holdout window "
                                  f"from {config.HOLDOUT_DECISION}")
    for t in targets or config.TARGETS:
        n = config.periods_between(config.HISTORY_START, config.add_periods(d, -config.target_lag(t)))
        if n < config.SEASON_LENGTH:
            raise BacktestWindowError(f"{t}: only {n} {config.PERIOD_NAME}s of published context before {d} "
                                      f"(need {config.SEASON_LENGTH} from {config.HISTORY_START})")
    return d


def earlier_backtest_decisions(horizon: int = config.HORIZON) -> list[date]:
    """Every decision before the first validation fold that passes `assert_backtest_allowed`."""
    out, d = [], config.HISTORY_START
    while d < min(config.VALIDATION_DECISIONS):
        try:
            out.append(assert_backtest_allowed(d, horizon))
        except BacktestWindowError:
            pass
        d = config.add_periods(d, 1)
    return out
