from biscuitpilot import backtest, config, db
from biscuitpilot.forecast import runner
from biscuitpilot.tuner import cli


def test_backtest_writes_four_methods(loaded_db, monkeypatch, capsys):
    monkeypatch.setattr(config, "TIMESTRAL_FINAL_MODEL", config.TIMESTRAL_TUNING_MODEL)
    cli.main(["experiment", "--target", "demand", "--vars", "christmas_season", "--note", "x"])
    cli.main(["freeze", "--target", "demand", "--vars", "christmas_season", "--why", "kept christmas"])
    capsys.readouterr()
    assert backtest.main(["backtest", "--target", "demand", "--model", config.TIMESTRAL_TUNING_MODEL]) == 0
    bt = db.query_df("SELECT method, vars FROM {db}.backtests WHERE target = 'demand'")
    assert set(bt["method"]) == set(backtest.METHODS)
    enriched = bt[bt["method"] == "timestral_enriched"]["vars"].iloc[0]
    assert "festival_cornouaille" in list(enriched)            # announced before the holdout decision
    fc = db.query_df("SELECT method, min(week) AS w0, count() AS n FROM {db}.forecasts "
                     "WHERE kind = 'backtest' GROUP BY method")
    assert len(fc) == 4 and (fc["n"] == 5 * config.HORIZON_WEEKS).all()
    # one backtest per frozen config
    assert backtest.main(["backtest", "--target", "demand", "--model", config.TIMESTRAL_TUNING_MODEL]) == 1


def test_seasonal_naive_uses_last_year(loaded_db):
    from biscuitpilot.forecast import features
    x = features.build_inputs("demand", [], config.HOLDOUT_DECISION, 4)
    p = backtest.seasonal_naive(x, "demand")["p50"]
    y = features.target_frame("demand", config.HISTORY_START, config.HOLDOUT_DECISION)
    import pandas as pd
    assert p[0, 0] == y.loc[pd.Timestamp("2024-09-02"), x["series_ids"][0]]


def test_live_forecast_runs(loaded_db, capsys):
    assert runner.main(["forecast", "--target", "volume", "--model", config.TIMESTRAL_TUNING_MODEL]) == 0
    fc = db.query_df("SELECT count() AS n, min(week) AS w0 FROM {db}.forecasts WHERE kind = 'live' AND target = 'volume'")
    assert fc["n"].iloc[0] == len(config.SUPPLIERS) * config.HORIZON_WEEKS
