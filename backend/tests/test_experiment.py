import json
import subprocess

import pytest

from biscuitpilot import config
from biscuitpilot.tuner import cli, run


def test_experiment_writes_one_row_per_fold(loaded_db, capsys):
    before = len(cli.experiments_df("volume"))
    had_baseline = any(not r["vars"] for r in cli.runs("volume"))
    assert cli.main(["experiment", "--target", "volume", "--vars", "weekdays", "--note", "weekdays drive imports"]) == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert set(out) >= {"mean_wape", "per_fold", "bias", "coverage", "baseline_wape_history_only"}
    assert [f["fold"] for f in out["per_fold"]] == [str(d) for d in config.VALIDATION_DECISIONS]
    df = cli.experiments_df("volume")
    rows = df[df["run_id"] == out["run_id"]]
    assert len(rows) == len(config.VALIDATION_DECISIONS)
    assert set(rows["note"]) == {"weekdays drive imports"}
    assert all(list(v) == ["weekdays"] for v in rows["vars"])
    # + auto baseline rows (history only), computed once
    assert len(df) == before + (1 if had_baseline else 2) * len(config.VALIDATION_DECISIONS)


def test_freeze_requires_an_experiment_then_history(loaded_db, capsys):
    assert cli.main(["freeze", "--target", "demand", "--vars", "working_days_fr", "--why", "x"]) == 1
    assert "no experiment" in capsys.readouterr().out
    assert cli.main(["experiment", "--target", "demand", "--vars", "working_days_fr", "--note", "h"]) == 0
    capsys.readouterr()
    freeze = ["freeze", "--target", "demand", "--vars", "working_days_fr", "--why", "kept working days"]
    assert cli.main([*freeze, "--override", "test of the freeze itself, not of the margin"]) == 0
    capsys.readouterr()
    assert cli.main(["history", "--target", "demand"]) == 0
    h = json.loads(capsys.readouterr().out)
    assert h["frozen"]["vars"] == ["working_days_fr"]
    assert h["experiments"]


def test_unknown_variable_is_an_error(loaded_db, capsys):
    assert cli.main(["experiment", "--target", "demand", "--vars", "port_strike"]) == 1
    assert "unknown variables" in capsys.readouterr().out


def test_vars_lists_earliest_fold_variables(loaded_db, capsys):
    assert cli.main(["vars", "--target", "price"]) == 0
    names = {v["name"] for v in json.loads(capsys.readouterr().out)["variables"]}
    assert "hazelnut_frost" not in names and "cocoa_price" in names


def test_audit_flags_forbidden_access():
    calls = [
        {"tool": "bash", "input": {"command": "./bp experiment --target demand --vars ''"}},
        {"tool": "read_file", "input": {"path": "../biscuitpilot/simulate/generate.py"}},
        {"tool": "bash", "input": {"command": "../.venv/bin/bp backtest --target demand"}},
        {"tool": "read_file", "input": {"path": "../../real_data/observations_imports.csv"}},
    ]
    w = run.audit(calls)
    assert {x["violation"] for x in w} >= {"simulator source", "holdout backtest", "real data snapshots"}
    assert all(x["call"] != 0 for x in w)


def test_workspace_wrapper_only_exposes_tuning_commands():
    run.ensure_workspace()
    wrapper = config.AGENT_WORKSPACE / "bp"
    r = subprocess.run([str(wrapper), "backtest", "--target", "demand"], capture_output=True, text=True)
    assert r.returncode == 2 and "only" in r.stdout
    readme = (config.AGENT_WORKSPACE / "README.md").read_text()
    assert "backtest" not in readme and "simulate" not in readme


def test_prompt_mentions_protocol():
    p = run.build_prompt("demand", 15, 0.003)
    assert "./bp freeze" in p and "--note" in p and "0.003" in p


def test_default_metric_per_target(monkeypatch):
    monkeypatch.delenv("BP_METRIC", raising=False)
    assert cli.resolve_metric("volume") == "mase"
    assert cli.resolve_metric("demand") == "wape" and cli.resolve_metric("price") == "wape"
    monkeypatch.setenv("BP_METRIC", "wql")  # set by `bp tune --metric`
    assert cli.resolve_metric("volume") == "wql"
    assert cli.resolve_metric("volume", "wape") == "wape"
    with pytest.raises(ValueError):
        cli.resolve_metric("volume", "rmse")


def test_experiment_metric_selects_score_and_delta(loaded_db, capsys, monkeypatch):
    monkeypatch.delenv("BP_METRIC", raising=False)
    assert (
        cli.main(
            [
                "experiment",
                "--target",
                "volume",
                "--vars",
                "hs6_total_imports",
                "--metric",
                "wql",
                "--note",
                "market size",
            ]
        )
        == 0
    )
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["metric"] == "wql" and out["score"] == out["mean_wql"]
    assert out["delta_vs_baseline"] == out["deltas_vs_baseline"]["wql"]
    assert set(out["baseline_history_only"]) == {"wape", "wql", "mase"}
    assert cli.main(["experiment", "--target", "volume", "--vars", "hs6_total_imports"]) == 0  # default: mase
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["metric"] == "mase" and out["score"] == out["mean_mase"]


def test_freeze_and_history_use_the_metric(loaded_db, capsys, monkeypatch):
    monkeypatch.delenv("BP_METRIC", raising=False)
    assert (
        cli.main(
            [
                "freeze",
                "--target",
                "volume",
                "--vars",
                "hs6_total_imports",
                "--why",
                "kept: market size",
                "--metric",
                "mase",
                "--override",
                "test of the metric, not of the margin",
            ]
        )
        == 0
    )
    out = json.loads(capsys.readouterr().out)
    assert out["metric"] == "mase" and "mean_mase" in out
    assert cli.main(["history", "--target", "volume", "--metric", "mase"]) == 0
    h = json.loads(capsys.readouterr().out)
    assert h["metric"] == "mase" and "mean_mase" in h["best"]
    assert h["frozen"]["metric"] == "mase"
    assert all("mean_mase" in r and "mean_wql" in r for r in h["experiments"])


def test_prompt_names_the_metric_and_margin():
    vol = run.build_prompt("volume", 15)
    assert "`mase`" in vol and str(config.MIN_GAIN["mase"]) in vol and "every series counts equally" in vol
    dem = run.build_prompt("demand", 15)
    assert "`wape`" in dem and str(config.MIN_GAIN["wape"]) in dem
    assert "`wql`" in run.build_prompt("volume", 15, 0.002, "wql") and "0.002" in run.build_prompt("volume", 15, 0.002)
