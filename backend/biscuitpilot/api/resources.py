"""
Company-scoped resource routes of docs/API_CONTRACT.md, under /api/companies/{company_id}.

GETs read persisted rows (or simple deterministic transformations of them); the two POSTs record a human
decision and write a sandbox purchase order through `prescribe.approvals`, the only write path.

Scoping: the company is resolved from the `companies` table (404 otherwise). Sites, suppliers and plans carry
a `company_id`. The catalogue, forecasts, evaluations and proposals have no company column yet: they belong
to the single company the database was seeded for, and are served for any existing company.

Plans and their requirements / inventory projections / risks are written by `bp propose`
(prescribe/publish.py); decisions come from the `decisions` history table (migration 0006).

Pagination: `limit` (default 50, max 200) and an opaque `cursor` = the offset plus a digest of the filters,
so a cursor replayed with other filters is refused (422).
"""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Sequence
from datetime import date
from typing import Annotated, Any

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from fastapi.responses import JSONResponse

from .. import config, db, refdata
from ..prescribe import approvals
from . import schemas as s
from .views import METHODS, clean, utc_iso

DEFAULT_LIMIT, MAX_LIMIT = 50, 200
LAST_DATE = date(2149, 1, 1)  # ClickHouse Date upper bound

router = APIRouter(prefix="/companies")

Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT)]


# --------------------------------------------------------------------------- pagination
def _digest(filters: dict[str, Any]) -> str:
    raw = json.dumps({k: str(v) for k, v in sorted(filters.items()) if v is not None})
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def page(rows: Sequence[Any], limit: int, cursor: str | None, **filters: Any) -> dict:
    """{items, next_cursor} for one page of `rows` (already in a stable order)."""
    key = _digest(filters)
    offset = 0
    if cursor:
        try:
            c = json.loads(base64.urlsafe_b64decode(cursor.encode()))
            offset, ok = int(c["o"]), c["k"] == key and int(c["o"]) >= 0
        except (ValueError, KeyError, TypeError):
            ok = False
        if not ok:
            raise HTTPException(422, "invalid cursor for these filters")
    items = list(rows[offset : offset + limit])
    nxt = offset + limit
    next_cursor = (
        base64.urlsafe_b64encode(json.dumps({"o": nxt, "k": key}).encode()).decode() if nxt < len(rows) else None
    )
    return {"items": items, "next_cursor": next_cursor}


# --------------------------------------------------------------------------- company scope
def _df(sql: str, params: dict | None = None) -> pd.DataFrame:
    return db.query_df(sql, params or {})


def _company_row(company_id: str) -> dict | None:
    df = _df("SELECT * FROM {db}.companies FINAL WHERE company_id = {c:String}", {"c": company_id})
    return df.iloc[0].to_dict() if len(df) else None


def company_scope(company_id: Annotated[str, Path()]) -> str:
    if _company_row(company_id) is None:
        raise HTTPException(404, f"unknown company: {company_id}")
    return company_id


Company = Annotated[str, Depends(company_scope)]


def _company(r: dict) -> dict:
    return {k: r[k] for k in ("company_id", "name", "country", "sector", "description")}


@router.get("", response_model=s.CompanyCollection)
def list_companies(limit: Limit = DEFAULT_LIMIT, cursor: str | None = None):
    df = _df("SELECT * FROM {db}.companies FINAL ORDER BY company_id")
    return page([_company(r) for r in df.to_dict("records")], limit, cursor)


@router.get("/{company_id}", response_model=s.Company)
def get_company(company_id: Company):
    return _company(_company_row(company_id))


# --------------------------------------------------------------------------- sites
def _sites(company_id: str, site_id: str | None = None) -> list[dict]:
    where = "company_id = {c:String}" + (" AND site_id = {s:String}" if site_id else "")
    df = _df(f"SELECT * FROM {{db}}.sites FINAL WHERE {where} ORDER BY site_id", {"c": company_id, "s": site_id})
    keys = ("site_id", "company_id", "name", "city", "region", "country", "lat", "lon")
    return [{k: r[k] for k in keys} for r in df.to_dict("records")]


def _site_or_404(company_id: str, site_id: str) -> dict:
    rows = _sites(company_id, site_id)
    if not rows:
        raise HTTPException(404, f"unknown site: {site_id}")
    return rows[0]


@router.get("/{company_id}/sites", response_model=s.SiteCollection)
def list_sites(company_id: Company, limit: Limit = DEFAULT_LIMIT, cursor: str | None = None):
    return page(_sites(company_id), limit, cursor)


@router.get("/{company_id}/sites/{site_id}", response_model=s.CompanySite)
def get_site(company_id: Company, site_id: str):
    return _site_or_404(company_id, site_id)


# --------------------------------------------------------------------------- products and recipes
KIND_OF_ITEM_TYPE = {"finished": s.ProductKind.FINISHED, "semi": s.ProductKind.INTERMEDIATE}


def _kind(item_type: str) -> s.ProductKind:
    return KIND_OF_ITEM_TYPE.get(item_type, s.ProductKind.MATERIAL)


def _catalog() -> dict[str, dict]:
    """product_id -> product, in a stable order: finished, intermediate, then materials (by id)."""
    items = _df("SELECT item_code, name, unit, item_type FROM {db}.items FINAL")
    outputs = set(_df("SELECT DISTINCT output_code FROM {db}.bom FINAL")["output_code"])
    rank = {s.ProductKind.FINISHED: 0, s.ProductKind.INTERMEDIATE: 1, s.ProductKind.MATERIAL: 2}
    rows = [
        {
            "product_id": r["item_code"],
            "name": r["name"],
            "kind": _kind(r["item_type"]),
            "unit": r["unit"],
            "has_recipe": r["item_code"] in outputs,
        }
        for r in items.to_dict("records")
    ]
    rows.sort(key=lambda r: (rank[r["kind"]], r["product_id"]))
    return {r["product_id"]: r for r in rows}


def _product_or_404(product_id: str) -> dict:
    p = _catalog().get(product_id)
    if p is None:
        raise HTTPException(404, f"unknown product: {product_id}")
    return p


@router.get("/{company_id}/products", response_model=s.ProductCollection)
def list_products(
    company_id: Company,
    kind: s.ProductKind | None = None,
    q: str | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    rows = list(_catalog().values())
    if kind:
        rows = [r for r in rows if r["kind"] == kind]
    if q:
        needle = q.casefold()
        rows = [r for r in rows if needle in r["product_id"].casefold() or needle in r["name"].casefold()]
    return page(rows, limit, cursor, kind=kind, q=q)


@router.get("/{company_id}/products/{product_id}", response_model=s.CatalogProduct)
def get_product(company_id: Company, product_id: str):
    return _product_or_404(product_id)


@router.get("/{company_id}/products/{product_id}/recipe", response_model=s.Recipe)
def get_recipe(company_id: Company, product_id: str):
    """Stored composition for 1 output unit. `ratio` is a mass fraction (kg of input per kg of output),
    so each input quantity is the ratio expressed in the input's own unit."""
    out = _product_or_404(product_id)
    edges = _df(
        "SELECT input_code, ratio FROM {db}.bom FINAL WHERE output_code = {p:String} ORDER BY input_code",
        {"p": product_id},
    )
    if edges.empty:
        raise HTTPException(404, f"no stored recipe for product: {product_id}")
    catalog = _catalog()
    inputs = []
    for r in edges.itertuples():
        inp = catalog.get(r.input_code) or {
            "product_id": r.input_code,
            "name": r.input_code,
            "kind": s.ProductKind.MATERIAL,
            "unit": out["unit"],
            "has_recipe": False,
        }
        qty = refdata.convert(float(r.ratio), out["unit"], inp["unit"])
        inputs.append({**inp, "quantity": qty})
    return clean(
        {
            "product_id": product_id,
            "name": out["name"],
            "output_quantity": 1.0,
            "output_unit": out["unit"],
            "inputs": inputs,
        }
    )


# --------------------------------------------------------------------------- suppliers and inventory
SUPPLIER_KEYS = (
    "supplier_id",
    "company_id",
    "name",
    "country",
    "city",
    "lat",
    "lon",
    "nominal_lead_days",
    "min_order",
    "source",
)


def _suppliers(company_id: str, product_id: str | None = None, supplier_id: str | None = None) -> list[dict]:
    where = ["company_id = {c:String}"]
    if product_id:
        where.append("material_id = {p:String}")
    if supplier_id:
        where.append("supplier_id = {s:String}")
    df = _df(
        f"SELECT * FROM {{db}}.suppliers FINAL WHERE {' AND '.join(where)} ORDER BY material_id, supplier_id",
        {"c": company_id, "p": product_id, "s": supplier_id},
    )
    mats = refdata.materials_by_id()
    return [
        {
            **{k: r[k] for k in SUPPLIER_KEYS},
            "product_id": r["material_id"],
            "unit": mats[r["material_id"]].unit if r["material_id"] in mats else "",
        }
        for r in df.to_dict("records")
    ]


@router.get("/{company_id}/suppliers", response_model=s.SupplierCollection)
def list_suppliers(
    company_id: Company, product_id: str | None = None, limit: Limit = DEFAULT_LIMIT, cursor: str | None = None
):
    return page(_suppliers(company_id, product_id), limit, cursor, product_id=product_id)


@router.get("/{company_id}/suppliers/{supplier_id}", response_model=s.CompanySupplier)
def get_supplier(company_id: Company, supplier_id: str):
    rows = _suppliers(company_id, supplier_id=supplier_id)
    if not rows:
        raise HTTPException(404, f"unknown supplier: {supplier_id}")
    return rows[0]


@router.get("/{company_id}/sites/{site_id}/inventory", response_model=s.InventoryCollection)
def get_inventory(
    company_id: Company,
    site_id: str,
    as_of: date | None = None,
    product_id: str | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    _site_or_404(company_id, site_id)
    params = {"s": site_id, "a": as_of or LAST_DATE, "p": product_id}
    snaps = _df(
        "SELECT max(period) AS d, count() AS n FROM {db}.material_stock WHERE site_id = {s:String} AND period <= {a:Date}",
        params,
    )
    snap_date = pd.Timestamp(snaps["d"].iloc[0]).date() if int(snaps["n"].iloc[0]) else None
    rows: list[dict] = []
    if snap_date is not None:
        where = "site_id = {s:String} AND period = {d:Date}" + (" AND material_id = {p:String}" if product_id else "")
        df = _df(
            f"SELECT material_id, sum(qty) AS qty FROM {{db}}.material_stock WHERE {where} "
            "GROUP BY material_id ORDER BY material_id",
            {**params, "d": snap_date},
        )
        catalog = _catalog()
        rows = [
            {
                "product_id": r.material_id,
                "name": catalog.get(r.material_id, {}).get("name", r.material_id),
                "quantity": float(r.qty),
                "unit": catalog.get(r.material_id, {}).get("unit", ""),
            }
            for r in df.itertuples()
        ]
    return {
        "site_id": site_id,
        "as_of": snap_date,
        **page(rows, limit, cursor, site_id=site_id, as_of=as_of, product_id=product_id),
    }


# --------------------------------------------------------------------------- forecast runs
QUANTITY = {
    s.ForecastTarget.DEMAND: s.MeasuredQuantity.SALES_DEMAND,
    s.ForecastTarget.PRICE: s.MeasuredQuantity.PURCHASE_PRICE,
    s.ForecastTarget.VOLUME: s.MeasuredQuantity.IMPORT_VOLUME,
}


def _series_identity(target: str, series_id: str, supplier_material: dict[str, str]) -> dict:
    """The subject of a series: demand series are channels of the main site's finished product, supplier
    series (price, volume) are a purchased material's supplier relationship."""
    t = s.ForecastTarget(target)
    match t:
        case s.ForecastTarget.DEMAND:
            ident = {
                "product_id": config.PRODUCT_ID,
                "site_id": config.MAIN_SITE,
                "channel_id": series_id,
                "supplier_id": None,
            }
        case s.ForecastTarget.PRICE | s.ForecastTarget.VOLUME:
            ident = {
                "product_id": supplier_material.get(series_id, series_id.split("__")[0]),
                "site_id": None,
                "channel_id": None,
                "supplier_id": series_id,
            }
    return {"target": t, "series_id": series_id, "quantity": QUANTITY[t], "unit": config.TARGET_UNITS[target], **ident}


def _supplier_material() -> dict[str, str]:
    df = _df("SELECT supplier_id, material_id FROM {db}.suppliers FINAL")
    return dict(zip(df["supplier_id"], df["material_id"]))


def _run_series(run_id: str | None = None) -> pd.DataFrame:
    """One row per run x target x series x window x method (no points)."""
    where = "WHERE run_id = {r:String}" if run_id else ""
    df = _df(
        "SELECT run_id, any(kind) AS kind, target, series_id, decision_period, method, any(model) AS model, "
        "any(config_vars) AS config_vars, count() AS n, min(created_at) AS created_at "
        f"FROM {{db}}.forecasts {where} GROUP BY run_id, target, series_id, decision_period, method",
        {"r": run_id},
    )
    if len(df):
        df["decision_period"] = pd.to_datetime(df["decision_period"]).dt.date
    return df


def _run_summary(run_id: str, g: pd.DataFrame) -> dict:
    targets = [t for t in s.ForecastTarget if t in set(g["target"])]
    return {
        "run_id": run_id,
        "kind": s.ForecastKind(g["kind"].iloc[0]),
        "created_at": utc_iso(g["created_at"].min()),
        "targets": targets,
        "series_count": int(g[["target", "series_id"]].drop_duplicates().shape[0]),
    }


@router.get("/{company_id}/forecast-runs", response_model=s.ForecastRunCollection)
def list_forecast_runs(
    company_id: Company,
    target: s.ForecastTarget | None = None,
    product_id: str | None = None,
    site_id: str | None = None,
    supplier_id: str | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    df = _run_series()
    runs = []
    if len(df):
        sm = _supplier_material()
        idents = {
            (t, sid): _series_identity(t, sid, sm)
            for t, sid in df[["target", "series_id"]].drop_duplicates().itertuples(index=False)
        }

        def keep(t: str, sid: str) -> bool:
            i = idents[(t, sid)]
            return (
                (target is None or i["target"] == target)
                and (product_id is None or i["product_id"] == product_id)
                and (site_id is None or i["site_id"] == site_id)
                and (supplier_id is None or i["supplier_id"] == supplier_id)
            )

        mask = [keep(t, sid) for t, sid in zip(df["target"], df["series_id"])]
        matching = set(df.loc[mask, "run_id"])
        for run_id, g in df[df["run_id"].isin(matching)].groupby("run_id"):
            runs.append(_run_summary(run_id, g))
        runs.sort(key=lambda r: (r["created_at"], r["run_id"]), reverse=True)
    return page(runs, limit, cursor, target=target, product_id=product_id, site_id=site_id, supplier_id=supplier_id)


@router.get("/{company_id}/forecast-runs/{run_id}", response_model=s.ForecastRun)
def get_forecast_run(company_id: Company, run_id: str):
    df = _run_series(run_id)
    if df.empty:
        raise HTTPException(404, f"unknown forecast run: {run_id}")
    sm = _supplier_material()
    configs = []
    for t in s.ForecastTarget:
        g = df[df["target"] == t]
        if g.empty:
            continue
        configs.append(
            {
                "target": t,
                "models": sorted(set(g["model"])),
                "methods": sorted(set(g["method"])),
                "config_vars": sorted({v for vs in g["config_vars"] for v in vs}),
                "cutoffs": sorted(set(g["decision_period"])),
                "horizon_months": int(g["n"].max()),
            }
        )
    series = []
    for (t, sid), g in df.groupby(["target", "series_id"], sort=True):
        series.append(
            {
                **_series_identity(t, sid, sm),
                "decision_periods": sorted(set(g["decision_period"])),
                "methods": sorted(set(g["method"])),
            }
        )
    return clean({**_run_summary(run_id, df), "target_configs": configs, "trace_url": None, "series": series})


def _bounds(frm: date | None, to: date | None) -> tuple[str, dict]:
    sql, params = "", {}
    if frm:
        sql += " AND period >= {frm:Date}"
        params["frm"] = frm
    if to:
        sql += " AND period < {to:Date}"
        params["to"] = to
    return sql, params


@router.get("/{company_id}/forecast-runs/{run_id}/points", response_model=s.ForecastPointCollection)
def get_forecast_points(
    company_id: Company,
    run_id: str,
    target: s.ForecastTarget,
    series_id: str,
    frm: Annotated[date | None, Query(alias="from")] = None,
    to: date | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    exists = db.command(
        "SELECT count() FROM {db}.forecasts WHERE run_id = {r:String} AND target = {t:String} AND series_id = {s:String}",
        {"r": run_id, "t": target.value, "s": series_id},
    )
    if not int(exists or 0):
        raise HTTPException(404, f"no series {target.value}/{series_id} in forecast run {run_id}")
    bsql, bparams = _bounds(frm, to)
    df = _df(
        "SELECT decision_period, method, period, p10, p50, p90 FROM {db}.forecasts "
        "WHERE run_id = {r:String} AND target = {t:String} AND series_id = {s:String}"
        + bsql
        + " ORDER BY decision_period, method, period",
        {"r": run_id, "t": target.value, "s": series_id, **bparams},
    )
    pts = clean(df.to_dict("records"))
    return {
        "run_id": run_id,
        "target": target,
        "series_id": series_id,
        "unit": config.TARGET_UNITS[target.value],
        **page(pts, limit, cursor, run_id=run_id, target=target, series_id=series_id, frm=frm, to=to),
    }


# --------------------------------------------------------------------------- backtests
BASELINE_METHOD = "seasonal_naive"


def _backtest_id(run_id: str, target: str, dp: date) -> str:
    return f"{run_id}.{target}.{dp.isoformat()}"


def _parse_backtest_id(backtest_id: str) -> tuple[str, str, date]:
    try:
        run_id, target, dp = backtest_id.rsplit(".", 2)
        return run_id, s.ForecastTarget(target).value, date.fromisoformat(dp)
    except ValueError:
        raise HTTPException(404, f"unknown backtest: {backtest_id}") from None


def _backtest_rows(run_id: str | None = None, target: str | None = None, dp: date | None = None) -> pd.DataFrame:
    where, params = [], {}
    for col, typ, v in (("run_id", "String", run_id), ("target", "String", target), ("decision_period", "Date", dp)):
        if v is not None:
            where.append(f"{col} = {{{col}:{typ}}}")
            params[col] = v
    df = _df(
        "SELECT * FROM {db}.backtests" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY created_at",
        params,
    )
    if len(df):
        df["decision_period"] = pd.to_datetime(df["decision_period"]).dt.date
    return df


def _backtest_summary(run_id: str, target: str, dp: date, g: pd.DataFrame) -> dict:
    order = {m: i for i, m in enumerate(METHODS)}
    return {
        "backtest_id": _backtest_id(run_id, target, dp),
        "run_id": run_id,
        "target": s.ForecastTarget(target),
        "decision_period": dp,
        "created_at": utc_iso(g["created_at"].max()),
        "methods": sorted(set(g["method"]), key=lambda m: (order.get(m, 99), m)),
    }


@router.get("/{company_id}/backtests", response_model=s.BacktestCollection)
def list_backtests(
    company_id: Company,
    run_id: str | None = None,
    target: s.ForecastTarget | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    df = _backtest_rows(run_id, target.value if target else None)
    rows = (
        [_backtest_summary(r, t, dp, g) for (r, t, dp), g in df.groupby(["run_id", "target", "decision_period"])]
        if len(df)
        else []
    )
    rows.sort(key=lambda b: (b["created_at"], b["backtest_id"]), reverse=True)
    return page(rows, limit, cursor, run_id=run_id, target=target)


def _backtest_forecasts(
    run_id: str, target: str, dp: date, series_id: str | None = None, bsql: str = "", bparams: dict | None = None
) -> pd.DataFrame:
    df = _df(
        "SELECT series_id, method, period, p10, p50, p90 FROM {db}.forecasts WHERE kind = 'backtest' "
        "AND run_id = {r:String} AND target = {t:String} AND decision_period = {d:Date}"
        + (" AND series_id = {s:String}" if series_id else "")
        + bsql
        + " ORDER BY series_id, method, period",
        {"r": run_id, "t": target, "d": dp, "s": series_id, **(bparams or {})},
    )
    if len(df):
        df["period"] = pd.to_datetime(df["period"]).dt.date
    return df


@router.get("/{company_id}/backtests/{backtest_id}", response_model=s.BacktestDetail)
def get_backtest(company_id: Company, backtest_id: str):
    run_id, target, dp = _parse_backtest_id(backtest_id)
    g = _backtest_rows(run_id, target, dp)
    if g.empty:
        raise HTTPException(404, f"unknown backtest: {backtest_id}")
    latest = g.sort_values("created_at").groupby("method").tail(1)
    summary = _backtest_summary(run_id, target, dp, g)
    order = {m: i for i, m in enumerate(summary["methods"])}
    scores = [
        {
            "method": r.method,
            "wape": r.wape,
            "bias": r.bias,
            "coverage": r.coverage,
            "wql": r.wql,
            "mase": r.mase,
            "vars": list(r.vars),
        }
        for r in sorted(latest.itertuples(), key=lambda r: order[r.method])
    ]
    fc = _backtest_forecasts(run_id, target, dp)
    trace = next((t for t in latest["langfuse_trace_id"] if t), None)
    return clean(
        {
            **summary,
            "test_from": fc["period"].min() if len(fc) else None,
            "test_to": fc["period"].max() if len(fc) else None,
            "baseline_method": BASELINE_METHOD,
            "scores": scores,
            "series_ids": sorted(set(fc["series_id"])) if len(fc) else [],
            "trace_url": approvals.safe_trace_url(trace),
        }
    )


def _actuals(target: str, series_id: str, start: date, end: date) -> dict[date, float]:
    from ..prescribe import data

    match s.ForecastTarget(target):
        case s.ForecastTarget.DEMAND:
            df = data.sales_by_channel(start, end)
            df = df[df["channel_id"] == series_id] if len(df) else df
            return dict(zip(df["period"], df["t"])) if len(df) else {}
        case s.ForecastTarget.PRICE | s.ForecastTarget.VOLUME as t:
            df = data.flow_actuals(start, end)
            df = df[df["supplier_id"] == series_id] if len(df) else df
            col = "unit_price" if t == s.ForecastTarget.PRICE else "qty_t"
            return dict(zip(df["period"], df[col])) if len(df) else {}


@router.get("/{company_id}/backtests/{backtest_id}/points", response_model=s.EvaluationPointCollection)
def get_backtest_points(
    company_id: Company,
    backtest_id: str,
    series_id: str,
    frm: Annotated[date | None, Query(alias="from")] = None,
    to: date | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    run_id, target, dp = _parse_backtest_id(backtest_id)
    if _backtest_rows(run_id, target, dp).empty:
        raise HTTPException(404, f"unknown backtest: {backtest_id}")
    bsql, bparams = _bounds(frm, to)
    fc = _backtest_forecasts(run_id, target, dp, series_id, bsql, bparams)
    if fc.empty and _backtest_forecasts(run_id, target, dp, series_id).empty:
        raise HTTPException(404, f"no series {series_id} in backtest {backtest_id}")
    act = _actuals(target, series_id, fc["period"].min(), fc["period"].max()) if len(fc) else {}
    pts = clean(
        [
            {
                "method": r.method,
                "period": r.period,
                "p10": r.p10,
                "p50": r.p50,
                "p90": r.p90,
                "actual": act.get(r.period),
            }
            for r in fc.itertuples()
        ]
    )
    return {
        "backtest_id": backtest_id,
        "series_id": series_id,
        "unit": config.TARGET_UNITS[target],
        **page(pts, limit, cursor, backtest_id=backtest_id, series_id=series_id, frm=frm, to=to),
    }


# --------------------------------------------------------------------------- experiments
def _experiments(target: str | None = None, experiment_id: str | None = None) -> list[dict]:
    where, params = [], {}
    if target:
        where.append("target = {t:String}")
        params["t"] = target
    if experiment_id:
        where.append("run_id = {r:String}")
        params["r"] = experiment_id
    df = _df(
        "SELECT * FROM {db}.forecast_experiments"
        + (" WHERE " + " AND ".join(where) if where else "")
        + " ORDER BY ts, fold",
        params,
    )
    out = []
    for (run_id, t), g in df.groupby(["run_id", "target"], sort=False) if len(df) else []:
        out.append(
            {
                "experiment_id": run_id,
                "target": s.ForecastTarget(t),
                "created_at": utc_iso(g["ts"].min()),
                "agent": g["agent"].iloc[0],
                "vars": list(g["vars"].iloc[0]),
                "note": g["note"].iloc[0],
                "mean_wape": g["wape"].mean(),
                "folds": [
                    {
                        "fold": pd.Timestamp(r.fold).date(),
                        "wape": r.wape,
                        "bias": r.bias,
                        "coverage": r.coverage,
                        "wql": r.wql,
                        "mase": r.mase,
                    }
                    for r in g.itertuples()
                ],
                "trace_url": approvals.safe_trace_url(next((x for x in g["langfuse_trace_id"] if x), None)),
            }
        )
    out.sort(key=lambda e: (e["created_at"], e["experiment_id"]), reverse=True)
    return clean(out)


@router.get("/{company_id}/experiments", response_model=s.ExperimentCollection)
def list_experiments(
    company_id: Company, target: s.ForecastTarget | None = None, limit: Limit = DEFAULT_LIMIT, cursor: str | None = None
):
    rows = [
        {k: v for k, v in e.items() if k not in ("folds", "trace_url")}
        for e in _experiments(target.value if target else None)
    ]
    return page(rows, limit, cursor, target=target)


@router.get("/{company_id}/experiments/{experiment_id}", response_model=s.ExperimentDetail)
def get_experiment(company_id: Company, experiment_id: str):
    rows = _experiments(experiment_id=experiment_id)
    if not rows:
        raise HTTPException(404, f"unknown experiment: {experiment_id}")
    return rows[0]


# --------------------------------------------------------------------------- plans
LEVEL_ORDER = {"high": 0, "medium": 1, "low": 2}


def _plans(plan_id: str | None = None) -> list[dict]:
    df = _df(
        "SELECT * FROM {db}.plans FINAL"
        + (" WHERE plan_id = {p:String}" if plan_id else "")
        + " ORDER BY created_at DESC, plan_id DESC",
        {"p": plan_id},
    )
    keys = ("plan_id", "company_id", "site_id", "product_id", "horizon_months", "proposal_count", "expected_cost_eur")
    return clean(
        [
            {
                **{k: r[k] for k in keys},
                "created_at": utc_iso(r["created_at"]),
                "decision_period": pd.Timestamp(r["decision_period"]).date(),
                "inventory_as_of": pd.Timestamp(r["inventory_as_of"]).date(),
                "forecast_run_ids": list(r["forecast_run_ids"]),
            }
            for r in df.to_dict("records")
        ]
    )


def _plan_or_404(plan_id: str) -> dict:
    rows = _plans(plan_id)
    if not rows:
        raise HTTPException(404, f"unknown plan: {plan_id}")
    return rows[0]


@router.get("/{company_id}/plans", response_model=s.PlanCollection)
def list_plans(
    company_id: Company,
    site_id: str | None = None,
    product_id: str | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    rows = [p for p in _plans() if p["company_id"] == company_id and (site_id is None or p["site_id"] == site_id)]
    if product_id:
        req = _df(
            "SELECT DISTINCT plan_id FROM {db}.plan_requirements WHERE product_id = {p:String} OR output_product_id = {p:String}",
            {"p": product_id},
        )
        hit = set(req["plan_id"])
        rows = [p for p in rows if p["product_id"] == product_id or p["plan_id"] in hit]
    return page(rows, limit, cursor, site_id=site_id, product_id=product_id)


@router.get("/{company_id}/plans/{plan_id}", response_model=s.Plan)
def get_plan(company_id: Company, plan_id: str):
    return _plan_or_404(plan_id)


def _plan_rows(table: str, plan_id: str, filters: dict[str, str | None], order: str) -> list[dict]:
    where = ["plan_id = {plan_id:String}"] + [f"{col} = {{{col}:String}}" for col, v in filters.items() if v]
    df = _df(
        f"SELECT * FROM {{db}}.{table} WHERE {' AND '.join(where)} ORDER BY {order}", {"plan_id": plan_id, **filters}
    )
    for col in ("period",):
        if col in df:
            df[col] = [None if pd.isna(v) else pd.Timestamp(v).date() for v in df[col]]
    return clean([{k: v for k, v in r.items() if k != "plan_id"} for r in df.to_dict("records")])


@router.get("/{company_id}/plans/{plan_id}/requirements", response_model=s.PlanRequirementCollection)
def get_plan_requirements(
    company_id: Company,
    plan_id: str,
    product_id: str | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    """`product_id` selects the output product (finished good or intermediate) whose requirements are read."""
    _plan_or_404(plan_id)
    rows = _plan_rows(
        "plan_requirements", plan_id, {"output_product_id": product_id}, "output_product_id, product_id, period"
    )
    return {"plan_id": plan_id, **page(rows, limit, cursor, plan_id=plan_id, product_id=product_id)}


@router.get("/{company_id}/plans/{plan_id}/inventory-projections", response_model=s.InventoryProjectionCollection)
def get_plan_projections(
    company_id: Company,
    plan_id: str,
    product_id: str | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    _plan_or_404(plan_id)
    rows = _plan_rows("plan_inventory_projections", plan_id, {"product_id": product_id}, "product_id, period")
    return {"plan_id": plan_id, **page(rows, limit, cursor, plan_id=plan_id, product_id=product_id)}


@router.get("/{company_id}/plans/{plan_id}/risks", response_model=s.PlanRiskCollection)
def get_plan_risks(
    company_id: Company,
    plan_id: str,
    product_id: str | None = None,
    supplier_id: str | None = None,
    level: s.RiskLevel | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    _plan_or_404(plan_id)
    rows = _plan_rows(
        "plan_risks",
        plan_id,
        {"product_id": product_id, "supplier_id": supplier_id, "level": level},
        "product_id, risk_id",
    )
    for r in rows:
        r["supplier_id"] = r["supplier_id"] or None
    rows.sort(key=lambda r: (LEVEL_ORDER[r["level"]], r["product_id"], r["risk_id"]))
    return {
        "plan_id": plan_id,
        **page(rows, limit, cursor, plan_id=plan_id, product_id=product_id, supplier_id=supplier_id, level=level),
    }


# --------------------------------------------------------------------------- proposals and decisions
def _decision(r: dict) -> dict:
    qty = r.get("qty_override")
    return {
        "decision_id": r["decision_id"],
        "proposal_id": r["proposal_id"],
        "decision": s.DecisionKind(r["status"]),
        "quantity": None if qty is None or pd.isna(qty) else float(qty),
        "decided_by": r["decided_by"],
        "comment": r["comment"],
        "decided_at": utc_iso(r["decided_at"]),
    }


def _proposal(row: dict, suppliers: dict[str, refdata.Supplier] | None = None) -> dict:
    current = None
    if row["status"] != "pending":
        current = _decision({**row, "status": row["decision"]})
    return {
        **approvals.to_api(row, suppliers),
        "plan_id": row["run_id"],
        "current_decision": current,
        "purchase_order_id": row.get("po_id") or None,
    }


def _proposal_row_or_404(proposal_id: str) -> dict:
    try:
        return approvals.get_row(proposal_id)
    except approvals.ProposalNotFound:
        raise HTTPException(404, f"unknown proposal: {proposal_id}") from None


@router.get("/{company_id}/proposals", response_model=s.ProposalCollection)
def list_proposals(
    company_id: Company,
    plan_id: str,
    product_id: str | None = None,
    supplier_id: str | None = None,
    status: s.ProposalStatus | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    df = approvals.proposals_df(all_runs=True)
    rows = []
    if len(df):
        df = df[df["run_id"] == plan_id]
        if product_id:
            df = df[df["material_id"] == product_id]
        if supplier_id:
            df = df[df["supplier_id"] == supplier_id]
        if status:
            df = df[df["status"] == status]
        suppliers = refdata.suppliers_by_id()  # once, not per proposal
        rows = [_proposal(r, suppliers) for r in df.sort_values("proposal_id").to_dict("records")]
    return page(rows, limit, cursor, plan_id=plan_id, product_id=product_id, supplier_id=supplier_id, status=status)


@router.get("/{company_id}/proposals/{proposal_id}", response_model=s.ProposalResource)
def get_proposal(company_id: Company, proposal_id: str):
    return _proposal(_proposal_row_or_404(proposal_id))


def _decisions(proposal_id: str) -> list[dict]:
    with db.fresh_reads():  # a decision POSTed a moment ago, whichever replica answers
        df = _df(
            "SELECT decision_id, proposal_id, status, qty_override, decided_by, comment, decided_at "
            "FROM {db}.decisions WHERE proposal_id = {p:String} ORDER BY decided_at, decision_id",
            {"p": proposal_id},
        )
    return [_decision(r) for r in df.to_dict("records")]


@router.get("/{company_id}/proposals/{proposal_id}/decisions", response_model=s.DecisionCollection)
def list_decisions(company_id: Company, proposal_id: str, limit: Limit = DEFAULT_LIMIT, cursor: str | None = None):
    _proposal_row_or_404(proposal_id)
    return page(_decisions(proposal_id), limit, cursor, proposal_id=proposal_id)


@router.post("/{company_id}/proposals/{proposal_id}/decisions", response_model=s.Decision, status_code=201)
def create_decision(company_id: Company, proposal_id: str, body: s.DecisionCreate, response: Response):
    _proposal_row_or_404(proposal_id)
    try:
        approvals.decide(proposal_id, body.decision.value, body.decided_by, body.comment, body.quantity)
    except approvals.AlreadyExecutedError as e:
        raise HTTPException(409, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    latest = _decisions(proposal_id)[-1]  # fresh: includes the decision just written
    response.headers["Location"] = (
        f"/api/companies/{company_id}/proposals/{proposal_id}/decisions/{latest['decision_id']}"
    )
    return latest


@router.get("/{company_id}/proposals/{proposal_id}/decisions/{decision_id}", response_model=s.Decision)
def get_decision(company_id: Company, proposal_id: str, decision_id: str):
    _proposal_row_or_404(proposal_id)
    d = next((d for d in _decisions(proposal_id) if d["decision_id"] == decision_id), None)
    if d is None:
        raise HTTPException(404, f"unknown decision: {decision_id}")
    return d


# --------------------------------------------------------------------------- purchase orders
def _purchase_orders(
    proposal_id: str | None = None,
    supplier_id: str | None = None,
    product_id: str | None = None,
    purchase_order_id: str | None = None,
) -> list[dict]:
    where, params = [], {}
    for col, v in (
        ("proposal_id", proposal_id),
        ("supplier_id", supplier_id),
        ("material_id", product_id),
        ("po_id", purchase_order_id),
    ):
        if v:
            where.append(f"{col} = {{{col}:String}}")
            params[col] = v
    with db.fresh_reads():  # an order POSTed a moment ago, whichever replica answers
        df = _df(
            "SELECT * FROM {db}.purchase_orders FINAL"
            + (" WHERE " + " AND ".join(where) if where else "")
            + " ORDER BY created_at, po_id",
            params,
        )
    mats = refdata.materials_by_id()
    return clean(
        [
            {
                "purchase_order_id": r["po_id"],
                "proposal_id": r["proposal_id"],
                "supplier_id": r["supplier_id"],
                "product_id": r["material_id"],
                "quantity": float(r["qty"]),
                "unit": mats[r["material_id"]].unit if r["material_id"] in mats else "",
                "order_period": pd.Timestamp(r["order_period"]).date(),
                "status": s.PurchaseOrderStatus(r["status"]),
                "created_at": utc_iso(r["created_at"]),
            }
            for r in df.to_dict("records")
        ]
    )


@router.get("/{company_id}/purchase-orders", response_model=s.PurchaseOrderCollection)
def list_purchase_orders(
    company_id: Company,
    proposal_id: str | None = None,
    supplier_id: str | None = None,
    product_id: str | None = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: str | None = None,
):
    rows = _purchase_orders(proposal_id, supplier_id, product_id)
    return page(rows, limit, cursor, proposal_id=proposal_id, supplier_id=supplier_id, product_id=product_id)


@router.post(
    "/{company_id}/purchase-orders",
    response_model=s.PurchaseOrder,
    status_code=201,
    responses={200: {"model": s.PurchaseOrder, "description": "the proposal already has an order"}},
)
def create_purchase_order(company_id: Company, body: s.PurchaseOrderCreate):
    try:
        with db.LOCK:  # check-then-insert is atomic for the local driver; the PO id is deterministic anyway
            res = approvals.execute(body.proposal_id)
    except approvals.ProposalNotFound:
        raise HTTPException(422, f"unknown proposal: {body.proposal_id}") from None
    except approvals.NotApprovedError as e:
        raise HTTPException(409, str(e)) from e
    po = _purchase_orders(purchase_order_id=res["po_id"])[0]  # fresh: includes the order just written
    location = f"/api/companies/{company_id}/purchase-orders/{po['purchase_order_id']}"
    return JSONResponse(po, status_code=201 if res.get("created") else 200, headers={"Location": location})


@router.get("/{company_id}/purchase-orders/{purchase_order_id}", response_model=s.PurchaseOrder)
def get_purchase_order(company_id: Company, purchase_order_id: str):
    rows = _purchase_orders(purchase_order_id=purchase_order_id)
    if not rows:
        raise HTTPException(404, f"unknown purchase order: {purchase_order_id}")
    return rows[0]
