import pandas as pd

from biscuitpilot import config, db
from biscuitpilot.forecast import backtest, features, runner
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
    assert "hazelnut_frost" in list(enriched)  # announced before the holdout decision
    assert "port_strike" not in list(enriched)  # announced after it
    fc = db.query_df(
        "SELECT method, min(period) AS p0, count() AS n FROM {db}.forecasts "
        "WHERE kind = 'backtest' AND target = 'price' GROUP BY method"
    )
    n_series = len(features.series_ids_for("price"))
    assert len(fc) == 4 and (fc["n"] == n_series * config.HORIZON).all()
    assert (pd.to_datetime(fc["p0"]).dt.date == config.HOLDOUT_DECISION).all()
    # run counter: one backtest per window and context, even after re-tuning, unless --force
    cli.main(["freeze", "--target", "price", "--vars", "cocoa_price", "--why", "re-frozen"])
    capsys.readouterr()
    assert backtest.main(["backtest", "--target", "price", "--model", config.TIMESTRAL_TUNING_MODEL]) == 1
    assert "already backtested 1 time" in capsys.readouterr().out
    assert backtest.window_runs("price", config.HOLDOUT_DECISION) == 1


def test_seasonal_naive_uses_same_month_last_year(loaded_db):
    x = features.build_inputs("demand", [], config.HOLDOUT_DECISION, 4)
    p = backtest.seasonal_naive(x, "demand")["p50"]
    y = features.target_frame("demand", config.HISTORY_START, config.HOLDOUT_DECISION)
    last_year = config.add_periods(config.HOLDOUT_DECISION, -12)
    assert p[0, 0] == y.loc[pd.Timestamp(last_year), x["series_ids"][0]]


def test_live_forecast_runs(loaded_db, capsys):
    assert runner.main(["forecast", "--target", "volume", "--model", config.TIMESTRAL_TUNING_MODEL]) == 0
    fc = db.query_df(
        "SELECT count() AS n, min(period) AS p0 FROM {db}.forecasts WHERE kind = 'live' AND target = 'volume'"
    )
    assert fc["n"].iloc[0] == len(features.series_ids_for("volume")) * config.HORIZON
    assert pd.Timestamp(fc["p0"].iloc[0]).date() == config.LIVE_DECISION  # nowcast steps are dropped


def test_backtest_on_an_extra_window_keeps_the_holdout_rows(loaded_db, monkeypatch, capsys):
    from datetime import date

    cli.main(["experiment", "--target", "demand", "--vars", "", "--note", "baseline"])
    cli.main(["freeze", "--target", "demand", "--vars", "", "--why", "history only"])
    capsys.readouterr()
    before = db.query_df(
        "SELECT count() AS n FROM {db}.backtests WHERE decision_period = {d:Date}", {"d": config.HOLDOUT_DECISION}
    )["n"].iloc[0]
    assert (
        backtest.main(
            [
                "backtest",
                "--target",
                "demand",
                "--decision",
                "2024-06",
                "--model",
                config.TIMESTRAL_TUNING_MODEL,
                "--no-report",
            ]
        )
        == 1
    )  # overlaps a fold
    assert "validation fold" in capsys.readouterr().out
    assert (
        backtest.main(
            [
                "backtest",
                "--target",
                "demand",
                "--decision",
                "2024-03",
                "--model",
                config.TIMESTRAL_TUNING_MODEL,
                "--no-report",
            ]
        )
        == 0
    )
    bt = db.query_df(
        "SELECT method, decision_period FROM {db}.backtests WHERE target = 'demand' AND decision_period = {d:Date}",
        {"d": date(2024, 3, 1)},
    )
    assert set(bt["method"]) == set(backtest.METHODS)
    after = db.query_df(
        "SELECT count() AS n FROM {db}.backtests WHERE decision_period = {d:Date}", {"d": config.HOLDOUT_DECISION}
    )["n"].iloc[0]
    assert after == before
    fc = db.query_df(
        "SELECT min(period) AS p0, max(period) AS p1 FROM {db}.forecasts WHERE kind = 'backtest' "
        "AND decision_period = {d:Date}",
        {"d": date(2024, 3, 1)},
    )
    assert pd.Timestamp(fc["p0"].iloc[0]).date() == date(2024, 3, 1)
    assert pd.Timestamp(fc["p1"].iloc[0]).date() == date(2024, 8, 1)
