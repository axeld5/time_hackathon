import pandas as pd

from biscuitpilot import backtest, config, db
from biscuitpilot.forecast import features, runner
from biscuitpilot.tuner import cli


def test_backtest_writes_four_methods(loaded_db, monkeypatch, capsys):
    monkeypatch.setattr(config, "TIMESTRAL_FINAL_MODEL", config.TIMESTRAL_TUNING_MODEL)
    cli.main(["experiment", "--target", "price", "--vars", "cocoa_price", "--note", "x"])
    cli.main(["freeze", "--target", "price", "--vars", "cocoa_price", "--why", "kept cocoa"])
    capsys.readouterr()
    assert backtest.main(["backtest", "--target", "price", "--model", config.TIMESTRAL_TUNING_MODEL]) == 0
    bt = db.query_df("SELECT method, vars, mase FROM {db}.backtests WHERE target = 'price'")
    assert set(bt["method"]) == set(backtest.METHODS)
    enriched = bt[bt["method"] == "timestral_enriched"]["vars"].iloc[0]
    assert "hazelnut_frost" in list(enriched)               # announced before the holdout decision
    assert "port_strike" not in list(enriched)              # announced after it
    fc = db.query_df("SELECT method, min(period) AS p0, count() AS n FROM {db}.forecasts "
                     "WHERE kind = 'backtest' AND target = 'price' GROUP BY method")
    n_series = len(features.series_ids_for("price"))
    assert len(fc) == 4 and (fc["n"] == n_series * config.HORIZON).all()
    assert (pd.to_datetime(fc["p0"]).dt.date == config.HOLDOUT_DECISION).all()
    # one backtest per frozen config
    assert backtest.main(["backtest", "--target", "price", "--model", config.TIMESTRAL_TUNING_MODEL]) == 1


def test_seasonal_naive_uses_same_month_last_year(loaded_db):
    x = features.build_inputs("demand", [], config.HOLDOUT_DECISION, 4)
    p = backtest.seasonal_naive(x, "demand")["p50"]
    y = features.target_frame("demand", config.HISTORY_START, config.HOLDOUT_DECISION)
    last_year = config.add_periods(config.HOLDOUT_DECISION, -12)
    assert p[0, 0] == y.loc[pd.Timestamp(last_year), x["series_ids"][0]]


def test_live_forecast_runs(loaded_db, capsys):
    assert runner.main(["forecast", "--target", "volume", "--model", config.TIMESTRAL_TUNING_MODEL]) == 0
    fc = db.query_df("SELECT count() AS n, min(period) AS p0 FROM {db}.forecasts WHERE kind = 'live' AND target = 'volume'")
    assert fc["n"].iloc[0] == len(features.series_ids_for("volume")) * config.HORIZON
    assert pd.Timestamp(fc["p0"].iloc[0]).date() == config.LIVE_DECISION      # nowcast steps are dropped
