"""`bp db push` policies, run chDB -> chDB (two databases of the same session): no cloud needed."""

from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import pytest

from biscuitpilot import db, dbadmin

SRC, DST = "bp_test_push_src", "bp_test_push_dst"
NOW = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)


def _forecast_rows(run_id: str) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "run_id": run_id,
                "kind": "live",
                "target": "price",
                "series_id": "hazelnuts__TR",
                "decision_period": date(2026, 11, 1),
                "period": date(2026, 11 + i, 1),
                "p10": 1.0,
                "p50": 2.0,
                "p90": np.nan,
                "model": "m",
                "config_vars": ["weekdays"],
                "method": "timestral_vibe",
                "created_at": NOW,
            }
            for i in range(2)
        ]
    )


@pytest.fixture(scope="module")
def dbs():
    c = db.local_client()
    for d in (SRC, DST):
        c.command(f"DROP DATABASE IF EXISTS {d}")
        db.migrate(d, c)
    c.insert_df(
        f"{SRC}.sites", pd.DataFrame([{"site_id": "quimper", "name": "Q", "city": "Quimper", "lat": 48.0, "lon": -4.1}])
    )
    c.insert_df(f"{SRC}.forecasts", _forecast_rows("run-1"))
    c.insert_df(
        f"{SRC}.approvals",
        pd.DataFrame(
            [
                {
                    "proposal_id": "p1",
                    "status": "approved",
                    "qty_override": None,
                    "decided_by": "local",
                    "comment": "",
                    "decided_at": NOW,
                }
            ]
        ),
    )
    # the cloud already has: a stale site, a decision made in prod
    c.insert_df(f"{DST}.sites", pd.DataFrame([{"site_id": "old", "name": "Old", "city": "X", "lat": 0.0, "lon": 0.0}]))
    c.insert_df(
        f"{DST}.approvals",
        pd.DataFrame(
            [
                {
                    "proposal_id": "p9",
                    "status": "rejected",
                    "qty_override": None,
                    "decided_by": "prod user",
                    "comment": "",
                    "decided_at": NOW,
                }
            ]
        ),
    )
    return c


def test_every_table_has_a_push_policy(dbs):
    assert set(db.tables(SRC, dbs)) == set(dbadmin.PUSH_POLICY)
    assert set(dbadmin.APPEND_KEYS) == {t for t, p in dbadmin.PUSH_POLICY.items() if p == "append"}


def test_push_policies(dbs):
    report = dbadmin.push(dbs, dbs, SRC, DST, log=lambda *_: None)
    by = {r["table"]: r for r in report}
    # replace: the cloud copy is the local one
    sites = dbs.query_df(f"SELECT site_id FROM {DST}.sites FINAL")
    assert list(sites["site_id"]) == ["quimper"]
    assert by["sites"]["written"] == 1
    # append: rows land once, with their types intact
    fc = dbs.query_df(f"SELECT * FROM {DST}.forecasts ORDER BY period")
    assert len(fc) == 2 and list(fc["config_vars"][0]) == ["weekdays"] and np.isnan(fc["p90"][0])
    assert str(fc["period"][1])[:10] == "2026-12-01"
    # skip: prod decisions are never touched, local ones never sent
    ap = dbs.query_df(f"SELECT proposal_id, decided_by FROM {DST}.approvals")
    assert list(ap["proposal_id"]) == ["p9"]
    assert by["approvals"]["written"] == 0
    # no staging table left behind
    assert not [t for t in db.tables(DST, dbs) if t.endswith("__staging")]


def test_second_push_appends_only_new_rows(dbs):
    dbadmin.push(dbs, dbs, SRC, DST, log=lambda *_: None)
    dbs.insert_df(f"{SRC}.forecasts", _forecast_rows("run-2"))
    report = dbadmin.push(dbs, dbs, SRC, DST, tables=["forecasts"], log=lambda *_: None)
    assert report[0]["written"] == 2
    assert dbs.command(f"SELECT count() FROM {DST}.forecasts") == 4


def test_dry_run_writes_nothing(dbs):
    before = dbs.command(f"SELECT count() FROM {DST}.forecasts")
    dbs.insert_df(f"{SRC}.forecasts", _forecast_rows("run-3"))
    dbadmin.push(dbs, dbs, SRC, DST, dry_run=True, log=lambda *_: None)
    assert dbs.command(f"SELECT count() FROM {DST}.forecasts") == before


def test_unknown_table_is_refused(dbs):
    dbs.command(f"CREATE TABLE IF NOT EXISTS {SRC}.mystery (a String) ENGINE = MergeTree ORDER BY a")
    try:
        with pytest.raises(ValueError, match="no push policy"):
            dbadmin.push(dbs, dbs, SRC, DST, log=lambda *_: None)
    finally:
        dbs.command(f"DROP TABLE {SRC}.mystery")


def test_pull_is_push_in_reverse(dbs):
    """`bp db pull` = push(cloud -> local): a fresh local database gets the data, never prod decisions."""
    fresh = "bp_test_pull_local"
    dbs.command(f"DROP DATABASE IF EXISTS {fresh}")
    dbadmin.push(dbs, dbs, DST, fresh, log=lambda *_: None)
    assert dbs.command(f"SELECT count() FROM {fresh}.forecasts") == dbs.command(f"SELECT count() FROM {DST}.forecasts")
    assert dbs.command(f"SELECT count() FROM {fresh}.approvals") == 0
