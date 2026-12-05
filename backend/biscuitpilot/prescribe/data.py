"""
Read helpers shared by procurement, approvals and the API (all reads go through db.py).

Dates: chDB returns Date columns as datetime64; everything here is converted to `datetime.date`.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from .. import config, db

FC_COLS = ["series_id", "period", "p10", "p50", "p90"]


def _to_date(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s).dt.date


def latest_forecasts(target: str, decision: date, kind: str = "live") -> pd.DataFrame:
    """Latest run (by created_at) of each series of `target` for `decision`.

    Returns columns series_id, period (date), p10, p50, p90, run_id, model, method.
    """
    df = db.query_df(
        """
        SELECT series_id, period, p10, p50, p90, run_id, model, method
        FROM {db}.forecasts
        WHERE kind = {kind:String} AND target = {target:String} AND decision_period = {dp:Date}
          AND (series_id, run_id) IN (
              SELECT series_id, argMax(run_id, created_at) FROM {db}.forecasts
              WHERE kind = {kind:String} AND target = {target:String} AND decision_period = {dp:Date}
              GROUP BY series_id)
        ORDER BY series_id, period
        """,
        {"kind": kind, "target": target, "dp": decision},
    )
    if df.empty:
        return pd.DataFrame(columns=FC_COLS + ["run_id", "model", "method"])
    df["period"] = _to_date(df["period"])
    return df


def backtest_forecasts(target: str, decision: date) -> pd.DataFrame:
    """kind='backtest' forecasts, latest run per (method, series)."""
    df = db.query_df(
        """
        SELECT method, series_id, period, p10, p50, p90
        FROM {db}.forecasts
        WHERE kind = 'backtest' AND target = {target:String} AND decision_period = {dp:Date}
          AND (method, series_id, run_id) IN (
              SELECT method, series_id, argMax(run_id, created_at) FROM {db}.forecasts
              WHERE kind = 'backtest' AND target = {target:String} AND decision_period = {dp:Date}
              GROUP BY method, series_id)
        """,
        {"target": target, "dp": decision},
    )
    if df.empty:
        return pd.DataFrame(columns=["method"] + FC_COLS)
    df["period"] = _to_date(df["period"])
    return df


def current_stock(as_of: date = config.HISTORY_END, site_id: str = config.MAIN_SITE) -> dict[str, float]:
    """Latest stock per material at or before `as_of`."""
    df = db.query_df(
        """
        SELECT material_id, argMax(qty, period) AS qty FROM {db}.material_stock
        WHERE site_id = {site:String} AND period <= {asof:Date}
        GROUP BY material_id
        """,
        {"site": site_id, "asof": as_of},
    )
    return {r.material_id: float(r.qty) for r in df.itertuples()}


def open_orders() -> pd.DataFrame:
    df = db.query_df("SELECT order_id, supplier_id, material_id, qty, expected_period FROM {db}.open_orders FINAL")
    if df.empty:
        return pd.DataFrame(columns=["order_id", "supplier_id", "material_id", "qty", "expected_period"])
    df["expected_period"] = _to_date(df["expected_period"])
    return df


def committed_orders() -> pd.DataFrame:
    """Purchase orders written to the outbox by approvals.execute(): treated as incoming supply
    (expected at the proposal's delivery period) when re-planning."""
    df = db.query_df(
        """
        SELECT po.po_id AS po_id, po.proposal_id AS proposal_id, po.supplier_id AS supplier_id,
               po.material_id AS material_id, po.qty AS qty, p.delivery_period AS expected_period
        FROM {db}.purchase_orders AS po FINAL
        INNER JOIN (SELECT proposal_id, delivery_period FROM {db}.procurement_proposals FINAL) AS p
            ON po.proposal_id = p.proposal_id
        """
    )
    if df.empty:
        return pd.DataFrame(columns=["po_id", "proposal_id", "supplier_id", "material_id", "qty", "expected_period"])
    df["expected_period"] = _to_date(df["expected_period"])
    return df


def flow_stats(as_of: date = config.HISTORY_END) -> pd.DataFrame:
    """Per supplier, from the real import flows up to `as_of`: `baseline_t` = median monthly tonnes over
    the history window (the 'normal' level availability is measured against), `recent_t` = median over
    the last 6 published months (window from config.REFERENCE_WINDOW_START), `last_price` = latest unit value (EUR/kg)."""
    df = db.query_df(
        "SELECT supplier_id, period, qty_t, unit_price FROM {db}.supply_flows "
        "WHERE period >= {start:Date} AND period <= {asof:Date} ORDER BY supplier_id, period",
        {"start": config.REFERENCE_WINDOW_START, "asof": as_of},
    )
    if df.empty:
        return pd.DataFrame(columns=["baseline_t", "recent_t", "last_price"])
    rows = {}
    for sid, g in df.groupby("supplier_id"):
        priced = g["unit_price"][g["unit_price"].notna() & (g["unit_price"] > 0)]
        rows[sid] = {
            "baseline_t": float(g["qty_t"].median()),
            "recent_t": float(g["qty_t"].tail(6).median()),
            "last_price": float(priced.iloc[-1]) if len(priced) else float("nan"),
        }
    return pd.DataFrame.from_dict(rows, orient="index")


def flow_actuals(start: date, end: date) -> pd.DataFrame:
    """Observed volume (t) and unit price per supplier and period, start <= period <= end."""
    df = db.query_df(
        "SELECT supplier_id, period, qty_t, unit_price FROM {db}.supply_flows "
        "WHERE period >= {s:Date} AND period <= {e:Date}",
        {"s": start, "e": end},
    )
    if not df.empty:
        df["period"] = _to_date(df["period"])
    return df


def sales_total(start: date, end: date) -> dict[date, float]:
    """Tonnes of finished product per period, start <= period <= end."""
    df = db.query_df(
        "SELECT period, sum(qty_t) AS t FROM {db}.sales "
        "WHERE period >= {s:Date} AND period <= {e:Date} GROUP BY period",
        {"s": start, "e": end},
    )
    if df.empty:
        return {}
    return dict(zip(_to_date(df["period"]), df["t"].astype(float)))


def sales_by_channel(start: date, end: date) -> pd.DataFrame:
    df = db.query_df(
        "SELECT channel_id, period, sum(qty_t) AS t FROM {db}.sales "
        "WHERE period >= {s:Date} AND period <= {e:Date} GROUP BY channel_id, period",
        {"s": start, "e": end},
    )
    if not df.empty:
        df["period"] = _to_date(df["period"])
    return df
