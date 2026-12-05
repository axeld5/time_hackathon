"""The variables report: every candidate with its status, deltas and the frozen rationale."""

import pandas as pd

from biscuitpilot import config, report
from biscuitpilot.tuner import cli


def test_report_lists_studied_and_retained_variables(loaded_db, tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("BP_METRIC", raising=False)
    for vars_ in ("", "matched_sector_fr", "own_unit_price"):
        assert cli.main(["experiment", "--target", "volume", "--vars", vars_, "--note", "report test"]) == 0
    assert cli.main(["freeze", "--target", "volume", "--vars", "matched_sector_fr",
                     "--why", "kept: matched_sector_fr; dropped: own_unit_price"]) == 0
    capsys.readouterr()
    path = report.write(tmp_path)
    md = path.read_text()
    assert "## demand" in md and "## price" in md and "## volume" in md
    assert "kept: matched_sector_fr; dropped: own_unit_price" in md
    assert "Tuning criterion**: `mase`" in md
    df = pd.read_csv(tmp_path / "variables.csv")
    vol = df[df["target"] == "volume"].set_index("name")
    assert vol.loc["matched_sector_fr", "status"] == "retained"
    assert vol.loc["own_unit_price", "status"] == "dropped"
    assert vol.loc["matched_sector_origin", "status"] == "not tried"
    assert bool(vol.loc["matched_sector_origin", "per_series"]) and not bool(vol.loc["weekdays", "per_series"])
    assert vol.loc["matched_sector_fr", "n_experiments"] >= 1
    assert pd.notna(vol.loc["matched_sector_fr", "best_delta_mase"])
    assert vol.loc["matched_sector_fr", "frozen_metric"] == "mase"
    assert {"frozen_config_trace", "tuner_run_trace"} <= set(df.columns)     # empty: tracing is off in tests
    price = df[df["target"] == "price"].set_index("name")
    assert "hazelnut_frost" in price.index                       # discovered signal listed
    assert set(df.columns) >= {"best_delta_wape", "best_delta_wql", "best_delta_mase", "description", "source"}


def test_report_includes_backtest_windows(loaded_db, tmp_path):
    from datetime import date, datetime

    from biscuitpilot import db

    rows = [{"run_id": f"bt-report-{d}", "target": "price", "method": m, "decision_period": d, "wape": 0.2,
             "bias": 0.0, "coverage": 0.8, "wql": 0.15, "mase": 0.9, "vars": [], "created_at": datetime(2001, 1, 1)}
            for d in (config.HOLDOUT_DECISION, date(2024, 3, 1)) for m in ("seasonal_naive", "timestral_vibe")]
    db.insert_df("backtests", pd.DataFrame(rows))
    path = report.write(tmp_path, ["price", "demand"])
    md = path.read_text()
    assert f"Decision {str(config.HOLDOUT_DECISION)[:7]}" in md and "frozen holdout" in md
    assert "Decision 2024-03" in md and "extra window before the validation folds" in md
    bt = pd.read_csv(tmp_path / "backtests.csv")
    assert set(bt["method"]) >= {"seasonal_naive", "timestral_vibe"}


def test_cli_entry_point(loaded_db, tmp_path, capsys):
    assert report.main(["variables-report", "--out", str(tmp_path), "--target", "demand"]) == 0
    assert (tmp_path / "variables.md").exists() and (tmp_path / "variables.csv").exists()
