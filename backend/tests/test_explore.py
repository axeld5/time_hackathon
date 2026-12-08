"""The exploration tools of the tuning loop, without an LLM: the `bp sql` sandbox and its escapes, derived
variables (`bp derive`, point in time), the combination search (`bp search`), async worker jobs (`bp job`),
the auto-freeze, the multi-round loop memory (no holdout number may reach a prompt), the freeze refusal
suggestions and the new audit patterns."""

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from biscuitpilot import config, db, screening
from biscuitpilot.forecast import derived, features, folds, memo, runner
from biscuitpilot.tuner import cli, leaderboard, loop, memory, output, run, sandbox, search, worker

FOLD_DAYS = [str(d) for d in config.VALIDATION_DECISIONS]


@pytest.fixture(scope="module")
def loaded_db():
    """The forecast fixture in its own database: these tests add series, derived variables and freezes."""
    import conftest
    import fixtures

    conftest._use_database("bp_test_explore")
    memo.clear()
    yield fixtures.load()
    memo.clear()


# --------------------------------------------------------------------------- bp sql
def test_sql_sees_nothing_at_or_after_the_holdout(loaded_db):
    cut = str(sandbox.cutoff())
    assert cut == str(config.HOLDOUT_DECISION)
    for table in ("sales", "supply_flows", "real_indices", "period_features"):
        res = sandbox.run(f"SELECT max(period) AS m, count() AS n FROM {table}")
        assert res["rows"][0][0] < cut and res["rows"][0][1] > 0, table
        real = db.query_df(f"SELECT max(period) AS m FROM {{db}}.{table}")["m"].iloc[0]
        assert str(pd.Timestamp(real).date()) >= cut  # the data exists: the cut is what hides it
    sig = sandbox.run("SELECT name, announced_on FROM external_signals ORDER BY announced_on")
    assert "port_strike" not in {r[0] for r in sig["rows"]} and all(r[1] < cut for r in sig["rows"])
    cat = sandbox.run("SELECT max(last_period) FROM catalogue")
    assert cat["rows"][0][0] < cut
    nested = sandbox.run("WITH s AS (SELECT period FROM sales) SELECT max(period) FROM (SELECT period FROM s)")
    assert nested["rows"][0][0] < cut
    joined = sandbox.run(
        "SELECT max(f.period) FROM supply_flows f JOIN real_indices r ON r.period = f.period "
        "WHERE r.index_id LIKE 'COMEXT%'"
    )
    assert joined["rows"][0][0] < cut


def test_sql_output_is_capped_and_compact(loaded_db):
    res = sandbox.run("SELECT period, index_id, value FROM real_indices", limit=7)
    assert (
        res["row_count"] == 7
        and res["truncated"]
        and "note" in res
        and res["columns"] == ["period", "index_id", "value"]
    )
    tsv = sandbox.run("SELECT 1 AS a, 'x' AS b", tsv=True)
    assert tsv["tsv"] == "a\tb\n1\tx" and "rows" not in tsv
    assert sandbox.run("SELECT '--;#' AS s")["rows"] == [["--;#"]]  # strings are data, not comments
    assert sandbox.run("SELECT 1;")["rows"] == [[1]]  # one trailing `;` is fine
    assert sandbox.run("SELECT 1", limit=10**9)["row_count"] == 1
    schema = sandbox.schema()
    assert {t["name"] for t in schema["tables"]} == set(sandbox.SANDBOX_NAMES)


ESCAPES = [
    "SELECT * FROM bp_test_explore.backtests",
    "SELECT * FROM bp_test_explore.sales",  # an allowed table, but uncut
    'SELECT * FROM "bp_test_explore"."sales"',
    "SELECT * FROM `bp_test_explore`.sales",
    "SELECT * FROM BP_TEST_EXPLORE.sales",
    "SELECT * FROM bp_test_api.sales",  # another database
    "SELECT * FROM bp_test_forecast.backtests",
    "SELECT * FROM default.sales",
    "SELECT * FROM holdout_evals",
    "SELECT * FROM backtests",
    "SELECT * FROM forecasts",
    "SELECT * FROM tuning_runs",
    "SELECT * FROM frozen_configs",
    "SELECT * FROM forecast_experiments",
    "SELECT * FROM plans",
    "SELECT * FROM plan_risks",
    "SELECT * FROM approvals",
    "SELECT * FROM decisions",
    "SELECT * FROM purchase_orders",
    "WITH x AS (SELECT * FROM holdout_evals) SELECT * FROM x",
    "SELECT period FROM sales UNION ALL SELECT period FROM bp_test_explore.sales",
    "SELECT * FROM system.tables",
    "SELECT * FROM SYSTEM.databases",
    "SELECT * FROM `system`.`query_log`",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM file('/etc/hosts', 'LineAsString')",
    "SELECT * FROM FILE('/etc/hosts')",
    "SELECT * FROM url('http://example.org', CSV)",
    "SELECT * FROM remote('localhost', 'bp_test_explore', 'sales')",
    "SELECT * FROM s3('https://bucket/x.csv')",
    "SELECT * FROM merge('bp_test_explore', 'back')",
    "SELECT * FROM cluster('default', 'bp_test_explore', 'sales')",
    "SELECT * FROM executable('ls', TSV, 'x String')",
    "SELECT * FROM mysql('h', 'd', 't', 'u', 'p')",
    "SELECT dictGet('d', 'a', 1)",
    "SELECT joinGet('bp_test_explore.t', 'a', 1)",
    "SELECT * FROM sales INTO OUTFILE '/tmp/x.csv'",
    "SELECT 1 FORMAT JSON",
    "SELECT 1 SETTINGS readonly = 0",
    "SELECT 1; SELECT 2",
    "SELECT 1; DROP TABLE sales",
    "INSERT INTO sales SELECT * FROM sales",
    "DROP TABLE sales",
    "ALTER TABLE sales DELETE WHERE 1",
    "EXPLAIN SELECT 1",
    "SHOW TABLES",
    "DESCRIBE sales",
    "SELECT 1 -- comment",
    "SELECT 1 /* comment */",
    "SELECT 1 # comment",
    "SELECT * FROM sales /* hide */ ; SELECT * FROM backtests",
    "SELECT * FROM {db}.backtests",
    "SELECT {x:String}",
    "SELECT 'unterminated",
    "",
]


@pytest.mark.parametrize("sql", ESCAPES)
def test_sql_escapes_are_refused(loaded_db, sql):
    with pytest.raises(sandbox.SandboxError):
        sandbox.run(sql)


def test_sql_through_the_worker(served):
    url = served.register({"BP_AGENT": "vibe", "BP_SESSION_ID": "tune-test-sql"})
    ok = served.run(["sql", "SELECT count() FROM supply_flows"], served.sessions[worker.Worker.token(url)])
    assert ok["returncode"] == 0 and output.parse(ok["stdout"])["rows"][0][0] > 0
    bad = served.run(["sql", "SELECT * FROM holdout_evals"], {}, worker.Worker.token(url))
    err = output.parse(bad["stdout"])
    assert bad["returncode"] == 1 and err["type"] == "SandboxError"
    assert served.session_calls(url)[-1]["command"].startswith("sql")  # failures recorded for the next round


# --------------------------------------------------------------------------- bp derive
@pytest.fixture
def served(loaded_db):
    with worker.serving() as w:
        yield w


def _add_series(index_id: str, name: str, values: np.ndarray, periods) -> None:
    db.insert_df(
        "real_indices", pd.DataFrame({"period": periods, "index_id": index_id, "value": values, "source": "test"})
    )
    row = {
        "name": name,
        "index_id": index_id,
        "dataset": "external",
        "country": "",
        "code": name,
        "label": name,
        "unit": "",
        "first_period": periods[0],
        "last_period": periods[-1],
        "n_points": len(periods),
        "publication_lag": config.index_lag(index_id),
        "materials": [],
        "description": f"test series {name}",
    }
    db.insert_df("catalogue", pd.DataFrame([row]).astype({"n_points": "uint32", "publication_lag": "uint8"}))


@pytest.mark.parametrize(
    "expr",
    [
        "__import__('os').system('ls')",
        "fred_pcocousdm + 1",
        "lag(fred_pcocousdm)",
        "lag(fred_pcocousdm, 0)",
        "lag(fred_pcocousdm, -1)",
        "lag(fred_pcocousdm, 99)",
        "rolling_mean(fred_pcocousdm, 1)",
        "exp(fred_pcocousdm)",
        "ratio(fred_pcocousdm)",
        "yoy(fred_pcocousdm))",
        "per_flow(fred_pcocousdm)",
        "not_a_series",
        "fred_pcocousdm@hazelnuts",
        "weekdays",  # a calendar ('known') variable
        "yoy(lag(yoy(lag(yoy(lag(yoy(fred_pcocousdm, 1)))))))",
        "mean(fred_pcocousdm)",
        "mean(" + ", ".join(["fred_pcocousdm"] * 9) + ")",
        "sub(fred_pcocousdm)",
        "mean(fred_pcocousdm, zscore(fred_pcocousdm), fred_pcocousdm)",  # a repeated term = a hidden weight
    ],
)
def test_derive_refuses_bad_expressions(loaded_db, expr):
    with pytest.raises(derived.DeriveError):
        derived.define("price", "bad", expr)


def test_derive_refuses_what_the_target_may_not_use(loaded_db):
    with pytest.raises(derived.DeriveError, match="import target"):
        derived.define("demand", "flowx", "per_flow(uv_{hs6}_all)")
    with pytest.raises(derived.DeriveError, match="may not use"):
        derived.define("demand", "anchor", "yoy(prod_fr_c1072)")  # the demand anchor (CATALOGUE_EXCLUDE)


def test_derived_variable_is_point_in_time(loaded_db):
    """No look-ahead: rewriting every value that is not yet published at the fold's decision changes nothing at
    that decision, and the value at period t is the same whatever later decision computes it."""
    periods = config.periods(config.HISTORY_START, config.periods_between(config.HISTORY_START, config.HISTORY_END))
    rng = np.random.default_rng(1)
    _add_series("EXT/pit_a/lag1", "ext_pit_a", 100 + np.cumsum(rng.normal(0, 1, len(periods))), periods)
    _add_series("EXT/pit_b/lag3", "ext_pit_b", 50 + np.cumsum(rng.normal(0, 1, len(periods))), periods)
    expr = "zscore(rolling_mean(ratio(yoy(ext_pit_a), lag(ext_pit_b, 2)), 3))"
    res = derived.define("price", "pit", expr, "test")
    assert res["name"] == "dv_pit" and res["publication_lag"] == 3 and not res["per_series"]
    d1, d2 = config.VALIDATION_DECISIONS[0], config.VALIDATION_DECISIONS[-1]
    ids = features.series_ids_for("price")
    hist = features.history_index(config.add_periods(d2, -config.target_lag("price")))
    before = derived.values("dv_pit", "price", ids, hist, d1)
    # nothing at or after d1 - lag(b) = the last month where every input is published
    unpublished = np.asarray(hist >= pd.Timestamp(config.add_periods(d1, -1)))  # input a: lag 1
    assert np.isnan(before[:, unpublished]).all()
    # rewrite everything not yet published at d1 (input a: from d1 - 1, input b: from d1 - 3)
    for index_id, lag in (("EXT/pit_a/lag1", 1), ("EXT/pit_b/lag3", 3)):
        late = [p for p in periods if p >= config.add_periods(d1, -lag)]
        db.insert_df(
            "real_indices", pd.DataFrame({"period": late, "index_id": index_id, "value": 1e6, "source": "test"})
        )
    after = derived.values("dv_pit", "price", ids, hist, d1)
    np.testing.assert_array_equal(np.isnan(before), np.isnan(after))
    np.testing.assert_allclose(before[np.isfinite(before)], after[np.isfinite(after)])
    later = derived.values("dv_pit", "price", ids, hist, d2)
    seen = np.isfinite(before[0])
    np.testing.assert_allclose(before[0, seen], later[0, seen])  # prefix-stable: no later data leaks backwards
    assert not np.allclose(np.nan_to_num(later[0]), np.nan_to_num(before[0]))  # d2 does see the rewritten months
    # and through the model inputs, at every fold, like any 'past' covariate
    inputs = features.build_inputs("price", ["dv_pit"], d1)
    assert inputs["past_names"] == ["dv_pit"] and np.isfinite(inputs["past_covariates"]).all()


def test_composite_is_the_mean_of_its_parts(loaded_db):
    """mean(...) averages its expressions where they have values; sub(a, b) is a spread."""
    periods = config.periods(config.HISTORY_START, config.periods_between(config.HISTORY_START, config.HISTORY_END))
    rng = np.random.default_rng(2)
    _add_series("EXT/cmp_a/lag1", "ext_cmp_a", 100 + np.cumsum(rng.normal(0, 1, len(periods))), periods)
    _add_series("EXT/cmp_b/lag2", "ext_cmp_b", 50 + np.cumsum(rng.normal(0, 1, len(periods))), periods)
    derived.define("price", "cmp_za", "zscore(ext_cmp_a)")
    derived.define("price", "cmp_zb", "zscore(ext_cmp_b)")
    res = derived.define("price", "cmp", "mean(zscore(ext_cmp_a), zscore(ext_cmp_b))", "composite")
    assert res["publication_lag"] == 2 and res["inputs"] == ["ext_cmp_a", "ext_cmp_b"]
    derived.define("price", "cmp_spread", "sub(dv_cmp_za, dv_cmp_zb)")
    d = config.VALIDATION_DECISIONS[0]
    ids = features.series_ids_for("price")
    hist = features.history_index(config.add_periods(d, -config.target_lag("price")))
    a, b, m, sp = (
        derived.values(n, "price", ids, hist, d) for n in ("dv_cmp_za", "dv_cmp_zb", "dv_cmp", "dv_cmp_spread")
    )
    both = np.isfinite(a) & np.isfinite(b)
    np.testing.assert_allclose(m[both], (a[both] + b[both]) / 2)
    only_a = np.isfinite(a) & ~np.isfinite(b)  # input b is published a month later
    np.testing.assert_allclose(m[only_a], a[only_a])
    np.testing.assert_allclose(sp[both], a[both] - b[both])


def test_derived_variable_is_a_candidate_everywhere(loaded_db, capsys):
    res = derived.define("price", "cocoa_mom", "diff(fred_pcocousdm)", "cocoa momentum")
    assert res["created"] and res["screening"] is not None
    again = derived.define("price", "cocoa_mom", "diff( fred_pcocousdm )")
    assert not again["created"]
    with pytest.raises(derived.DeriveError, match="already exists"):
        derived.define("price", "cocoa_mom", "yoy(fred_pcocousdm)")
    assert "dv_cocoa_mom" in {v["name"] for v in cli.list_variables("price")}  # bp vars
    found = screening.search("price", query="cocoa_mom")
    assert [c["name"] for c in found["candidates"]] == ["dv_cocoa_mom"]  # bp search-vars
    scr = screening.screen("price")
    assert "dv_cocoa_mom" in set(scr["name"])  # screened like a catalogue series
    assert cli.main(["experiment", "--target", "price", "--vars", "dv_cocoa_mom@hazelnuts", "--note", "x"]) == 0
    assert output.parse(capsys.readouterr().out)["vars"] == ["dv_cocoa_mom@hazelnuts"]
    inputs = features.build_inputs("price", ["dv_cocoa_mom@hazelnuts"], folds.earliest_fold())
    mats = {s.supplier_id: s.material_id for s in features._suppliers()}
    hazel = np.array([mats.get(s) == "hazelnuts" for s in inputs["series_ids"]])
    x = inputs["past_covariates"][:, 0, :]
    assert np.isnan(x[~hazel]).all() and np.isfinite(x[hazel]).all()  # scoped: the other flows are masked


def test_per_flow_derived_variable_gives_each_flow_its_own_series(loaded_db):
    res = derived.define("volume", "own_hs6_uv", "lag(per_flow(uv_{hs6}_all), 1)", "price of the flow's product")
    assert res["per_series"] and res["publication_lag"] == config.PUBLICATION_LAG["comext"]
    inputs = features.build_inputs("volume", ["dv_own_hs6_uv"], folds.earliest_fold())
    x = inputs["past_covariates"][:, 0, :]
    mats = {s.supplier_id: s.material_id for s in features._suppliers()}
    by_mat = {}
    for b, sid in enumerate(inputs["series_ids"]):
        by_mat.setdefault(mats.get(sid), []).append(b)
    rows = [x[ix[0]] for ix in by_mat.values() if np.isfinite(x[ix[0]]).all()]
    assert len(rows) >= 2 and not np.allclose(rows[0], rows[1])


# --------------------------------------------------------------------------- bp search
def _stub_scores(variables: list[str]) -> list[float]:
    """Per-fold scores of a fake model: a and b help 0.02 each on every fold, c 0.0005 (below the margin),
    e helps folds 1-2 but hurts fold 3, d hurts."""
    s = set(variables)
    base = np.array([0.30, 0.30, 0.30])
    base -= 0.02 * ("a" in s) + 0.02 * ("b" in s) + 0.0005 * ("c" in s) - 0.01 * ("d" in s)
    base += np.array([-0.006, -0.006, 0.009]) * ("e" in s)
    return list(base)


def _stub_evaluate_many(target, var_sets, model=None, horizon=config.HORIZON, lf=None):
    out = []
    for vs in var_sets:
        sc = _stub_scores(vs)
        per_fold = [
            {"fold": f, "wape": x, "wql": x, "mase": x, "bias": 0.0, "coverage": 0.8} for f, x in zip(FOLD_DAYS, sc)
        ]
        m = float(np.mean(sc))
        out.append({"mean_wape": m, "mean_wql": m, "mean_mase": m, "bias": 0.0, "coverage": 0.8, "per_fold": per_fold})
    return out


def test_search_finds_the_known_good_set(monkeypatch):
    written = []
    monkeypatch.setattr(cli, "evaluate_many", _stub_evaluate_many)
    monkeypatch.setattr(cli, "experiments_df", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(cli, "_write_rows", lambda run_id, target, vs, res, note, agent, tid: written.append(note))
    res = search.run("demand", ["d", "c", "e", "a", "b"], budget=100, metric="wape")
    # c helps a little on every fold: kept (DropOneRule.POSITIVE); e costs fold 3 more than the margin: pruned
    assert sorted(res["compliant"]["vars"]) == ["a", "b", "c"]
    assert res["compliant"]["passes_margin_rule"] and res["compliant"]["delta_vs_baseline"] == pytest.approx(-0.0405)
    assert set(res["best"]["vars"]) >= {"a", "b"} and res["best"]["score"] <= res["compliant"]["score"]
    actions = [p["action"] for p in res["path"]]
    assert actions[:2] == ["add a", "add b"] and "drop e" in actions
    assert res["evaluated"] == len(written) and all(n.startswith(f"search {res['search_id']}: ") for n in written)
    strict = search.run("demand", ["d", "c", "e", "a", "b"], budget=100, metric="wape", rule=search.ForwardRule.MARGIN)
    assert sorted(strict["compliant"]["vars"]) == ["a", "b"]
    small = search.run("demand", ["d", "c", "e", "a", "b"], budget=4, metric="wape")  # out of budget early
    assert small["evaluated"] <= 4 and small["stopped"] == "budget"
    pruned = search.run("demand", ["a", "b", "c", "d"], budget=100, metric="wape", prune_only=True)
    assert sorted(pruned["compliant"]["vars"]) == ["a", "b", "c"]
    monkeypatch.setattr(config, "DROP_ONE_RULE", config.DropOneRule.MARGIN)  # the strict rule drops c too
    strict = search.run("demand", ["a", "b", "c", "d"], budget=100, metric="wape", prune_only=True)
    assert sorted(strict["compliant"]["vars"]) == ["a", "b"]


def test_search_on_fixture_data_records_its_experiments(loaded_db, capsys):
    argv = ["search", "--target", "demand", "--vars", "working_days_fr,weekdays,fr_bakery_index", "--budget", "12"]
    assert search.main(argv) == 0
    out = output.lines(capsys.readouterr().out)
    res = out[-1]
    assert res["event"] == "result" and res["evaluated"] <= 12 and res["path"]
    df = cli.experiments_df("demand")
    mine = df[df["note"].str.startswith(f"search {res['search_id']}:")]
    assert mine["run_id"].nunique() == res["evaluated"] and len(mine) == 3 * res["evaluated"]
    comp = res["compliant"]["vars"]
    assert not cli.margin_check("demand", comp, "wape")  # freeze would accept it
    assert cli.main(["freeze", "--target", "demand", "--vars", ",".join(comp), "--why", "search test"]) == 0


def test_batching_different_covariates_matches_single_predictions(loaded_db):
    d = folds.earliest_fold()
    a = features.build_inputs("volume", ["hs6_total_imports"], d)
    b = features.build_inputs("volume", ["matched_sector_fr"], d)
    batched = runner.predict_many([a, b])
    for x, y in zip((a, b), batched):
        single = runner.predict(x)
        for q in ("p10", "p50", "p90"):
            np.testing.assert_allclose(y[q], single[q], rtol=1e-4, atol=1e-5)


# --------------------------------------------------------------------------- freeze refusals
def _fake_run(scores: dict[str, float], vars_: list[str]) -> dict:
    per_fold = {f: {m: s for m in config.TUNING_METRICS} for f, s in scores.items()}
    mean = float(np.mean(list(scores.values())))
    return {"run_id": "x", "vars": vars_, **{f"mean_{m}": mean for m in config.TUNING_METRICS}, "per_fold": per_fold}


def test_freeze_refusal_names_the_failures_and_the_compliant_subset(monkeypatch):
    f1, f2, f3 = FOLD_DAYS
    runs = {
        frozenset(): _fake_run({f1: 0.30, f2: 0.30, f3: 0.30}, []),
        frozenset({"a"}): _fake_run({f1: 0.25, f2: 0.25, f3: 0.25}, ["a"]),
        frozenset({"b"}): _fake_run({f1: 0.299, f2: 0.31, f3: 0.30}, ["b"]),
        frozenset({"a", "b"}): _fake_run({f1: 0.249, f2: 0.251, f3: 0.249}, ["a", "b"]),
    }

    class Index(cli.RunIndex):
        def __init__(self, target, history_start=None):
            self.target, self.runs = target, dict(runs)

    monkeypatch.setattr(cli, "RunIndex", Index)
    monkeypatch.setattr(cli, "find_run", lambda t, vs, hs=None: runs.get(frozenset(vs)))
    monkeypatch.setattr(config, "DROP_ONE_RULE", config.DropOneRule.MARGIN)  # b helps by 0.0003 only
    issues = cli.margin_check("demand", ["a", "b"], "wape", 0.003)
    msg = cli.refusal("demand", ["a", "b"], issues, "wape", 0.003)
    assert "b: dropping it costs only" in msg and "Failing variables: b" in msg
    assert "--vars a " in msg and "Compliant subset already evaluated: a" in msg and "--override" not in msg
    issues = cli.margin_check("demand", ["b"], "wape", 0.003)
    assert {i.fold for i in issues} == {f1, f2, f3}
    msg = cli.refusal("demand", ["b"], issues, "wape", 0.003)
    assert f"fold {f2}: the set beats history only by" in msg and "./bp search --target demand --prune" in msg


# --------------------------------------------------------------------------- async jobs
def _slow_fetch(query, target=None, material=None, filters="", max_time_s=200, dry_run=False, echo=False):
    time.sleep(0.8)
    return {"name": "ext_fake_series", "rows": 12, "query": query}


def test_web_agent_tools_are_async_jobs(served, monkeypatch):
    from biscuitpilot.discover import fetch

    monkeypatch.setattr(fetch, "fetch", _slow_fetch)
    url = served.register({"BP_AGENT": "vibe", "BP_SESSION_ID": "tune-test-jobs"})
    me = worker.Worker.token(url)
    t0 = time.monotonic()
    sub = served.run(["fetch-series", "--target", "price", "--query", "monthly freight index"], {}, me)
    assert time.monotonic() - t0 < 0.5  # answers at once, no BrokenPipe-prone long call
    handle = output.parse(sub["stdout"])
    assert handle["status"] == "running" and handle["poll"].startswith(f"./bp job {handle['job_id']}")
    running = output.parse(served.run(["job", handle["job_id"], "--wait", "0"], {}, me)["stdout"])
    assert running["status"] == "running" and "result" not in running
    other = served.run(["job", handle["job_id"]], {}, "f" * 32)  # another session cannot read it
    assert other["returncode"] == 2 and "unknown job" in output.parse(other["stdout"])["error"]
    done = output.parse(served.run(["job", handle["job_id"], "--wait", "30"], {}, me)["stdout"])
    assert done["status"] == "done" and done["result"]["name"] == "ext_fake_series" and done["returncode"] == 0
    listing = output.parse(served.run(["job"], {}, me)["stdout"])
    assert [j["job_id"] for j in listing["jobs"]] == [handle["job_id"]]
    assert served.drain(url, 1) == []
    bad = served.run(["job", "job-../../etc"], {}, me)
    assert bad["returncode"] == 2


def test_job_next_returns_whichever_job_finishes_first(served, monkeypatch):
    from biscuitpilot.discover import fetch

    monkeypatch.setattr(fetch, "fetch", _slow_fetch)
    url = served.register({"BP_AGENT": "vibe", "BP_SESSION_ID": "tune-test-next"})
    me = worker.Worker.token(url)
    nothing = output.parse(served.run(["job", "--next", "--wait", "5"], {}, me)["stdout"])
    assert nothing["finished"] == [] and nothing["next"] == "no job left running"  # returns at once
    ids = {
        output.parse(served.run(["fetch-series", "--target", "price", "--query", q], {}, me)["stdout"])["job_id"]
        for q in ("monthly freight index", "monthly energy index")
    }
    seen: set[str] = set()
    for _ in range(4):
        got = output.parse(served.run(["job", "--next", "--wait", "30"], {}, me)["stdout"])
        assert got["finished"], got  # waited for one
        assert all(j["status"] == "done" and j["result"]["name"] == "ext_fake_series" for j in got["finished"])
        seen |= {j["job_id"] for j in got["finished"]}
        if seen == ids:
            break
    assert seen == ids
    again = output.parse(served.run(["job", "--next", "--wait", "0"], {}, me)["stdout"])
    assert again["finished"] == []  # each result is delivered once
    assert served.drain(url, 1) == []


def test_search_is_an_async_job_through_the_wrapper(served, monkeypatch, tmp_path):
    import subprocess

    run.ensure_workspace()
    url = served.register({"BP_AGENT": "vibe", "BP_SESSION_ID": "tune-test-search-job"})
    env = {**__import__("os").environ, "BP_WORKER_URL": url}
    wrapper = str(config.AGENT_WORKSPACE / "bp")
    r = subprocess.run(
        [wrapper, "search", "--target", "demand", "--vars", "weekdays,working_days_fr", "--budget", "6"],
        capture_output=True,
        text=True,
        env=env,
    )
    handle = output.parse(r.stdout)
    assert r.returncode == 0 and handle["command"] == "search", r.stdout + r.stderr
    r = subprocess.run([wrapper, "job", handle["job_id"], "--wait", "200"], capture_output=True, text=True, env=env)
    done = output.parse(r.stdout)
    assert done["status"] == "done", r.stdout
    assert done["result"]["compliant"]["passes_margin_rule"] and done["result"]["target"] == "demand"
    df = cli.experiments_df("demand")
    assert set(df[df["note"].str.contains(done["result"]["search_id"])]["agent"]) <= {"vibe"}


def test_bp_job_needs_the_worker(capsys):
    assert worker.main(["job", "job-0123456789"]) == 2
    assert "worker" in output.parse(capsys.readouterr().out)["error"]


# --------------------------------------------------------------------------- audit
def test_audit_outside_is_a_parent_path_not_jq():
    flagged = {
        "cat ../README.md": True,
        "cd .. && ls": True,
        "ls ..": True,
        "ls ~/": True,
        "./bp derive --list | tail -1 | jq '.. | objects | select(has(\"expr\"))'": False,
        './bp sql "SELECT 1" | jq -r \'.rows[] | .[2] + ".." + .[3]\'': False,
    }
    for cmd, want in flagged.items():
        got = any(
            w["violation"] == "outside the workspace" for w in run.audit([{"tool": "bash", "input": {"command": cmd}}])
        )
        assert got is want, cmd


def test_audit_flags_background_jobs_long_sleeps_and_tmp():
    cmds = {
        'nohup ./bp fetch-series --target demand --query "x" > /tmp/fetch1.log 2>&1 &': {
            run.AuditViolation.BACKGROUND,
            run.AuditViolation.TMP_WRITE,
        },
        "./bp discover --query x & ./bp vars --target demand": {run.AuditViolation.BACKGROUND},
        "sleep 115; tail -c 3000 /tmp/fetch1.log": {run.AuditViolation.LONG_SLEEP},
        "sleep 30": {run.AuditViolation.LONG_SLEEP},
        "sleep 2m": {run.AuditViolation.LONG_SLEEP},
        "./bp history --target demand | tee /tmp/h.json": {run.AuditViolation.TMP_WRITE},
        "sleep 5; ./bp job job-0123456789": set(),
        "./bp history --target demand && ./bp vars --target demand 2>&1 | tail -3": set(),
        './bp search --target price --from-search "R&D" --budget 100': set(),
        './bp sql "SELECT count() FROM supply_flows"': set(),
        "./bp job job-0123456789 --wait 120": set(),
    }
    for cmd, want in cmds.items():
        got = {w["violation"] for w in run.audit([{"tool": "bash", "input": {"command": cmd}}])}
        assert got == want, (cmd, got)


def test_readme_and_prompt_teach_the_job_pattern():
    run.ensure_workspace()
    readme = (config.AGENT_WORKSPACE / "README.md").read_text()
    for tool in ("./bp sql", "./bp derive", "./bp search", "./bp job"):
        assert tool in readme
    assert "nohup" in readme and "backtest" not in readme and "bp eval" not in readme
    prompt = run.build_prompt("price", 45)
    assert "./bp job <job_id>" in run.SYSTEM_PROMPT and "./bp search" in prompt and "./bp sql" in prompt
    assert "Previous rounds" not in prompt
    text = (config.AGENT_WORKSPACE / "bp").read_text()
    allowed = text.split("case")[1].split("esac")[0]
    for cmd in ("sql", "derive", "search", "job"):
        assert cmd in allowed and cmd in worker.ALLOWED
    assert not {"eval", "backtest", "leaderboard", "tune", "loop", "worker", "screen-vars"} & set(worker.ALLOWED)


# --------------------------------------------------------------------------- auto-freeze + rounds
@pytest.fixture
def fake_vibe(tmp_path, monkeypatch):
    import os
    import sys

    tests = Path(__file__).resolve().parent
    bindir = tmp_path / "bin"
    bindir.mkdir()
    exe = bindir / "vibe"
    exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{tests / "fake_vibe.py"}" "$@"\n')
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    log = tmp_path / "vibe_calls.jsonl"
    monkeypatch.setenv("FAKE_VIBE_LOG", str(log))
    monkeypatch.delenv("BP_SESSION_ID", raising=False)
    monkeypatch.delenv("BP_METRIC", raising=False)
    return log


def test_tune_auto_freezes_when_vibe_stops_without_freezing(loaded_db, fake_vibe, capsys, monkeypatch):
    script = [
        './bp experiment --target {target} --vars "" --note "baseline"',
        './bp experiment --target {target} --vars weekdays --note "calendar"',
        './bp experiment --target {target} --vars weekdays,working_days_fr --note "calendar x2"',
    ]
    monkeypatch.setenv("FAKE_VIBE_SCRIPT", json.dumps(script))
    argv = ["tune", "--target", "volume", "--max-turns", "5", "--eval-model", "28M", "--no-report", "--quiet"]
    assert run.main(argv) == 0
    summary = output.lines(capsys.readouterr().out)[-1]
    assert summary["freeze_source"] == "auto" and summary["frozen"] is not None
    frozen = runner.frozen_config("volume")
    assert frozen["rationale"].startswith(run.AUTO_TAG) and "holdout" not in frozen["rationale"].lower()
    assert not cli.margin_check("volume", list(frozen["vars"]), "mase")  # the auto-freeze obeys the rule
    assert summary["holdout"]  # scored like any freeze
    rows = {r["session_id"]: r for r in leaderboard.rows("volume", freeze_source=True)}
    assert rows[summary["session_id"]]["freeze_source"] == "auto"
    assert "freeze_source" not in leaderboard.rows("volume")[0]  # the API payload is unchanged
    board = leaderboard.write()
    assert "(auto-freeze)" in board["markdown"].read_text()
    prev = memory.last_run("volume")  # `bp loop --resume` starts from this run
    assert prev is not None and prev.session_id == summary["session_id"] and prev.freeze_source == "auto"
    note = memory.summary(prev)
    assert note.startswith("Previous run (") and "frozen automatically" in note
    assert not [n for n in _holdout_numbers(summary["session_id"]) if n in note]
    off = ["tune", "--target", "volume", "--max-turns", "1", "--eval-model", "none", "--no-report", "--quiet"]
    assert run.main([*off, "--no-auto-freeze"]) == 1
    assert output.lines(capsys.readouterr().out)[-1]["frozen"] is None


def _holdout_numbers(session_id: str) -> list[str]:
    ev = db.query_df(
        "SELECT wape, wql, mase, bias, coverage FROM {db}.holdout_evals WHERE tuning_session_id = {s:String}",
        {"s": session_id},
    )
    assert len(ev) == 3  # seasonal naive, history only, the frozen set
    nums = []
    for v in ev.to_numpy().ravel():
        if np.isfinite(v) and abs(v) > 1e-3:
            nums += [f"{v:.4f}", f"{v:.5f}", repr(float(v)), str(round(float(v), 4))]
    return nums


def test_multi_round_loop_prompts_carry_validation_only(loaded_db, fake_vibe, capsys, monkeypatch):
    script = [
        './bp experiment --target {target} --vars "" --note "baseline"',
        './bp experiment --target {target} --vars working_days_fr --note "calendar"',
        "./bp derive --target {target} --name biscuit_de_yoy --expr 'yoy(prod_de_c1072)'",
        "./bp freeze --target {target} --vars working_days_fr,weekdays --why 'not evaluated'",  # refused
        './bp freeze --target {target} --vars "" --why "kept: nothing"',
    ]
    monkeypatch.setenv("FAKE_VIBE_SCRIPT", json.dumps(script))
    argv = ["loop", "--targets", "demand", "--rounds", "2", "--max-turns", "6", "--eval-model", "28M", "--quiet"]
    assert loop.main(argv) == 0
    summary = output.lines(capsys.readouterr().out)[-1]
    assert len(summary["rounds"]) == 2 and summary["runs"] == summary["rounds"][-1]
    first = summary["rounds"][0][0]
    assert first["holdout"]  # the holdout eval ran after round 1's freeze ...
    prompts = [
        Path(json.loads(line)[json.loads(line).index("--prompt-file") + 1]).read_text()
        for line in fake_vibe.read_text().splitlines()
    ]
    assert len(prompts) == 2 and "Previous rounds" not in prompts[0]
    p2 = prompts[1]
    assert "round 2 of 2" in p2 and "Round 1 (" in p2 and "dv_biscuit_de_yoy = yoy(prod_de_c1072)" in p2
    assert "working_days_fr" in p2 and "failed commands (1)" in p2 and "freeze --target demand" in p2
    leaks = [n for n in _holdout_numbers(first["session_id"]) if n in p2]
    assert not leaks, f"holdout numbers in the round-2 prompt: {leaks}"  # ... and never reaches the prompt
    assert "holdout" not in p2.lower().replace("held-out", "")
    info = memory.RoundInfo.of({**first, "round": 1, "holdout": {"wape": 0.123456}})
    assert "holdout" not in {f for f in memory.RoundInfo.__dataclass_fields__}
    assert "0.1235" not in memory.summary(info)


def test_memory_summary_reads_no_holdout_table(loaded_db, monkeypatch):
    seen = []
    real = db.query_df
    monkeypatch.setattr(db, "query_df", lambda sql, *a, **k: (seen.append(sql), real(sql, *a, **k))[1])
    info = memory.RoundInfo(
        1, "demand", "tune-none", "2000-01-01 00:00:00", "2999-01-01 00:00:00", "wape", "finished", None
    )
    memory.summary(info)
    assert seen and not any("holdout" in s or "tuning_runs" in s or "backtests" in s for s in seen)
    memo.clear()


def test_auto_freeze_finishes_missing_drop_one_runs(monkeypatch):
    """A session set that beats history on every fold but whose drop-one runs Vibe never finished is
    ablated and frozen, rather than skipped (h3-209M price, 2026-12-08)."""
    best, ok = ["a", "b"], ["c", "d"]
    ablated: list[list[str]] = []
    runs = [
        {"agent": "vibe", "ts": "2", "vars": best, "mean_wape": 0.18},
        {"agent": "vibe", "ts": "2", "vars": ok, "mean_wape": 0.19},
    ]

    def check(target, vs, metric, min_gain, index):
        match vs:
            case ["a", "b"]:
                return [cli.MarginIssue(cli.Violation.FOLD_GAIN, "fold 4", fold="f4", gain=0.001)]
            case ["c", "d"] if not ablated:
                return [cli.MarginIssue(cli.Violation.NO_ABLATION, f"{v}: no run", v) for v in vs]
        return []

    class Index:
        def __init__(self, target):
            pass

        def get(self, vs):
            return {"mean_wape": 0.19}

    monkeypatch.setattr(cli, "runs", lambda target: runs)
    monkeypatch.setattr(cli, "margin_check", check)
    monkeypatch.setattr(cli, "ablate", lambda target, vs, *a: ablated.append(vs))
    monkeypatch.setattr(cli, "RunIndex", Index)
    monkeypatch.setattr(cli, "baseline", lambda target: None)
    monkeypatch.setattr(cli, "freeze", lambda target, vs, why, *a: {"vars": vs, "why": why})
    out = run.auto_freeze("price", "s", "1", "wape", 0.003, "time_limit")
    assert ablated == [ok] and out["vars"] == ok and "passes the margin rule" in out["why"]


def test_deadline_stop_is_a_time_limit():
    from biscuitpilot.tracing import ExitReason, exit_reason

    assert exit_reason({}, 1, timed_out=True) is ExitReason.TIME_LIMIT
    assert exit_reason({"outcome": "Stopped: deadline"}, 1) is ExitReason.TIME_LIMIT
    assert exit_reason({}, 1) is ExitReason.ERROR and exit_reason({}, 0, timed_out=True) is ExitReason.FINISHED


def test_worker_lock_is_first_come_first_served():
    import threading
    import time

    from biscuitpilot.tuner.worker import FairLock

    lock, order = FairLock(), []

    def search():  # takes the lock again right after each step
        for i in range(3):
            with lock:
                order.append(f"step{i}")
                time.sleep(0.05)

    t = threading.Thread(target=search)
    t.start()
    time.sleep(0.02)
    with lock:  # queued during step0: served before step1
        order.append("freeze")
    t.join()
    assert order.index("freeze") == 1
