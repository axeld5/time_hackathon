"""
Read models of the HTTP API (pure functions returning JSON-ready dicts; shapes = api/schemas.py).

Risk rules (documented, deliberately simple)
--------------------------------------------
Supplier (= origin country of a material's imports; forecast averages over the next 3 months, price trend
over the horizon). availability = forecast import tonnes / the origin's normal monthly tonnes, capped at 1:
  high   : availability_p50 < 0.70
  medium : price_trend_pct > +15 %  or  availability_p50 < 0.85
  low    : otherwise
Material (cover = (stock + on_order) / mean monthly P50 need over the next 3 months):
  high   : projected stock (incl. open orders + current proposals, see below) goes negative within
           the proposal window = shortfall even if every proposal is approved;
           or no supplier with availability_p50 >= 0.70
  medium : cover < lead time of the fastest supplier = must order now;
           or a supplier of the material is high risk;
           or the cheapest reliable supplier's price trend > +15 %
  low    : otherwise
`cover_months` returned by /api/materials is stock / mean monthly need (stock on hand only).
`materials_at_risk` in the overview counts materials whose risk is high or medium.
Delivery delays have no public data: they are not forecast (`delay_days` = [], `delay_days_p50` = null).

Projections (/api/materials/{id} `monthly`): projected_stock = stock + incoming - need_P50, cumulated,
NOT floored (negative = shortfall); incoming = open orders + executed POs + current proposals that
are not rejected (modified ones at their qty_override), at their delivery period.
need_horizon_p90 = sum of monthly P90 needs (conservative upper bound).
"""

from __future__ import annotations

import contextvars
import math
import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from typing import Any

import numpy as np
import pandas as pd

from .. import config, db, refdata
from ..prescribe import approvals, bom, data, procurement
from ..prescribe import events as events_mod
from ..prescribe.needs import aggregate_demand, material_needs

PRICE_TREND_RISK = 15.0
FILL_HIGH, FILL_MEDIUM = 0.70, 0.85
NEAR = 3  # periods averaged for "current" supplier stats and cover
LEVELS = {"low": 0, "medium": 1, "high": 2}
METHODS = ["seasonal_naive", "timestral_history_only", "timestral_vibe", "timestral_enriched"]


def clean(o):
    """numpy / NaN / dates -> plain JSON values."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return [clean(v) for v in o.tolist()]
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if math.isnan(f) or math.isinf(f) else round(f, 4)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (date, pd.Timestamp)):
        return o.isoformat()[:10]
    if o is pd.NA or o is pd.NaT:
        return None
    return o


def utc_iso(ts) -> str:
    """ISO timestamp with an explicit UTC offset, whatever the driver returned: chDB gives tz-aware
    values, clickhouse-connect (ClickHouse Cloud) naive UTC ones (see db.py)."""
    t = pd.Timestamp(ts)
    return (t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")).isoformat()


def _site() -> dict:
    s = config.SITES[0]
    return {"site_id": s.site_id, "name": s.name, "city": s.city, "country": s.country, "lat": s.lat, "lon": s.lon}


def _fc_points(df: pd.DataFrame, actual: dict | None = None, scale: float | None = None) -> list[dict]:
    actual = actual or {}
    k = scale or 1.0
    return [
        {
            "period": r.period,
            "p10": r.p10 * k,
            "p50": r.p50 * k,
            "p90": r.p90 * k,
            "actual": None if actual.get(r.period) is None else actual.get(r.period) * k,
        }
        for r in df.sort_values("period").itertuples()
    ]


def _trend(a) -> float:
    a = np.asarray(a, float)
    if len(a) < 2 or not np.isfinite(a).all():
        return 0.0
    k = 2 if len(a) >= 4 else 1
    base = np.mean(a[:k])
    return float((np.mean(a[-k:]) / base - 1) * 100) if base else 0.0


def fmt(x: float, nd: int = 1) -> str:
    return f"{x:,.{nd}f}"


def worst(*levels: str) -> str:
    return max(levels, key=lambda lv: LEVELS[lv]) if levels else "low"


# --------------------------------------------------------------------------- snapshot
def parallel(tasks: dict[str, Callable[[], Any]]) -> dict[str, Any]:
    """Run independent reads at once and return their results by name. On ClickHouse Cloud each is
    its own HTTP request; on chDB they queue on db.LOCK (same result, no speed-up)."""
    with ThreadPoolExecutor(max_workers=len(tasks), thread_name_prefix="snapshot") as pool:
        # each task runs in a copy of the caller's context (db.fresh_reads() carries over)
        futures = {k: pool.submit(contextvars.copy_context().run, fn) for k, fn in tasks.items()}
        return {k: f.result() for k, f in futures.items()}


class Snapshot:
    """Everything the dashboard read endpoints need, loaded at once (two parallel rounds of queries).

    Read-only once built, so concurrent requests can share it (see SnapshotCache)."""

    def __init__(self, decision: date | None = None):
        self.decision = d = decision or config.LIVE_DECISION
        raw = parallel(
            {
                "demand": lambda: data.latest_forecasts("demand", d),
                "price": lambda: data.latest_forecasts("price", d),
                "volume": lambda: data.latest_forecasts("volume", d),
                "flow_stats": data.flow_stats,
                "suppliers": refdata.suppliers,
                "signals": events_mod.load_signals,
                "bom": bom.load_edges,
                "stock": data.current_stock,
                "open_orders": data.open_orders,
                "committed": data.committed_orders,
                "proposals": lambda: approvals.proposals_df("all"),
            }
        )
        self.demand: pd.DataFrame = raw["demand"]
        self.periods: list[date] = (
            sorted(p for p in self.demand["period"].unique() if p >= d)[: config.HORIZON]
            if len(self.demand)
            else config.periods(d, config.HORIZON)
        )
        self._raw = {"demand": self.demand, "price": raw["price"], "volume": raw["volume"]}
        self.needs = material_needs(self.demand, raw["bom"])
        supplier_list: list[refdata.Supplier] = raw["suppliers"]
        self.flow_stats: pd.DataFrame = raw["flow_stats"]
        self.suppliers = procurement.load_supplier_inputs(
            d, self.periods, price=raw["price"], vol=raw["volume"], stats=self.flow_stats, suppliers=supplier_list
        )
        # same event-overlay scenario as `bp propose` (prescribe/events.py): risks use the adjusted inputs
        self.events = events_mod.evaluate(raw["signals"], d, self.periods, supplier_list)
        self.events_by_supplier = events_mod.apply_overlay(self.suppliers, self.events, self.periods)
        self.supplier_meta = {s.supplier_id: s for s in supplier_list}
        self.materials_by_id = refdata.materials_by_id()
        self.stock: dict[str, float] = raw["stock"]
        self.open_orders: pd.DataFrame = raw["open_orders"]
        self.committed: pd.DataFrame = raw["committed"]
        self.proposals: pd.DataFrame = raw["proposals"]
        # observed values over the horizon (and a year earlier), for the actual / last-year lines
        self._flows, self.sales, self.sales_last_year = pd.DataFrame(), {}, {}
        self.sales_by_channel = pd.DataFrame()
        if self.periods:
            first, last, year = self.periods[0], self.periods[-1], config.PERIODS_PER_YEAR
            act = parallel(
                {
                    "flows": lambda: data.flow_actuals(first, last),
                    "sales": lambda: data.sales_total(first, last),
                    "sales_last_year": lambda: data.sales_total(
                        config.add_periods(first, -year), config.add_periods(last, -year)
                    ),
                    "sales_by_channel": lambda: data.sales_by_channel(first, last),
                }
            )
            self._flows, self.sales = act["flows"], act["sales"]
            self.sales_last_year, self.sales_by_channel = act["sales_last_year"], act["sales_by_channel"]

    def forecasts(self, target: str) -> pd.DataFrame:
        return self._raw[target]

    def flows(self) -> pd.DataFrame:
        return self._flows

    def points(self, target: str, series_id: str, scale: float | None = None) -> list[dict]:
        """Forecast points of one supplier series straight from `forecasts` (+ actuals if published)."""
        df = self.forecasts(target)
        sub = df[df["series_id"] == series_id] if len(df) else df
        fl = self.flows()
        col = "unit_price" if target == "price" else "qty_t"
        act = {}
        if len(fl):
            f = fl[fl["supplier_id"] == series_id]
            act = {p: float(v) for p, v in zip(f["period"], f[col]) if np.isfinite(v)}
        return _fc_points(sub, act, scale) if len(sub) else []

    # ---- suppliers
    def supplier_stats(self, si: procurement.SupplierInput) -> dict:
        n = min(NEAR, len(si.fill_p50))
        fill = float(np.mean(si.fill_p50[:n])) if n else 1.0
        trend = _trend(si.price_p50)
        msgs, level = [], "low"
        if fill < FILL_HIGH:
            level = "high"
            msgs.append(f"forecast availability {fill * 100:.0f} % of normal (< {FILL_HIGH * 100:.0f} %)")
        elif fill < FILL_MEDIUM:
            level = worst(level, "medium")
            msgs.append(f"forecast availability {fill * 100:.0f} % of normal")
        if trend > PRICE_TREND_RISK:
            level = worst(level, "medium")
            msgs.append(f"price forecast {trend:+.0f} % over the horizon")
        return {"fill": fill, "trend": trend, "risk": level, "messages": msgs}

    def supplier_rows(self) -> list[dict]:
        out = []
        for _, sis in self.suppliers.items():
            for si in sis:
                s = self.supplier_meta[si.supplier_id]
                st = self.supplier_stats(si)
                out.append(
                    {
                        "supplier_id": s.supplier_id,
                        "name": s.name,
                        "material_id": s.material_id,
                        "country": s.country,
                        "city": s.city,
                        "lat": s.lat,
                        "lon": s.lon,
                        "nominal_lead_days": s.nominal_lead_days,
                        "price_trend_pct": round(st["trend"], 1),
                        "delay_days_p50": None,
                        "fill_rate_p50": round(st["fill"], 3),
                        "risk": st["risk"],
                    }
                )
        return out

    # ---- materials
    def need(self, material_id: str) -> pd.DataFrame:
        n = self.needs[self.needs["material_id"] == material_id].set_index("period").reindex(self.periods)
        return n[["need_p50", "need_p90"]].fillna(0.0)

    def on_order(self, material_id: str) -> float:
        q = 0.0
        for df in (self.open_orders, self.committed):
            if len(df):
                q += float(df.loc[df["material_id"] == material_id, "qty"].sum())
        return q

    def projection(self, material_id: str) -> list[dict]:
        """Monthly projected stock including open orders, executed POs and current proposals."""
        n, periods = self.need(material_id), self.periods
        incoming = pd.Series(0.0, index=periods)

        def add(period, qty):
            p = max(period, periods[0]) if periods else None
            if p in incoming.index:
                incoming[p] += float(qty)

        for df in (self.open_orders, self.committed):
            for r in df[df["material_id"] == material_id].itertuples() if len(df) else []:
                add(r.expected_period, r.qty)
        props = self.proposals
        mp = props[props["material_id"] == material_id] if len(props) else props
        for r in mp.itertuples() if len(mp) else []:
            if r.status == "rejected" or r.po_id:  # executed ones are already in `committed`
                continue
            add(r.delivery_period, r.qty_override if r.status == "modified" else r.qty)
        stock, out = float(self.stock.get(material_id, 0.0)), []
        for p in periods:
            stock += incoming[p] - float(n.loc[p, "need_p50"])
            out.append(
                {
                    "period": p,
                    "need_p50": float(n.loc[p, "need_p50"]),
                    "need_p90": float(n.loc[p, "need_p90"]),
                    "projected_stock": stock,
                    "incoming": float(incoming[p]),
                }
            )
        return out

    def material_status(self, m: refdata.Material) -> dict:
        n = self.need(m.material_id)
        stock = float(self.stock.get(m.material_id, 0.0))
        on_order = self.on_order(m.material_id)
        avg = float(n["need_p50"].head(NEAR).mean()) if len(n) else 0.0
        cover = stock / avg if avg > 0 else None
        cover_all = (stock + on_order) / avg if avg > 0 else math.inf
        sis = self.suppliers.get(m.material_id, [])
        stats = {si.supplier_id: self.supplier_stats(si) for si in sis}
        level, msgs = "low", []
        fastest = min((si.lead(0) for si in sis), default=0)
        # only within the proposal window: later periods are covered by future (re-planned) proposals
        window = self.projection(m.material_id)[: procurement.PROPOSAL_WINDOW_PERIODS]
        short = [p for p in window if p["projected_stock"] < 0]
        if short:
            level = "high"
            msgs.append(
                f"shortage expected from {short[0]['period']:%B %Y} despite the proposed orders "
                f"(up to {fmt(-min(p['projected_stock'] for p in short), 0)} {m.unit} missing)"
            )
        elif cover_all < fastest:
            level = "medium"
            msgs.append(
                f"cover {fmt(cover_all)} months (stock + orders) < lead time of the fastest supplier "
                f"({fastest} months): order now"
            )
        reliable = [si for si in sis if stats[si.supplier_id]["fill"] >= FILL_HIGH]
        if sis and not reliable:
            level = "high"
            msgs.append("no supplier with a forecast availability >= 70 %")
        for si in sis:
            st = stats[si.supplier_id]
            if st["risk"] == "high":
                level = worst(level, "medium")
                msgs.append(f"{self.supplier_meta[si.supplier_id].name}: " + ", ".join(st["messages"]))
        if reliable:
            cheapest = min(reliable, key=lambda si: float(si.price_p50[0]))
            tr = stats[cheapest.supplier_id]["trend"]
            if tr > PRICE_TREND_RISK:
                level = worst(level, "medium")
                msgs.append(f"price forecast {tr:+.0f} % at {self.supplier_meta[cheapest.supplier_id].name}")
        for a in self.material_events(m.material_id):
            if a["status"] == "applied":
                level = worst(level, "medium")
                eff = "availability" if a["effect"] == "supply" else "price"
                msgs.append(
                    f"event {a['name']} (announced {a['announced_on']}, {a['source_url']}): "
                    f"{eff} x{a['factor']:.2f} applied as a scenario"
                )
        props = self.proposals
        pending = (
            int(((props["material_id"] == m.material_id) & (props["status"] == "pending")).sum()) if len(props) else 0
        )
        return {
            "material_id": m.material_id,
            "name": m.name,
            "unit": m.unit,
            "need_horizon_p50": round(float(n["need_p50"].sum()), 1),
            "need_horizon_p90": round(float(n["need_p90"].sum()), 1),
            "stock": round(stock, 1),
            "on_order": round(on_order, 1),
            "cover_months": round(cover, 1) if cover is not None else None,
            "risk": level,
            "pending_proposals": pending,
            "_messages": msgs,
        }

    @cached_property
    def material_rows(self) -> list[dict]:
        """material_status of every material, computed once per snapshot (do not mutate)."""
        return [self.material_status(m) for m in refdata.materials()]

    def materials(self) -> list[dict]:
        return self.material_rows

    def material_events(self, material_id: str) -> list[dict]:
        return events_mod.events_for_material(material_id, self.events, list(self.supplier_meta.values()))


def public(material_row: dict) -> dict:
    return {k: v for k, v in material_row.items() if not k.startswith("_")}


# --------------------------------------------------------------------------- snapshot cache
# Tables a Snapshot reads: any insert, merge or replace in them changes the data version.
SNAPSHOT_TABLES = (
    "forecasts",
    "procurement_proposals",
    "decisions",
    "purchase_orders",
    "external_signals",
    "suppliers",
    "supply_flows",
    "material_stock",
    "open_orders",
    "sales",
    "bom",
)


def data_version() -> tuple:
    """Cheap fingerprint of the snapshot's tables (metadata only): number, rows and last modification of
    their active parts. It changes on every write, whichever process or API replica made it."""
    tables = ", ".join(f"'{t}'" for t in SNAPSHOT_TABLES)
    df = db.query_df(
        "SELECT count() AS parts, sum(rows) AS rows, max(modification_time) AS modified FROM system.parts "
        f"WHERE database = {{d:String}} AND active AND table IN ({tables})",
        {"d": config.DATABASE},
    )
    return tuple(str(v) for v in df.iloc[0]) if len(df) else ()


@dataclass
class _Cached:
    snapshot: Snapshot
    version: tuple
    generation: int
    built_at: float
    checked_at: float


class SnapshotCache:
    """One shared Snapshot per (database, decision), so a page load's burst of requests reads the
    database once.

    - Within `fresh_s` of the last check, the cached snapshot is served as is.
    - After that, one metadata query (`data_version`) decides: same version -> keep it; otherwise rebuild.
    - `invalidate()` (every write route and job of this process) forces the next read to rebuild.
    - `max_age_s` bounds the age of a snapshot whatever the version says.
    Building holds the lock: concurrent requests wait for the one build instead of each running it.
    `fresh_s` = 0 disables the cache (default on local chDB, where reads are in-process and fast).
    Rebuilds read with db.fresh_reads(), so a write acknowledged just before is always included.
    """

    def __init__(self, fresh_s: float, max_age_s: float = 300.0):
        self.fresh_s, self.max_age_s = fresh_s, max_age_s
        self._entries: dict[tuple[str, date], _Cached] = {}
        self._lock = threading.Lock()
        self._generation = 0

    def invalidate(self) -> None:
        """Never blocks (it may run while a snapshot is being built): bumps a generation counter."""
        self._generation += 1

    def get(self, decision: date | None = None) -> Snapshot:
        if self.fresh_s <= 0:
            return Snapshot(decision)
        key = (config.DATABASE, decision or config.LIVE_DECISION)
        with self._lock:
            now, generation = time.monotonic(), self._generation
            hit = self._entries.get(key)
            if hit and hit.generation == generation:
                if now - hit.checked_at < self.fresh_s:
                    return hit.snapshot
                if now - hit.built_at < self.max_age_s and data_version() == hit.version:
                    hit.checked_at = now
                    return hit.snapshot
            with db.fresh_reads():
                version = data_version()
                snap = Snapshot(decision)
            self._entries[key] = _Cached(snap, version, generation, built_at=now, checked_at=now)
            return snap


def _default_fresh_s() -> float:
    match db.STORAGE:
        case db.Storage.CLOUD:
            return float(os.environ.get("BP_SNAPSHOT_FRESH_S", 5))
        case db.Storage.LOCAL:
            return float(os.environ.get("BP_SNAPSHOT_FRESH_S", 0))


SNAPSHOTS = SnapshotCache(_default_fresh_s())


# --------------------------------------------------------------------------- endpoints
def overview(snap: Snapshot) -> dict:
    total = aggregate_demand(snap.demand)
    year = config.PERIODS_PER_YEAR
    ly, act = snap.sales_last_year, snap.sales
    series, ly_sum, p50_sum = [], 0.0, 0.0
    for r in total.itertuples():
        last = ly.get(config.add_periods(r.period, -year))
        series.append(
            {
                "period": r.period,
                "p10": r.p10,
                "p50": r.p50,
                "p90": r.p90,
                "actual": act.get(r.period),
                "last_year": last,
            }
        )
        p50_sum += r.p50
        ly_sum += last or 0.0
    mats = snap.materials()
    props = snap.proposals
    budget = 0.0
    if len(props):
        live = props[props["status"] != "rejected"]
        qty = np.where(live["status"] == "modified", live["qty_override"].astype(float), live["qty"].astype(float))
        budget = float((qty * live["expected_unit_price"].astype(float)).sum())
    risks = sorted(
        (
            {
                "material_id": m["material_id"],
                "level": m["risk"],
                "message": f"{m['name']}: " + "; ".join(m["_messages"]),
            }
            for m in mats
            if m["risk"] != "low"
        ),
        key=lambda r: -LEVELS[r["level"]],
    )
    return {
        "as_of": config.HISTORY_END,
        "decision_period": snap.decision,
        "horizon_months": config.HORIZON,
        "site": _site(),
        "product": {"product_id": config.PRODUCT_ID, "name": config.PRODUCT_NAME},
        "kpis": {
            "demand_next_horizon_t": round(p50_sum, 1),
            "demand_vs_last_year_pct": round((p50_sum / ly_sum - 1) * 100, 1) if ly_sum else None,
            "purchase_budget_eur": round(budget, 0),
            "proposals_pending": int((props["status"] == "pending").sum()) if len(props) else 0,
            "materials_at_risk": sum(m["risk"] != "low" for m in mats),
        },
        "risks": risks,
        "demand_total": series,
        "disclaimer": config.DISCLAIMER,
    }


def demand(snap: Snapshot) -> dict:
    act = snap.sales_by_channel
    out = []
    for ch, name in config.CHANNELS.items():
        a = {} if act.empty else dict(act.loc[act["channel_id"] == ch, ["period", "t"]].itertuples(index=False))
        sub = snap.demand[snap.demand["series_id"] == ch]
        out.append({"channel_id": ch, "name": name, "series": _fc_points(sub, a)})
    return {"channels": out}


def materials(snap: Snapshot) -> list[dict]:
    return [public(m) for m in snap.materials()]


def _availability_points(snap: Snapshot, supplier_id: str) -> list[dict]:
    """Volume forecast / the origin's normal level, capped at 1 (the API's `fill_rate`)."""
    st = snap.flow_stats
    base = float(st.loc[supplier_id, "baseline_t"]) if supplier_id in st.index else 0.0
    if base <= 0:
        return []
    pts = snap.points("volume", supplier_id, scale=1.0 / base)
    for p in pts:
        for k in ("p10", "p50", "p90", "actual"):
            if p[k] is not None:
                p[k] = min(1.0, max(0.0, p[k]))
    return pts


def material_detail(snap: Snapshot, material_id: str) -> dict | None:
    m = snap.materials_by_id.get(material_id)
    if not m:
        return None
    status = snap.material_status(m)
    monthly = snap.projection(material_id)
    props = snap.proposals
    mp = props[props["material_id"] == material_id] if len(props) else props
    sups = []
    for si in snap.suppliers.get(material_id, []):
        s = snap.supplier_meta[si.supplier_id]
        sups.append(
            {
                "supplier_id": s.supplier_id,
                "name": s.name,
                "country": s.country,
                "nominal_lead_days": s.nominal_lead_days,
                "price": snap.points("price", s.supplier_id),
                "delay_days": [],
                "fill_rate": _availability_points(snap, s.supplier_id),
                "import_volume_t": snap.points("volume", s.supplier_id),
            }
        )
    proposals = [approvals.to_api(r, snap.supplier_meta) for r in mp.to_dict("records")] if len(mp) else []
    return {
        "material": public(status),
        "monthly": monthly,
        "suppliers": sups,
        "proposals": proposals,
        "events": snap.material_events(material_id),
    }


def suppliers(snap: Snapshot) -> dict:
    return {"site": _site(), "suppliers": snap.supplier_rows()}


def proposals(snap: Snapshot, status: str = "all") -> list[dict]:
    """Proposals of the latest run (the snapshot's), optionally one status only."""
    df = snap.proposals
    if len(df) and status != "all":
        df = df[df["status"] == status]
    return [approvals.to_api(r, snap.supplier_meta) for r in df.to_dict("records")] if len(df) else []


def live_signals(snap: Snapshot) -> list[dict]:
    """Applied external events across materials, most recently announced first (GET /api/live-signals)."""
    out = [
        {**e, "material_id": m.material_id, "material_name": m.name}
        for m in refdata.materials()
        for e in snap.material_events(m.material_id)
        if e["status"] == "applied"
    ]
    return sorted(out, key=lambda e: str(e["announced_on"]), reverse=True)


# --------------------------------------------------------------------------- backtest / experiments
def _num(x) -> float | None:
    """JSON-safe float: NaN/inf/None -> None."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if np.isfinite(x) else None


def _backtest_series(target: str, fc: pd.DataFrame) -> list[dict]:
    """One row per period: actual + P50 of every method. demand: total (quantile-aggregated);
    volume: sum over the suppliers (tonnes); price: mean over the suppliers (EUR/kg)."""
    periods = sorted(fc["period"].unique())
    ids = set(fc["series_id"])
    if target == "demand":
        act = data.sales_total(periods[0], periods[-1])
    else:
        fl = data.flow_actuals(periods[0], periods[-1])
        fl = fl[fl["supplier_id"].isin(ids)] if len(fl) else fl
        col, how = ("qty_t", "sum") if target == "volume" else ("unit_price", "mean")
        act = fl.groupby("period")[col].agg(how).to_dict() if len(fl) else {}
    agg = {}
    for meth, g in fc.groupby("method"):
        if target == "demand":
            agg[meth] = aggregate_demand(g).set_index("period")
        elif target == "volume":
            agg[meth] = g.groupby("period")[["p10", "p50", "p90"]].sum()
        else:
            agg[meth] = g.groupby("period")[["p10", "p50", "p90"]].mean()
    band = next((agg[m] for m in reversed(METHODS) if m in agg and m != "seasonal_naive"), None)
    series = []
    for p in periods:
        row = {"period": p, "actual": _num(act.get(p))}
        for m in METHODS:
            row[m] = float(agg[m].loc[p, "p50"]) if m in agg and p in agg[m].index else None
        row["p10"] = float(band.loc[p, "p10"]) if band is not None and p in band.index else None
        row["p90"] = float(band.loc[p, "p90"]) if band is not None and p in band.index else None
        series.append(row)
    return series


def backtest(decision: date | None = None) -> dict:
    """Latest backtest per target and method for one window: `decision` (default the frozen holdout).
    `available_decisions` lists every backtested window (additive field)."""
    decision = decision or config.HOLDOUT_DECISION
    avail = db.query_df("SELECT DISTINCT decision_period FROM {db}.backtests ORDER BY decision_period")
    available = [pd.Timestamp(x).date() for x in avail["decision_period"]] if len(avail) else []
    bt = db.query_df(
        """
        SELECT target, method, decision_period,
               argMax(wape, created_at) AS wape, argMax(bias, created_at) AS bias,
               argMax(coverage, created_at) AS coverage, argMax(wql, created_at) AS wql,
               argMax(mase, created_at) AS mase, argMax(vars, created_at) AS vars
        FROM {db}.backtests WHERE decision_period = {d:Date} GROUP BY target, method, decision_period""",
        {"d": decision},
    )
    out = []
    if bt.empty:
        return {"targets": out, "decision_period": decision, "available_decisions": available}
    bt["decision_period"] = pd.to_datetime(bt["decision_period"]).dt.date
    for target in [t for t in config.TARGETS if t in set(bt["target"])]:
        rows = bt[bt["target"] == target]
        dp = decision
        order = {m: i for i, m in enumerate(METHODS)}
        methods = [
            {
                "method": r.method,
                "wape": _num(r.wape),
                "bias": _num(r.bias),
                "coverage": _num(r.coverage),
                "wql": _num(r.wql),
                "mase": _num(r.mase),
                "vars": list(r.vars),
            }
            for r in sorted(rows.itertuples(), key=lambda r: order.get(r.method, 99))
        ]
        fc = data.backtest_forecasts(target, dp)
        series = _backtest_series(target, fc) if len(fc) else []
        out.append({"target": target, "decision_period": dp, "methods": methods, "series": series})
    return {"targets": out, "decision_period": decision, "available_decisions": available}


def experiments() -> dict:
    exps = db.query_df(
        "SELECT run_id, ts, target, fold, vars, wape, wql, mase, note, langfuse_trace_id "
        "FROM {db}.forecast_experiments WHERE history_start = {hs:Date} ORDER BY ts",
        {"hs": config.HISTORY_START},
    )  # experiments of the current context length only
    frozen = db.query_df("SELECT target, vars, rationale, frozen_at, langfuse_trace_id FROM {db}.frozen_configs FINAL")
    signals = db.query_df("SELECT name, scope, description, discovered_by FROM {db}.external_signals FINAL")
    out = []
    for target in config.TARGETS:
        fz = frozen[frozen["target"] == target] if len(frozen) else frozen
        frozen_obj, kept = None, set()
        if len(fz):
            r = fz.iloc[0]
            kept = set(r["vars"])
            frozen_obj = {
                "vars": list(r["vars"]),
                "rationale": r["rationale"],
                "frozen_at": utc_iso(r["frozen_at"]),
                "langfuse_url": approvals.safe_trace_url(r["langfuse_trace_id"]),
            }
        ex = exps[exps["target"] == target] if len(exps) else exps
        ex_list = [
            {
                "run_id": r.run_id,
                "ts": utc_iso(r.ts),
                "fold": pd.Timestamp(r.fold).date(),
                "vars": list(r.vars),
                "wape": _num(r.wape),
                "wql": _num(r.wql),
                "mase": _num(r.mase),
                "note": r.note,
                "langfuse_url": approvals.safe_trace_url(r.langfuse_trace_id),
            }
            for r in ex.itertuples()
        ]
        tried = set(v for vs in ex["vars"] for v in vs) if len(ex) else set()
        catalog = {v.name: v.description for v in config.BASE_VARIABLES if target in v.targets}
        discovered = {}
        for r in signals.itertuples() if len(signals) else []:
            discovered.setdefault(r.name, f"{r.description} (discovered by {r.discovered_by})")
        variables = []
        for name in (
            list(catalog)
            + [n for n in discovered if n not in catalog]
            + sorted(v for v in tried | kept if v not in catalog and v not in discovered)
        ):
            if name in kept:
                status = "kept"
            elif name in tried:
                status = "dropped"
            elif name in discovered:
                status = "discovered"
            else:
                status = "never_tried"
            variables.append(
                {
                    "name": name,
                    "description": catalog.get(name) or discovered.get(name, ""),
                    "status": status,
                    "delta_wape": _delta_wape(ex, name),
                    "note": "discovered external signal" if name in discovered else "",
                }
            )
        out.append({"target": target, "frozen": frozen_obj, "experiments": ex_list, "variables": variables})
    return {"targets": out}


def _delta_wape(ex: pd.DataFrame, name: str) -> float | None:
    """Mean over folds of (mean WAPE of experiments with the variable - mean WAPE without it).
    Negative = the variable helps. None if never compared."""
    if not len(ex):
        return None
    deltas = []
    for _, g in ex.groupby("fold"):
        has = g["vars"].apply(lambda vs: name in set(vs))
        if has.any() and (~has).any():
            deltas.append(float(g.loc[has, "wape"].mean() - g.loc[~has, "wape"].mean()))
    return round(float(np.mean(deltas)), 4) if deltas else None
