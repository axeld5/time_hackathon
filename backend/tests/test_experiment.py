import json
import subprocess
from pathlib import Path

import pytest

from biscuitpilot import config, db
from biscuitpilot.tuner import cli, run


def test_experiment_writes_one_row_per_fold(loaded_db, capsys):
    before = len(cli.experiments_df("volume"))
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
    assert len(df) == before + 2 * len(config.VALIDATION_DECISIONS)


def test_freeze_requires_an_experiment_then_history(loaded_db, capsys):
    assert cli.main(["freeze", "--target", "demand", "--vars", "working_days_fr", "--why", "x"]) == 1
    assert "no experiment" in capsys.readouterr().out
    assert cli.main(["experiment", "--target", "demand", "--vars", "working_days_fr", "--note", "h"]) == 0
    capsys.readouterr()
    assert cli.main(["freeze", "--target", "demand", "--vars", "working_days_fr", "--why", "kept working days"]) == 0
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
    names = {v["name"] for v in json.loads(capsys.readouterr().out)}
    assert "hazelnut_frost" not in names and "cocoa_price" in names


def test_audit_flags_forbidden_access():
    calls = [{"tool": "bash", "input": {"command": "./bp experiment --target demand --vars ''"}},
             {"tool": "read_file", "input": {"path": "../biscuitpilot/simulate/generate.py"}},
             {"tool": "bash", "input": {"command": "../.venv/bin/bp backtest --target demand"}},
             {"tool": "read_file", "input": {"path": "../../real_data/observations_imports.csv"}}]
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
