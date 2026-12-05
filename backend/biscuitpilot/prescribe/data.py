"""
Read helpers shared by procurement, approvals and the API (all reads go through db.py).

Dates: chDB returns Date columns as datetime64; everything here is converted to `datetime.date`.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from .. import config, db

FC_COLS = ["series_id", "week", "p10", "p50", "p90"]


def _to_date(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s).dt.date


def latest_forecasts(target: str, decision_week: date, kind: str = "live") -> pd.DataFrame:
    """Latest run (by created_at) of each series of `target` for `decision_week`.

    Returns columns series_id, week (date), p10, p50, p90, run_id, model, method.
    """
    df = db.query_df(
        """
        SELECT series_id, week, p10, p50, p90, run_id, model, method
        FROM {db}.forecasts
        WHERE kind = {kind:String} AND target = {target:String} AND decision_week = {dw:Date}
          AND (series_id, run_id) IN (
              SELECT series_id, argMax(run_id, created_at) FROM {db}.forecasts
              WHERE kind = {kind:String} AND target = {target:String} AND decision_week = {dw:Date}
              GROUP BY series_id)
        ORDER BY series_id, week
        """,
        {"kind": kind, "target": target, "dw": decision_week},
    )
    if df.empty:
        return pd.DataFrame(columns=FC_COLS + ["run_id", "model", "method"])
    df["week"] = _to_date(df["week"])
    return df


def backtest_forecasts(target: str, decision_week: date) -> pd.DataFrame:
    """kind='backtest' forecasts, latest run per (method, series)."""
    df = db.query_df(
        """
        SELECT method, series_id, week, p10, p50, p90
        FROM {db}.forecasts
        WHERE kind = 'backtest' AND target = {target:String} AND decision_week = {dw:Date}
          AND (method, series_id, run_id) IN (
              SELECT method, series_id, argMax(run_id, created_at) FROM {db}.forecasts
              WHERE kind = 'backtest' AND target = {target:String} AND decision_week = {dw:Date}
              GROUP BY method, series_id)
        """,
        {"target": target, "dw": decision_week},
    )
    if df.empty:
        return pd.DataFrame(columns=["method"] + FC_COLS)
    df["week"] = _to_date(df["week"])
    return df


def current_stock(as_of: date = config.HISTORY_END, site_id: str = config.MAIN_SITE) -> dict[str, float]:
    """Latest stock per material at or before `as_of`."""
    df = db.query_df(
        """
        SELECT material_id, argMax(qty, week) AS qty FROM {db}.material_stock
        WHERE site_id = {site:String} AND week <= {asof:Date}
        GROUP BY material_id
        """,
        {"site": site_id, "asof": as_of},
    )
    return {r.material_id: float(r.qty) for r in df.itertuples()}


def open_orders() -> pd.DataFrame:
    df = db.query_df("SELECT order_id, supplier_id, material_id, qty, expected_week FROM {db}.open_orders FINAL")
    if df.empty:
        return pd.DataFrame(columns=["order_id", "supplier_id", "material_id", "qty", "expected_week"])
    df["expected_week"] = _to_date(df["expected_week"])
    return df


def committed_orders() -> pd.DataFrame:
    """Purchase orders written to the outbox by approvals.execute(): treated as incoming supply
    (expected at the proposal's delivery week) when re-planning."""
    df = db.query_df(
        """
        SELECT po.po_id AS po_id, po.proposal_id AS proposal_id, po.supplier_id AS supplier_id,
               po.material_id AS material_id, po.qty AS qty, p.delivery_week AS expected_week
        FROM {db}.purchase_orders AS po FINAL
        INNER JOIN (SELECT proposal_id, delivery_week FROM {db}.procurement_proposals FINAL) AS p
            ON po.proposal_id = p.proposal_id
        """
    )
    if df.empty:
        return pd.DataFrame(columns=["po_id", "proposal_id", "supplier_id", "material_id", "qty", "expected_week"])
    df["expected_week"] = _to_date(df["expected_week"])
    return df


def supplier_capacity(as_of: date = config.HISTORY_END, n_weeks: int = 8) -> dict[str, float]:
    """Recent weekly capacity per supplier (median of `available_qty` over the last n weeks)."""
    df = db.query_df(
        """
        SELECT supplier_id, median(available_qty) AS cap FROM {db}.supplier_weekly
        WHERE week <= {asof:Date} AND week > {asof:Date} - toIntervalWeek({n:UInt32})
          AND available_qty > 0
        GROUP BY supplier_id
        """,
        {"asof": as_of, "n": n_weeks},
    )
    return {r.supplier_id: float(r.cap) for r in df.itertuples()}


def last_prices(as_of: date = config.HISTORY_END) -> dict[str, float]:
    df = db.query_df(
        "SELECT supplier_id, argMax(price, week) AS price FROM {db}.material_prices "
        "WHERE week <= {asof:Date} GROUP BY supplier_id",
        {"asof": as_of},
    )
    return {r.supplier_id: float(r.price) for r in df.itertuples()}


def weekly_sales_total(start: date, end: date) -> dict[date, float]:
    df = db.query_df(
        "SELECT week, sum(units_kg) AS kg FROM {db}.weekly_sales "
        "WHERE week >= {s:Date} AND week <= {e:Date} GROUP BY week",
        {"s": start, "e": end},
    )
    if df.empty:
        return {}
    return dict(zip(_to_date(df["week"]), df["kg"].astype(float)))


def weekly_sales_by_channel(start: date, end: date) -> pd.DataFrame:
    df = db.query_df(
        "SELECT channel_id, week, sum(units_kg) AS kg FROM {db}.weekly_sales "
        "WHERE week >= {s:Date} AND week <= {e:Date} GROUP BY channel_id, week",
        {"s": start, "e": end},
    )
    if not df.empty:
        df["week"] = _to_date(df["week"])
    return df
