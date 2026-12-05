"""
Read models of the HTTP API (pure functions returning JSON-ready dicts; shapes = CONTRACTS.md).

Risk rules (documented, deliberately simple)
--------------------------------------------
Supplier (forecast averages over the next 8 weeks, price trend over the 26-week horizon):
  high   : fill_rate_p50 < 0.70  or  delay_days_p50 > 7
  medium : price_trend_pct > +15 %  or  fill_rate_p50 < 0.85  or  delay_days_p90 > 7
  low    : otherwise
Material (cover = (stock + on_order) / mean weekly P50 need over the next 4 weeks):
  high   : projected stock (incl. open orders + current proposals, see below) goes negative within
           the 8-week proposal window = shortfall even if every proposal is approved;  or no supplier with fill_rate_p50 >= 0.70
  medium : cover < lead time of the fastest supplier (nominal + P90 delay) = must order now;
           or a supplier of the material is high risk;
           or the cheapest reliable supplier's price trend > +15 %
  low    : otherwise
`cover_weeks` returned by /api/materials is stock / mean weekly need (stock on hand only).
`materials_at_risk` in the overview counts materials whose risk is high or medium.

Projections (/api/materials/{id} weekly): projected_stock = stock + incoming - need_P50, cumulated,
NOT floored (negative = shortfall); incoming = open orders + executed POs + current proposals that
are not rejected (modified ones at their qty_override), at their delivery week.
need_horizon_p90 = sum of weekly P90 needs (conservative upper bound).
"""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pandas as pd

from .. import approvals, config, db
from ..prescribe import data, procurement
from ..prescribe.needs import aggregate_demand, material_needs

PRICE_TREND_RISK = 15.0
FILL_HIGH, FILL_MEDIUM = 0.70, 0.85
DELAY_RISK_DAYS = 7.0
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


def _site() -> dict:
    s = config.SITES[0]
    return {"site_id": s.site_id, "name": s.name, "city": s.city, "lat": s.lat, "lon": s.lon}


def _fc_points(df: pd.DataFrame, actual: dict | None = None) -> list[dict]:
    actual = actual or {}
    return [{"week": r.week, "p10": r.p10, "p50": r.p50, "p90": r.p90, "actual": actual.get(r.week)}
            for r in df.sort_values("week").itertuples()]


def _trend(a) -> float:
    a = np.asarray(a, float)
    if len(a) < 2 or not np.isfinite(a).all():
        return 0.0
    k = 4 if len(a) >= 8 else 1
    base = np.mean(a[:k])
    return float((np.mean(a[-k:]) / base - 1) * 100) if base else 0.0


def fr(x: float, nd: int = 1) -> str:
    """French number formatting: 1 234,5"""
    return f"{x:,.{nd}f}".replace(",", "\u202f").replace(".", ",")


def worst(*levels: str) -> str:
    return max(levels, key=lambda lv: LEVELS[lv]) if levels else "low"


# --------------------------------------------------------------------------- snapshot
class Snapshot:
    """Everything the read endpoints need, loaded once per request."""

    def __init__(self, decision_week: date | None = None):
        self.decision_week = decision_week or config.LIVE_DECISION
        self.demand = data.latest_forecasts("demand", self.decision_week)
        self.weeks = sorted(w for w in self.demand["week"].unique() if w >= self.decision_week)[: config.HORIZON_WEEKS] \
            if len(self.demand) else config.weeks(self.decision_week, config.HORIZON_WEEKS)
        self.needs = material_needs(self.demand)
        self.suppliers = procurement.load_supplier_inputs(self.decision_week, self.weeks)
        self.stock = data.current_stock()
        self.open_orders = data.open_orders()
        self.committed = data.committed_orders()
        self.proposals = approvals.proposals_df("all")
        self._raw: dict[str, pd.DataFrame] = {}

    def points(self, target: str, series_id: str) -> list[dict]:
        """Forecast points of one supplier series (price / delay / volume) straight from `forecasts`."""
        if target not in self._raw:
            self._raw[target] = data.latest_forecasts(target, self.decision_week)
        df = self._raw[target]
        sub = df[df["series_id"] == series_id] if len(df) else df
        return _fc_points(sub) if len(sub) else []

    # ---- suppliers
    def supplier_stats(self, si: procurement.SupplierInput) -> dict:
        n = min(8, len(si.fill_p50))
        fill = float(np.mean(si.fill_p50[:n])) if n else 1.0
        d50 = float(np.mean(si.delay_p50[:n])) if n else 0.0
        d90 = float(np.mean(si.delay_p90[:n])) if n else 0.0
        trend = _trend(si.price_p50)
        msgs, level = [], "low"
        if fill < FILL_HIGH:
            level = "high"; msgs.append(f"taux de service prévu {fr(fill * 100, 0)} % (< {fr(FILL_HIGH * 100, 0)} %)")
        elif fill < FILL_MEDIUM:
            level = worst(level, "medium"); msgs.append(f"taux de service prévu {fr(fill * 100, 0)} %")
        if d50 > DELAY_RISK_DAYS:
            level = "high"; msgs.append(f"retard médian prévu {d50:.0f} j")
        elif d90 > DELAY_RISK_DAYS:
            level = worst(level, "medium"); msgs.append(f"retard P90 prévu {d90:.0f} j")
        if trend > PRICE_TREND_RISK:
            level = worst(level, "medium"); msgs.append(f"prix prévu {trend:+.0f} % sur l'horizon")
        return {"fill": fill, "d50": d50, "d90": d90, "trend": trend, "risk": level, "messages": msgs}

    def supplier_rows(self) -> list[dict]:
        out = []
        for mid, sis in self.suppliers.items():
            for si in sis:
                s = config.SUPPLIERS_BY_ID[si.supplier_id]
                st = self.supplier_stats(si)
                out.append({"supplier_id": s.supplier_id, "name": s.name, "material_id": s.material_id,
                            "city": s.city, "lat": s.lat, "lon": s.lon, "nominal_lead_weeks": s.nominal_lead_weeks,
                            "price_trend_pct": round(st["trend"], 1), "delay_days_p50": round(st["d50"], 1),
                            "fill_rate_p50": round(st["fill"], 3), "risk": st["risk"]})
        return out

    # ---- materials
    def need(self, material_id: str) -> pd.DataFrame:
        n = self.needs[self.needs["material_id"] == material_id].set_index("week").reindex(self.weeks)
        return n[["need_p50", "need_p90"]].fillna(0.0)

    def on_order(self, material_id: str) -> float:
        q = 0.0
        for df in (self.open_orders, self.committed):
            if len(df):
                q += float(df.loc[df["material_id"] == material_id, "qty"].sum())
        return q

    def projection(self, material_id: str) -> list[dict]:
        """Weekly projected stock including open orders, executed POs and current proposals."""
        n, weeks = self.need(material_id), self.weeks
        incoming = pd.Series(0.0, index=weeks)

        def add(week, qty):
            w = max(week, weeks[0]) if weeks else None
            if w in incoming.index:
                incoming[w] += float(qty)

        for df in (self.open_orders, self.committed):
            for r in df[df["material_id"] == material_id].itertuples() if len(df) else []:
                add(r.expected_week, r.qty)
        props = self.proposals
        mp = props[props["material_id"] == material_id] if len(props) else props
        for r in mp.itertuples() if len(mp) else []:
            if r.status == "rejected" or r.po_id:          # executed ones are already in `committed`
                continue
            add(r.delivery_week, r.qty_override if r.status == "modified" else r.qty)
        stock, out = float(self.stock.get(material_id, 0.0)), []
        for w in weeks:
            stock += incoming[w] - float(n.loc[w, "need_p50"])
            out.append({"week": w, "need_p50": float(n.loc[w, "need_p50"]), "need_p90": float(n.loc[w, "need_p90"]),
                        "projected_stock": stock, "incoming": float(incoming[w])})
        return out

    def material_status(self, m: config.Material) -> dict:
        n = self.need(m.material_id)
        stock = float(self.stock.get(m.material_id, 0.0))
        on_order = self.on_order(m.material_id)
        avg = float(n["need_p50"].head(4).mean()) if len(n) else 0.0
        cover = stock / avg if avg > 0 else None
        cover_all = (stock + on_order) / avg if avg > 0 else math.inf
        sis = self.suppliers.get(m.material_id, [])
        stats = {si.supplier_id: self.supplier_stats(si) for si in sis}
        level, msgs = "low", []
        fastest = min((si.lead(0) for si in sis), default=0)
        # only within the proposal window: later weeks are covered by future (re-planned) proposals
        window = self.projection(m.material_id)[: procurement.PROPOSAL_WINDOW_WEEKS]
        short = [p for p in window if p["projected_stock"] < 0]
        if short:
            level = "high"
            msgs.append(f"rupture prévue dès la semaine du {short[0]['week']:%d/%m/%Y} malgré les commandes proposées "
                        f"(jusqu'à {fr(-min(p['projected_stock'] for p in short), 0)} {m.unit} manquants)")
        elif cover_all < fastest:
            level = "medium"
            msgs.append(f"couverture {fr(cover_all)} sem. (stock + commandes) < délai du fournisseur le plus rapide "
                        f"({fastest} sem.) : commande à passer maintenant")
        reliable = [si for si in sis if stats[si.supplier_id]["fill"] >= FILL_HIGH]
        if sis and not reliable:
            level = "high"; msgs.append("aucun fournisseur avec un taux de service prévu ≥ 70 %")
        for si in sis:
            st = stats[si.supplier_id]
            if st["risk"] == "high":
                level = worst(level, "medium")
                msgs.append(f"{config.SUPPLIERS_BY_ID[si.supplier_id].name} : " + ", ".join(st["messages"]))
        if reliable:
            cheapest = min(reliable, key=lambda si: float(si.price_p50[0]))
            tr = stats[cheapest.supplier_id]["trend"]
            if tr > PRICE_TREND_RISK:
                level = worst(level, "medium")
                msgs.append(f"prix prévu {tr:+.0f} % chez {config.SUPPLIERS_BY_ID[cheapest.supplier_id].name}")
        props = self.proposals
        pending = int(((props["material_id"] == m.material_id) & (props["status"] == "pending")).sum()) if len(props) else 0
        return {
            "material_id": m.material_id, "name": m.name, "unit": m.unit,
            "need_horizon_p50": round(float(n["need_p50"].sum()), 1),
            "need_horizon_p90": round(float(n["need_p90"].sum()), 1),
            "stock": round(stock, 1), "on_order": round(on_order, 1),
            "cover_weeks": round(cover, 1) if cover is not None else None,
            "risk": level, "pending_proposals": pending, "_messages": msgs,
        }

    def materials(self) -> list[dict]:
        return [self.material_status(m) for m in config.MATERIALS]


def public(material_row: dict) -> dict:
    return {k: v for k, v in material_row.items() if not k.startswith("_")}


# --------------------------------------------------------------------------- endpoints
def overview(snap: Snapshot) -> dict:
    total = aggregate_demand(snap.demand)
    ly = data.weekly_sales_total(snap.weeks[0] - timedelta(weeks=52), snap.weeks[-1] - timedelta(weeks=52)) \
        if snap.weeks else {}
    act = data.weekly_sales_total(snap.weeks[0], snap.weeks[-1]) if snap.weeks else {}
    series, ly_sum, p50_sum = [], 0.0, 0.0
    for r in total.itertuples():
        last = ly.get(r.week - timedelta(weeks=52))
        series.append({"week": r.week, "p10": r.p10, "p50": r.p50, "p90": r.p90, "actual": act.get(r.week),
                       "last_year": last})
        p50_sum += r.p50
        ly_sum += last or 0.0
    mats = snap.materials()
    props = snap.proposals
    budget = 0.0
    if len(props):
        live = props[props["status"] != "rejected"]
        qty = np.where(live["status"] == "modified", live["qty_override"].astype(float), live["qty"].astype(float))
        budget = float((qty * live["expected_unit_price"].astype(float)).sum())
    risks = sorted(({"material_id": m["material_id"], "level": m["risk"],
                     "message": f"{m['name']} : " + " ; ".join(m["_messages"])}
                    for m in mats if m["risk"] != "low"), key=lambda r: -LEVELS[r["level"]])
    return {
        "as_of": config.HISTORY_END, "decision_week": snap.decision_week, "horizon_weeks": config.HORIZON_WEEKS,
        "site": _site(), "product": {"product_id": config.PRODUCT_ID, "name": config.PRODUCT_NAME},
        "kpis": {
            "demand_next_horizon_kg": round(p50_sum, 0),
            "demand_vs_last_year_pct": round((p50_sum / ly_sum - 1) * 100, 1) if ly_sum else None,
            "purchase_budget_eur": round(budget, 0),
            "proposals_pending": int((props["status"] == "pending").sum()) if len(props) else 0,
            "materials_at_risk": sum(m["risk"] != "low" for m in mats),
        },
        "risks": risks,
        "demand_total": series,
        "disclaimer": "Données synthétiques — cas d'usage inspiré de la Biscuiterie de Quimper.",
    }


def demand(snap: Snapshot) -> dict:
    act = data.weekly_sales_by_channel(snap.weeks[0], snap.weeks[-1]) if snap.weeks else pd.DataFrame()
    out = []
    for ch, name in config.CHANNELS.items():
        a = {} if act.empty else dict(act.loc[act["channel_id"] == ch, ["week", "kg"]].itertuples(index=False))
        sub = snap.demand[snap.demand["series_id"] == ch]
        out.append({"channel_id": ch, "name": name, "series": _fc_points(sub, a)})
    return {"channels": out}


def materials(snap: Snapshot) -> list[dict]:
    return [public(m) for m in snap.materials()]


def material_detail(snap: Snapshot, material_id: str) -> dict | None:
    m = config.MATERIALS_BY_ID.get(material_id)
    if not m:
        return None
    status = snap.material_status(m)
    weekly = snap.projection(material_id)
    props = snap.proposals
    mp = props[props["material_id"] == material_id] if len(props) else props
    sups = []
    for si in snap.suppliers.get(material_id, []):
        s = config.SUPPLIERS_BY_ID[si.supplier_id]
        sups.append({"supplier_id": s.supplier_id, "name": s.name, "nominal_lead_weeks": s.nominal_lead_weeks,
                     "price": snap.points("price", s.supplier_id),
                     "delay_days": snap.points("delay", s.supplier_id),
                     "fill_rate": snap.points("volume", s.supplier_id)})
    proposals = [approvals.to_api(r) for r in mp.to_dict("records")] if len(mp) else []
    return {"material": public(status), "weekly": weekly, "suppliers": sups, "proposals": proposals}


def suppliers(snap: Snapshot) -> dict:
    return {"site": _site(), "suppliers": snap.supplier_rows()}


def proposals(status: str = "all") -> list[dict]:
    df = approvals.proposals_df(status or "all")
    return [approvals.to_api(r) for r in df.to_dict("records")] if len(df) else []


# --------------------------------------------------------------------------- backtest / experiments
def _actuals(target: str, start: date, end: date) -> dict:
    if target == "demand":
        return data.weekly_sales_total(start, end)
    sql = {
        "price": "SELECT week, avg(price) AS v FROM {db}.material_prices WHERE week >= {s:Date} AND week <= {e:Date} GROUP BY week",
        "delay": "SELECT week, avg(avg_delay_days) AS v FROM {db}.supplier_weekly WHERE week >= {s:Date} AND week <= {e:Date} GROUP BY week",
        "volume": "SELECT week, avg(fill_rate) AS v FROM {db}.supplier_weekly WHERE week >= {s:Date} AND week <= {e:Date} GROUP BY week",
    }.get(target)
    if not sql:
        return {}
    df = db.query_df(sql, {"s": start, "e": end})
    return dict(zip(pd.to_datetime(df["week"]).dt.date, df["v"].astype(float))) if len(df) else {}


def _num(x) -> float | None:
    """JSON-safe float: NaN/inf/None -> None."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if np.isfinite(x) else None


def backtest() -> dict:
    bt = db.query_df("""
        SELECT target, method, argMax(decision_week, created_at) AS decision_week, argMax(wape, created_at) AS wape,
               argMax(bias, created_at) AS bias, argMax(coverage, created_at) AS coverage,
               argMax(wql, created_at) AS wql, argMax(mase, created_at) AS mase,
               argMax(vars, created_at) AS vars
        FROM {db}.backtests GROUP BY target, method""")
    out = []
    if bt.empty:
        return {"targets": out}
    bt["decision_week"] = pd.to_datetime(bt["decision_week"]).dt.date
    for target in [t for t in config.TARGETS if t in set(bt["target"])]:
        rows = bt[bt["target"] == target]
        dw = max(rows["decision_week"])
        order = {m: i for i, m in enumerate(METHODS)}
        methods = [{"method": r.method, "wape": _num(r.wape), "bias": _num(r.bias), "coverage": _num(r.coverage),
                    "wql": _num(r.wql), "mase": _num(r.mase), "vars": list(r.vars)}
                   for r in sorted(rows.itertuples(), key=lambda r: order.get(r.method, 99))]
        fc = data.backtest_forecasts(target, dw)
        series = []
        if len(fc):
            weeks = sorted(fc["week"].unique())
            act = _actuals(target, weeks[0], weeks[-1])
            agg = {}
            for meth, g in fc.groupby("method"):
                if target == "demand":
                    agg[meth] = aggregate_demand(g).set_index("week")
                else:
                    agg[meth] = g.groupby("week")[["p10", "p50", "p90"]].mean()
            band = next((agg[m] for m in reversed(METHODS) if m in agg and m != "seasonal_naive"), None)
            for w in weeks:
                row = {"week": w, "actual": act.get(w)}
                for m in METHODS:
                    row[m] = float(agg[m].loc[w, "p50"]) if m in agg and w in agg[m].index else None
                row["p10"] = float(band.loc[w, "p10"]) if band is not None and w in band.index else None
                row["p90"] = float(band.loc[w, "p90"]) if band is not None and w in band.index else None
                series.append(row)
        out.append({"target": target, "decision_week": dw, "methods": methods, "series": series})
    return {"targets": out}


def experiments() -> dict:
    exps = db.query_df("SELECT run_id, ts, target, fold, vars, wape, wql, mase, note, langfuse_trace_id "
                       "FROM {db}.forecast_experiments ORDER BY ts")
    frozen = db.query_df("SELECT target, vars, rationale, frozen_at, langfuse_trace_id FROM {db}.frozen_configs FINAL")
    signals = db.query_df("SELECT name, scope, description, discovered_by FROM {db}.external_signals FINAL")
    out = []
    for target in config.TARGETS:
        fz = frozen[frozen["target"] == target] if len(frozen) else frozen
        frozen_obj, kept = None, set()
        if len(fz):
            r = fz.iloc[0]
            kept = set(r["vars"])
            frozen_obj = {"vars": list(r["vars"]), "rationale": r["rationale"],
                          "frozen_at": pd.Timestamp(r["frozen_at"]).isoformat(),
                          "langfuse_url": approvals.safe_trace_url(r["langfuse_trace_id"])}
        ex = exps[exps["target"] == target] if len(exps) else exps
        ex_list = [{"run_id": r.run_id, "ts": pd.Timestamp(r.ts).isoformat(), "fold": pd.Timestamp(r.fold).date(),
                    "vars": list(r.vars), "wape": _num(r.wape), "wql": _num(r.wql), "mase": _num(r.mase),
                    "note": r.note,
                    "langfuse_url": approvals.safe_trace_url(r.langfuse_trace_id)} for r in ex.itertuples()]
        tried = set(v for vs in ex["vars"] for v in vs) if len(ex) else set()
        catalog = {v.name: v.description for v in config.BASE_VARIABLES if target in v.targets}
        discovered = {}
        for r in signals.itertuples() if len(signals) else []:
            discovered.setdefault(r.name, f"{r.description} (découvert par {r.discovered_by})")
        variables = []
        for name in list(catalog) + [n for n in discovered if n not in catalog] + \
                sorted(v for v in tried | kept if v not in catalog and v not in discovered):
            if name in kept:
                status = "kept"
            elif name in tried:
                status = "dropped"
            elif name in discovered:
                status = "discovered"
            else:
                status = "never_tried"
            variables.append({"name": name, "description": catalog.get(name) or discovered.get(name, ""),
                              "status": status, "delta_wape": _delta_wape(ex, name),
                              "note": "signal externe découvert" if name in discovered else ""})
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
