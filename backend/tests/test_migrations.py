"""Schema migrations (db.migrate) and the committed schema dump (schemas/clickhouse.sql)."""

import shutil

import pytest

from biscuitpilot import db, dbadmin


@pytest.fixture
def c():
    return db.local_client()


def test_migrate_is_idempotent(c):
    first = db.migrate("bp_test_mig_fresh", c)
    assert first == [m.name for m in db.migrations()]
    assert db.migrate("bp_test_mig_fresh", c) == []
    assert db.schema_version("bp_test_mig_fresh", c) == db.migrations()[-1].version
    assert "sales" in db.tables("bp_test_mig_fresh", c)
    assert "schema_migrations" not in db.tables("bp_test_mig_fresh", c)


def test_edited_applied_migration_is_refused(c, tmp_path):
    for f in db.MIGRATIONS_DIR.glob("*.sql"):
        shutil.copy(f, tmp_path / f.name)
    db.migrate("bp_test_mig_edit", c, directory=tmp_path)
    first = sorted(tmp_path.glob("*.sql"))[0]
    first.write_text(first.read_text() + "\n-- edited\n")
    with pytest.raises(db.MigrationError, match="edited"):
        db.migrate("bp_test_mig_edit", c, directory=tmp_path)


def test_new_migration_is_applied_once(c, tmp_path):
    for f in db.MIGRATIONS_DIR.glob("*.sql"):
        shutil.copy(f, tmp_path / f.name)
    db.migrate("bp_test_mig_new", c, directory=tmp_path)
    (tmp_path / "9999_extra.sql").write_text(
        "ALTER TABLE {DB}.sites ADD COLUMN IF NOT EXISTS extra String DEFAULT '';\n"
    )
    assert db.migrate("bp_test_mig_new", c, directory=tmp_path) == ["9999_extra"]
    assert db.migrate("bp_test_mig_new", c, directory=tmp_path) == []
    assert db.schema_version("bp_test_mig_new", c) == 9999


def test_bad_file_name_is_refused(tmp_path):
    (tmp_path / "init.sql").write_text("SELECT 1;\n")
    with pytest.raises(db.MigrationError, match="NNNN_name"):
        db.migrations(tmp_path)


def test_legacy_database_upgrades_to_the_fresh_schema(c):
    """A database created by the pre-migration DDL (later columns added by ALTER) ends up identical."""
    legacy = "bp_test_mig_legacy"
    c.command(f"CREATE DATABASE IF NOT EXISTS {legacy}")
    c.command(f"""CREATE TABLE {legacy}.tuning_runs (
        session_id String, target LowCardinality(String), trace_id String, metric String, min_gain Float64,
        agent_model String, tuning_model String, frozen_vars Array(String), experiments UInt32,
        returncode Int32, started_at DateTime64(3, 'UTC'), finished_at DateTime64(3, 'UTC')
    ) ENGINE = MergeTree ORDER BY (target, started_at)""")
    c.command(f"""CREATE TABLE {legacy}.materials (
        material_id String, name String, unit String, hs6 String, hs6_label String,
        shelf_life_months UInt16, holding_cost_pct_month Float64, min_order Float64, ref_price_eur_kg Float64
    ) ENGINE = ReplacingMergeTree ORDER BY material_id""")
    db.migrate(legacy, c)
    db.migrate("bp_test_mig_fresh2", c)
    assert db.schema_dump(legacy, c) == db.schema_dump("bp_test_mig_fresh2", c)


def test_committed_schema_dump_is_current():
    assert dbadmin.SCHEMA_FILE.read_text() == dbadmin.fresh_schema_dump(), "run `make schema`"
