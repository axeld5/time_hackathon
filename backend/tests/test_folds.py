from datetime import date

import pytest

from biscuitpilot import config
from biscuitpilot.forecast import folds
from biscuitpilot.forecast.folds import HoldoutAccessError, assert_tuning_allowed


def test_period_helpers():
    assert config.period_of(date(2026, 11, 17)) == date(2026, 11, 1)
    assert config.add_periods(date(2026, 11, 1), 2) == date(2027, 1, 1)
    assert config.add_periods(date(2026, 3, 1), -3) == date(2025, 12, 1)
    assert config.periods_between(date(2023, 1, 1), date(2024, 1, 1)) == 12
    assert config.periods(date(2026, 11, 1), 3) == [date(2026, 11, 1), date(2026, 12, 1), date(2027, 1, 1)]
    assert config.SEASON_LENGTH == 12 and config.HORIZON == 6


def test_validation_folds_are_allowed():
    assert folds.validation_folds() == config.VALIDATION_DECISIONS
    for d in config.VALIDATION_DECISIONS:
        assert folds.last_forecast_period(d) < config.HOLDOUT_DECISION


@pytest.mark.parametrize("d", [config.HOLDOUT_DECISION, config.add_periods(config.HOLDOUT_DECISION, 1),
                               config.LIVE_DECISION, date(2025, 10, 1), date(2025, 12, 1)])
def test_holdout_and_late_decisions_raise(d):
    with pytest.raises(HoldoutAccessError):
        assert_tuning_allowed(d)


def test_non_fold_decision_raises():
    with pytest.raises(HoldoutAccessError):
        assert_tuning_allowed(date(2024, 6, 1))


def test_longer_horizon_reaching_holdout_raises():
    last_fold = max(config.VALIDATION_DECISIONS)
    assert_tuning_allowed(last_fold, config.HORIZON)
    with pytest.raises(HoldoutAccessError):
        assert_tuning_allowed(last_fold, config.HORIZON + 1)


def test_guard_holds_even_if_fold_list_is_tampered(monkeypatch):
    monkeypatch.setattr(config, "VALIDATION_DECISIONS", [*config.VALIDATION_DECISIONS, config.HOLDOUT_DECISION])
    with pytest.raises(HoldoutAccessError):
        folds.validation_folds()


def test_experiment_cli_has_no_way_to_pick_a_decision():
    from biscuitpilot.tuner import cli

    with pytest.raises(SystemExit):
        cli.main(["experiment", "--target", "demand", "--vars", "", "--decision", "2026-03-01"])


def test_evaluate_refuses_tampered_folds(monkeypatch, loaded_db):
    from biscuitpilot.tuner import cli

    monkeypatch.setattr(config, "VALIDATION_DECISIONS", [config.HOLDOUT_DECISION])
    with pytest.raises(HoldoutAccessError):
        cli.evaluate("demand", [])


def test_backtest_guard_is_computed_from_config(monkeypatch):
    from biscuitpilot.forecast.folds import BacktestWindowError, assert_backtest_allowed, earlier_backtest_decisions

    assert assert_backtest_allowed(config.HOLDOUT_DECISION) == config.HOLDOUT_DECISION
    assert earlier_backtest_decisions() == [date(2024, 3, 1)]           # with HISTORY_START 2023-01
    assert_backtest_allowed(date(2024, 3, 1))
    with pytest.raises(BacktestWindowError, match="validation fold"):
        assert_backtest_allowed(date(2024, 4, 1))                         # window reaches the 2024-09 fold
    with pytest.raises(BacktestWindowError, match="context"):
        assert_backtest_allowed(date(2024, 2, 1))                         # volume: 11 months of context
    with pytest.raises(BacktestWindowError, match="holdout"):
        assert_backtest_allowed(config.add_periods(config.HOLDOUT_DECISION, 1))
    monkeypatch.setattr(config, "HISTORY_START", date(2022, 1, 1))       # longer history: more windows
    assert earlier_backtest_decisions()[0] == date(2023, 3, 1) and date(2024, 3, 1) in earlier_backtest_decisions()
