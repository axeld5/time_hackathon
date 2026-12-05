"""Company-scoped resource routes (docs/API_CONTRACT.md) against the fixture DB (FastAPI TestClient)."""

import pytest
from fastapi.testclient import TestClient

from biscuitpilot import config
from biscuitpilot.api.main import app

C = "/api/companies/biscuiterie_demo"


@pytest.fixture(scope="module")
def client(fixture_db):
    with TestClient(app) as c:
        yield c


def _all(client, url, **params):
    """Follow next_cursor to the end of a collection."""
    items, cursor = [], None
    while True:
        r = client.get(url, params={**params, **({"cursor": cursor} if cursor else {})})
        assert r.status_code == 200, r.text
        body = r.json()
        items += body["items"]
        cursor = body["next_cursor"]
        if not cursor:
            return items


# --------------------------------------------------------------------------- companies and sites
def test_companies_and_scope(client):
    body = client.get("/api/companies").json()
    assert [c["company_id"] for c in body["items"]] == ["biscuiterie_demo"]
    assert body["next_cursor"] is None
    assert client.get(C).json()["country"] == "FR"
    assert client.get("/api/companies/nope").status_code == 404
    assert client.get("/api/companies/nope/products").status_code == 404


def test_sites(client):
    sites = client.get(f"{C}/sites").json()["items"]
    assert [s["site_id"] for s in sites] == [config.MAIN_SITE]
    assert sites[0]["company_id"] == "biscuiterie_demo"
    assert client.get(f"{C}/sites/{config.MAIN_SITE}").json()["city"] == "Quimper"
    assert client.get(f"{C}/sites/nowhere").status_code == 404


# --------------------------------------------------------------------------- products, recipes, pagination
def test_products_and_kinds(client):
    products = _all(client, f"{C}/products", limit=5)
    kinds = [p["kind"] for p in products]
    assert kinds == sorted(kinds, key=["finished", "intermediate", "material"].index)
    assert {p["product_id"] for p in products if p["kind"] == "finished"} == {config.PRODUCT_ID}
    mats = _all(client, f"{C}/products", kind="material")
    assert mats and all(p["kind"] == "material" and not p["has_recipe"] for p in mats)
    hits = client.get(f"{C}/products", params={"q": "hazel"}).json()["items"]
    assert "hazelnuts" in {p["product_id"] for p in hits}
    assert client.get(f"{C}/products", params={"kind": "gadget"}).status_code == 422


def test_cursor_is_tied_to_filters(client):
    first = client.get(f"{C}/products", params={"limit": 2}).json()
    assert len(first["items"]) == 2 and first["next_cursor"]
    second = client.get(f"{C}/products", params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert {p["product_id"] for p in second["items"]}.isdisjoint({p["product_id"] for p in first["items"]})
    bad = client.get(f"{C}/products", params={"limit": 2, "kind": "material", "cursor": first["next_cursor"]})
    assert bad.status_code == 422
    assert client.get(f"{C}/products", params={"cursor": "garbage"}).status_code == 422
    assert client.get(f"{C}/products", params={"limit": 201}).status_code == 422


def test_recipe(client):
    r = client.get(f"{C}/products/{config.PRODUCT_ID}/recipe").json()
    assert r["output_quantity"] == 1 and r["output_unit"] == "t"
    by_id = {i["product_id"]: i for i in r["inputs"]}
    assert set(by_id) == {"shell", "filling"}
    assert by_id["shell"]["kind"] == "intermediate" and by_id["shell"]["has_recipe"]
    assert by_id["shell"]["quantity"] == pytest.approx(0.6)
    shell = client.get(f"{C}/products/shell/recipe").json()
    flour = next(i for i in shell["inputs"] if i["product_id"] == "wheat_flour")
    assert flour["unit"] == "kg" and flour["quantity"] == pytest.approx(541.67, rel=1e-3)  # kg per t of shell
    assert client.get(f"{C}/products/hazelnuts").status_code == 200
    assert client.get(f"{C}/products/hazelnuts/recipe").status_code == 404
    assert client.get(f"{C}/products/unobtainium").status_code == 404


# --------------------------------------------------------------------------- suppliers and inventory
def test_suppliers(client):
    sups = _all(client, f"{C}/suppliers", product_id="hazelnuts")
    assert sups and all(s["product_id"] == "hazelnuts" and s["company_id"] == "biscuiterie_demo" for s in sups)
    sid = sups[0]["supplier_id"]
    assert client.get(f"{C}/suppliers/{sid}").json()["unit"] == "kg"
    assert client.get(f"{C}/suppliers/nobody__XX").status_code == 404


def test_inventory_snapshot(client):
    inv = client.get(f"{C}/sites/{config.MAIN_SITE}/inventory").json()
    assert inv["as_of"] is not None and inv["items"]
    one = client.get(f"{C}/sites/{config.MAIN_SITE}/inventory", params={"product_id": "hazelnuts"}).json()
    assert [i["product_id"] for i in one["items"]] == ["hazelnuts"]
    early = client.get(f"{C}/sites/{config.MAIN_SITE}/inventory", params={"as_of": "2000-01-01"}).json()
    assert early["as_of"] is None and early["items"] == []
    assert client.get(f"{C}/sites/nowhere/inventory").status_code == 404


# --------------------------------------------------------------------------- forecast runs
def test_forecast_runs(client):
    runs = _all(client, f"{C}/forecast-runs")
    assert runs and {r["kind"] for r in runs} <= {"live", "backtest"}
    live = next(r for r in runs if r["kind"] == "live" and "demand" in r["targets"])
    run = client.get(f"{C}/forecast-runs/{live['run_id']}").json()
    assert {c["target"] for c in run["target_configs"]} == set(live["targets"])
    assert len(run["series"]) == live["series_count"]
    demand = next(s for s in run["series"] if s["target"] == "demand")
    assert demand["product_id"] == config.PRODUCT_ID and demand["site_id"] == config.MAIN_SITE
    assert demand["quantity"] == "sales_demand" and demand["unit"] == "t"
    price_run = next(r for r in runs if r["kind"] == "live" and "price" in r["targets"])
    price_series = client.get(f"{C}/forecast-runs/{price_run['run_id']}").json()["series"]
    price = next(s for s in price_series if s["target"] == "price")
    assert price["supplier_id"] == price["series_id"] and price["unit"] == "EUR/kg"
    assert price["product_id"] == price["supplier_id"].split("__")[0]

    pts = client.get(
        f"{C}/forecast-runs/{live['run_id']}/points", params={"target": "demand", "series_id": demand["series_id"]}
    ).json()
    assert len(pts["items"]) == config.HORIZON
    assert all(p["p10"] <= p["p50"] <= p["p90"] for p in pts["items"])
    first = pts["items"][0]["period"]
    bounded = client.get(
        f"{C}/forecast-runs/{live['run_id']}/points",
        params={"target": "demand", "series_id": demand["series_id"], "from": first, "to": first},
    ).json()
    assert bounded["items"] == []  # `to` is exclusive
    miss = client.get(f"{C}/forecast-runs/{live['run_id']}/points", params={"target": "demand", "series_id": "nope"})
    assert miss.status_code == 404
    assert client.get(f"{C}/forecast-runs/{live['run_id']}/points", params={"series_id": "x"}).status_code == 422
    assert client.get(f"{C}/forecast-runs/nope").status_code == 404

    by_sup = _all(client, f"{C}/forecast-runs", supplier_id=price["supplier_id"])
    assert price_run["run_id"] in {r["run_id"] for r in by_sup} and live["run_id"] not in {r["run_id"] for r in by_sup}
    assert _all(client, f"{C}/forecast-runs", supplier_id="nobody__XX") == []


# --------------------------------------------------------------------------- backtests and experiments
def test_backtests(client):
    bts = _all(client, f"{C}/backtests", target="demand")
    assert bts and all(b["target"] == "demand" for b in bts)
    bt = client.get(f"{C}/backtests/{bts[0]['backtest_id']}").json()
    assert bt["baseline_method"] == "seasonal_naive"
    assert {sc["method"] for sc in bt["scores"]} == set(bt["methods"])
    assert bt["series_ids"] and bt["test_from"] <= bt["test_to"]
    pts = client.get(f"{C}/backtests/{bt['backtest_id']}/points", params={"series_id": bt["series_ids"][0]}).json()
    assert pts["items"] and any(p["actual"] is not None for p in pts["items"])
    assert client.get(f"{C}/backtests/{bt['backtest_id']}/points", params={"series_id": "nope"}).status_code == 404
    assert client.get(f"{C}/backtests/garbage").status_code == 404


def test_experiments(client):
    exps = _all(client, f"{C}/experiments", target="demand")
    assert exps and all(e["target"] == "demand" for e in exps)
    created = [e["created_at"] for e in exps]
    assert created == sorted(created, reverse=True)
    e = client.get(f"{C}/experiments/{exps[0]['experiment_id']}").json()
    assert len(e["folds"]) == len(config.VALIDATION_DECISIONS)
    assert client.get(f"{C}/experiments/nope").status_code == 404


# --------------------------------------------------------------------------- plans, proposals, decisions, orders
@pytest.fixture(scope="module")
def plan_id(client):
    plans = client.get(f"{C}/plans").json()["items"]
    assert plans
    return plans[0]["plan_id"]


def test_plans(client, plan_id):
    plan = client.get(f"{C}/plans/{plan_id}").json()
    assert plan["company_id"] == "biscuiterie_demo" and plan["site_id"] == config.MAIN_SITE
    assert plan["proposal_count"] > 0 and plan["horizon_months"] == config.HORIZON
    assert plan["decision_period"] == config.LIVE_DECISION.isoformat()
    for run_id in plan["forecast_run_ids"]:  # the plan links to the exact runs it used
        assert client.get(f"{C}/forecast-runs/{run_id}").status_code == 200
    assert client.get(f"{C}/plans/nope").status_code == 404
    assert plan_id in {p["plan_id"] for p in _all(client, f"{C}/plans", product_id="hazelnuts")}
    assert _all(client, f"{C}/plans", product_id="unobtainium") == []


def test_plan_requirements_follow_the_recipe(client, plan_id):
    reqs = _all(client, f"{C}/plans/{plan_id}/requirements", limit=200)
    by = {(r["output_product_id"], r["product_id"], r["period"]): r for r in reqs}
    period = reqs[0]["period"]
    top = by[(config.PRODUCT_ID, "shell", period)]
    shell_flour = by[("shell", "wheat_flour", period)]
    assert top["unit"] == "t" and shell_flour["unit"] == "kg"
    # wheat flour per t of shell (541.67 kg) x shell tonnes
    assert shell_flour["qty_p50"] == pytest.approx(top["qty_p50"] * 541.6666667, rel=1e-6)
    assert all(r["qty_p90"] >= r["qty_p50"] for r in reqs)
    only = _all(client, f"{C}/plans/{plan_id}/requirements", product_id="filling")
    assert only and {r["output_product_id"] for r in only} == {"filling"}
    assert client.get(f"{C}/plans/nope/requirements").status_code == 404


def test_plan_inventory_projections(client, plan_id):
    proj = _all(client, f"{C}/plans/{plan_id}/inventory-projections", product_id="hazelnuts")
    assert len(proj) == config.HORIZON and all(p["product_id"] == "hazelnuts" for p in proj)
    assert all(p["projected_qty"] >= 0 and p["unit"] == "kg" for p in proj)
    assert sum(p["planned_qty"] for p in proj) > 0


def test_plan_risks(client, plan_id):
    risks = _all(client, f"{C}/plans/{plan_id}/risks")
    levels = [r["level"] for r in risks]
    assert levels == sorted(levels, key=["high", "medium", "low"].index)
    # fixture shock: hazelnuts__TR forecast at ~45 % of its normal volume
    tr = [r for r in risks if r["supplier_id"] == "hazelnuts__TR" and r["kind"] == "supplier_availability"]
    assert tr and tr[0]["level"] == "high"
    assert {r["supplier_id"] for r in _all(client, f"{C}/plans/{plan_id}/risks", supplier_id="hazelnuts__TR")} == {
        "hazelnuts__TR"
    }
    assert all(r["level"] == "high" for r in _all(client, f"{C}/plans/{plan_id}/risks", level="high"))
    assert client.get(f"{C}/plans/{plan_id}/risks", params={"level": "extreme"}).status_code == 422


def test_proposals_require_plan(client, plan_id):
    assert client.get(f"{C}/proposals").status_code == 422
    items = _all(client, f"{C}/proposals", plan_id=plan_id)
    assert items and all(p["plan_id"] == plan_id for p in items)
    assert _all(client, f"{C}/proposals", plan_id="nope") == []
    assert client.get(f"{C}/proposals/nope").status_code == 404


def test_decision_and_order_flow(client, plan_id):
    pending = _all(client, f"{C}/proposals", plan_id=plan_id, status="pending")
    pid = pending[-1]["proposal_id"]
    base = f"{C}/proposals/{pid}"

    # no order before a decision
    assert client.post(f"{C}/purchase-orders", json={"proposal_id": pid}).status_code == 409
    # a modification needs a quantity, and only a modification takes one
    bad = client.post(f"{base}/decisions", json={"decision": "modified", "decided_by": "alice"})
    assert bad.status_code == 422
    bad = client.post(f"{base}/decisions", json={"decision": "approved", "decided_by": "alice", "quantity": 3})
    assert bad.status_code == 422

    r = client.post(f"{base}/decisions", json={"decision": "modified", "decided_by": "alice", "quantity": 1234})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["decision"] == "modified" and d["quantity"] == 1234
    assert r.headers["location"].endswith(f"/decisions/{d['decision_id']}")
    assert client.get(r.headers["location"]).json() == d
    assert client.get(f"{base}/decisions/D-nope").status_code == 404

    p = client.get(base).json()
    assert p["status"] == "modified" and p["current_decision"]["decision_id"] == d["decision_id"]
    assert p["purchase_order_id"] is None

    r = client.post(f"{C}/purchase-orders", json={"proposal_id": pid})
    assert r.status_code == 201, r.text
    po = r.json()
    assert po["quantity"] == 1234 and po["status"] == "outbox"
    assert r.headers["location"].endswith(po["purchase_order_id"])
    again = client.post(f"{C}/purchase-orders", json={"proposal_id": pid})
    assert again.status_code == 200 and again.json() == po
    assert client.get(f"{C}/purchase-orders/{po['purchase_order_id']}").json() == po
    assert [o["purchase_order_id"] for o in _all(client, f"{C}/purchase-orders", proposal_id=pid)] == [
        po["purchase_order_id"]
    ]
    assert client.get(base).json()["purchase_order_id"] == po["purchase_order_id"]

    # an executed proposal takes no further decision
    late = client.post(f"{base}/decisions", json={"decision": "rejected", "decided_by": "bob"})
    assert late.status_code == 409
    assert client.post(f"{C}/purchase-orders", json={"proposal_id": "nope"}).status_code == 422
    assert client.get(f"{C}/purchase-orders/nope").status_code == 404


def test_rejected_proposal_gets_no_order(client, plan_id):
    pid = _all(client, f"{C}/proposals", plan_id=plan_id, status="pending")[0]["proposal_id"]
    r = client.post(f"{C}/proposals/{pid}/decisions", json={"decision": "rejected", "decided_by": "carol"})
    assert r.status_code == 201
    assert client.post(f"{C}/purchase-orders", json={"proposal_id": pid}).status_code == 409
    r = client.post(f"{C}/proposals/{pid}/decisions", json={"decision": "approved", "decided_by": "dave"})
    assert r.status_code == 201
    hist = client.get(f"{C}/proposals/{pid}/decisions").json()["items"]
    assert [d["decision"] for d in hist] == ["rejected", "approved"]  # full history, oldest first
    assert client.get(f"{C}/proposals/{pid}").json()["current_decision"] == hist[-1]


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
