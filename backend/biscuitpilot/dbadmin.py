"""
`bp db <migrate|status|dump-schema|push>`: schema migrations and local -> ClickHouse Cloud publishing.

    bp db migrate [--cloud] [--database NAME]   apply pending migrations (local chDB by default)
    bp db status [--cloud]                      schema version + row count per table (local, and cloud with --cloud)
    bp db dump-schema [--check]                 write schemas/clickhouse.sql from a fresh, migrated chDB
                                                database (--check: exit 1 if the committed file differs)
    bp db push [--database NAME] [--tables a,b] [--dry-run]
                                                copy the local database to ClickHouse Cloud
    bp db pull [--database NAME] [--tables a,b] [--dry-run]
                                                copy ClickHouse Cloud into the local database (dev setup:
                                                the real data without the public APIs; no data is committed)
    BP_HORIZON=3 BP_TUNING_MODEL=209M bp db protocol-copy [--force]
                                                copy the local chDB for that experiment protocol
                                                (data/chdb-<protocol>), tuning results emptied

ClickHouse Cloud is the single shared database: the writers (`bp forecast`, `bp propose`, ...) run
against it with BP_STORAGE=cloud (`make pipeline-cloud`). `push` is for bootstrapping a Cloud database
and for staging rehearsals (`--database biscuitpilot_staging`); local chDB is for dev and tests.
`push` copies table by table, in PUSH_POLICY order, following each table's policy:

- `replace`: the cloud table becomes a copy of the local one. The rows go to `<table>__staging`, then
  `EXCHANGE TABLES` swaps it in, so the API never reads a half-loaded table. Reference data, the real
  public data and the synthetic company layer: the local load is the source of truth.
- `append`: only local rows whose key (APPEND_KEYS) is not in the cloud table yet are inserted. Runs,
  forecasts, backtests, proposals, signals: prod may write some of these too (API jobs), so nothing in
  the cloud is deleted.
- `skip`: never pushed. Human decisions (`approvals`) and the purchase-order outbox are written in prod
  only; a push must never overwrite them.

Every table of the schema must have a policy (a test checks it): a new table needs a decision here.
Order matters: `plans` is pushed after the proposals and plan results it publishes, so the API never
lists a plan whose rows are not there yet.
`pull` applies the same policies in the other direction: prod decisions (`skip`) stay in prod.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import uuid
from enum import StrEnum
from pathlib import Path

import pandas as pd

from . import config, db


class Policy(StrEnum):
    REPLACE = "replace"
    APPEND = "append"
    SKIP = "skip"


# in push order
PUSH_POLICY: dict[str, Policy] = {
    # reference + master data
    "companies": Policy.REPLACE,
    "sites": Policy.REPLACE,
    "channels": Policy.REPLACE,
    "materials": Policy.REPLACE,
    "items": Policy.REPLACE,
    "bom": Policy.REPLACE,
    "suppliers": Policy.REPLACE,
    # REAL public data
    "real_indices": Policy.REPLACE,
    "supply_flows": Policy.REPLACE,
    "period_features": Policy.REPLACE,
    # SYNTHETIC company layer
    "sales": Policy.REPLACE,
    "material_stock": Policy.REPLACE,
    "open_orders": Policy.REPLACE,
    # runs and their outputs
    "forecast_experiments": Policy.APPEND,
    "tuning_runs": Policy.APPEND,
    "frozen_configs": Policy.APPEND,
    "forecasts": Policy.APPEND,
    "backtests": Policy.APPEND,
    "holdout_evals": Policy.APPEND,
    "procurement_proposals": Policy.APPEND,
    # published plans (bp propose): their persisted results first, the plan itself last
    "plan_requirements": Policy.APPEND,
    "plan_inventory_projections": Policy.APPEND,
    "plan_risks": Policy.APPEND,
    "plans": Policy.APPEND,
    "external_signals": Policy.APPEND,
    # candidate covariates (rebuilt by bp load-eurostat), screening runs, H web-agent audit trail
    "catalogue": Policy.REPLACE,
    "screening": Policy.APPEND,
    "agent_calls": Policy.APPEND,
    "fetched_series": Policy.APPEND,
    # variables derived by the tuning agent (`bp derive`): definitions only, one row per version
    "derived_variables": Policy.APPEND,
    # written in prod only
    "approvals": Policy.SKIP,
    "decisions": Policy.SKIP,
    "purchase_orders": Policy.SKIP,
}

APPEND_KEYS: dict[str, tuple[str, ...]] = {
    "forecast_experiments": ("run_id", "target", "fold"),
    "tuning_runs": ("session_id", "target", "started_at"),
    "frozen_configs": ("target", "frozen_at"),
    "forecasts": ("run_id", "kind", "target", "series_id", "decision_period", "period", "method"),
    "backtests": ("run_id", "target", "method", "decision_period"),
    "holdout_evals": ("eval_id", "target", "method"),
    "procurement_proposals": ("proposal_id",),
    "plans": ("plan_id",),
    "plan_requirements": ("plan_id", "output_product_id", "product_id", "period"),
    "plan_inventory_projections": ("plan_id", "product_id", "period"),
    "plan_risks": ("plan_id", "risk_id"),
    "external_signals": ("signal_id",),
    "screening": ("run_id", "target", "scope", "name"),
    "agent_calls": ("call_id",),
    "fetched_series": ("fetch_id",),
    "derived_variables": ("name", "created_at"),
}

SCHEMA_FILE = config.REPO_ROOT / "schemas" / "clickhouse.sql"
SCHEMA_HEADER = (
    "-- GENERATED by `bp db dump-schema` (make schema): every migration in backend/biscuitpilot/migrations/\n"
    "-- applied to a fresh local chDB database. Do not edit: add a migration. CI fails if this file is stale.\n\n"
)


# --------------------------------------------------------------------------- reading
def _engine(c, database: str, name: str) -> str:
    return str(
        c.command(
            "SELECT engine FROM system.tables WHERE database = {db:String} AND name = {t:String}",
            parameters={"db": database, "t": name},
        )
        or ""
    )


def read_table(c, database: str, name: str) -> pd.DataFrame:
    """All rows of a table; collapsed with FINAL for ReplacingMergeTree tables."""
    final = " FINAL" if "Replacing" in _engine(c, database, name) else ""
    return c.query_df(f"SELECT * FROM {database}.{name}{final}")


def row_count(c, database: str, name: str) -> int:
    return int(c.command(f"SELECT count() FROM {database}.{name}") or 0)


def _key_frame(df: pd.DataFrame, keys: tuple[str, ...]) -> pd.DataFrame:
    """Key columns normalised so that local and cloud values compare equal (dates, timestamps, numbers)."""
    out = pd.DataFrame(index=df.index)
    for k in keys:
        col = df[k]
        if pd.api.types.is_datetime64_any_dtype(col):
            col = pd.to_datetime(col, utc=True).dt.strftime("%Y-%m-%dT%H:%M:%S.%f").str[:-3]
        out[k] = col.astype(str)
    return out


# --------------------------------------------------------------------------- push
def push(
    source=None,
    target=None,
    source_db: str | None = None,
    target_db: str | None = None,
    tables: list[str] | None = None,
    dry_run: bool = False,
    log=print,
) -> list[dict]:
    """Copy tables from `source` (default: local chDB) to `target` (default: ClickHouse Cloud).

    Returns one dict per table: table, policy, source_rows, written. Raises if a table has no policy.
    """
    source = source or db.local_client()
    target = target or db.cloud_client()
    source_db = source_db or config.DATABASE
    target_db = target_db or source_db
    names = tables or db.tables(source_db, source)
    unknown = [t for t in names if t not in PUSH_POLICY]
    if unknown:
        raise ValueError(f"no push policy for {', '.join(unknown)}: add them to dbadmin.PUSH_POLICY")
    names = [t for t in PUSH_POLICY if t in names]  # dependency order, not alphabetical
    if not dry_run:
        applied = db.migrate(target_db, target)
        if applied:
            log(f"target {target_db}: applied migrations {', '.join(applied)}")
    report = []
    for name in names:
        policy = PUSH_POLICY[name]
        if policy is Policy.SKIP:
            report.append({"table": name, "policy": policy, "source_rows": None, "written": 0})
            continue
        df = read_table(source, source_db, name)
        source_rows = written = len(df)
        if policy is Policy.APPEND and not dry_run and len(df):
            keys = APPEND_KEYS[name]
            have = target.query_df(f"SELECT {', '.join(keys)} FROM {target_db}.{name}")
            if len(have):
                seen = set(map(tuple, _key_frame(have, keys).to_numpy()))
                new = [tuple(r) not in seen for r in _key_frame(df, keys).to_numpy()]
                df = df[new]
            written = len(df)
            if written:
                target.insert_df(f"{target_db}.{name}", df)
        elif policy is Policy.REPLACE and not dry_run:
            staging = f"{target_db}.{name}__staging"
            target.command(f"DROP TABLE IF EXISTS {staging}")
            target.command(f"CREATE TABLE {staging} AS {target_db}.{name}")
            if len(df):
                target.insert_df(staging, df)
            target.command(f"EXCHANGE TABLES {staging} AND {target_db}.{name}")
            target.command(f"DROP TABLE IF EXISTS {staging}")
        report.append({"table": name, "policy": policy, "source_rows": source_rows, "written": written})
        log(
            f"  {name:<22} {policy:<8} {source_rows:>8} rows in source, {'would write' if dry_run else 'wrote'} {written}"
        )
    return report


# --------------------------------------------------------------------------- schema dump
def fresh_schema_dump() -> str:
    """Schema of a brand-new database after every migration, built in a throwaway database.

    chDB allows one data directory per process: reuse the open session if there is one (a temporary
    database, dropped after), else a temporary directory (so `bp db dump-schema` never needs the dev
    directory a running `bp serve` may hold).
    """
    name = f"bp_schema_{uuid.uuid4().hex[:8]}"
    if db.local_client.cache_info().currsize:
        c = db.local_client()
        try:
            db.migrate(name, c)
            return SCHEMA_HEADER + db.schema_dump(name, c)
        finally:
            c.command(f"DROP DATABASE IF EXISTS {name}")
    with tempfile.TemporaryDirectory(prefix="bp-schema-") as tmp:
        c = db.LocalClient(Path(tmp))
        try:
            db.migrate(name, c)
            return SCHEMA_HEADER + db.schema_dump(name, c)
        finally:
            c.close()


# --------------------------------------------------------------------------- CLI
def _status(c, database: str, label: str) -> None:
    print(f"{label}: database {database}, schema version {db.schema_version(database, c)}")
    for name in db.tables(database, c):
        print(f"  {name:<22} {PUSH_POLICY.get(name, '?'):<8} {row_count(c, database, name):>9} rows")


# Tuning results scored under one protocol (horizon, tuning model): emptied in a protocol copy, the data kept
# (public series, company layer, catalogue, screening, derived variable definitions, fetched series).
PROTOCOL_RESULT_TABLES = ("forecast_experiments", "frozen_configs", "tuning_runs", "holdout_evals")


def protocol_copy(force: bool = False) -> Path:
    """Copy the default local chDB to data/chdb-<protocol> for the protocol in the environment
    (BP_HORIZON / BP_TUNING_MODEL) and empty its tuning results; returns the path for BP_CHDB_PATH."""
    if config.default_protocol():
        raise ValueError("set BP_HORIZON and/or BP_TUNING_MODEL to a non-default protocol first")
    dest = config.DATA_DIR / f"chdb-{config.protocol_name()}"
    if dest.exists():
        if not force:
            raise ValueError(f"{dest} exists (its experiments would be kept): use it, or --force to start over")
        shutil.rmtree(dest)
    db.close()
    shutil.copytree(db.DEFAULT_CHDB_PATH, dest, symlinks=True)  # Atomic databases: relative links
    db.CHDB_PATH = dest
    c = db.local_client()
    for t in PROTOCOL_RESULT_TABLES:
        c.command(f"TRUNCATE TABLE IF EXISTS {config.DATABASE}.{t}")
    db.close()
    return dest


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "db":
        argv = argv[1:]
    ap = argparse.ArgumentParser(prog="bp db", description=__doc__.split("\n\n")[0].strip())
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("migrate", help="apply pending migrations")
    m.add_argument("--cloud", action="store_true", help="migrate ClickHouse Cloud instead of local chDB")
    m.add_argument("--database", default=None)
    s = sub.add_parser("status", help="schema version and row counts")
    s.add_argument("--cloud", action="store_true", help="also show ClickHouse Cloud")
    s.add_argument("--database", default=None)
    d = sub.add_parser("dump-schema", help=f"write {SCHEMA_FILE.relative_to(config.REPO_ROOT)}")
    d.add_argument("--check", action="store_true", help="exit 1 if the committed file is stale")
    p = sub.add_parser("push", help="copy the local database to ClickHouse Cloud")
    p.add_argument("--database", default=None, help="cloud database (default: the local one's name)")
    p.add_argument("--tables", default="", help="comma-separated subset")
    p.add_argument("--dry-run", action="store_true")
    q = sub.add_parser("pull", help="copy ClickHouse Cloud into the local database")
    q.add_argument("--database", default=None, help="cloud database (default: the local one's name)")
    q.add_argument("--tables", default="", help="comma-separated subset")
    q.add_argument("--dry-run", action="store_true")
    pc = sub.add_parser("protocol-copy", help="local chDB copy for BP_HORIZON / BP_TUNING_MODEL experiments")
    pc.add_argument("--force", action="store_true", help="replace an existing copy")
    a = ap.parse_args(argv)

    if a.cmd == "protocol-copy":
        dest = protocol_copy(a.force)
        print(
            f"{config.protocol_name()}: {dest} (tuning results emptied). Run with "
            f"BP_HORIZON={config.HORIZON} BP_TUNING_MODEL={config.protocol_name().split('-')[1]} "
            f"{f'BP_CONTEXT={config.CONTEXT_MONTHS} ' if config.CONTEXT_MONTHS else ''}BP_CHDB_PATH={dest}"
        )
        return 0
    if a.cmd == "migrate":
        c = db.cloud_client() if a.cloud else db.local_client()
        database = a.database or config.DATABASE
        applied = db.migrate(database, c)
        print(
            f"{'cloud' if a.cloud else 'local'} {database}: "
            f"{'applied ' + ', '.join(applied) if applied else 'up to date'} "
            f"(version {db.schema_version(database, c)})"
        )
    elif a.cmd == "status":
        database = a.database or config.DATABASE
        _status(db.local_client(), database, "local (chDB)")
        if a.cloud:
            _status(db.cloud_client(), database, "cloud (ClickHouse Cloud)")
    elif a.cmd == "dump-schema":
        text = fresh_schema_dump()
        if a.check:
            if not SCHEMA_FILE.exists() or SCHEMA_FILE.read_text() != text:
                print(f"{SCHEMA_FILE} is stale: run `make schema`", file=sys.stderr)
                return 1
            print(f"{SCHEMA_FILE.name} up to date")
        else:
            SCHEMA_FILE.parent.mkdir(parents=True, exist_ok=True)
            SCHEMA_FILE.write_text(text)
            print(f"wrote {SCHEMA_FILE}")
    elif a.cmd == "push":
        tables = [t.strip() for t in a.tables.split(",") if t.strip()] or None
        target_db = a.database or config.DATABASE
        print(f"push local {config.DATABASE} -> cloud {target_db}{' (dry run)' if a.dry_run else ''}")
        push(source_db=config.DATABASE, target_db=target_db, tables=tables, dry_run=a.dry_run)
    elif a.cmd == "pull":
        tables = [t.strip() for t in a.tables.split(",") if t.strip()] or None
        source_db = a.database or config.DATABASE
        print(f"pull cloud {source_db} -> local {config.DATABASE}{' (dry run)' if a.dry_run else ''}")
        push(
            source=db.cloud_client(),
            target=db.local_client(),
            source_db=source_db,
            target_db=config.DATABASE,
            tables=tables,
            dry_run=a.dry_run,
        )
    return 0
