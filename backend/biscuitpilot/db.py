"""
ClickHouse client + schema. This schema is the contract between all modules.

Conventions:
- `period` columns are Date: the first day of the period (config.PERIOD_FREQ, monthly by default).
- Timestamps are DateTime64(3, 'UTC'). clickhouse-connect returns naive UTC datetimes/dates by
  default: when building pandas indices from DateTime columns, call `.tz_localize("UTC")`.
- Mutable tables use ReplacingMergeTree(version); read them with FINAL.
"""

from __future__ import annotations

import os
import re
import tempfile
import threading
from functools import lru_cache
from pathlib import Path

import clickhouse_connect
import pandas as pd

from . import config

DDL = """
CREATE TABLE IF NOT EXISTS {DB}.sites (
    site_id String, name String, city String, lat Float64, lon Float64,
    region String DEFAULT '', country String DEFAULT 'France'
) ENGINE = ReplacingMergeTree ORDER BY site_id;

CREATE TABLE IF NOT EXISTS {DB}.channels (
    channel_id String, name String
) ENGINE = ReplacingMergeTree ORDER BY channel_id;

-- purchased materials (master data: biscuitpilot/master/materials.csv)
CREATE TABLE IF NOT EXISTS {DB}.materials (
    material_id String, name String, unit String, hs6 String, hs6_label String,
    shelf_life_months UInt16, holding_cost_pct_month Float64, min_order Float64, ref_price_eur_kg Float64,
    nace String DEFAULT ''
) ENGINE = ReplacingMergeTree ORDER BY material_id;
ALTER TABLE {DB}.materials ADD COLUMN IF NOT EXISTS nace String DEFAULT '';

-- every item: finished goods, semi-finished goods and purchased materials (see biscuitpilot/master)
CREATE TABLE IF NOT EXISTS {DB}.items (
    item_code String, name String, unit String, item_type LowCardinality(String)
) ENGINE = ReplacingMergeTree ORDER BY item_code;

-- bill of materials as a tree (DAG): ratio = input quantity per 1 unit of output (mass fraction)
CREATE TABLE IF NOT EXISTS {DB}.bom (
    output_code String, input_code String, ratio Float64, comment String DEFAULT ''
) ENGINE = ReplacingMergeTree ORDER BY (output_code, input_code);

-- supplier = origin country of a material's import flow (supplier_id '<material_id>__<ISO2>');
-- lead time and minimum order are synthetic
CREATE TABLE IF NOT EXISTS {DB}.suppliers (
    supplier_id String, name String, material_id String, country String, city String,
    lat Float64, lon Float64, nominal_lead_days UInt16, min_order Float64, source String DEFAULT 'comext'
) ENGINE = ReplacingMergeTree ORDER BY supplier_id;

-- demand history of the company (SYNTHETIC, anchored on the real FR/C1072 index), tonnes per period
CREATE TABLE IF NOT EXISTS {DB}.sales (
    period Date, site_id LowCardinality(String), channel_id LowCardinality(String),
    product_id LowCardinality(String), qty_t Float64, list_price_eur_kg Float64, revenue_eur Float64
) ENGINE = MergeTree ORDER BY (site_id, channel_id, product_id, period);

-- calendar covariates per period, long format
CREATE TABLE IF NOT EXISTS {DB}.period_features (
    period Date, feature LowCardinality(String), value Float64
) ENGINE = ReplacingMergeTree ORDER BY (feature, period);

-- real monthly indices: Eurostat production indices ('FR/C1072', ...) and FRED prices ('FRED/PCOCOUSDM')
CREATE TABLE IF NOT EXISTS {DB}.real_indices (
    period Date, index_id LowCardinality(String), value Float64, source String
) ENGINE = ReplacingMergeTree ORDER BY (index_id, period);

-- candidate covariate series (values in real_indices), loaded by `bp load-eurostat` (biscuitpilot/catalogue.py).
-- name = stable covariate name (prod_<iso2>_<nace>, imp_<hs6>_<iso2>, uv_<hs6>_<iso2>, fred_<id>);
-- materials = material ids it relates to (same HS6 code, or NACE code in the material's chain)
CREATE TABLE IF NOT EXISTS {DB}.catalogue (
    name String, index_id String, dataset LowCardinality(String), country String, code String,
    label String, unit String, first_period Date, last_period Date, n_points UInt32,
    publication_lag UInt8, materials Array(String), description String
) ENGINE = ReplacingMergeTree ORDER BY name;

-- `bp screen-vars`: one row per run x target x scope ('all' or a material id) x catalogue entry.
-- score = mean |rank correlation| of YoY growth over the scope's series at best_lag, data < cutoff only
CREATE TABLE IF NOT EXISTS {DB}.screening (
    run_id String, target LowCardinality(String), scope LowCardinality(String), name String,
    score Float64, mean_r Float64, best_lag UInt8, n_points UInt32, n_series UInt32, rank UInt32,
    top UInt8, cutoff Date, screened_at DateTime64(3, 'UTC'), history_start Date
) ENGINE = MergeTree ORDER BY (target, run_id, scope, rank);

-- REAL French imports per supplier (= origin country) and period (Comext): tonnes, euros and
-- unit value EUR/kg (NaN when the flow is too small for a meaningful price). Targets 'volume', 'price'.
CREATE TABLE IF NOT EXISTS {DB}.supply_flows (
    period Date, supplier_id LowCardinality(String), material_id LowCardinality(String),
    hs6 String, partner String, qty_t Float64, value_eur Float64, unit_price Float64
) ENGINE = MergeTree ORDER BY (supplier_id, period);

-- company stock (SYNTHETIC snapshot)
CREATE TABLE IF NOT EXISTS {DB}.material_stock (
    period Date, site_id LowCardinality(String), material_id LowCardinality(String), qty Float64
) ENGINE = MergeTree ORDER BY (site_id, material_id, period);

-- current snapshot of orders placed but not yet received (SYNTHETIC, as of HISTORY_END)
CREATE TABLE IF NOT EXISTS {DB}.open_orders (
    order_id String, supplier_id String, material_id String, qty Float64, expected_period Date
) ENGINE = ReplacingMergeTree ORDER BY order_id;

-- signals discovered by the H computer-use agent (or entered by a human)
CREATE TABLE IF NOT EXISTS {DB}.external_signals (
    signal_id String, name LowCardinality(String), kind LowCardinality(String),
    start_period Date, end_period Date, value Float64,
    scope LowCardinality(String),           -- 'all' | material_id | supplier_id | channel_id
    announced_on Date,                      -- leakage control: usable as known-future only after this
    source_url String, discovered_by String, description String,
    created_at DateTime64(3, 'UTC') DEFAULT now64(3)
) ENGINE = ReplacingMergeTree(created_at) ORDER BY (name, signal_id);
-- source check (`bp verify-signals`): only 'verified' signals feed the live event overlay (prescribe/events.py);
-- source_published = publication date read on the source page; effect '' = derived from kind
ALTER TABLE {DB}.external_signals ADD COLUMN IF NOT EXISTS verification_status String DEFAULT 'unverified';
ALTER TABLE {DB}.external_signals ADD COLUMN IF NOT EXISTS verification_note String DEFAULT '';
ALTER TABLE {DB}.external_signals ADD COLUMN IF NOT EXISTS source_published Nullable(Date);
ALTER TABLE {DB}.external_signals ADD COLUMN IF NOT EXISTS effect String DEFAULT '';

-- every call of an H web-agent tool (bp discover, bp fetch-series), by Langfuse session (a `bp tune` run)
CREATE TABLE IF NOT EXISTS {DB}.agent_calls (
    call_id String, ts DateTime64(3, 'UTC'), session_id String, agent String, tool LowCardinality(String),
    query String, status LowCardinality(String), result String, trace_id String
) ENGINE = MergeTree ORDER BY (session_id, ts);

-- series found and downloaded by `bp fetch-series` (H agent), registered in the catalogue as ext_<slug>
CREATE TABLE IF NOT EXISTS {DB}.fetched_series (
    fetch_id String, ts DateTime64(3, 'UTC'), session_id String, agent String, query String, name String,
    index_id String, dataset_name String, publisher String, source_url String, download_url String,
    licence String, frequency String, unit String, publication_lag UInt8, lag_stated UInt8,
    first_period Date, last_period Date, n_points UInt32, file_path String, sha256 String, trace_id String
) ENGINE = MergeTree ORDER BY ts;

CREATE TABLE IF NOT EXISTS {DB}.forecast_experiments (
    run_id String, ts DateTime64(3, 'UTC'), target LowCardinality(String), fold Date,
    vars Array(String), wape Float64, bias Float64, coverage Float64,
    note String, agent String, langfuse_trace_id String,
    wql Float64 DEFAULT nan, mase Float64 DEFAULT nan
) ENGINE = MergeTree ORDER BY (target, ts);

-- metric = the tuning criterion the config was chosen on ('wape' | 'wql' | 'mase')
CREATE TABLE IF NOT EXISTS {DB}.frozen_configs (
    target String, vars Array(String), rationale String, run_id String,
    langfuse_trace_id String, frozen_at DateTime64(3, 'UTC'), metric String DEFAULT ''
) ENGINE = ReplacingMergeTree(frozen_at) ORDER BY target;
ALTER TABLE {DB}.frozen_configs ADD COLUMN IF NOT EXISTS metric String DEFAULT '';

-- one row per `bp tune` run (the Vibe trace), read by the variables report
CREATE TABLE IF NOT EXISTS {DB}.tuning_runs (
    session_id String, target LowCardinality(String), trace_id String, metric String, min_gain Float64,
    agent_model String, tuning_model String, frozen_vars Array(String), experiments UInt32,
    returncode Int32, started_at DateTime64(3, 'UTC'), finished_at DateTime64(3, 'UTC')
) ENGINE = MergeTree ORDER BY (target, started_at);

-- kind: 'live' | 'backtest', series_id follows config.TARGETS
CREATE TABLE IF NOT EXISTS {DB}.forecasts (
    run_id String, kind LowCardinality(String), target LowCardinality(String),
    series_id LowCardinality(String), decision_period Date, period Date,
    p10 Float64, p50 Float64, p90 Float64, model String, config_vars Array(String),
    method LowCardinality(String), created_at DateTime64(3, 'UTC')
) ENGINE = MergeTree ORDER BY (kind, target, series_id, decision_period, period, run_id);

-- method: 'seasonal_naive' | 'timestral_history_only' | 'timestral_vibe' | 'timestral_enriched'
CREATE TABLE IF NOT EXISTS {DB}.backtests (
    run_id String, target LowCardinality(String), method LowCardinality(String),
    decision_period Date, wape Float64, bias Float64, coverage Float64, vars Array(String),
    created_at DateTime64(3, 'UTC'), wql Float64 DEFAULT nan, mase Float64 DEFAULT nan,
    langfuse_trace_id String DEFAULT ''
) ENGINE = MergeTree ORDER BY (target, method, created_at);
ALTER TABLE {DB}.backtests ADD COLUMN IF NOT EXISTS langfuse_trace_id String DEFAULT '';

-- history_start = config.HISTORY_START (first context period) of the run that wrote the row; rows written
-- before this column existed used a context starting 2023-01.
ALTER TABLE {DB}.forecast_experiments ADD COLUMN IF NOT EXISTS history_start Date DEFAULT toDate('2023-01-01');
ALTER TABLE {DB}.frozen_configs ADD COLUMN IF NOT EXISTS history_start Date DEFAULT toDate('2023-01-01');
ALTER TABLE {DB}.backtests ADD COLUMN IF NOT EXISTS history_start Date DEFAULT toDate('2023-01-01');
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS history_start Date DEFAULT toDate('2023-01-01');
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS rationale String DEFAULT '';
ALTER TABLE {DB}.tuning_runs ADD COLUMN IF NOT EXISTS h_calls UInt32 DEFAULT 0;

CREATE TABLE IF NOT EXISTS {DB}.procurement_proposals (
    proposal_id String, run_id String, material_id LowCardinality(String),
    supplier_id LowCardinality(String), order_period Date, delivery_period Date, qty Float64,
    expected_unit_price Float64, expected_cost Float64,
    reason_code LowCardinality(String),     -- 'replenish' | 'forward_buy' | 'supplier_switch' | 'safety_stock'
    explanation String, langfuse_trace_id String, created_at DateTime64(3, 'UTC')
) ENGINE = ReplacingMergeTree(created_at) ORDER BY proposal_id;
-- event overlay (prescribe/events.py): JSON list of the applied signals, 1 if the proposal's inputs were adjusted
ALTER TABLE {DB}.procurement_proposals ADD COLUMN IF NOT EXISTS events String DEFAULT '[]';
ALTER TABLE {DB}.procurement_proposals ADD COLUMN IF NOT EXISTS event_adjusted UInt8 DEFAULT 0;

-- human decisions, latest row per proposal wins
CREATE TABLE IF NOT EXISTS {DB}.approvals (
    proposal_id String, status LowCardinality(String),   -- 'approved' | 'rejected' | 'modified'
    qty_override Nullable(Float64), decided_by String, comment String,
    decided_at DateTime64(3, 'UTC')
) ENGINE = ReplacingMergeTree(decided_at) ORDER BY proposal_id;

-- outbox: the ONLY place a purchase order is written, by approvals.execute(), nothing is sent
CREATE TABLE IF NOT EXISTS {DB}.purchase_orders (
    po_id String, proposal_id String, supplier_id String, material_id String, qty Float64,
    order_period Date, status LowCardinality(String), created_at DateTime64(3, 'UTC')
) ENGINE = ReplacingMergeTree(created_at) ORDER BY po_id;
"""


STORAGE = os.environ.get("BP_STORAGE", "local")   # 'local' (chDB) | 'cloud' (ClickHouse Cloud)
CHDB_PATH = Path(os.environ.get("BP_CHDB_PATH", config.DATA_DIR / "chdb"))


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

    def command(self, sql: str, parameters: dict | None = None):
        with LOCK:
            res = self._s.query(sql, "CSV", params=parameters or None)
        text = str(res).strip()
        if not text:
            return None
        try:
            return int(text) if text.lstrip("-").isdigit() else float(text)
        except ValueError:
            return text.strip('"')

    def query_df(self, sql: str, parameters: dict | None = None) -> pd.DataFrame:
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
    with LOCK:
        return _client()


def close() -> None:
    """Release the chDB data directory (so a subprocess, e.g. `bp experiment`, can open it).

    Hold `LOCK` around close() + the subprocess so no other thread reopens it meanwhile; the next
    `client()` call reopens the session lazily.
    """
    with LOCK:
        if _client.cache_info().currsize:
            c = _client()
            if hasattr(c, "close"):
                c.close()
        _client.cache_clear()


@lru_cache(maxsize=1)
def _client():
    if STORAGE == "local":
        return LocalClient(CHDB_PATH)
    missing = [k for k in ("CLICKHOUSE_HOST", "CLICKHOUSE_PASSWORD") if not os.environ.get(k)]
    if missing:
        raise RuntimeError(f"Missing {', '.join(missing)} in .env")
    return clickhouse_connect.get_client(
        host=os.environ["CLICKHOUSE_HOST"],
        port=int(os.environ.get("CLICKHOUSE_PORT", 8443)),
        username=os.environ.get("CLICKHOUSE_USER", "default"),
        password=os.environ["CLICKHOUSE_PASSWORD"],
        secure=True,
        connect_timeout=90,        # ClickHouse Cloud services idle out; waking takes ~30-60 s
        send_receive_timeout=600,
    )


def _statements(ddl: str) -> list[str]:
    """Split a DDL script into statements, dropping full-line `--` comments."""
    out = []
    for chunk in re.split(r";[ \t]*\n", ddl + "\n"):
        lines = [ln for ln in chunk.splitlines() if not ln.strip().startswith("--")]
        stmt = "\n".join(lines).strip()
        if stmt:
            out.append(stmt)
    return out


def init_schema(database: str | None = None) -> None:
    db = database or config.DATABASE
    c = client()
    c.command(f"CREATE DATABASE IF NOT EXISTS {db}")
    for stmt in _statements(DDL.replace("{DB}", db)):
        c.command(stmt)


def table(name: str, database: str | None = None) -> str:
    return f"{database or config.DATABASE}.{name}"


def query_df(sql: str, parameters: dict | None = None) -> pd.DataFrame:
    """SQL with `{db}` placeholder replaced by the active database; `{name:Type}` parameters.

    Date/DateTime columns come back as naive datetime64 (UTC). Use `.dt.date` for periods.
    """
    return client().query_df(sql.replace("{db}", config.DATABASE), parameters=parameters or {})


def command(sql: str, parameters: dict | None = None):
    return client().command(sql.replace("{db}", config.DATABASE), parameters=parameters or {})


def insert_df(name: str, df: pd.DataFrame, database: str | None = None) -> None:
    """Insert a DataFrame whose columns match the table (subset allowed, defaults for the rest)."""
    if len(df):
        client().insert_df(table(name, database), df)
