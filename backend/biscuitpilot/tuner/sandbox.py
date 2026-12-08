"""
`bp sql "<SELECT ...>"`: read-only SQL for the tuning agent, over a sandbox that ends before the holdout.

    bp sql "SELECT index_id, max(period) FROM real_indices GROUP BY index_id ORDER BY 2 DESC" [--limit 100] [--tsv]
    bp sql --schema                       # the sandbox tables, their columns and cut rules

The agent's query never touches the database tables directly. It runs as

    WITH <table> AS (SELECT <columns> FROM <db>.<table> WHERE <cut>), ...   -- one per SANDBOX table
    SELECT * FROM (<agent query>) LIMIT <limit + 1>
    SETTINGS readonly = 1, max_execution_time = ..., max_result_rows = ...

so every bare table name of the query resolves to its cut view (a CTE shadows a table of the same name), on
local chDB and on ClickHouse Cloud alike. The cut: periods strictly before `cutoff()` (the first test window,
config.HOLDOUT_DECISION; every validation fold ends before it), `announced_on < cutoff()` for external signals,
`last_period` capped for the series metadata. Only SANDBOX tables exist in it: never backtests, holdout_evals,
forecasts, tuning_runs, frozen_configs, forecast_experiments, plans*, approvals, decisions or purchase orders.

`check()` refuses, before anything runs (the query is tokenised, string literals and quoted identifiers
included): anything but one SELECT / WITH statement, a `;` other than a trailing one, comments, `{...}` query
parameters, the name of any database or of any non-sandbox table (so `<db>.backtests`, `system.tables`,
`INFORMATION_SCHEMA` are refused, quoted or not), table functions and functions that reach outside the
sandbox (file, url, remote, s3, mysql, executable, merge, cluster, dictGet, joinGet, ...), and the keywords
INTO / OUTFILE / SETTINGS / FORMAT. The row cap and the time limit are set by this module, not by the query.

Output (tuner/output.py JSON lines): `columns`, `rows` (lists, floats rounded), `row_count`, `truncated`, or
with `--tsv` a tab-separated preview. Same cap either way.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
import time
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

import pandas as pd

from .. import config, db
from . import output

DEFAULT_LIMIT = 100
MAX_LIMIT = 1000
TIME_LIMIT_S = 20
FLOAT_DIGITS = 6


class Cut(StrEnum):
    """How a sandbox table is cut at the holdout."""

    PERIOD = "period < cutoff"
    ANNOUNCED = "announced_on < cutoff"
    LAST_PERIOD = "last_period capped before cutoff"
    NONE = "no time axis (reference data)"


@dataclass(frozen=True)
class SandboxTable:
    name: str
    columns: str  # the SELECT list (only these columns are visible)
    cut: Cut
    final: bool = False  # ReplacingMergeTree: read with FINAL
    help: str = ""

    def view(self, cutoff: date) -> str:
        """The CTE body: the table, cut before `cutoff`."""
        src = f"{config.DATABASE}.{self.name}{' FINAL' if self.final else ''}"
        day = f"toDate('{cutoff.isoformat()}')"
        match self.cut:
            case Cut.PERIOD:
                return f"SELECT {self.columns} FROM {src} WHERE period < {day}"
            case Cut.ANNOUNCED:
                return f"SELECT {self.columns} FROM {src} WHERE announced_on < {day}"
            case Cut.LAST_PERIOD:
                cols = self.columns.replace("last_period", f"least(last_period, addMonths({day}, -1)) AS last_period")
                return f"SELECT {cols} FROM {src}"
            case Cut.NONE:
                return f"SELECT {self.columns} FROM {src}"


SANDBOX: tuple[SandboxTable, ...] = (
    SandboxTable(
        "real_indices",
        "period, index_id, value",
        Cut.PERIOD,
        True,
        "every public series by id: '<ISO2>/<nace>' production, 'COMEXT/<hs6>[/<ISO2>]' import tonnes, "
        "'COMEXT_UV/...' unit values, 'FRED/<id>', 'EXT/<slug>/lag<n>' fetched",
    ),
    SandboxTable(
        "supply_flows",
        "period, supplier_id, material_id, hs6, partner, qty_t, value_eur, unit_price",
        Cut.PERIOD,
        help="the import flows forecast by `price` (unit_price) and `volume` (qty_t), one per supplier_id",
    ),
    SandboxTable("sales", "period, channel_id, product_id, qty_t", Cut.PERIOD, help="the `demand` target"),
    SandboxTable("period_features", "period, feature, value", Cut.PERIOD, True, "calendar features"),
    SandboxTable(
        "catalogue",
        "name, index_id, dataset, country, code, label, unit, first_period, last_period, publication_lag, "
        "materials, description",
        Cut.LAST_PERIOD,
        True,
        "candidate covariates: catalogue name -> real_indices.index_id",
    ),
    SandboxTable(
        "screening",
        "run_id, target, scope, name, score, mean_r, best_lag, n_points, n_series, rank, top, cutoff, screened_at",
        Cut.NONE,
        help="screening scores (computed on data before the first validation fold)",
    ),
    SandboxTable(
        "fetched_series",
        "ts, query, name, index_id, dataset_name, publisher, source_url, frequency, unit, publication_lag, "
        "first_period, last_period",
        Cut.LAST_PERIOD,
        help="series added by fetch-series",
    ),
    SandboxTable(
        "external_signals",
        "signal_id, name, kind, start_period, end_period, value, scope, announced_on, description, verification_status",
        Cut.ANNOUNCED,
        True,
        "dated events (discover), only those announced before the cutoff",
    ),
    SandboxTable(
        "derived_variables",
        "name, expr, inputs, publication_lag, per_series, target, description",
        Cut.NONE,
        True,
        "variables defined with `bp derive`",
    ),
    SandboxTable("materials", "material_id, name, unit, hs6, hs6_label, nace", Cut.NONE, True, "raw materials"),
    SandboxTable("items", "item_code, name, unit, item_type", Cut.NONE, True, "items of the bill of materials"),
    SandboxTable("bom", "output_code, input_code, ratio", Cut.NONE, True, "bill of materials"),
    SandboxTable(
        "suppliers",
        "supplier_id, name, material_id, country, source",
        Cut.NONE,
        True,
        "supplier_id = <material_id>__<ISO2 origin>",
    ),
)
SANDBOX_NAMES = frozenset(t.name for t in SANDBOX)

# functions (or table functions) that read outside the sandbox: refused when followed by "("
FORBIDDEN_FUNCTION = re.compile(
    r"^(file|url|remote|cluster|merge|s3|gcs|oss|cosn|hdfs|azure|mysql|postgres|sqlite|mongo|redis|odbc|jdbc|"
    r"executable|input|dict|joinget|iceberg|delta|hudi|paimon|ytsaurus|arrowflight|timeseries|prometheus|"
    r"kafka|nats|rabbit|loop|view|getsetting|getserversetting|filesystem|hostname|fqdn|currentuser|"
    r"currentdatabase|currentprofiles|currentroles|getmacro|getclientsetting|shardnum|serveruuid)",
    re.I,
)
FORBIDDEN_KEYWORDS = frozenset({"into", "outfile", "settings", "format", "system", "information_schema"})


class SandboxError(ValueError):
    """The query was refused before running."""


@dataclass(frozen=True)
class Token:
    kind: str  # word | quoted | string | number | symbol
    text: str

    @property
    def name(self) -> str:
        """Identifier text without quotes, lower case (ClickHouse is case-sensitive: refusing more is safe)."""
        return self.text.strip('`"').lower()


_WORD = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
_NUMBER = re.compile(r"\d[\d_]*(\.\d*)?([eE][+-]?\d+)?|\.\d+([eE][+-]?\d+)?")


def tokenize(sql: str) -> list[Token]:
    """Tokens of `sql`. Refuses comments and unterminated strings or quoted identifiers."""
    out: list[Token] = []
    i, n = 0, len(sql)
    while i < n:
        c = sql[i]
        if c.isspace():
            i += 1
        elif sql.startswith("--", i) or sql.startswith("/*", i) or c == "#":
            raise SandboxError("comments are not allowed in `bp sql`: send the query alone")
        elif c in "'\"`":
            j = i + 1
            while j < n:
                if sql[j] == "\\":
                    j += 2
                    continue
                if sql[j] == c:
                    if j + 1 < n and sql[j + 1] == c:  # doubled quote
                        j += 2
                        continue
                    break
                j += 1
            if j >= n:
                raise SandboxError("unterminated string or quoted identifier")
            out.append(Token("string" if c == "'" else "quoted", sql[i : j + 1]))
            i = j + 1
        elif m := _WORD.match(sql, i):
            out.append(Token("word", m.group()))
            i = m.end()
        elif m := _NUMBER.match(sql, i):
            out.append(Token("number", m.group()))
            i = m.end()
        else:
            out.append(Token("symbol", c))
            i += 1
    return out


def cutoff() -> date:
    """First period hidden from the agent: the first test window (config.HOLDOUT_DECISION)."""
    cut = min(config.TEST_DECISIONS)
    last_fold_end = config.add_periods(max(config.VALIDATION_DECISIONS), config.HORIZON)
    assert last_fold_end <= cut, "a validation fold would end after the sandbox cutoff"
    return cut


def _blocked_names() -> tuple[set[str], set[str]]:
    """(database names, table names outside the sandbox), lower case, read by this module (not the agent)."""
    dbs = db.query_df("SELECT name FROM system.databases")
    # the system databases are refused by name; their tables (numbers, one, ...) are not reachable bare
    tables = db.query_df(
        "SELECT DISTINCT name FROM system.tables WHERE lower(database) NOT IN ('system', 'information_schema')"
    )
    db_names = {str(x).lower() for x in dbs["name"]} if len(dbs) else set()
    db_names |= {config.DATABASE.lower(), "system", "information_schema", "default"}
    table_names = {str(x).lower() for x in tables["name"]} if len(tables) else set()
    return db_names, table_names - SANDBOX_NAMES


def check(sql: str, blocked: tuple[set[str], set[str]] | None = None) -> str:
    """The query, stripped of one trailing `;`, if the sandbox accepts it; else SandboxError saying why."""
    text = sql.strip()
    if not text:
        raise SandboxError("empty query")
    toks = tokenize(text)
    if toks and toks[-1].text == ";":
        toks = toks[:-1]
        text = text[: text.rstrip().rfind(";")].rstrip()
    if not toks:
        raise SandboxError("empty query")
    if toks[0].kind != "word" or toks[0].name not in ("select", "with"):
        raise SandboxError("only one SELECT (or WITH ... SELECT) statement is allowed")
    db_names, other_tables = blocked or _blocked_names()
    for k, t in enumerate(toks):
        nxt = toks[k + 1].text if k + 1 < len(toks) else ""
        match t.kind:
            case "symbol" if t.text == ";":
                raise SandboxError("one statement only: remove the `;` between statements")
            case "symbol" if t.text in "{}":
                raise SandboxError("query parameters `{...}` are not allowed")
            case "word" | "quoted":
                name = t.name
                if name in FORBIDDEN_KEYWORDS:
                    raise SandboxError(f"`{t.text}` is not allowed in `bp sql`")
                if name in db_names:
                    raise SandboxError(
                        f"`{t.text}` names a database: only the sandbox tables are visible, by their bare name "
                        f"({', '.join(sorted(SANDBOX_NAMES))})"
                    )
                if name in other_tables:
                    raise SandboxError(f"table `{t.text}` is not in the sandbox; visible: {sorted(SANDBOX_NAMES)}")
                if nxt == "(" and FORBIDDEN_FUNCTION.match(name):
                    raise SandboxError(f"function `{t.text}(...)` is not available in `bp sql`")
    return text


def wrap(query: str, limit: int, cut: date) -> str:
    """The statement actually run: sandbox CTEs, the agent query as a subquery, our cap and settings."""
    ctes = ",\n".join(f"{t.name} AS ({t.view(cut)})" for t in SANDBOX)
    settings = (
        f"readonly = 1, max_execution_time = {TIME_LIMIT_S}, max_result_rows = {limit + 1}, "
        "result_overflow_mode = 'break', max_memory_usage = 4000000000"
    )
    return f"WITH\n{ctes}\nSELECT * FROM (\n{query}\n) LIMIT {limit + 1}\nSETTINGS {settings}"


def _cell(v):
    match v:
        case float() if not math.isfinite(v):
            return None
        case float():
            return float(f"{v:.{FLOAT_DIGITS}g}")
        case pd.Timestamp():
            return str(v.date()) if v == v.normalize() else str(v)
        case date():
            return str(v)
        case list() | tuple():
            return [_cell(x) for x in v]
        case _ if hasattr(v, "tolist"):  # numpy scalars and arrays
            return _cell(v.tolist())
        case _:
            return v


def run(sql: str, limit: int = DEFAULT_LIMIT, tsv: bool = False) -> dict:
    limit = max(1, min(int(limit), MAX_LIMIT))
    query = check(sql)
    cut = cutoff()
    t0 = time.monotonic()
    try:
        df = db.client().query_df(wrap(query, limit, cut))
    except Exception as e:  # noqa: BLE001 - a ClickHouse error is the agent's to read and fix
        msg = re.sub(r"\s+", " ", str(e)).strip()
        msg = msg.replace(f"{config.DATABASE}.", "")  # the agent addresses tables by their bare name
        raise SandboxError(f"query failed: {msg[:600]}") from None
    truncated = len(df) > limit
    df = df.head(limit)
    rows = [[_cell(v) for v in r] for r in df.itertuples(index=False, name=None)]
    out: dict = {
        "sandbox_cutoff": f"data before {cut} only",
        "columns": [str(c) for c in df.columns],
        "row_count": len(rows),
        "truncated": truncated,
        "elapsed_s": round(time.monotonic() - t0, 3),
    }
    if tsv:
        lines = ["\t".join(out["columns"])] + ["\t".join("" if v is None else str(v) for v in r) for r in rows]
        out["tsv"] = "\n".join(lines)
    else:
        out["rows"] = rows
    if truncated:
        out["note"] = f"only the first {limit} rows (--limit, max {MAX_LIMIT}): aggregate in SQL instead"
    return out


def schema() -> dict:
    cut = cutoff()
    return {
        "sandbox_cutoff": f"data before {cut} only",
        "tables": [{"name": t.name, "columns": t.columns, "cut": t.cut.value, "about": t.help} for t in SANDBOX],
        "rules": "one SELECT/WITH statement, bare table names, no comments, no table functions, no SETTINGS/FORMAT/"
        f"INTO; at most {MAX_LIMIT} rows (--limit, default {DEFAULT_LIMIT}) and {TIME_LIMIT_S} s",
    }


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "sql":
        argv = argv[1:]
    p = argparse.ArgumentParser(prog="bp sql", description="Read-only SQL over the tuner's sandbox (pre-holdout)")
    p.add_argument("query", nargs="?", default="", help="one SELECT / WITH statement")
    p.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help=f"rows returned (max {MAX_LIMIT})")
    p.add_argument("--tsv", action="store_true", help="a tab-separated preview instead of JSON rows")
    p.add_argument("--schema", action="store_true", help="list the sandbox tables and columns")
    a = p.parse_args(argv)
    try:
        output.emit(schema() if a.schema or not a.query.strip() else run(a.query, a.limit, a.tsv))
    except SandboxError as e:
        output.error(str(e), "SandboxError")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
