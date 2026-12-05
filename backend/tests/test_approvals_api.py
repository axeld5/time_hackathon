"""Approval gate + API route shapes against the fixture DB (FastAPI TestClient)."""

import subprocess
import sys
import time

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from biscuitpilot import approvals, config, db
from biscuitpilot.api import jobs
from biscuitpilot.api.main import app

PROPOSAL_KEYS = {"proposal_id", "material_id", "material_name", "unit", "supplier_id", "supplier_name", "order_week",
                 "delivery_week", "qty", "expected_unit_price", "expected_cost", "reason_code", "explanation",
                 "status", "qty_override", "langfuse_url"}
SERIES_KEYS = {"week", "p10", "p50", "p90", "actual"}


@pytest.fixture(scope="module")
def client(fixture_db):
    with TestClient(app) as c:
        yield c


def _pid(fixture_db, i):
    return fixture_db["proposal_id"].iloc[i]


def _po_rows(pid):
    return db.query_df("SELECT * FROM {db}.purchase_orders FINAL WHERE proposal_id = {p:String}", {"p": pid})


# --------------------------------------------------------------------------- approvals gate
def test_execute_without_approval_raises(fixture_db):
    pid = _pid(fixture_db, 0)
    with pytest.raises(approvals.NotApprovedError):
        approvals.execute(pid)
    assert _po_rows(pid).empty


def test_reject_then_execute_raises_and_no_po(fixture_db):
    pid = _pid(fixture_db, 1)
    p = approvals.decide(pid, "rejected", "alice", "trop cher")
    assert p["status"] == "rejected"
    with pytest.raises(approvals.NotApprovedError):
        approvals.execute(pid)
    assert _po_rows(pid).empty


def test_modify_requires_qty(fixture_db):
    with pytest.raises(ValueError):
        approvals.decide(_pid(fixture_db, 2), "modified", "alice")
    with pytest.raises(ValueError):
        approvals.decide(_pid(fixture_db, 2), "bogus", "alice")
    with pytest.raises(approvals.ProposalNotFound):
        approvals.decide("P-nope", "approved", "alice")


def test_modify_uses_qty_override_and_execute_is_idempotent(fixture_db):
    pid = _pid(fixture_db, 2)
    approvals.decide(pid, "approved", "alice")
    p = approvals.decide(pid, "modified", "bob", "lot réduit", qty_override=1234)
    assert p["status"] == "modified" and p["qty_override"] == 1234
    r1 = approvals.execute(pid)
    r2 = approvals.execute(pid)
    assert r1["po_id"] == r2["po_id"] and r1["created"] and not r2["created"]
    rows = _po_rows(pid)
    assert len(rows) == 1
    assert rows["qty"].iloc[0] == 1234 and rows["status"].iloc[0] == "outbox"
    with pytest.raises(approvals.AlreadyExecutedError):
        approvals.decide(pid, "rejected", "carol")


def test_latest_decision_wins(fixture_db):
    pid = _pid(fixture_db, 3)
    approvals.decide(pid, "rejected", "alice")
    approvals.decide(pid, "approved", "bob")
    assert approvals.get_proposal(pid)["status"] == "approved"
    assert approvals.execute(pid)["status"] == "outbox"


def test_executed_po_counts_as_incoming_when_replanning(fixture_db):
    from biscuitpilot.prescribe import data
    c = data.committed_orders()
    assert set(c["proposal_id"]) >= {_pid(fixture_db, 2), _pid(fixture_db, 3)}


# --------------------------------------------------------------------------- API reads
def test_overview_shape(client):
    r = client.get("/api/overview")
    assert r.status_code == 200
    j = r.json()
    assert set(j) == {"as_of", "decision_week", "horizon_weeks", "site", "product", "kpis", "risks", "demand_total",
                      "disclaimer"}
    assert j["decision_week"] == config.LIVE_DECISION.isoformat() and j["horizon_weeks"] == 26
    assert set(j["kpis"]) == {"demand_next_horizon_kg", "demand_vs_last_year_pct", "purchase_budget_eur",
                              "proposals_pending", "materials_at_risk"}
    assert len(j["demand_total"]) == 26
    assert set(j["demand_total"][0]) == SERIES_KEYS | {"last_year"}
    assert j["demand_total"][0]["last_year"] > 0
    assert any(r["material_id"] == "noisettes" and r["level"] == "high" for r in j["risks"])
    assert set(j["site"]) == {"site_id", "name", "city", "lat", "lon"}


def test_demand_shape(client):
    j = client.get("/api/demand").json()
    assert {c["channel_id"] for c in j["channels"]} == set(config.CHANNELS)
    c = j["channels"][0]
    assert set(c) == {"channel_id", "name", "series"} and set(c["series"][0]) == SERIES_KEYS


def test_materials_shape(client):
    j = client.get("/api/materials").json()
    assert len(j) == len(config.MATERIALS)
    assert set(j[0]) == {"material_id", "name", "unit", "need_horizon_p50", "need_horizon_p90", "stock", "on_order",
                         "cover_weeks", "risk", "pending_proposals"}
    assert all(m["risk"] in ("low", "medium", "high") for m in j)
    assert any(m["risk"] == "low" for m in j)        # pending proposals count as incoming in the projection


def test_material_detail_shape(client):
    r = client.get("/api/materials/noisettes")
    assert r.status_code == 200
    j = r.json()
    assert set(j) == {"material", "weekly", "suppliers", "proposals"}
    assert set(j["weekly"][0]) == {"week", "need_p50", "need_p90", "projected_stock", "incoming"}
    s = j["suppliers"][0]
    assert set(s) == {"supplier_id", "name", "nominal_lead_weeks", "price", "delay_days", "fill_rate"}
    assert set(s["price"][0]) == SERIES_KEYS and len(s["fill_rate"]) == 26
    assert j["proposals"] and PROPOSAL_KEYS <= set(j["proposals"][0])
    assert client.get("/api/materials/caviar").status_code == 404


def test_suppliers_shape(client):
    j = client.get("/api/suppliers").json()
    assert len(j["suppliers"]) == len(config.SUPPLIERS)
    assert set(j["suppliers"][0]) == {"supplier_id", "name", "material_id", "city", "lat", "lon", "nominal_lead_weeks",
                                      "price_trend_pct", "delay_days_p50", "fill_rate_p50", "risk"}
    tr = next(s for s in j["suppliers"] if s["supplier_id"] == "noisettes_turquie")
    assert tr["risk"] == "high" and tr["fill_rate_p50"] < 0.5


def test_proposals_shape_and_filter(client):
    allp = client.get("/api/proposals").json()
    assert allp and PROPOSAL_KEYS <= set(allp[0])
    assert all(p["po_id"] is None or p["po_id"].startswith("PO-") for p in allp)
    assert allp[0]["langfuse_url"] is None or allp[0]["langfuse_url"].startswith("https://")
    pend = client.get("/api/proposals", params={"status": "pending"}).json()
    assert all(p["status"] == "pending" for p in pend) and len(pend) < len(allp)
    assert client.get("/api/proposals", params={"status": "nope"}).status_code == 422


def test_backtest_shape(client):
    j = client.get("/api/backtest").json()
    t = next(t for t in j["targets"] if t["target"] == "demand")
    assert t["decision_week"] == config.HOLDOUT_DECISION.isoformat()
    assert {m["method"] for m in t["methods"]} == {"seasonal_naive", "timestral_history_only", "timestral_vibe",
                                                    "timestral_enriched"}
    assert set(t["methods"][0]) == {"method", "wape", "bias", "coverage", "wql", "mase", "vars"}
    assert set(t["series"][0]) == {"week", "actual", "seasonal_naive", "timestral_history_only", "timestral_vibe",
                                   "timestral_enriched", "p10", "p90"}
    assert t["series"][0]["actual"] > 0


def test_experiments_shape(client):
    j = client.get("/api/experiments").json()
    t = next(t for t in j["targets"] if t["target"] == "demand")
    assert set(t) == {"target", "frozen", "experiments", "variables"}
    assert set(t["frozen"]) == {"vars", "rationale", "frozen_at", "langfuse_url"}
    assert set(t["experiments"][0]) == {"run_id", "ts", "fold", "vars", "wape", "wql", "mase", "note",
                                       "langfuse_url"}
    st = {v["name"]: v for v in t["variables"]}
    assert st["christmas_season"]["status"] == "kept" and st["christmas_season"]["delta_wape"] < 0
    assert st["social_mentions"]["status"] == "dropped"
    assert st["rain_quimper"]["status"] == "never_tried"
    assert st["recolte_noisettes_turquie"]["status"] == "discovered"
    assert set(st["easter"]) == {"name", "description", "status", "delta_wape", "note"}


# --------------------------------------------------------------------------- API writes
def test_api_approve_modify_reject_execute(client, fixture_db):
    pid = _pid(fixture_db, 4)
    r = client.post(f"/api/proposals/{pid}/execute")
    assert r.status_code == 409
    r = client.post(f"/api/proposals/{pid}/modify", json={"decided_by": "alice", "qty": 0})
    assert r.status_code == 422
    r = client.post(f"/api/proposals/{pid}/reject", json={"decided_by": "alice", "comment": "non"})
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    r = client.post(f"/api/proposals/{pid}/modify", json={"decided_by": "alice", "qty": 777, "comment": ""})
    assert r.json()["status"] == "modified" and r.json()["qty_override"] == 777
    r = client.post(f"/api/proposals/{pid}/approve", json={"decided_by": "bob", "comment": "ok"})
    j = r.json()
    assert PROPOSAL_KEYS <= set(j) and j["status"] == "approved" and j["qty_override"] is None
    r = client.post(f"/api/proposals/{pid}/execute")
    assert r.status_code == 200 and r.json() == {"po_id": approvals.po_id_for(pid), "status": "outbox"}
    assert client.post(f"/api/proposals/{pid}/execute").json()["po_id"] == approvals.po_id_for(pid)
    assert client.post(f"/api/proposals/{pid}/reject", json={"decided_by": "x"}).status_code == 409
    assert client.post("/api/proposals/P-nope/approve", json={"decided_by": "x"}).status_code == 404


def test_cors(client):
    for origin in ("http://localhost:3000", "https://biscuitpilot-git-main.vercel.app"):
        r = client.get("/api/health", headers={"Origin": origin})
        assert r.headers.get("access-control-allow-origin") == origin
    r = client.get("/api/health", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in r.headers


# --------------------------------------------------------------------------- jobs
def _wait(client, job_id, timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = client.get(f"/api/jobs/{job_id}").json()
        if j["status"] in ("done", "failed"):
            return j
        time.sleep(0.2)
    raise AssertionError("job timeout")


def test_jobs_fail_clearly_when_other_branch_missing(client, monkeypatch):
    def missing(module, func):
        raise jobs.HookUnavailable(f"module {module} indisponible — branche non intégrée ({func})")

    monkeypatch.setattr(jobs, "hook", missing)
    r = client.post("/api/variables", json={"target": "demand", "name": "rain_quimper"})
    j = _wait(client, r.json()["job_id"])
    assert set(j) == {"job_id", "kind", "status", "log", "result"}
    assert j["status"] == "failed" and "biscuitpilot.tuner.run" in j["result"]["error"]
    j = _wait(client, client.post("/api/discover", json={"query": "récolte noisettes"}).json()["job_id"])
    assert j["status"] == "failed" and "discover" in j["result"]["error"]
    assert client.get("/api/jobs/nope").status_code == 404
    assert client.post("/api/variables", json={"target": "bogus", "name": "x"}).status_code == 422


def test_reintegrate_variable_with_hooks_and_db_release(client, monkeypatch):
    """The orchestration runs end to end with stand-in hooks; inside the validation step the DB is
    released so a SUBPROCESS can open the chDB directory, and API reads answer 503 meanwhile."""
    seen = {}

    def validate_variables(target, vars_):
        code = "from biscuitpilot import db; print(db.query_df('SELECT count() AS c FROM {db}.forecasts')['c'][0])"
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
        seen["subprocess_rc"], seen["out"], seen["err"] = p.returncode, p.stdout.strip(), p.stderr[-300:]
        seen["api_status"] = client.get("/api/materials").status_code
        return {"wape": 0.08, "baseline_wape": 0.081}

    def forecast(target, variables, decision_week, horizon=26):
        df = db.query_df("SELECT series_id, week, p10, p50, p90 FROM {db}.forecasts WHERE kind='live' "
                         "AND target={t:String} AND run_id='fx-live-demand'", {"t": target})
        df[["p10", "p50", "p90"]] *= 1.05
        return df

    real_hook = jobs.hook
    fakes = {("biscuitpilot.tuner.run", "validate_variables"): validate_variables,
             ("biscuitpilot.forecast.runner", "forecast"): forecast}
    monkeypatch.setattr(jobs, "hook", lambda m, f: fakes.get((m, f)) or real_hook(m, f))
    j = _wait(client, client.post("/api/variables", json={"target": "demand", "name": "rain_quimper"}).json()["job_id"])
    assert j["status"] == "done", j
    assert seen["subprocess_rc"] == 0, seen
    assert int(seen["out"]) > 0
    assert seen["api_status"] == 503
    assert "rain_quimper" in j["result"]["vars"] and j["result"]["n_proposals"] > 0
    assert "rain_quimper" in jobs.current_frozen_vars("demand")
    # API works again after the job (session reopened lazily)
    assert client.get("/api/materials").status_code == 200
    props = client.get("/api/proposals").json()
    assert props and all(p["status"] == "pending" for p in props)       # new run is the current plan
