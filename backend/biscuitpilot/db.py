"""
The only gateway to the data: ClickHouse clients, schema migrations and the query helpers.

Storage (`BP_STORAGE`):
- `local` (default, dev and tests): embedded chDB, files in `BP_CHDB_PATH` (backend/data/chdb/).
- `cloud` (prod, the single shared database): ClickHouse Cloud, from CLICKHOUSE_HOST / CLICKHOUSE_PORT /
  CLICKHOUSE_USER / CLICKHOUSE_PASSWORD. Writers (`bp forecast`, `bp propose`, ...) run against it too.
Same SQL in both. `local_client()` / `cloud_client()` give a specific one (`bp db push` copies local -> cloud).

Concurrency: chDB is not thread-safe, so `LOCK` serialises the local client. The cloud client is
session-less and thread-safe: no lock, queries run in parallel (the API loads a snapshot concurrently).
Read-your-writes: ClickHouse Cloud replicas catch up asynchronously, so a read right after a write may
miss it. `with fresh_reads():` makes the reads inside it wait for every acknowledged insert.

Schema: numbered SQL files in `biscuitpilot/migrations/` (`NNNN_name.sql`, `{DB}` = target database),
applied in order by `migrate()` and recorded with their checksum in `<db>.schema_migrations`. An applied
file must never change: add a new one. `schemas/clickhouse.sql` is the generated dump (`bp db dump-schema`).

Conventions:
- `period` columns are Date: the first day of the period (config.PERIOD_FREQ, monthly by default).
- Timestamps are DateTime64(3, 'UTC'). clickhouse-connect returns naive UTC datetimes/dates by
  default: when building pandas indices from DateTime columns, call `.tz_localize("UTC")`.
- Mutable tables use ReplacingMergeTree(version); read them with FINAL.
"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

import clickhouse_connect
import pandas as pd

from . import config

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


class Storage(StrEnum):
    LOCAL = "local"  # embedded chDB
    CLOUD = "cloud"  # ClickHouse Cloud


try:
    STORAGE = Storage(os.environ.get("BP_STORAGE", Storage.LOCAL))
except ValueError:
    raise RuntimeError(f"BP_STORAGE must be 'local' or 'cloud', not {os.environ['BP_STORAGE']!r}") from None
CLOUD_POOL_SIZE = 32  # HTTP connections kept to ClickHouse Cloud (concurrent snapshot queries x requests)
DEFAULT_CHDB_PATH = config.DATA_DIR / "chdb"
CHDB_PATH = Path(os.environ.get("BP_CHDB_PATH", DEFAULT_CHDB_PATH))


def check_protocol() -> None:
    """A non-default experiment protocol (BP_HORIZON / BP_TUNING_MODEL, config.default_protocol) writes
    experiments, frozen configs and evals that are not comparable with the main ones, and the tables do not
    say which protocol produced a row: it must run on its own local chDB copy (BP_CHDB_PATH)."""
    if config.default_protocol():
        return
    if STORAGE is Storage.CLOUD or CHDB_PATH.resolve() == DEFAULT_CHDB_PATH.resolve():
        raise RuntimeError(
            f"protocol {config.protocol_name()} (BP_HORIZON / BP_TUNING_MODEL) runs on its own local database "
            f"copy only: set BP_CHDB_PATH to a copy of {DEFAULT_CHDB_PATH} (e.g. `make protocol-db P=h3-209M`)"
        )


# Serialises access to the embedded chDB session (not thread-safe) across threads of one process
# (e.g. the FastAPI threadpool + background jobs). Re-entrant so a job can hold it around close().
LOCK = threading.RLock()


class LocalClient:
    """Tiny subset of the clickhouse-connect client API on top of chDB (embedded ClickHouse).

    Note: a chDB data directory is locked by one process at a time (see `close()`).
    """

    def __init__(self, path: Path):
        from chdb import session

        path.mkdir(parents=True, exist_ok=True)
        self._s = session.Session(str(path))

    def close(self) -> None:
        with LOCK:
            self._s.close()

    def command(self, sql: str, parameters: dict | None = None, settings: dict | None = None):
        with LOCK:
            res = self._s.query(sql, "CSV", params=parameters or None)
        text = str(res).strip()
        if not text:
            return None
        try:
            return int(text) if text.lstrip("-").isdigit() else float(text)
        except ValueError:
            return text.strip('"')

    def query_df(self, sql: str, parameters: dict | None = None, settings: dict | None = None) -> pd.DataFrame:
        with LOCK:
            df = self._s.query(sql, "DataFrame", params=parameters or None)
        return df if isinstance(df, pd.DataFrame) else pd.DataFrame()

    def insert_df(self, table_name: str, df: pd.DataFrame) -> None:
        with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as f:
            tmp = f.name
        try:
            import numpy as np
            import pyarrow as pa
            import pyarrow.parquet as pq

            # keep float NaN as NaN (pyarrow would turn it into NULL, i.e. 0 in a non-Nullable column)
            table = pa.Table.from_pandas(df, preserve_index=False)
            for i, name in enumerate(table.column_names):
                col = df[name]
                if isinstance(col.dtype, np.dtype) and col.dtype.kind == "f":
                    table = table.set_column(i, name, pa.array(col.to_numpy(), from_pandas=False))
            pq.write_table(table, tmp)
            cols = ", ".join(f"`{c}`" for c in df.columns)
            with LOCK:
                self._s.query(f"INSERT INTO {table_name} ({cols}) SELECT {cols} FROM file('{tmp}', Parquet)")
        finally:
            os.unlink(tmp)


def client():
    """The client of the active storage (`BP_STORAGE`). Only the local one needs the lock."""
    match STORAGE:
        case Storage.LOCAL:
            with LOCK:
                return local_client()
        case Storage.CLOUD:
            return cloud_client()


_FRESH_READS: ContextVar[bool] = ContextVar("bp_fresh_reads", default=False)


@contextmanager
def fresh_reads() -> Iterator[None]:
    """Reads inside see every insert acknowledged before them (ClickHouse Cloud: on any replica).

    Use around write-then-read paths (a decision, then the proposal it changed). No-op on chDB.
    """
    token = _FRESH_READS.set(True)
    try:
        yield
    finally:
        _FRESH_READS.reset(token)


def _read_settings() -> dict | None:
    if STORAGE is Storage.CLOUD and _FRESH_READS.get():
        return {"select_sequential_consistency": 1}
    return None


def close() -> None:
    """Release the chDB data directory (so a subprocess, e.g. `bp experiment`, can open it).

    Hold `LOCK` around close() + the subprocess so no other thread reopens it meanwhile; the next
    `client()` call reopens the session lazily.
    """
    with LOCK:
        if local_client.cache_info().currsize:
            local_client().close()
        local_client.cache_clear()


@lru_cache(maxsize=1)
def local_client() -> LocalClient:
    """Embedded chDB on `BP_CHDB_PATH` (one process at a time may hold the directory)."""
    check_protocol()
    return LocalClient(CHDB_PATH)


@lru_cache(maxsize=1)
def cloud_client():
    """ClickHouse Cloud (clickhouse-connect). Raises if the connection settings are missing."""
    check_protocol()
    missing = [k for k in ("CLICKHOUSE_HOST", "CLICKHOUSE_PASSWORD") if not os.environ.get(k)]
    if missing:
        raise RuntimeError(f"Missing {', '.join(missing)} in .env (needed for ClickHouse Cloud)")
    from clickhouse_connect.driver import httputil

    return clickhouse_connect.get_client(
        host=os.environ["CLICKHOUSE_HOST"],
        # 443 and 8443 both serve HTTPS on ClickHouse Cloud; 443 also passes networks that block 8443
        port=int(os.environ.get("CLICKHOUSE_PORT", 443)),
        username=os.environ.get("CLICKHOUSE_USER", "default"),
        password=os.environ["CLICKHOUSE_PASSWORD"],
        secure=True,
        connect_timeout=90,  # ClickHouse Cloud services idle out; waking takes ~30-60 s
        send_receive_timeout=600,
        # No ClickHouse session: the API's worker threads share this client, and a session admits one
        # query at a time ("concurrent queries within the same session"). Nothing here uses session state.
        autogenerate_session_id=False,
        pool_mgr=httputil.get_pool_manager(maxsize=CLOUD_POOL_SIZE),
    )


# --------------------------------------------------------------------------- migrations
class MigrationError(RuntimeError):
    """A migration file is malformed, or an applied one was edited."""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode()).hexdigest()


MIGRATIONS_TABLE = """CREATE TABLE IF NOT EXISTS {DB}.schema_migrations (
    version UInt32, name String, checksum String, applied_at DateTime64(3, 'UTC')
) ENGINE = MergeTree ORDER BY version"""


def migrations(directory: Path | None = None) -> list[Migration]:
    """The migration files, in version order (`NNNN_name.sql`)."""
    out = []
    for f in sorted((directory or MIGRATIONS_DIR).glob("*.sql")):
        m = re.fullmatch(r"(\d{4})_(\w+)\.sql", f.name)
        if not m:
            raise MigrationError(f"bad migration file name {f.name} (expected NNNN_name.sql)")
        out.append(Migration(int(m.group(1)), f.stem, f.read_text()))
    versions = [m.version for m in out]
    if len(set(versions)) != len(versions):
        raise MigrationError(f"duplicate migration versions in {directory or MIGRATIONS_DIR}")
    return out


def applied_migrations(database: str | None = None, c=None) -> pd.DataFrame:
    """version, name, checksum, applied_at of the migrations applied to a database (empty if none)."""
    db = database or config.DATABASE
    c = c or client()
    exists = c.command(f"EXISTS TABLE {db}.schema_migrations")
    if not exists:
        return pd.DataFrame(columns=["version", "name", "checksum", "applied_at"])
    return c.query_df(f"SELECT version, name, checksum, applied_at FROM {db}.schema_migrations ORDER BY version")


def migrate(database: str | None = None, c=None, directory: Path | None = None) -> list[str]:
    """Apply the pending migrations in order; returns the names applied. Idempotent.

    Raises MigrationError if a migration already applied to this database has changed since.
    """
    db = database or config.DATABASE
    c = c or client()
    files = migrations(directory)
    c.command(f"CREATE DATABASE IF NOT EXISTS {db}")
    c.command(MIGRATIONS_TABLE.replace("{DB}", db))
    done = {int(r.version): r.checksum for r in applied_migrations(db, c).itertuples()}
    changed = [m.name for m in files if m.version in done and done[m.version] != m.checksum]
    if changed:
        raise MigrationError(
            f"applied migrations were edited: {', '.join(changed)}. "
            "Never edit an applied migration: add a new numbered file."
        )
    applied = []
    for m in files:
        if m.version in done:
            continue
        for stmt in _statements(m.sql.replace("{DB}", db)):
            c.command(stmt)
        c.insert_df(
            f"{db}.schema_migrations",
            pd.DataFrame(
                [
                    {
                        "version": m.version,
                        "name": m.name,
                        "checksum": m.checksum,
                        "applied_at": datetime.now(timezone.utc),
                    }
                ]
            ),
        )
        applied.append(m.name)
    return applied


def schema_version(database: str | None = None, c=None) -> int | None:
    """Highest applied migration version, None if the database was never migrated."""
    df = applied_migrations(database, c)
    return int(df["version"].max()) if len(df) else None


def _statements(ddl: str) -> list[str]:
    """Split a DDL script into statements, dropping full-line `--` comments first."""
    code = "\n".join(ln for ln in ddl.splitlines() if not ln.strip().startswith("--"))
    return [stmt.strip() for stmt in re.split(r";[ \t]*\n", code + "\n") if stmt.strip()]


def init_schema(database: str | None = None) -> None:
    """Create or upgrade the schema of a database (= `migrate`). Idempotent; called by every writer."""
    migrate(database)


def tables(database: str | None = None, c=None) -> list[str]:
    """Application tables of a database (schema_migrations and staging tables excluded)."""
    db = database or config.DATABASE
    df = (c or client()).query_df(
        "SELECT name FROM system.tables WHERE database = {db:String} AND name != 'schema_migrations' "
        "AND NOT endsWith(name, '__staging') ORDER BY name",
        parameters={"db": db},
    )
    return [str(n) for n in df["name"]] if len(df) else []


def schema_dump(database: str | None = None, c=None) -> str:
    """Readable `CREATE TABLE` of every table (database prefix and engine-version SETTINGS removed)."""
    db = database or config.DATABASE
    df = (c or client()).query_df(
        "SELECT name, formatQuery(create_table_query) AS q FROM system.tables "
        "WHERE database = {db:String} ORDER BY name",
        parameters={"db": db},
    )
    parts = []
    for q in df["q"]:
        q = str(q).replace(f"CREATE TABLE {db}.", "CREATE TABLE ")
        q = "\n".join(ln for ln in q.splitlines() if not ln.startswith("SETTINGS "))
        parts.append(q + ";")
    return "\n\n".join(parts) + "\n"


def table(name: str, database: str | None = None) -> str:
    return f"{database or config.DATABASE}.{name}"


def query_df(sql: str, parameters: dict | None = None) -> pd.DataFrame:
    """SQL with `{db}` placeholder replaced by the active database; `{name:Type}` parameters.

    Date/DateTime columns come back as naive datetime64 (UTC). Use `.dt.date` for periods.
    """
    return client().query_df(
        sql.replace("{db}", config.DATABASE), parameters=parameters or {}, settings=_read_settings()
    )


def command(sql: str, parameters: dict | None = None):
    return client().command(
        sql.replace("{db}", config.DATABASE), parameters=parameters or {}, settings=_read_settings()
    )


def insert_df(name: str, df: pd.DataFrame, database: str | None = None) -> None:
    """Insert a DataFrame whose columns match the table (subset allowed, defaults for the rest)."""
    if len(df):
        client().insert_df(table(name, database), df)
