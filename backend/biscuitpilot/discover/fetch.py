"""
`bp fetch-series --query "<what series and why>" [--target T] [--material M] [--filter col=value]
[--max-time 200] [--dry-run]`: the H web agent locates a PUBLIC downloadable time series, the file is
downloaded, parsed into a monthly series and registered in the candidate catalogue as `ext_<slug>`, so
`bp experiment` can test it like any catalogue series. A tool of the tuner (Vibe), also usable by a human.

Safety
- Downloads are DATA: saved under backend/data/fetched/ (gitignored), never executed, http(s) only, at most
  FETCH_MAX_BYTES, and only CSV, JSON or XLSX content (HTML, PDF, ZIP, old XLS are refused).
- The caller gets a compact JSON summary only (name, months covered, rows, source, screening score), never
  the page or file text. Text fields of the agent's answer (dataset name, unit...) are cut and flattened.

Leakage
- A fetched series is a 'past' covariate like any other: at a decision d it is read only for periods
  < d - lag (SQL cutoff in features._index_values via config.index_lag('EXT/<slug>/lag<n>')). The lag is the
  publication delay stated by the source when the agent reports one (0..12 months), else the conservative
  default config.PUBLICATION_LAG["external"].
- Values of a frequency lower than monthly (quarterly, annual) are dated at the LAST month of their period,
  so they only become visible once the period is over (plus the lag).
- The screening score returned uses data before the earliest validation fold only (screening.screen).

Tracing: one Langfuse trace per call, in the tuner's session (BP_SESSION_ID), logged in `agent_calls`;
the details of each registered series go to `fetched_series`.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field, field_validator

from .. import catalogue, config, tracing
from . import hagent

FETCH_DIR = config.DATA_DIR / "fetched"
FETCH_MAX_BYTES = 20_000_000
MIN_POINTS = 24
MAX_LAG = 12

TASK_TEMPLATE = """Find a PUBLIC, free, downloadable data file that contains this time series:

{query}

Requirements: a direct download link (no login, no paywall, no captcha) to a CSV, JSON or XLSX file (not a
web page, PDF or ZIP) with one value per month (or per day or week; per quarter or year only if nothing
finer exists), covering {start_year} to the most recent period. Prefer official statistics offices,
international organisations and central banks, whose data portals or APIs return CSV or JSON. Open the pages
and check that the link is a data file and what it contains.
These APIs answer CSV directly (look the dataset code and series key up on their pages first):
- Eurostat: https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/<DATASET>/<KEY>?format=SDMX-CSV&startPeriod={start_year}-01
  (e.g. ei_bsco_m/M.BS-CSMCI.SA.BAL.EU27_2020 = EU consumer confidence; the last key part is the country);
  date column TIME_PERIOD, value column OBS_VALUE.
- ECB: https://data-api.ecb.europa.eu/service/data/<FLOW>/<KEY>?format=csvdata&startPeriod={start_year}-01
  (e.g. EXR/M.USD.EUR.SP00.A = monthly US dollars per euro); date column TIME_PERIOD, value column OBS_VALUE.
A site that answers with a bot challenge, a login or a cookie wall is not usable: take another publisher.
Report: whether you found one, the dataset name, the publisher, the landing page URL, the direct download
URL, the file format, the frequency, the unit, the licence, how many months after the end of a period its
value is published (as stated by the publisher, if stated), the names of the date column and of the value
column in the file, and, if the file holds several series, a column=value filter selecting the requested one.
Only report what you saw on the pages you opened. Time is short: once the data file is verified, answer at
once. Do not open extra pages for the licence, the landing page or the release timing; leave them empty if
you have not already seen them."""


class FoundSeries(BaseModel):
    found: bool = Field(description="true if a downloadable data file was found")
    dataset_name: str = Field(default="", description="name of the dataset / series")
    publisher: str = Field(default="", description="organisation publishing it")
    source_url: str = Field(default="", description="landing page that documents the series")
    download_url: str = Field(default="", description="direct link to the CSV / JSON / XLSX file")
    file_format: str = Field(default="", description="csv | json | xlsx")
    frequency: str = Field(default="", description="monthly | daily | weekly | quarterly | annual")
    unit: str = Field(default="", description="unit of the values")
    licence: str = Field(default="", description="licence or terms of reuse")
    publication_lag_months: int | None = Field(
        default=None,
        description="months after the end of a period until its value is published, if stated by the publisher",
    )
    publication_info: str = Field(default="", description="what the publisher says about release timing")
    date_column: str = Field(default="", description="name of the date column in the file")
    value_column: str = Field(default="", description="name of the value column in the file")
    series_filter: str = Field(default="", description="column=value selecting the series, if several")
    description: str = Field(default="", description="one sentence: what the series measures")

    @field_validator(
        "dataset_name",
        "publisher",
        "source_url",
        "download_url",
        "file_format",
        "frequency",
        "unit",
        "licence",
        "publication_info",
        "date_column",
        "value_column",
        "series_filter",
        "description",
        mode="before",
    )
    @classmethod
    def _none_is_empty(cls, v):  # the agent answers null for what it did not find
        return "" if v is None else v


def build_task(query: str) -> str:
    return TASK_TEMPLATE.format(query=query.strip(), start_year=config.DATA_START.year)


def _flat(s: str, n: int = 120) -> str:
    """Agent-provided text as a short single-line label (never instructions)."""
    s = re.sub(r"[\x00-\x1f`<>]+", " ", str(s or "")).strip()
    s = re.sub(r"\s+", " ", s)
    return s if len(s) <= n else s[: n - 3].rstrip() + "..."


def slug(s: str, n: int = 40) -> str:
    out = re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_")
    return out[:n].rstrip("_") or "series"


# --------------------------------------------------------------------------- download (data only)
class FetchError(ValueError):
    pass


def _sniff(head: bytes, url: str, content_type: str) -> str:
    ct = (content_type or "").lower()
    low = head.lstrip()[:200].lower()
    if head.startswith(b"PK"):
        if url.lower().endswith((".zip",)) or "zip" in ct:
            raise FetchError("the link is a ZIP archive (only CSV, JSON or XLSX files are accepted)")
        return "xlsx"
    if head.startswith(b"%PDF"):
        raise FetchError("the link is a PDF, not a data file")
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        raise FetchError("old binary XLS files are not accepted (CSV, JSON or XLSX only)")
    if low.startswith((b"<!doctype html", b"<html")) or "text/html" in ct:
        raise FetchError("the link returned a web page, not a data file")
    if low.startswith((b"{", b"[")):
        return "json"
    if low.startswith(b"<"):
        raise FetchError("the link returned XML/HTML, not CSV, JSON or XLSX")
    return "csv"


def download(url: str, max_bytes: int = FETCH_MAX_BYTES) -> tuple[bytes, str, str]:
    """GET an http(s) URL with a size cap -> (content, format, final url). Nothing is executed."""
    if urlparse(url).scheme not in ("http", "https"):
        raise FetchError(f"only http(s) links are accepted, got {urlparse(url).scheme or 'none'!r}")
    chunks, size = [], 0
    with httpx.stream(
        "GET", url, timeout=60, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (data download)"}
    ) as r:
        if urlparse(str(r.url)).scheme not in ("http", "https"):
            raise FetchError("redirected to a non-http(s) location")
        r.raise_for_status()
        for chunk in r.iter_bytes():
            size += len(chunk)
            if size > max_bytes:
                raise FetchError(f"file larger than {max_bytes // 1_000_000} MB")
            chunks.append(chunk)
        content_type = r.headers.get("content-type", "")
        final = str(r.url)
    data = b"".join(chunks)
    if not data:
        raise FetchError("empty file")
    return data, _sniff(data[:4096], final, content_type), final


def save(data: bytes, fmt: str) -> tuple[str, str]:
    """Write the download in the sandbox directory (read-only, non-executable) -> (path, sha256)."""
    sha = hashlib.sha256(data).hexdigest()
    FETCH_DIR.mkdir(parents=True, exist_ok=True)
    path = FETCH_DIR / f"{sha[:16]}.{fmt}"
    path.write_bytes(data)
    path.chmod(0o444)
    return str(path), sha


# --------------------------------------------------------------------------- parsing
_YM = re.compile(r"^\s*(\d{4})\s*(?:-|/|\.|M|m)\s*(\d{1,2})\s*$")
_YQ = re.compile(r"^\s*(\d{4})\s*-?\s*[Qq]([1-4])\s*$")
_Y = re.compile(r"^\s*(\d{4})\s*$")


def to_dates(col: pd.Series) -> tuple[pd.Series, int]:
    """Parse a date column -> (Timestamps of the period start, months per period: 1, 3 or 12; 0 = unknown)."""
    s = col.astype(str).str.strip()
    ym = s.str.extract(_YM)
    if ym.notna().all(axis=1).mean() >= 0.8:
        return pd.to_datetime(ym[0] + "-" + ym[1].str.zfill(2) + "-01", errors="coerce"), 1
    yq = s.str.extract(_YQ)
    if yq.notna().all(axis=1).mean() >= 0.8:
        month = (yq[1].astype(float) - 1) * 3 + 1
        return pd.to_datetime(yq[0] + "-" + month.astype("Int64").astype(str).str.zfill(2) + "-01", errors="coerce"), 3
    y = s.str.extract(_Y)
    if y.notna().all(axis=1).mean() >= 0.8 and y[0].dropna().astype(int).between(1900, 2100).all():
        return pd.to_datetime(y[0] + "-01-01", errors="coerce"), 12
    d = pd.to_datetime(s, errors="coerce", format="mixed", dayfirst=False)
    return d, 0


def _numeric(col: pd.Series) -> pd.Series:
    if col.dtype.kind in "if":
        return col.astype(float)
    s = col.astype(str).str.replace(" ", "").str.replace(" ", "").str.replace(",", ".", regex=False)
    return pd.to_numeric(s.str.replace(r"[^0-9eE+\-.]", "", regex=True).replace("", np.nan), errors="coerce")


def _find(df: pd.DataFrame, name: str) -> str | None:
    if not name:
        return None
    for c in df.columns:
        if str(c).strip().lower() == name.strip().lower():
            return c
    return None


def _apply_filters(df: pd.DataFrame, filters: str) -> pd.DataFrame:
    for part in re.split(r"[;&]", filters or ""):
        if "=" not in part:
            continue
        k, v = (x.strip() for x in part.split("=", 1))
        c = _find(df, k)
        if c is not None and v:
            df = df[df[c].astype(str).str.strip().str.lower() == v.lower()]
    return df


_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def _year_by_month(df: pd.DataFrame) -> pd.DataFrame | None:
    """Climate-style layout: one row per year and one column per month (Jan..Dec, plus annual or seasonal
    summary columns that are ignored) -> long table (date, value). None if the table is not laid out so."""
    month_cols = {}
    for c in df.columns:
        k = str(c).strip().lower()[:3]
        if k in _MONTHS and str(c).strip().lower() in (k, _full_month(k)) and k not in month_cols:
            month_cols[k] = c
    if len(month_cols) < 12:
        return None
    ycol = next(
        (
            c
            for c in df.columns
            if c not in month_cols.values() and pd.to_numeric(df[c], errors="coerce").between(1800, 2100).mean() >= 0.8
        ),
        None,
    )
    if ycol is None:
        return None
    years = pd.to_numeric(df[ycol], errors="coerce")
    rows = [
        (f"{int(y)}-{i + 1:02d}", v)
        for y, (_, r) in zip(years, df.iterrows())
        if pd.notna(y)
        for i, v in enumerate(r[month_cols[m]] for m in _MONTHS)
    ]
    return pd.DataFrame(rows, columns=["date", "value"])


def _full_month(k: str) -> str:
    return {
        "jan": "january",
        "feb": "february",
        "mar": "march",
        "apr": "april",
        "jun": "june",
        "jul": "july",
        "aug": "august",
        "sep": "september",
        "oct": "october",
        "nov": "november",
        "dec": "december",
    }.get(k, k)


def table_to_series(df: pd.DataFrame, date_column: str = "", value_column: str = "", filters: str = "") -> pd.Series:
    """A table (long: date + value columns, wide: dates as column names, or one row per year with one
    column per month) -> monthly series."""
    df = _apply_filters(df.dropna(how="all"), filters)
    if df.empty:
        raise FetchError("no rows left after the filter")
    ym = _year_by_month(df)
    if ym is not None:
        df, date_column, value_column = ym, "date", "value"
    dcol = _find(df, date_column)
    if dcol is None:
        for c in df.columns:
            d, _ = to_dates(df[c])
            if d.notna().mean() >= 0.8 and d.nunique() >= MIN_POINTS // 2:
                dcol = c
                break
    if dcol is None:  # wide: one column per period
        heads = pd.Series([str(c) for c in df.columns])
        d, step = to_dates(heads)
        if d.notna().sum() >= MIN_POINTS:
            num = df[[c for c, ok in zip(df.columns, d.notna()) if ok]].apply(_numeric)
            if len(num) != 1:
                raise FetchError(
                    f"the file holds {len(num)} series (one per row); add --filter col=value. "
                    f"Columns: {', '.join(map(str, df.columns[:8]))}"
                )
            return monthly(pd.Series(num.iloc[0].values, index=d[d.notna()].values), step)
        raise FetchError(f"no date column found. Columns: {', '.join(map(str, df.columns[:10]))}")
    dates, step = to_dates(df[dcol])
    vcol = _find(df, value_column)
    if vcol is None:
        for c in df.columns:
            if c != dcol and _numeric(df[c]).notna().mean() >= 0.8:
                vcol = c
                break
    if vcol is None:
        raise FetchError(f"no numeric value column found. Columns: {', '.join(map(str, df.columns[:10]))}")
    s = pd.Series(_numeric(df[vcol]).values, index=dates.values).dropna()
    s = s[s.index.notna()]
    per_period = s.groupby(s.index.to_period("M")).nunique()
    if step in (1, 3, 12) and (per_period > 1).mean() > 0.5:
        cats = [str(c) for c in df.columns if c not in (dcol, vcol) and df[c].dtype == object][:5]
        raise FetchError(
            f"several values per period (several series in one file); add --filter col=value "
            f"using one of the columns {cats}"
        )
    return monthly(s, step)


def monthly(s: pd.Series, step: int = 0) -> pd.Series:
    """Values indexed by dates -> one value per month (period start). Finer than monthly: monthly mean.
    Coarser (quarterly, annual): the value is dated at the LAST month of its period (known once it is over)."""
    s = s.dropna()
    s.index = pd.DatetimeIndex(s.index)
    if s.empty:
        raise FetchError("no numeric values")
    s = s.sort_index()
    if step == 0:
        gaps = s.index.to_series().diff().dt.days.dropna()
        step = 12 if len(gaps) and gaps.median() > 300 else 3 if len(gaps) and gaps.median() > 80 else 1
    m = s.groupby(s.index.to_period("M")).mean()
    if step > 1:
        m.index = m.index + (step - 1)
    out = pd.Series(m.values, index=m.index.to_timestamp())
    out = out[out.index >= pd.Timestamp(config.DATA_START)]
    if len(out) < MIN_POINTS // (step if step > 1 else 1):
        raise FetchError(f"only {len(out)} periods since {config.DATA_START:%Y-%m}")
    return out


def _delimiter(data: bytes) -> str:
    """CSV delimiter from the last lines (data rows; preambles at the top are ignored)."""
    lines = [ln for ln in data.decode("utf-8", errors="replace").splitlines() if ln.strip()][-50:]
    best, score = ",", -1.0
    for sep in (",", ";", "\t", "|"):
        counts = [ln.count(sep) for ln in lines]
        if counts and min(counts) > 0:
            consistency = sum(c == counts[-1] for c in counts) / len(counts)
            if consistency > score:
                best, score = sep, consistency
    return best


def parse(data: bytes, fmt: str, date_column: str = "", value_column: str = "", filters: str = "") -> pd.Series:
    if fmt == "json":
        obj = json.loads(data.decode("utf-8", errors="replace"))
        if isinstance(obj, dict) and "dimension" in obj and "value" in obj:  # JSON-stat
            from ..ingest.eurostat import jsonstat_frame

            return table_to_series(jsonstat_frame(obj), date_column or "time", value_column or "value", filters)
        rows = obj
        for _ in range(3):  # unwrap {"data": [...]}, [meta, [...]] ...
            if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                break
            if isinstance(rows, dict):
                lists = [v for v in rows.values() if isinstance(v, (list, dict))]
                rows = max(lists, key=len) if lists else []
            elif isinstance(rows, list):
                lists = [v for v in rows if isinstance(v, list)]
                rows = lists[-1] if lists else rows
        if not (isinstance(rows, list) and rows and isinstance(rows[0], dict)):
            raise FetchError("JSON without a list of records")
        return table_to_series(pd.json_normalize(rows), date_column, value_column, filters)
    errors = []
    sep = _delimiter(data) if fmt == "csv" else None
    for header in range(0, 12):
        try:
            if fmt == "xlsx":
                df = pd.read_excel(io.BytesIO(data), header=header)
            else:
                df = pd.read_csv(
                    io.BytesIO(data),
                    header=header,
                    sep=sep,
                    engine="python",
                    encoding_errors="replace",
                    on_bad_lines="skip",
                    skip_blank_lines=True,
                )
            return table_to_series(df, date_column, value_column, filters)
        except FetchError as e:
            errors.append(str(e))
            if "several" in str(e) or "--filter" in str(e):
                raise
        except Exception as e:  # noqa: BLE001 - try the next header row
            errors.append(f"{type(e).__name__}")
    raise FetchError(f"could not read a dated series from the {fmt.upper()} file ({errors[0] if errors else ''})")


# --------------------------------------------------------------------------- register
def register(
    series: pd.Series,
    found: FoundSeries,
    lag: int,
    material: str | None = None,
    query: str = "",
    file_path: str = "",
    sha: str = "",
    trace_id: str | None = None,
    session_id: str = "",
) -> dict:
    """Store the series in real_indices and the catalogue; returns the catalogue row."""
    from .. import db

    db.init_schema()
    base = slug(found.dataset_name or query)
    name = f"ext_{base}"
    old = catalogue.lookup(name)
    if old is not None and not old["index_id"].startswith(f"EXT/{base}/lag{lag}"):
        base = f"{base}_{sha[:4]}"
        name = f"ext_{base}"
    index_id = f"EXT/{base}/lag{lag}"
    periods = pd.DatetimeIndex(series.index).date
    db.insert_df(
        "real_indices",
        pd.DataFrame(
            {
                "period": periods,
                "index_id": index_id,
                "value": series.astype(float).values,
                "source": f"external:{found.download_url[:300]}",
            }
        ),
    )
    domain = urlparse(found.source_url or found.download_url).netloc
    desc = (
        f"{_flat(found.dataset_name, 90)} ({_flat(found.publisher, 50)}); {_flat(found.unit, 40) or 'unit n/a'}; "
        f"{_flat(found.frequency, 15) or 'frequency n/a'}; fetched by the web agent from {domain}"
    )
    row = {
        "name": name,
        "index_id": index_id,
        "dataset": "external",
        "country": "",
        "code": base,
        "label": _flat(found.dataset_name, 90),
        "unit": _flat(found.unit, 40),
        "first_period": min(periods),
        "last_period": max(periods),
        "n_points": len(series),
        "publication_lag": lag,
        "materials": [material] if material else [],
        "description": desc,
    }
    db.insert_df("catalogue", pd.DataFrame([row]).astype({"n_points": "uint32", "publication_lag": "uint8"}))
    db.insert_df(
        "fetched_series",
        pd.DataFrame(
            [
                {
                    "fetch_id": f"fx-{uuid.uuid4().hex[:10]}",
                    "ts": datetime.now(timezone.utc).replace(tzinfo=None),
                    "session_id": session_id,
                    "agent": hagent.agent_name(),
                    "query": query[:1000],
                    "name": name,
                    "index_id": index_id,
                    "dataset_name": _flat(found.dataset_name, 200),
                    "publisher": _flat(found.publisher, 100),
                    "source_url": found.source_url[:500],
                    "download_url": found.download_url[:500],
                    "licence": _flat(found.licence, 100),
                    "frequency": _flat(found.frequency, 30),
                    "unit": _flat(found.unit, 60),
                    "publication_lag": lag,
                    "lag_stated": int(found.publication_lag_months is not None),
                    "first_period": min(periods),
                    "last_period": max(periods),
                    "n_points": len(series),
                    "file_path": file_path,
                    "sha256": sha,
                    "trace_id": trace_id or "",
                }
            ]
        ).astype({"publication_lag": "uint8", "lag_stated": "uint8", "n_points": "uint32"}),
    )
    return row


def publication_lag(found: FoundSeries) -> int:
    lag = found.publication_lag_months
    return int(lag) if lag is not None and 0 <= int(lag) <= MAX_LAG else config.PUBLICATION_LAG["external"]


def _screen(row: dict, target: str | None) -> dict | None:
    """Screening score of the new series (data before the earliest validation fold only)."""
    if not target:
        return None
    from .. import screening

    df = screening.screen(target, entries=pd.DataFrame([row]))
    if df.empty:
        return {"note": "too few overlapping points before the first validation fold to score it"}
    best = df.sort_values("score", ascending=False)
    return {
        "all": next(
            (
                {"score": r.score, "lag": int(r.best_lag), "r": r.mean_r}
                for r in best[best["scope"] == "all"].itertuples()
            ),
            None,
        ),
        "best_materials": [
            {"material": r.scope, "score": r.score, "lag": int(r.best_lag)}
            for r in best[best["scope"] != "all"].head(3).itertuples()
        ],
    }


def fetch(
    query: str,
    target: str | None = None,
    material: str | None = None,
    filters: str = "",
    max_time_s: float = 200,
    dry_run: bool = False,
    echo: bool = False,
) -> dict:
    log = (lambda *a: print(*a, flush=True)) if echo else (lambda *a: None)
    lf = tracing.langfuse()
    sid = tracing.env("BP_SESSION_ID") or tracing.new_session_id("fetch")
    task = build_task(query)
    out: dict = {}
    with tracing.session(
        sid, "h-agent-fetch-series", tags=["h-agent", hagent.AGENT, "fetch-series", hagent.agent_name()]
    ):
        with lf.start_as_current_observation(
            as_type="agent",
            name="h-agent fetch-series",
            input=task,
            metadata={
                "agent": hagent.AGENT,
                "caller": hagent.agent_name(),
                "target": target or "",
                "material": material or "",
            },
        ) as root:
            trace_id = lf.get_current_trace_id()
            try:
                result, steps = hagent.run(task, FoundSeries, root, log, max_time_s, max_steps=40)
                found = result.answer if isinstance(result.answer, FoundSeries) else None
                if found is None:
                    raise FetchError(f"the web agent gave no answer ({result.outcome})")
                root.update(metadata={"answer": found.model_dump()})
                if not found.found or not found.download_url:
                    raise FetchError("the web agent found no downloadable file for this request")
                with lf.start_as_current_observation(
                    as_type="span", name="download", input={"url": found.download_url}
                ) as sp:
                    data, fmt, final = download(found.download_url)
                    path, sha = ("", hashlib.sha256(data).hexdigest()) if dry_run else save(data, fmt)
                    sp.update(output={"bytes": len(data), "format": fmt, "final_url": final, "sha256": sha})
                with lf.start_as_current_observation(as_type="span", name="parse") as sp:
                    series = parse(data, fmt, found.date_column, found.value_column, filters or found.series_filter)
                    sp.update(
                        output={
                            "months": len(series),
                            "first": str(series.index.min().date()),
                            "last": str(series.index.max().date()),
                        }
                    )
                lag = publication_lag(found)
                out = {
                    "name": f"ext_{slug(found.dataset_name or query)}",
                    "rows": len(series),
                    "periods": f"{series.index.min():%Y-%m}..{series.index.max():%Y-%m}",
                    "publication_lag": lag,
                    "lag_source": "stated by the source"
                    if found.publication_lag_months is not None
                    else "default (not stated)",
                    "dataset": _flat(found.dataset_name, 90),
                    "publisher": _flat(found.publisher, 60),
                    "unit": _flat(found.unit, 40),
                    "frequency": _flat(found.frequency, 15),
                    "source_url": found.source_url[:300],
                    "steps": steps,
                }
                if not dry_run:
                    row = register(series, found, lag, material, query, path, sha, trace_id, sid)
                    out["name"] = row["name"]
                    out["description"] = row["description"]
                    out["screening"] = _screen(row, target)
                    out["use"] = f"./bp experiment --target {target or '<target>'} --vars {row['name']}" + (
                        f" (or {row['name']}@{material} for that material's flows only)" if material else ""
                    )
                root.update(output=out)
            except (FetchError, httpx.HTTPError, ValueError) as e:
                out = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
                root.update(output=out, level="ERROR")
            except Exception as e:  # noqa: BLE001 - the tuner gets a clear error, never a traceback
                out = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
                root.update(output=out, level="ERROR")
    lf.flush()
    hagent.log_call(
        "fetch-series",
        query,
        "error" if "error" in out else "ok",
        out.get("error") or out.get("name", ""),
        trace_id,
        sid,
    )
    out["langfuse_url"] = tracing.trace_url(trace_id)
    return out


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "fetch-series":
        argv = argv[1:]
    p = argparse.ArgumentParser(
        prog="bp fetch-series",
        description="H agent: find, download and register a public time series as a catalogue candidate",
    )
    p.add_argument("--query", required=True, help="what series, and why (the economic hypothesis)")
    p.add_argument("--target", choices=list(config.TARGETS), default=None, help="score it for this target")
    p.add_argument("--material", default=None, help="material the series relates to (metadata)")
    p.add_argument("--filter", default="", help="col=value selecting one series in a multi-series file")
    p.add_argument("--max-time", type=float, default=200, help="seconds for the web agent (capped)")
    p.add_argument("--dry-run", action="store_true", help="do not save nor register")
    a = p.parse_args(argv)
    out = fetch(a.query, a.target, a.material, a.filter, a.max_time, a.dry_run, echo=hagent.agent_name() != "vibe")
    print(json.dumps(out, ensure_ascii=False, default=str))
    return 0 if "error" not in out else 1
