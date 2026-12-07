"""The variables report: every candidate with its status, deltas and the frozen rationale."""

import pandas as pd

from biscuitpilot import config
from biscuitpilot.forecast import report
from biscuitpilot.tuner import cli


def test_report_lists_studied_and_retained_variables(loaded_db, tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("BP_METRIC", raising=False)
    for vars_ in ("", "matched_sector_fr", "own_unit_price"):
        assert cli.main(["experiment", "--target", "volume", "--vars", vars_, "--note", "report test"]) == 0
    assert (
        cli.main(
            [
                "freeze",
                "--target",
                "volume",
                "--vars",
                "matched_sector_fr",
                "--why",
                "kept: matched_sector_fr; dropped: own_unit_price",
                "--override",
                "report test: the fixture data has no real signal",
            ]
        )
        == 0
    )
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
    assert {"frozen_config_trace", "tuner_run_trace"} <= set(df.columns)  # empty: tracing is off in tests
    price = df[df["target"] == "price"].set_index("name")
    assert "hazelnut_frost" in price.index  # discovered signal listed
    assert set(df.columns) >= {"best_delta_wape", "best_delta_wql", "best_delta_mase", "description", "source"}


def test_report_includes_backtest_windows(loaded_db, tmp_path):
    from datetime import date, datetime

    from biscuitpilot import db

    rows = [
        {
            "run_id": f"bt-report-{d}",
            "target": "price",
            "method": m,
            "decision_period": d,
            "wape": 0.2,
            "bias": 0.0,
            "coverage": 0.8,
            "wql": 0.15,
            "mase": 0.9,
            "vars": [],
            "created_at": datetime(2001, 1, 1),
        }
        for d in (config.HOLDOUT_DECISION, date(2024, 3, 1))
        for m in ("seasonal_naive", "timestral_vibe")
    ]
    rows = [{**r, "history_start": config.HISTORY_START} for r in rows]
    db.insert_df("backtests", pd.DataFrame(rows))
    path = report.write(tmp_path, ["price", "demand"])
    md = path.read_text()
    assert f"Decision {str(config.HOLDOUT_DECISION)[:7]}" in md and "final holdout" in md
    assert "Decision 2024-03" in md and "extra window" in md
    bt = pd.read_csv(tmp_path / "backtests.csv")
    assert set(bt["method"]) >= {"seasonal_naive", "timestral_vibe"}


def test_cli_entry_point(loaded_db, tmp_path, capsys):
    assert report.main(["variables-report", "--out", str(tmp_path), "--target", "demand"]) == 0
    assert (tmp_path / "variables.md").exists() and (tmp_path / "variables.csv").exists()


def test_previous_context_is_kept_as_previous_run(loaded_db, tmp_path, monkeypatch):
    """Experiments of another context length never feed the current baseline; the report shows them as
    the previous run and compares the backtests."""
    from datetime import date, datetime

    from biscuitpilot import db

    old = date(2023, 1, 1)
    assert old != config.HISTORY_START
    exps = [
        {
            "run_id": f"exp-old-{v}",
            "ts": datetime(2001, 1, 1),
            "target": "price",
            "fold": f,
            "vars": vs,
            "wape": w,
            "bias": 0.0,
            "coverage": 0.8,
            "note": "old",
            "agent": "vibe",
            "langfuse_trace_id": "",
            "wql": w,
            "mase": w * 4,
            "history_start": old,
        }
        for v, vs, w in (("base", [], 0.5), ("cocoa", ["cocoa_price"], 0.4))
        for f in config.VALIDATION_DECISIONS
    ]
    db.insert_df("forecast_experiments", pd.DataFrame(exps))
    assert all(r["run_id"] not in ("exp-old-base", "exp-old-cocoa") for r in cli.runs("price"))
    assert {r["run_id"] for r in cli.runs("price", old)} == {"exp-old-base", "exp-old-cocoa"}
    md = report.write(tmp_path, ["price"]).read_text()
    assert "Previous run: history from 2023-01" in md and "Current context: history from" in md
    assert "Validation folds, by context start" in md and "Backtest runs per window" in md
    df = pd.read_csv(tmp_path / "variables.csv")
    prev = df[(df["context"] == "previous") & (df["name"] == "cocoa_price")]
    assert len(prev) == 1 and abs(prev["best_delta_wape"].iloc[0] + 0.1) < 1e-9


def test_report_lists_screened_catalogue_and_previous_configs(loaded_db, tmp_path, capsys, monkeypatch):
    from datetime import datetime

    from biscuitpilot import db, screening

    monkeypatch.delenv("BP_METRIC", raising=False)
    screening.run("volume", top_k=4)
    top = screening.latest("volume")
    cand = top[(top["scope"] == "hazelnuts") & (top["rank"] == 1)]["name"].iloc[0] + "@hazelnuts"
    assert cli.main(["experiment", "--target", "volume", "--vars", cand, "--note", "catalogue candidate"]) == 0
    capsys.readouterr()
    now = datetime(2030, 1, 1)
    for i, vars_ in enumerate(([], [cand])):
        db.insert_df(
            "tuning_runs",
            pd.DataFrame(
                [
                    {
                        "session_id": f"tune-report-{i}",
                        "target": "volume",
                        "trace_id": "",
                        "metric": "mase",
                        "min_gain": 0.01,
                        "agent_model": "m",
                        "tuning_model": "t",
                        "frozen_vars": vars_,
                        "experiments": 3,
                        "returncode": 0,
                        "started_at": now.replace(hour=i),
                        "finished_at": now.replace(hour=i, minute=5),
                        "history_start": config.HISTORY_START,
                        "rationale": f"config {i}",
                        "h_calls": i,
                    }
                ]
            ),
        )
    md = report.write(tmp_path, ["volume"]).read_text()
    assert "Candidate catalogue and pre-screening" in md and "data before 2024-09 only" in md
    assert "Frozen configs of this context" in md and "Current vs previous config" in md
    scr = pd.read_csv(tmp_path / "screening.csv")
    assert set(scr["scope"]) >= {"all", "hazelnuts"} and (scr.groupby("scope")["rank"].max() <= 4).all()
    assert scr.set_index("name").loc[cand, "status"] in ("dropped", "retained")
    cfg = pd.read_csv(tmp_path / "frozen_configs.csv")
    assert list(cfg["config"]) == ["previous", "current"]
    var = pd.read_csv(tmp_path / "variables.csv")
    row = var[(var["target"] == "volume") & (var["name"] == cand)]
    assert len(row) == 1 and row["source"].iloc[0] == "catalogue" and bool(row["per_series"].iloc[0])
