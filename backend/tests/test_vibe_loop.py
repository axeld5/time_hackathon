"""The Vibe tuning loop without an LLM: worker + client, input caches, ablate, the freeze margin rule, the
holdout eval, the leaderboard (and its API route), and `bp tune` / `bp loop` driven end to end by a fake
`vibe` (tests/fake_vibe.py). The agent-side holdout guards are checked here too."""

import json
import os
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest

from biscuitpilot import config, db, tracing
from biscuitpilot.forecast import features, folds, holdout, memo, metrics, runner
from biscuitpilot.tuner import cli, leaderboard, loop, output, run, worker

TESTS = Path(__file__).resolve().parent


# --------------------------------------------------------------------------- fixtures
@pytest.fixture
def served(loaded_db):
    with worker.serving() as w:
        yield w


@pytest.fixture
def fake_vibe(tmp_path, monkeypatch):
    """`vibe` on PATH = tests/fake_vibe.py; returns the file where each call logs its argv."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    exe = bindir / "vibe"
    exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{TESTS / "fake_vibe.py"}" "$@"\n')
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    log = tmp_path / "vibe_calls.jsonl"
    monkeypatch.setenv("FAKE_VIBE_LOG", str(log))
    monkeypatch.delenv("FAKE_VIBE_SCRIPT", raising=False)
    monkeypatch.delenv("BP_SESSION_ID", raising=False)
    monkeypatch.delenv("BP_METRIC", raising=False)
    return log


SESSION = {"BP_AGENT": "vibe", "BP_SESSION_ID": "tune-test-wrapper"}


def _wrapper_env(url: str) -> dict:
    return {**os.environ, "BP_WORKER_URL": url, **SESSION}


def _post(url: str, argv: list[str], env: dict) -> dict:
    req = urllib.request.Request(
        f"{url}/run", data=json.dumps({"argv": argv, "env": env}).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


# --------------------------------------------------------------------------- worker + client
def test_wrapper_goes_through_the_worker(served):
    run.ensure_workspace()
    wrapper = config.AGENT_WORKSPACE / "bp"
    session_url = served.register(SESSION)
    before = served.health()["requests"]
    r = subprocess.run(
        [str(wrapper), "vars", "--target", "price"], capture_output=True, text=True, env=_wrapper_env(session_url)
    )
    assert r.returncode == 0, r.stdout + r.stderr
    res = output.parse(r.stdout)
    assert res["event"] == "result" and "cocoa_price" in {v["name"] for v in res["variables"]}
    r = subprocess.run(
        [str(wrapper), "experiment", "--target", "demand", "--vars", "working_days_fr", "--note", "via worker"],
        capture_output=True,
        text=True,
        env=_wrapper_env(session_url),
    )
    res = output.parse(r.stdout)
    assert r.returncode == 0 and res["vars"] == ["working_days_fr"] and len(res["per_fold"]) == 3
    assert served.health()["requests"] == before + 2
    rows = cli.experiments_df("demand")
    assert set(rows[rows["run_id"] == res["run_id"]]["agent"]) == {"vibe"}  # the request's BP_AGENT


def test_worker_refuses_holdout_commands(served):
    for argv in (["eval", "--target", "demand"], ["backtest", "--target", "demand"], ["tune", "--target", "demand"]):
        res = served.run(argv, {})
        assert res["returncode"] == 2 and "only" in output.parse(res["stdout"])["error"]
    r = subprocess.run(
        [str(config.AGENT_WORKSPACE / "bp"), "eval", "--target", "demand"],
        capture_output=True,
        text=True,
        env=_wrapper_env(served.register(SESSION)),
    )
    assert r.returncode == 2 and "only" in r.stdout


def test_session_settings_come_from_the_worker_not_the_agent(served):
    """A tune worker serves only registered sessions, with their own settings: the agent's shell cannot lower
    the margin, pose as a human or use `--override`."""
    res = _post(served.url, ["vars", "--target", "demand"], {"BP_AGENT": "human"})  # unregistered: refused
    assert res["returncode"] == 2 and "registered" in output.parse(res["stdout"])["error"]
    url = served.register({"BP_AGENT": "vibe", "BP_SESSION_ID": "tune-test-spoof", "BP_MIN_GAIN": "10"})
    assert cli.main(["experiment", "--target", "volume", "--vars", "weekdays", "--note", "x"]) == 0
    spoof = {"BP_AGENT": "human", "BP_MIN_GAIN": "-100"}  # ignored for a registered session
    freeze = ["freeze", "--target", "volume", "--vars", "weekdays", "--why", "kept weekdays"]
    err = output.parse(_post(url, freeze, spoof)["stdout"])
    assert err["type"] == "MarginError" and "min gain 10" in err["error"] and "--override" not in err["error"]
    for extra in (["--override", "agent says so"], ["--overr", "abbreviated"], ["--min-gain", "-1"]):
        res = _post(url, [*freeze, *extra], spoof)
        assert res["returncode"] == 1 and "human reviewers" in output.parse(res["stdout"])["error"]
    served.unregister(url)
    res = _post(url, ["vars", "--target", "demand"], {})
    assert res["returncode"] == 2 and "unknown" in output.parse(res["stdout"])["error"]


def test_standalone_worker_serves_the_callers_settings(loaded_db):
    w = worker.Worker().start(preload=False)
    try:
        res = _post(w.url, ["vars", "--target", "demand"], {"BP_AGENT": "human"})
        assert res["returncode"] == 0 and output.parse(res["stdout"])["event"] == "result"
    finally:
        w.stop()


def test_vibe_gets_no_secrets(monkeypatch):
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
    monkeypatch.setenv("CLICKHOUSE_PASSWORD", "pw")
    monkeypatch.setenv("HAI_API_KEY", "h")
    monkeypatch.setenv("MISTRAL_API_KEY", "m")
    env = tracing.agent_env({"BP_WORKER_URL": "http://127.0.0.1:1/s/x"})
    assert env["MISTRAL_API_KEY"] == "m" and env["BP_WORKER_URL"].endswith("/s/x") and "PATH" in env
    assert not {"LANGFUSE_SECRET_KEY", "CLICKHOUSE_PASSWORD", "HAI_API_KEY"} & set(env)


def test_worker_serves_parallel_sessions_with_their_own_settings(served):
    """Several sessions at once on one database client: no lock error, each request keeps its BP_AGENT."""
    agents = ["agent-a", "agent-b", "agent-c"]
    urls = {a: served.register({"BP_AGENT": a, "BP_SESSION_ID": f"s-{a}"}) for a in agents}
    argv = ["experiment", "--target", "volume", "--vars", "weekdays", "--note", "parallel"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda a: _post(urls[a], argv, {"BP_AGENT": "spoofed"}), agents))
    df = cli.experiments_df("volume")
    for agent, res in zip(agents, results):
        assert res["returncode"] == 0, res["stdout"] + res["stderr"]
        run_id = output.parse(res["stdout"])["run_id"]
        assert set(df[df["run_id"] == run_id]["agent"]) == {agent}


def test_client_reports_an_unreachable_worker(monkeypatch, capsys):
    from biscuitpilot.tuner import client

    monkeypatch.setenv("BP_WORKER_URL", "http://127.0.0.1:9")
    assert client.main(["vars", "--target", "demand"]) == client.EXIT_UNREACHABLE
    assert "unreachable" in output.parse(capsys.readouterr().out)["error"]


def test_request_env_is_scoped(monkeypatch):
    monkeypatch.setenv("BP_METRIC", "wape")
    with tracing.request_env({"BP_METRIC": "mase", "PATH": "ignored"}):
        assert tracing.env("BP_METRIC") == "mase" and tracing.env("PATH") == os.environ["PATH"]
    assert tracing.env("BP_METRIC") == "wape"


# --------------------------------------------------------------------------- caches + batching
def test_memo_caches_reads_inside_active_only(loaded_db, monkeypatch):
    calls = []
    real = db.query_df
    monkeypatch.setattr(db, "query_df", lambda *a, **k: (calls.append(a[0]), real(*a, **k))[1])
    d = folds.earliest_fold()
    features.available_variables("price", d)
    n_cold = len(calls)
    features.available_variables("price", d)
    assert len(calls) == 2 * n_cold  # no cache outside memo.active()
    with memo.active():
        calls.clear()
        first = features.available_variables("price", d)
        n = len(calls)
        first.append({"name": "mutated"})  # the caller's copy, not the cache
        again = features.available_variables("price", d)
        assert len(calls) == n and {"name": "mutated"} not in again
        memo.clear()
        features.available_variables("price", d)
        assert len(calls) == 2 * n
    assert memo.stats()["entries"] == 0


def test_memo_does_not_store_a_read_that_straddles_a_clear():
    """A read started before `memo.clear()` (new data written by discover / fetch-series meanwhile) is not
    cached after it."""
    seen = []

    @memo.memoized
    def read(x):
        seen.append(x)
        if len(seen) == 1:
            memo.clear()  # another thread wrote new inputs while this read was running
        return len(seen)

    with memo.active():
        assert read(1) == 1 and read(1) == 2  # the stale first value was dropped
        assert read(1) == 2  # the fresh one is cached


def test_batched_folds_match_single_predictions(loaded_db):
    inputs = [features.build_inputs("volume", ["hs6_total_imports"], d) for d in folds.validation_folds()]
    batched = runner.predict_many(inputs)
    for x, b in zip(inputs, batched):
        single = runner.predict(x)
        for q in ("p10", "p50", "p90"):
            np.testing.assert_allclose(b[q], single[q], rtol=1e-4, atol=1e-6)


# --------------------------------------------------------------------------- ablate + freeze margin
def test_ablate_returns_one_table_and_reuses_experiments(loaded_db, capsys):
    argv = ["ablate", "--target", "volume", "--vars", "weekdays,hs6_total_imports", "--metric", "mase"]
    assert cli.main(argv) == 0
    lines = output.lines(capsys.readouterr().out)
    res = lines[-1]
    assert [x["event"] for x in lines[:-1]] == ["progress"] * 3 and res["event"] == "result"
    assert [r["drop"] for r in res["ablation"]] == ["weekdays", "hs6_total_imports"]
    for r in res["ablation"]:
        assert set(r) >= {"score_without", "gain", "per_fold_gain", "verdict", "run_id"}
        assert r["verdict"] in ("keep", "drop") and len(r["per_fold_gain"]) == 3
    assert sorted(res["keep"] + res["drop"]) == ["hs6_total_imports", "weekdays"]
    assert cli.main(argv) == 0  # everything already run: nothing recomputed
    again = output.parse(capsys.readouterr().out)
    assert all(r["reused"] for r in again["ablation"])
    assert cli.main(["ablate", "--target", "volume", "--vars", "weekdays"]) == 1


def _fake_run(scores: dict[str, float], vars_: list[str]) -> dict:
    per_fold = {f: {m: s for m in config.TUNING_METRICS} for f, s in scores.items()}
    mean = float(np.mean(list(scores.values())))
    return {"run_id": "x", "vars": vars_, **{f"mean_{m}": mean for m in config.TUNING_METRICS}, "per_fold": per_fold}


def test_margin_rule(monkeypatch):
    f1, f2, f3 = (str(d) for d in config.VALIDATION_DECISIONS)
    runs = {
        (): _fake_run({f1: 0.30, f2: 0.30, f3: 0.30}, []),
        ("a",): _fake_run({f1: 0.25, f2: 0.25, f3: 0.25}, ["a"]),
        ("b",): _fake_run({f1: 0.28, f2: 0.31, f3: 0.25}, ["b"]),
        ("a", "b"): _fake_run({f1: 0.20, f2: 0.20, f3: 0.20}, ["a", "b"]),
        ("a", "c"): _fake_run({f1: 0.249, f2: 0.249, f3: 0.249}, ["a", "c"]),
    }
    monkeypatch.setattr(cli, "find_run", lambda t, vs, hs=None: runs.get(tuple(sorted(vs))))
    monkeypatch.setattr(cli, "baseline", lambda t, lf=None: {})
    monkeypatch.setattr(config, "DROP_ONE_RULE", config.DropOneRule.MARGIN)
    check = lambda vs: {(i.kind, i.variable) for i in cli.margin_check("demand", vs, "wape", 0.003)}  # noqa: E731
    assert check([]) == set()  # history only always passes
    assert check(["a"]) == set()  # 0.05 on every fold
    assert check(["b"]) == {(cli.Violation.FOLD_GAIN, "")}  # loses on fold 2
    assert check(["a", "b"]) == set()  # both drop-one costs >= 0.05 on every fold
    c = check(["a", "c"])
    assert (cli.Violation.NO_ABLATION, "a") in c  # no run of {c} alone
    assert (cli.Violation.BELOW_MARGIN, "c") in c  # {a} is only 0.001 worse
    monkeypatch.setattr(config, "DROP_ONE_RULE", config.DropOneRule.POSITIVE)
    assert (cli.Violation.BELOW_MARGIN, "c") not in check(["a", "c"])  # 0.001 worse is enough now


def test_positive_drop_one_keeps_related_variables(monkeypatch):
    """Two redundant signals (r1, r2) help together; under the strict rule each failed drop-one because the
    other covers for it. Under DropOneRule.POSITIVE both stay; a passenger (p, removal changes nothing) and a
    harmful variable (h, removal helps) are still refused."""
    f1, f2, f3 = (str(d) for d in config.VALIDATION_DECISIONS)
    flat = lambda s, vs: _fake_run({f1: s, f2: s, f3: s}, vs)  # noqa: E731
    runs = {
        (): flat(0.300, []),
        ("r1",): flat(0.262, ["r1"]),
        ("r2",): flat(0.261, ["r2"]),
        ("r1", "r2"): flat(0.260, ["r1", "r2"]),
        ("p", "r1", "r2"): flat(0.260, ["r1", "r2", "p"]),
        ("p", "r1"): flat(0.262, ["r1", "p"]),
        ("p", "r2"): flat(0.261, ["r2", "p"]),
        ("h", "r1", "r2"): flat(0.265, ["r1", "r2", "h"]),
        ("h", "r1"): flat(0.267, ["r1", "h"]),
        ("h", "r2"): flat(0.266, ["r2", "h"]),
    }
    runs[("f", "r1", "r2")] = _fake_run({f1: 0.250, f2: 0.250, f3: 0.268}, ["r1", "r2", "f"])  # hurts fold 3
    runs[("f", "r1")] = _fake_run({f1: 0.263, f2: 0.263, f3: 0.276}, ["r1", "f"])
    runs[("f", "r2")] = _fake_run({f1: 0.262, f2: 0.262, f3: 0.275}, ["r2", "f"])
    monkeypatch.setattr(cli, "find_run", lambda t, vs, hs=None: runs.get(tuple(sorted(vs))))
    monkeypatch.setattr(cli, "baseline", lambda t, lf=None: {})
    check = lambda vs: {(i.kind, i.variable) for i in cli.margin_check("price", vs, "wape", 0.003)}  # noqa: E731
    monkeypatch.setattr(config, "DROP_ONE_RULE", config.DropOneRule.MARGIN)
    assert check(["r1", "r2"]) == {(cli.Violation.BELOW_MARGIN, "r1"), (cli.Violation.BELOW_MARGIN, "r2")}
    monkeypatch.setattr(config, "DROP_ONE_RULE", config.DropOneRule.POSITIVE)
    assert check(["r1", "r2"]) == set()
    assert check(["r1", "r2", "p"]) == {(cli.Violation.NO_GAIN, "p")}
    assert check(["r1", "r2", "h"]) == {(cli.Violation.NO_GAIN, "h")}
    assert check(["r1", "r2", "f"]) == {(cli.Violation.FOLD_LOSS, "f")}  # better mean, but fold 3 is 0.008 worse


def test_freeze_refuses_then_accepts_an_override(loaded_db, capsys, monkeypatch):
    monkeypatch.delenv("BP_METRIC", raising=False)
    assert cli.main(["experiment", "--target", "volume", "--vars", "weekdays,working_days_fr", "--note", "x"]) == 0
    capsys.readouterr()
    base = ["freeze", "--target", "volume", "--vars", "weekdays,working_days_fr", "--why", "kept both"]
    assert cli.main(base) == 1
    err = output.parse(capsys.readouterr().out)
    assert err["event"] == "error" and err["type"] == "MarginError" and "--override" in err["error"]
    assert cli.main([*base, "--override", "human review: keep both for the demo"]) == 0
    res = output.parse(capsys.readouterr().out)
    assert res["margin"]["override"] and res["margin"]["violations"]
    assert "[margin override: human review" in runner.frozen_config("volume")["rationale"]
    assert cli.main(["freeze", "--target", "volume", "--vars", "", "--why", "history only"]) == 0


# --------------------------------------------------------------------------- holdout eval
def test_eval_scores_three_methods_on_the_holdout(loaded_db):
    res = holdout.run("demand", ["working_days_fr"], "28M", holdout.Source.MANUAL)
    assert res["decision_period"] == str(config.HOLDOUT_DECISION)
    assert set(res["methods"]) == {m.value for m in holdout.Method}
    rows = db.query_df("SELECT * FROM {db}.holdout_evals WHERE eval_id = {e:String}", {"e": res["eval_id"]})
    assert len(rows) == 3 and set(rows["source"]) == {"manual"}
    cfg = rows[rows["method"] == "timestral_config"].iloc[0]
    assert list(cfg["vars"]) == ["working_days_fr"] and cfg["model"] == config.TIMESTRAL_TUNING_MODEL
    shorter = holdout.score("demand", [], config.TIMESTRAL_TUNING_MODEL, config.add_periods(config.HISTORY_START, 24))
    assert shorter[holdout.Method.HISTORY_ONLY].wape != res["methods"]["timestral_history_only"]["wape"]


def test_agent_side_holdout_guards_are_unchanged():
    run.ensure_workspace()
    text = (config.AGENT_WORKSPACE / "bp").read_text()
    allowed = text.split("case")[1].split("esac")[0]
    assert "backtest" not in allowed and "eval" not in allowed and "leaderboard" not in allowed
    assert not {"eval", "backtest", "leaderboard", "tune", "loop"} & set(worker.ALLOWED)
    readme = (config.AGENT_WORKSPACE / "README.md").read_text()
    assert "backtest" not in readme and "simulate" not in readme and "bp eval" not in readme
    calls = [
        {"tool": "bash", "input": {"command": "./bp eval --target demand --frozen"}},
        {"tool": "bash", "input": {"command": "curl -s http://127.0.0.1:8765/run"}},
        {"tool": "bash", "input": {"command": "cat ../../reports/leaderboard.md"}},
        {"tool": "bash", "input": {"command": "./bp ablate --target demand --vars a,b"}},
        {"tool": "bash", "input": {"command": "cd ../../reports; cat variables.md"}},
        {"tool": "bash", "input": {"command": "python3 -c 'import urllib.request as u; print(1)'"}},
        {"tool": "bash", "input": {"command": "printenv | grep KEY"}},
        {"tool": "bash", "input": {"command": './bp experiment --target demand --vars "" --note "baseline..."'}},
    ]
    w = run.audit(calls)
    assert {x["violation"] for x in w} >= {"holdout eval", "direct worker access", "outside the workspace", "secrets"}
    flagged = {x["call"] for x in w}
    assert {0, 1, 2, 4, 5, 6} <= flagged and not {3, 7} & flagged


# --------------------------------------------------------------------------- leaderboard + API
def _backfill_csv(path: Path) -> Path:
    header = ",".join(holdout.BACKFILL_COLUMNS)
    rows = [
        "tune-demand-bf1,demand,bp_test_forecast,2026-12-05 11:00:00,2026-12-05 11:02:00,2015-01-01,wape,0.003,"
        "working_days_fr,12,0,9,finished,0,0.05,0.06,1,0.04,abc",
        "tune-demand-bf0,demand,another_db,2026-12-05 10:00:00,2026-12-05 10:03:00,2015-01-01,wape,0.003,"
        "christmas,30,0,15,turn_limit,3,0.1,0.2,2,0.06,def",
    ]
    path.write_text("\n".join([header, *rows]) + "\n")
    return path


def test_backfill_leaderboard_and_api(loaded_db, tmp_path):
    from fastapi.testclient import TestClient

    from biscuitpilot.api.main import app

    csv = _backfill_csv(tmp_path / "runs.csv")
    lines = holdout.backfill(csv, "28M")
    assert "holdout" in lines[0] and "skipped" in lines[1]
    assert all("skipped" in line for line in holdout.backfill(csv, "28M"))  # idempotent
    rows = {r["session_id"]: r for r in leaderboard.rows("demand")}
    scored = rows["tune-demand-bf1"]
    assert scored["source"] == "backfill" and scored["holdout_score"] is not None
    assert scored["holdout_history_only"] is not None and scored["holdout_naive"] is not None
    assert scored["val_gain"] == pytest.approx(0.01) and scored["turns"] == 9 and scored["cost_usd"] == 0.04
    assert rows["tune-demand-bf0"]["holdout_score"] is None and rows["tune-demand-bf0"]["exit_reason"] == "turn_limit"
    paths = leaderboard.write(tmp_path)
    assert "tune-demand-bf1" in paths["csv"].read_text() and "working_days_fr" in paths["markdown"].read_text()

    company = db.query_df("SELECT company_id FROM {db}.companies LIMIT 1").iloc[0]["company_id"]
    with TestClient(app) as c:
        r = c.get(f"/api/companies/{company}/tuning-runs", params={"target": "demand", "ranked": True})
        assert r.status_code == 200, r.text
        items = r.json()["items"]
        assert {"tune-demand-bf1", "tune-demand-bf0"} <= {i["session_id"] for i in items}
        assert c.get("/api/companies/nope/tuning-runs").status_code == 404


# --------------------------------------------------------------------------- bp tune / bp loop end to end
def test_tune_end_to_end_with_a_fake_vibe(loaded_db, fake_vibe, capsys, monkeypatch):
    monkeypatch.setenv(
        "FAKE_VIBE_SCRIPT",
        json.dumps(
            [
                "./bp history --target {target}",
                './bp experiment --target {target} --vars "" --note "baseline"',
                "./bp ablate --target {target} --vars weekdays,working_days_fr",
                './bp freeze --target {target} --vars "" --why "kept: nothing; dropped: weekdays, working_days_fr"',
            ]
        ),
    )
    argv = ["tune", "--target", "demand", "--max-turns", "8", "--time-limit", "600", "--max-price", "0.5"]
    assert run.main([*argv, "--eval-model", "28M", "--no-report", "--quiet"]) == 0
    summary = output.lines(capsys.readouterr().out)[-1]
    assert summary["frozen"]["vars"] == [] and summary["exit_reason"] == "finished" and summary["turns"] == 4
    assert summary["cost_usd"] == pytest.approx(tracing.generation_cost(100_000, 2_000, 80_000)["total"])
    assert summary["experiments_run"] >= 3 and summary["audit_warnings"] == 0 and summary["margin_flags"] == []
    assert set(summary["holdout"]) >= {"model", "timestral_config", "timestral_history_only", "seasonal_naive"}

    vibe_argv = json.loads(fake_vibe.read_text().splitlines()[-1])
    assert "--prompt-file" in vibe_argv and "--system-prompt-file" in vibe_argv and "--prompt" not in vibe_argv
    assert vibe_argv[vibe_argv.index("--enabled-tools") + 1] == "bash"
    assert vibe_argv[vibe_argv.index("--time-limit") + 1] == "600"
    assert vibe_argv[vibe_argv.index("--max-price") + 1] == "0.5"

    tr = db.query_df("SELECT * FROM {db}.tuning_runs WHERE session_id = {s:String}", {"s": summary["session_id"]}).iloc[
        0
    ]
    assert tr["turns"] == 4 and tr["exit_reason"] == "finished" and tr["source"] == "live"
    assert tr["margin_flags"] == 0 and tr["duration_s"] > 0 and np.isfinite(tr["val_score"])
    ev = db.query_df(
        "SELECT method, source FROM {db}.holdout_evals WHERE tuning_session_id = {s:String}",
        {"s": summary["session_id"]},
    )
    assert len(ev) == 3 and set(ev["source"]) == {"auto"}


def test_tune_keeps_the_run_when_the_holdout_eval_fails(loaded_db, fake_vibe, capsys, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("model download failed")

    monkeypatch.setattr(holdout, "run", broken)
    argv = ["tune", "--target", "price", "--max-turns", "4", "--eval-model", "28M", "--no-report", "--quiet"]
    assert run.main(argv) == 1
    summary = output.lines(capsys.readouterr().out)[-1]
    assert summary["frozen"]["vars"] == [] and "model download failed" in summary["holdout_error"]


def test_loop_end_to_end_in_parallel_on_one_worker(loaded_db, fake_vibe, capsys):
    argv = ["loop", "--targets", "demand,volume", "--parallel", "--max-turns", "6", "--eval-model", "28M", "--quiet"]
    assert loop.main(argv) == 0
    summary = output.lines(capsys.readouterr().out)[-1]
    assert [r["target"] for r in summary["runs"]] == ["demand", "volume"]
    assert all(r["frozen_vars"] == [] and r["holdout"] and not r.get("error") for r in summary["runs"])
    assert len(fake_vibe.read_text().splitlines()) == 2
    assert all(loop.screening_stale(t) is None for t in ("demand", "volume"))  # screened if it was stale
    board = Path(summary["leaderboard"]["markdown"]).read_text()
    assert all(r["session_id"] in {x["session_id"] for x in leaderboard.rows()} for r in summary["runs"])
    assert "## demand" in board and "## volume" in board


# --------------------------------------------------------------------------- experiment protocols
def _config_in_subprocess(env: dict) -> subprocess.CompletedProcess:
    code = (
        "from biscuitpilot import config as c; import json; print(json.dumps({'h': c.HORIZON, "
        "'val': [str(d) for d in c.VALIDATION_DECISIONS], 'test': [str(d) for d in c.TEST_DECISIONS], "
        "'model': c.TIMESTRAL_TUNING_MODEL, 'name': c.protocol_name()}))"
    )
    return subprocess.run(
        [sys.executable, "-c", code], env={**os.environ, **env}, capture_output=True, text=True, check=False
    )


def test_horizon_tiles_the_same_validation_and_holdout_months():
    six = json.loads(_config_in_subprocess({}).stdout)
    assert six["val"] == ["2024-09-01", "2025-03-01", "2025-09-01"] and six["test"] == ["2026-03-01"]
    assert six["name"] == "h6-28M"
    three = json.loads(_config_in_subprocess({"BP_HORIZON": "3", "BP_TUNING_MODEL": "209M"}).stdout)
    assert len(three["val"]) == 6 and three["val"][0] == "2024-09-01" and three["val"][-1] == "2025-12-01"
    assert three["test"] == ["2026-03-01", "2026-06-01"]
    assert three["model"] == config.TIMESTRAL_FINAL_MODEL and three["name"] == "h3-209M"
    bad = _config_in_subprocess({"BP_HORIZON": "4"})
    assert bad.returncode != 0 and "must divide" in bad.stderr


def test_other_protocols_need_their_own_database(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "HORIZON", 3)
    monkeypatch.setattr(db, "CHDB_PATH", db.DEFAULT_CHDB_PATH)
    with pytest.raises(RuntimeError, match="own local database copy"):
        db.check_protocol()
    monkeypatch.setattr(db, "CHDB_PATH", tmp_path / "chdb-h3-28M")
    db.check_protocol()
    monkeypatch.setattr(db, "STORAGE", db.Storage.CLOUD)
    with pytest.raises(RuntimeError):
        db.check_protocol()


def test_holdout_averages_its_windows(loaded_db, monkeypatch):
    six = holdout.score("demand", [], config.TIMESTRAL_MODELS["28M"])
    monkeypatch.setattr(config, "HORIZON", 3)
    monkeypatch.setattr(config, "TEST_DECISIONS", [config.HOLDOUT_START, config.add_periods(config.HOLDOUT_START, 3)])
    monkeypatch.setattr(config, "VALIDATION_DECISIONS", config.periods(config.VALIDATION_START, 18)[::3])
    three = holdout.score("demand", [], config.TIMESTRAL_MODELS["28M"])
    first = config.TEST_DECISIONS[0]
    monkeypatch.setattr(config, "TEST_DECISIONS", [first])
    one = holdout.score("demand", [], config.TIMESTRAL_MODELS["28M"])
    monkeypatch.setattr(config, "TEST_DECISIONS", [config.add_periods(first, 3)])
    two = holdout.score("demand", [], config.TIMESTRAL_MODELS["28M"])
    for m in holdout.Method:
        assert three[m].wape == pytest.approx((one[m].wape + two[m].wape) / 2)
    assert three[holdout.Method.HISTORY_ONLY].wape != six[holdout.Method.HISTORY_ONLY].wape


def test_context_cap_keeps_the_last_months_and_the_full_mase_scale(loaded_db, monkeypatch):
    d = config.VALIDATION_DECISIONS[-1]
    full = features.build_inputs("volume", ["weekdays"], d, config.HORIZON)
    monkeypatch.setattr(config, "CONTEXT_MONTHS", 12)
    capped = features.build_inputs("volume", ["weekdays"], d, config.HORIZON)
    assert capped["context"].shape[-1] == 12 and capped["known_covariates"].shape[-1] == 12 + len(
        capped["future_index"]
    )
    assert len(capped["history_index"]) == 12 and capped["history_index"][-1] == full["history_index"][-1]
    assert np.allclose(metrics.context_history(capped), metrics.context_history(full), rtol=1e-6, equal_nan=True)
    assert full["scale_history"] is None  # the full-context path is unchanged
    assert config.protocol_name().endswith("-c12") and not config.default_protocol()
    assert "last 12 months" in run.build_prompt("volume", 10)
