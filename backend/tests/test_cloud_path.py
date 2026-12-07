"""Cloud data path: snapshot cache, live signals, no lock on Cloud, read-your-writes, .env parsing, serve
settings, push order. Runs on local chDB (the fixture DB); Cloud behaviour is checked by switching
`db.STORAGE`, never by calling ClickHouse Cloud."""

from __future__ import annotations

import os
import threading
import time
from datetime import date, datetime, timezone

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from biscuitpilot import config, db, dbadmin, refdata
from biscuitpilot.api import jobs, views
from biscuitpilot.api import main as api_main
from biscuitpilot.prescribe import events


@pytest.fixture(scope="module")
def client(fixture_db):
    with TestClient(api_main.app) as c:
        yield c


# --------------------------------------------------------------------------- .env parsing
@pytest.mark.parametrize(
    ("raw", "value"),
    [
        ("443   # 8443 works too, unless the network blocks it", "443"),
        ("443", "443"),
        ('"quoted # not a comment"', "quoted # not a comment"),
        ("'single'", "single"),
        ("pa#ss", "pa#ss"),  # no blank before '#': part of the value
        ("#pass", "#pass"),
        ("   # optional, unset", ""),  # only a comment after the '='
        ("https://example.org/a#frag", "https://example.org/a#frag"),
        ('"https://example.org/a #x"  # note', "https://example.org/a #x"),
        ("", ""),
    ],
)
def test_env_value(raw, value):
    assert config.env_value(raw) == value


def test_load_env_strips_inline_comments(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("BP_TEST_PORT=443   # comment\n# a comment line\nBP_TEST_NAME='x'\n")
    monkeypatch.setenv("BP_ENV_FILE", str(env))
    for k in ("BP_TEST_PORT", "BP_TEST_NAME"):
        monkeypatch.delenv(k, raising=False)
    try:
        config.load_env()
        assert int(os.environ["BP_TEST_PORT"]) == 443
        assert os.environ["BP_TEST_NAME"] == "x"
    finally:
        for k in ("BP_TEST_PORT", "BP_TEST_NAME"):
            os.environ.pop(k, None)


# --------------------------------------------------------------------------- snapshot cache
def test_snapshot_cache_reuses_until_invalidated(fixture_db):
    cache = views.SnapshotCache(fresh_s=60)
    first = cache.get()
    assert cache.get() is first
    cache.invalidate()
    assert cache.get() is not first


def test_snapshot_cache_rebuilds_when_the_data_version_changes(fixture_db):
    cache = views.SnapshotCache(fresh_s=0.001)
    first = cache.get()
    time.sleep(0.01)
    assert cache.get() is first  # checked again: same data, same snapshot
    # a write from another process (no invalidate() here): a decision on a proposal of no plan
    db.insert_df(
        "decisions",
        pd.DataFrame(
            [
                {
                    "decision_id": "D-cache-test",
                    "proposal_id": "P-not-a-proposal",
                    "status": "rejected",
                    "qty_override": None,
                    "decided_by": "test",
                    "comment": "",
                    "decided_at": datetime.now(timezone.utc),
                }
            ]
        ).astype({"qty_override": "Float64"}),
    )
    time.sleep(0.01)
    assert cache.get() is not first


def test_snapshot_cache_is_off_by_default_on_local_chdb():
    assert views.SNAPSHOTS.fresh_s == 0  # tests and dev read chDB directly


def test_write_routes_invalidate_the_shared_snapshot(client, monkeypatch):
    calls = []
    monkeypatch.setattr(views.SNAPSHOTS, "invalidate", lambda: calls.append(1))
    client.get("/api/overview")
    assert calls == []
    client.post("/api/proposals/P-unknown/approve", json={"decided_by": "x"})  # 404, still a write route
    assert calls == [1]


# --------------------------------------------------------------------------- live signals
def _applied_signal() -> events.Signal:
    return events.Signal(
        signal_id="sig-live-test",
        name="hazelnut_harvest_turkey",
        kind="supply_shock",
        start_period=config.LIVE_DECISION,
        end_period=config.add_periods(config.LIVE_DECISION, 6),
        value=-0.25,
        scope="hazelnuts",
        announced_on=config.add_periods(config.LIVE_DECISION, -1),
        source_url="https://example.org/live",
        verification_status="verified",
    )


def test_live_signals_route(client, monkeypatch):
    monkeypatch.setattr(events, "load_signals", lambda: [_applied_signal()])
    r = client.get("/api/live-signals")
    assert r.status_code == 200
    rows = r.json()
    assert rows, "the verified hazelnut signal applies inside the horizon"
    assert {row["material_id"] for row in rows} == {"hazelnuts"}
    assert all(row["status"] == "applied" and row["material_name"] for row in rows)
    # the same events as reading every material's detail (what the UI used to fan out)
    detail = []
    for m in refdata.materials():
        for e in client.get(f"/api/materials/{m.material_id}").json()["events"]:
            if e["status"] == "applied":
                detail.append((m.material_id, e["signal_id"]))
    assert sorted((row["material_id"], row["signal_id"]) for row in rows) == sorted(detail)


def test_live_signals_empty_without_applied_events(client, monkeypatch):
    monkeypatch.setattr(events, "load_signals", lambda: [])
    assert client.get("/api/live-signals").json() == []


def test_proposal_lists_read_the_suppliers_once(client, monkeypatch):
    reads = []
    real = db.query_df

    def counting(sql, parameters=None):
        if ".suppliers FINAL" in sql:
            reads.append(sql)
        return real(sql, parameters)

    monkeypatch.setattr(db, "query_df", counting)
    assert len(client.get("/api/proposals?status=all").json()) > 1
    assert len(reads) == 1  # the snapshot's, not one per proposal
    reads.clear()
    plan = client.get("/api/companies").json()["items"][0]["company_id"]
    plan_id = client.get(f"/api/companies/{plan}/plans").json()["items"][0]["plan_id"]
    assert len(client.get(f"/api/companies/{plan}/proposals", params={"plan_id": plan_id}).json()["items"]) > 1
    assert len(reads) == 1


# --------------------------------------------------------------------------- storage behaviour
def test_cloud_client_takes_no_lock(monkeypatch):
    sentinel = object()
    monkeypatch.setattr(db, "STORAGE", db.Storage.CLOUD)
    monkeypatch.setattr(db, "cloud_client", lambda: sentinel)
    held, release = threading.Event(), threading.Event()

    def hold():
        with db.LOCK:
            held.set()
            release.wait(5)

    t = threading.Thread(target=hold)
    t.start()
    held.wait(5)
    try:
        got = []
        worker = threading.Thread(target=lambda: got.append(db.client()))
        worker.start()
        worker.join(1)
        assert got == [sentinel], "db.client() waited on the chDB lock in cloud mode"
    finally:
        release.set()
        t.join()


def test_db_released_is_a_noop_on_cloud(monkeypatch):
    monkeypatch.setattr(db, "STORAGE", db.Storage.CLOUD)
    with jobs.db_released():
        assert not jobs.DB_RELEASED.is_set()


def test_fresh_reads_only_on_cloud_and_carried_into_snapshot_threads(monkeypatch):
    assert db._read_settings() is None
    with db.fresh_reads():
        assert db._read_settings() is None  # chDB: nothing to wait for
    monkeypatch.setattr(db, "STORAGE", db.Storage.CLOUD)
    assert db._read_settings() is None
    with db.fresh_reads():
        assert views.parallel({"s": db._read_settings})["s"] == {"select_sequential_consistency": 1}
    assert db._read_settings() is None


def test_reads_of_decisions_and_orders_are_fresh_on_cloud(client, monkeypatch):
    """Any GET after a decision or an order sees it (docs/API_CONTRACT.md, read-your-writes), not only
    the POST's own response: the company-scoped proposal, decision and order reads wait for the inserts."""
    local = db.local_client()
    seen: list[tuple[str, dict | None]] = []

    class Recording:
        def __getattr__(self, name):
            return getattr(local, name)

        def query_df(self, sql, parameters=None, settings=None):
            seen.append((sql, settings))
            return local.query_df(sql, parameters, settings)

    monkeypatch.setattr(db, "STORAGE", db.Storage.CLOUD)
    monkeypatch.setattr(db, "cloud_client", lambda: Recording())
    c = client.get("/api/companies").json()["items"][0]["company_id"]
    plan_id = client.get(f"/api/companies/{c}/plans").json()["items"][0]["plan_id"]
    items = client.get(f"/api/companies/{c}/proposals", params={"plan_id": plan_id}).json()["items"]
    pid = items[0]["proposal_id"]
    for path in (f"/proposals/{pid}", f"/proposals/{pid}/decisions", "/purchase-orders"):
        assert client.get(f"/api/companies/{c}{path}").status_code == 200
    reads = [st for sql, st in seen if ".decisions" in sql or ".purchase_orders" in sql]
    assert len(reads) >= 4
    assert all(st == {"select_sequential_consistency": 1} for st in reads)


def test_supplier_read_errors_surface(monkeypatch):
    monkeypatch.setattr(config, "DATABASE", "bp_test_no_such_database")
    with pytest.raises(Exception):  # noqa: B017 - any driver error, as long as it is not swallowed
        refdata.suppliers()


# --------------------------------------------------------------------------- serving
def test_serve_reads_port_and_web_concurrency(monkeypatch):
    import uvicorn

    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: seen.update(app=app, **kw))
    monkeypatch.setenv("PORT", "9123")
    monkeypatch.setenv("WEB_CONCURRENCY", "3")
    assert api_main.main(["serve"]) == 0
    assert seen["port"] == 9123
    assert seen["app"] is api_main.app and "workers" not in seen  # chDB: one process holds the directory

    monkeypatch.setattr(db, "STORAGE", db.Storage.CLOUD)
    monkeypatch.setattr(db, "migrate", lambda *a, **k: [])
    assert api_main.main(["serve", "--host", "0.0.0.0"]) == 0
    assert seen["app"] == "biscuitpilot.api.main:app" and seen["workers"] == 3 and seen["host"] == "0.0.0.0"


# --------------------------------------------------------------------------- push order
def test_push_publishes_a_plan_after_its_rows():
    order = list(dbadmin.PUSH_POLICY)
    for table in ("procurement_proposals", "plan_requirements", "plan_inventory_projections", "plan_risks"):
        assert order.index(table) < order.index("plans")
    assert order.index("forecasts") < order.index("procurement_proposals")


def test_live_signal_dates_are_iso(client, monkeypatch):
    monkeypatch.setattr(events, "load_signals", lambda: [_applied_signal()])
    row = client.get("/api/live-signals").json()[0]
    assert date.fromisoformat(row["announced_on"]) <= config.LIVE_DECISION
