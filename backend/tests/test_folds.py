from datetime import date, timedelta

import pytest

from biscuitpilot import config
from biscuitpilot.forecast import folds
from biscuitpilot.forecast.folds import HoldoutAccessError, assert_tuning_allowed


def test_validation_folds_are_allowed():
    assert folds.validation_folds() == config.VALIDATION_DECISIONS
    for d in config.VALIDATION_DECISIONS:
        last = folds.last_forecast_week(d)
        assert last < config.HOLDOUT_DECISION


@pytest.mark.parametrize("d", [config.HOLDOUT_DECISION, config.HOLDOUT_DECISION + timedelta(weeks=1),
                               config.LIVE_DECISION, date(2025, 3, 10), date(2025, 6, 2)])
def test_holdout_and_late_decisions_raise(d):
    with pytest.raises(HoldoutAccessError):
        assert_tuning_allowed(d)


def test_non_fold_decision_raises():
    with pytest.raises(HoldoutAccessError):
        assert_tuning_allowed(date(2024, 6, 3))


def test_longer_horizon_reaching_holdout_raises():
    last_fold = max(config.VALIDATION_DECISIONS)
    assert_tuning_allowed(last_fold, config.HORIZON_WEEKS)
    with pytest.raises(HoldoutAccessError):
        assert_tuning_allowed(last_fold, config.HORIZON_WEEKS + 1)


def test_guard_holds_even_if_fold_list_is_tampered(monkeypatch):
    monkeypatch.setattr(config, "VALIDATION_DECISIONS", [*config.VALIDATION_DECISIONS, config.HOLDOUT_DECISION])
    with pytest.raises(HoldoutAccessError):
        folds.validation_folds()


def test_experiment_cli_has_no_way_to_pick_a_decision_week():
    from biscuitpilot.tuner import cli

    with pytest.raises(SystemExit):
        cli.main(["experiment", "--target", "demand", "--vars", "", "--decision", "2025-09-01"])


def test_evaluate_refuses_tampered_folds(monkeypatch, loaded_db):
    from biscuitpilot.tuner import cli

    monkeypatch.setattr(config, "VALIDATION_DECISIONS", [config.HOLDOUT_DECISION])
    with pytest.raises(HoldoutAccessError):
        cli.evaluate("demand", [])
