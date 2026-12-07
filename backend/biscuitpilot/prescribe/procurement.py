"""
Purchase-order proposals: deterministic time-phased planning per material, then explained by
Mistral Large 4 (explain.py). Nothing is ordered here: proposals wait for a human decision
(approvals.py), and only approvals.execute() writes to the `purchase_orders` outbox.

Planning logic (per material, monthly buckets over the horizon, see `plan_material`)
------------------------------------------------------------------------------------
Inputs: needs P50/P90 (needs.py), current stock, open orders + already-executed POs (incoming),
and per supplier (= origin country of the material's imports):
- price: live forecast of the import unit value (EUR/kg, real Comext history);
- availability ("fill rate"): live forecast of the tonnes imported from that country divided by its
  normal level (median monthly tonnes over the history window), capped at 1. A country whose flow is
  forecast at 45 % of normal is treated as delivering ~45 % of what is ordered from it (assumption);
- capacity per period: config.MAX_SHARE_OF_FLOW x the forecast monthly flow (the company cannot buy a
  whole national flow);
- nominal lead time and minimum order (SYNTHETIC master data). There is no public data on delivery
  delays, so delays are not forecast: the lead time is the nominal one.

1. Lead time in periods: L_s = round(nominal_lead_days / days per period) (EU road ~5-10 days -> 0,
   delivered within the month; overseas ~30-40 days -> 1).
2. Safety stock in period t (service level config.SERVICE_QUANTILE):
       SS(t) = k * sqrt( sum_{w in [t, t+L+R)} (need_P90(w) - need_P50(w))^2 )        demand
             + mean(need_P50 over the cover) * R * (avail_P50 - avail_P10) / avail_P50   supply
   with k = z(SERVICE_QUANTILE) / z(0.9) (P90-P50 is ~1.28 sigma), L the lead time of the reference
   supplier and R the cover period. Flows are planned on P50 needs; the SS brings the protection up to
   the service quantile.
3. Projected stock: on_hand(t) = on_hand(t-1) + incoming(t) + planned receipts(t) - need_P50(t)
   (floored at 0: a shortfall is lost production, reported as such). When on_hand(t) would fall below
   SS(t), an order is planned to arrive in period t covering R periods:
   net = SS + need_P50[t..t+R) - available - other incoming in the cover.
   reason = 'replenish' if stock would go negative, else 'safety_stock'. Cover R = 1 month.
4. Supplier choice / split: candidates ranked by (cannot deliver in time, availability_P50 < 0.7,
   price P50 at the order period). The net need is grossed up by availability (net / avail_P50), capped
   by the supplier's capacity x R and the rest spills to the next supplier. If the cheapest supplier is
   skipped because its availability is below 0.7, the order to the reliable one gets 'supplier_switch'.
   order_period = t - L_s. No order is planned to arrive before the fastest supplier's lead time (frozen
   zone: a shortfall there is unavoidable and reported). If the chosen supplier still cannot make it in
   time, the order is placed now and arrives late (flag 'late' -> risk).
5. Forward buying: for the main on-time line, period j's need (j beyond the cover) is bought now when the
   price we would pay later (min reliable P50 price at j's normal order period) exceeds today's price plus
   holding cost p_now * holding_pct_month * (j - t) by MIN_FORWARD_GAIN (1 %, forecast noise); bounded by
   shelf life (total cover <= shelf_life - 1 months), R + MAX_FORWARD_PERIODS and the capacity.
   The extra quantity is a separate proposal with reason 'forward_buy' (approved independently).
6. Quantities are rounded up to a lot (10 kg) and to the supplier's min_order.
7. Budget (optional, config.BUDGET_EUR_PER_PERIOD_CAP): per order period, forward buys are trimmed
   (largest first) until the total fits; replenishment is never cut (flagged instead).
8. Only orders to be placed within PROPOSAL_WINDOW_PERIODS are proposed (rolling plan, re-run monthly).
9. Event overlay (events.py, `events=True`): verified external signals announced by the decision scale
   the supplier inputs (availability for supply events, price path for price events) BEFORE planning;
   the stored forecasts are unchanged and every proposal of an affected material carries `events` and
   `event_adjusted`. It is a scenario on top of the model, labelled as such.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from statistics import NormalDist

import numpy as np
import pandas as pd

from .. import config, db, refdata, tracing
from . import data
from .needs import material_needs

FILL_RATE_SWITCH = 0.7  # below this forecast availability a supplier is avoided
DEFAULT_COVER_PERIODS = 1  # each order covers one month
PROPOSAL_WINDOW_PERIODS = 2  # propose orders to place this month and next month
MAX_FORWARD_PERIODS = 3
MIN_FORWARD_GAIN = 0.01  # forward buy only if the later price beats now + holding by >= 1 %
LOT = {"kg": 10.0, "t": 0.01, "unit": 100.0}

PROPOSAL_COLUMNS = [
    "proposal_id",
    "run_id",
    "material_id",
    "supplier_id",
    "order_period",
    "delivery_period",
    "qty",
    "expected_unit_price",
    "expected_cost",
    "reason_code",
    "explanation",
    "langfuse_trace_id",
    "created_at",
    "events",
    "event_adjusted",
]


# --------------------------------------------------------------------------- inputs
def lead_periods(lead_days: float) -> int:
    return int(math.floor(max(lead_days, 0) / config.DAYS_PER_PERIOD + 0.5))


@dataclass
class SupplierInput:
    """Forecasts of one supplier, arrays aligned on the planning periods (length H)."""

    supplier_id: str
    name: str
    nominal_lead_days: int
    min_order: float
    price_p10: np.ndarray
    price_p50: np.ndarray
    price_p90: np.ndarray
    fill_p10: np.ndarray  # availability 0..1
    fill_p50: np.ndarray
    capacity_period: float | None = None  # material units per period, None = unconstrained
    volume_p50: np.ndarray | None = None  # forecast tonnes imported from the country (for display)
    notes: list = field(default_factory=list)

    def lead(self, t: int = 0) -> int:
        return lead_periods(self.nominal_lead_days)

    def at(self, arr: np.ndarray, t: int) -> float:
        return float(arr[min(max(t, 0), len(arr) - 1)])


def _lot(unit: str) -> float:
    return LOT.get(unit, 1.0)


def _round_up(q: float, lot: float) -> float:
    return math.ceil(q / lot - 1e-9) * lot


def _round_down(q: float, lot: float) -> float:
    return math.floor(q / lot + 1e-9) * lot


def cover_periods(material: refdata.Material) -> int:
    return max(1, min(DEFAULT_COVER_PERIODS, material.shelf_life_months // 2))


def _z_scale() -> float:
    q = min(max(config.SERVICE_QUANTILE, 0.51), 0.999)
    return NormalDist().inv_cdf(q) / NormalDist().inv_cdf(0.9)


# --------------------------------------------------------------------------- core (pure)
def _candidates(suppliers: list[SupplierInput], t: int, R: int, H: int) -> list[dict]:
    cands = []
    for s in suppliers:
        L = s.lead(t)
        oi = t - L
        late = oi < 0
        if late:
            oi, di = 0, max(t, s.lead(0))
        else:
            di = t
        f = max(s.at(s.fill_p50, di), 0.05)
        cap = s.capacity_period * R if s.capacity_period else math.inf
        cands.append(
            {
                "s": s,
                "L": L,
                "order_idx": oi,
                "delivery_idx": di,
                "late": late,
                "price": s.at(s.price_p50, oi),
                "fill": f,
                "fill_p10": s.at(s.fill_p10, di),
                "cap": cap,
            }
        )
    return cands


def _rank(cands: list[dict]) -> list[dict]:
    return sorted(cands, key=lambda c: (c["late"], c["fill"] < FILL_RATE_SWITCH, c["price"]))


def plan_material(
    material: refdata.Material,
    periods: list[date],
    need_p50: np.ndarray,
    need_p90: np.ndarray,
    stock0: float,
    incoming: np.ndarray,
    suppliers: list[SupplierInput],
    window_periods: int = PROPOSAL_WINDOW_PERIODS,
) -> dict:
    """Plan one material. Returns {"orders": [...], "periodic": DataFrame, "context": {...}}.

    `incoming[t]`: supply already on its way arriving in period t (open orders, executed POs).
    Each order: material_id, supplier_id, order_period, delivery_period, qty, expected_unit_price,
    expected_cost, reason_code, late, details (dict of the numbers behind the decision).
    """
    H = len(periods)
    need_p50 = np.asarray(need_p50, float)
    need_p90 = np.asarray(need_p90, float)
    incoming = np.asarray(incoming, float)
    unit, lot = material.unit, _lot(material.unit)
    R = cover_periods(material)
    h = material.holding_cost_pct_month / 100.0
    k = _z_scale()

    ref = _rank(_candidates(suppliers, 0, R, H))[0] if suppliers else None
    L_ref = ref["L"] if ref else 1
    ss = np.zeros(H)
    for t in range(H):
        w = slice(t, min(H, t + L_ref + R))
        ss_dem = k * math.sqrt(float(np.sum((need_p90[w] - need_p50[w]).clip(min=0) ** 2)))
        ss_fill = 0.0
        if ref:
            f50, f10 = ref["fill"], min(ref["fill_p10"], ref["fill"])
            ss_fill = float(np.mean(need_p50[t : t + R])) * R * (f50 - f10) / f50
        ss[t] = ss_dem + ss_fill

    # Frozen zone: nothing ordered today can arrive before the fastest supplier's lead time; a
    # shortfall there is unavoidable (reported), ordering starts at the first reachable period.
    t_first = min((s.lead(0) for s in suppliers), default=0)
    planned = np.zeros(H + 64)  # expected delivered quantities by period index
    on_hand = float(stock0)
    orders: list[dict] = []
    proj, shortfall, planned_in = np.zeros(H), np.zeros(H), np.zeros(H)
    unmet_total = 0.0

    for t in range(H):
        avail = on_hand + incoming[t] + planned[t]
        if suppliers and t >= t_first and avail - need_p50[t] < ss[t]:
            future_in = float(incoming[t + 1 : t + R].sum() + planned[t + 1 : t + R].sum())
            net = ss[t] + float(need_p50[t : t + R].sum()) - avail - future_in
            if net > 1e-6:
                base_reason = "replenish" if avail - need_p50[t] < 0 else "safety_stock"
                cands = _candidates(suppliers, t, R, H)
                cheapest = min(cands, key=lambda c: c["price"])
                rem = net
                main_line = None
                for c in _rank(cands):
                    if rem <= 1e-6:
                        break
                    s = c["s"]
                    if c["cap"] < s.min_order:
                        continue
                    qty = _round_up(max(rem / c["fill"], s.min_order), lot)
                    qty = min(qty, _round_down(c["cap"], lot)) if math.isfinite(c["cap"]) else qty
                    if qty <= 0:
                        continue
                    delivered = qty * c["fill"]
                    rem -= delivered
                    reason = base_reason
                    if (
                        c["s"] is not cheapest["s"]
                        and cheapest["fill"] < FILL_RATE_SWITCH
                        and c["fill"] >= FILL_RATE_SWITCH
                    ):
                        reason = "supplier_switch"
                    planned[c["delivery_idx"]] += delivered
                    order = _order(
                        material,
                        s,
                        periods,
                        c,
                        qty,
                        reason,
                        {
                            "net_need": round(float(net), 1),
                            "safety_stock": round(float(ss[t]), 1),
                            "cover_months": R,
                            "lead_months": c["L"],
                            "nominal_lead_days": s.nominal_lead_days,
                            "availability_p50": round(c["fill"], 3),
                            "availability_p10": round(c["fill_p10"], 3),
                            "expected_delivered": round(delivered, 1),
                            "capacity_per_order": None if not math.isfinite(c["cap"]) else round(c["cap"], 1),
                            "cheapest_supplier": cheapest["s"].supplier_id,
                            "cheapest_availability_p50": round(cheapest["fill"], 3),
                            "stock_before": round(float(avail), 1),
                            "need_period": periods[t].isoformat(),
                        },
                    )
                    orders.append(order)
                    if main_line is None and not c["late"] and c["fill"] >= FILL_RATE_SWITCH:
                        main_line = (c, qty)
                if rem > 1e-6:
                    unmet_total += rem
                if main_line:
                    fb = _forward_buy(material, periods, need_p50, suppliers, t, R, h, main_line, lot)
                    if fb:
                        planned[main_line[0]["delivery_idx"]] += fb["qty"] * main_line[0]["fill"]
                        orders.append(fb)
                avail = on_hand + incoming[t] + planned[t]
        end = avail - need_p50[t]
        shortfall[t] = max(0.0, -end)
        on_hand = max(0.0, end)
        proj[t] = on_hand
        planned_in[t] = planned[t]

    window_end = config.add_periods(periods[0], window_periods) if periods else None
    in_window = [o for o in orders if window_end and o["order_period"] < window_end]
    periodic = pd.DataFrame(
        {
            "period": periods,
            "need_p50": need_p50,
            "need_p90": need_p90,
            "safety_stock": ss,
            "incoming": incoming[:H] + planned_in,
            "projected_stock": proj,
            "shortfall": shortfall,
        }
    )
    context = {
        "material_id": material.material_id,
        "unit": unit,
        "stock": round(stock0, 1),
        "cover_months": R,
        "safety_stock_now": round(float(ss[0]), 1) if H else 0,
        "unmet_need": round(unmet_total, 1),
        "shortfall_total": round(float(shortfall.sum()), 1),
        "first_shortfall_period": next((periods[i].isoformat() for i in range(H) if shortfall[i] > 0), None),
    }
    return {"orders": in_window, "all_orders": orders, "periodic": periodic, "context": context}


def _order(material, s: SupplierInput, periods, c: dict, qty: float, reason: str, details: dict) -> dict:
    def per(i):
        return config.add_periods(periods[0], int(i))

    return {
        "material_id": material.material_id,
        "supplier_id": s.supplier_id,
        "order_period": per(c["order_idx"]),
        "delivery_period": per(c["delivery_idx"]),
        "qty": float(qty),
        "expected_unit_price": round(c["price"], 4),
        "expected_cost": round(float(qty) * c["price"], 2),
        "reason_code": reason,
        "late": bool(c["late"]),
        "details": {**details, "late": bool(c["late"])},
        "unit": material.unit,
        "min_order": float(s.min_order),
    }


def _forward_buy(material, periods, need_p50, suppliers, t, R, h, main_line, lot) -> dict | None:
    """Extra quantity bought now on the main line when later prices beat price + holding cost."""
    c, base_qty = main_line
    s: SupplierInput = c["s"]
    H = len(periods)
    p_now = c["price"]
    max_cover = min(material.shelf_life_months - 1, R + MAX_FORWARD_PERIODS)
    reliable = [x for x in suppliers if x.at(x.fill_p50, t) >= FILL_RATE_SWITCH] or suppliers
    extra, n, gains, last_j = 0.0, 0, [], None
    for j in range(t + R, min(H, t + max_cover)):
        p_later = min(x.at(x.price_p50, max(0, j - x.lead(j))) for x in reliable)
        carry = p_now * h * (j - t)
        gain = p_later - p_now - carry
        if gain <= p_now * MIN_FORWARD_GAIN:
            continue
        extra += float(need_p50[j])
        gains.append(gain * float(need_p50[j]))
        n, last_j = n + 1, j
    if n == 0 or extra <= 0:
        return None
    qty = _round_up(extra / c["fill"], lot)
    room = c["cap"] - base_qty
    capped = False
    if math.isfinite(room) and qty > room:
        qty, capped = _round_down(max(room, 0.0), lot), True
    if qty < lot:
        return None
    p_end = min(x.at(x.price_p50, max(0, last_j - x.lead(last_j))) for x in reliable)
    return _order(
        material,
        s,
        periods,
        c,
        qty,
        "forward_buy",
        {
            "forward_months": n,
            "extra_need": round(float(extra), 1),
            "price_now": round(float(p_now), 4),
            "price_later_max": round(float(p_end), 4),
            "holding_cost_pct_month": material.holding_cost_pct_month,
            "expected_saving_eur": round(float(sum(gains) * qty * c["fill"] / extra), 2),
            "shelf_life_months": material.shelf_life_months,
            "total_cover_months": last_j - t + 1,
            "capped_by_capacity": capped,
            "base_qty": base_qty,
        },
    )


def apply_budget(orders: list[dict], cap: float | None) -> list[dict]:
    """Trim forward buys per order period so total expected cost <= cap (replenishment kept)."""
    if not cap:
        return orders
    by_period: dict[date, list[dict]] = {}
    for o in orders:
        by_period.setdefault(o["order_period"], []).append(o)
    out = []
    for _, os_ in by_period.items():
        total = sum(o["expected_cost"] for o in os_)
        excess = total - cap
        for o in sorted([o for o in os_ if o["reason_code"] == "forward_buy"], key=lambda o: -o["expected_cost"]):
            if excess <= 0:
                break
            lot, min_order = _lot(o.get("unit", "kg")), o.get("min_order", 0.0)
            new_qty = _round_down(max(0.0, o["qty"] - excess / max(o["expected_unit_price"], 1e-9)), lot)
            if new_qty < max(min_order, lot):
                new_qty = 0.0
            excess -= (o["qty"] - new_qty) * o["expected_unit_price"]
            o["details"]["budget_trimmed_from"] = o["qty"]
            o["qty"] = new_qty
            o["expected_cost"] = round(new_qty * o["expected_unit_price"], 2)
        if excess > 0:
            for o in os_:
                o["details"]["budget_exceeded_eur"] = round(excess, 2)
        out.extend(o for o in os_ if o["qty"] > 0)
    return sorted(out, key=lambda o: (o["material_id"], o["order_period"], o["supplier_id"]))


# --------------------------------------------------------------------------- DB-backed
def _series(fc: pd.DataFrame, sid: str, periods: list[date], col: str) -> np.ndarray | None:
    if not len(fc):
        return None
    sub = fc[fc["series_id"] == sid].set_index("period")[col]
    s = pd.Series(sub).reindex(periods)
    return s.ffill().bfill().to_numpy(dtype=float) if s.notna().any() else None


def load_supplier_inputs(
    decision: date,
    periods: list[date],
    *,
    price: pd.DataFrame | None = None,
    vol: pd.DataFrame | None = None,
    stats: pd.DataFrame | None = None,
    suppliers: list[refdata.Supplier] | None = None,
) -> dict[str, list[SupplierInput]]:
    """Per material, SupplierInput built from the latest live price / volume forecasts.

    Missing forecasts fall back to: last observed unit value (else the material's synthetic reference
    price), availability from the recent flow vs its normal level (1 for a synthetic supplier). Noted.
    The keyword inputs, when given, are used instead of reading them (the API loads them in parallel)."""
    price = data.latest_forecasts("price", decision) if price is None else price
    vol = data.latest_forecasts("volume", decision) if vol is None else vol
    stats = data.flow_stats() if stats is None else stats
    mats = refdata.materials_by_id()
    H = len(periods)
    out: dict[str, list[SupplierInput]] = {}
    for s in refdata.suppliers() if suppliers is None else suppliers:
        m = mats.get(s.material_id)
        if m is None:
            continue
        notes = []
        st = stats.loc[s.supplier_id] if s.supplier_id in stats.index else None
        base_t = float(st["baseline_t"]) if st is not None and st["baseline_t"] > 0 else None
        # price (EUR/kg -> EUR per material unit)
        p = {q: _series(price, s.supplier_id, periods, q) for q in ("p10", "p50", "p90")}
        if p["p50"] is None:
            last = float(st["last_price"]) if st is not None and np.isfinite(st["last_price"]) else None
            p0 = last if last is not None else m.ref_price_eur_kg
            notes.append(
                "no price forecast: "
                + ("last observed import unit value" if last is not None else "synthetic reference price")
            )
            p = {q: np.full(H, p0) for q in p}
        p = {q: refdata.convert(v, m.unit, "kg") * 1.0 for q, v in p.items()}  # EUR/kg x kg per unit
        # availability = forecast volume / normal volume, and capacity
        v50, v10 = _series(vol, s.supplier_id, periods, "p50"), _series(vol, s.supplier_id, periods, "p10")
        if v50 is not None and base_t:
            f50, f10 = np.clip(v50 / base_t, 0, 1), np.clip(v10 / base_t, 0, 1)
            cap_t = config.MAX_SHARE_OF_FLOW * float(np.mean(v50[:3]))
        elif st is not None and base_t:
            r = float(np.clip(st["recent_t"] / base_t, 0, 1))
            f50, f10 = np.full(H, r), np.full(H, r)
            cap_t = config.MAX_SHARE_OF_FLOW * float(st["recent_t"])
            notes.append("no volume forecast: availability from the last 6 published months")
        else:
            f50, f10, cap_t = np.ones(H), np.ones(H), None
            if s.source != "synthetic":
                notes.append("no volume data: availability assumed 100 %")
        out.setdefault(s.material_id, []).append(
            SupplierInput(
                supplier_id=s.supplier_id,
                name=s.name,
                nominal_lead_days=s.nominal_lead_days,
                min_order=s.min_order,
                price_p10=p["p10"],
                price_p50=p["p50"],
                price_p90=p["p90"],
                fill_p10=f10,
                fill_p50=f50,
                capacity_period=refdata.convert(cap_t, "t", m.unit) if cap_t else None,
                volume_p50=v50,
                notes=notes,
            )
        )
    return out


def incoming_by_material(periods: list[date]) -> dict[str, np.ndarray]:
    """Open orders + executed POs bucketed on planning periods (overdue ones land in period 0)."""
    inc = {m.material_id: np.zeros(len(periods)) for m in refdata.materials()}
    if not periods:
        return inc
    frames = [df for df in (data.open_orders(), data.committed_orders()) if len(df)]
    for df in frames:
        for r in df.itertuples():
            if r.material_id not in inc:
                continue
            i = max(0, config.periods_between(periods[0], r.expected_period)) if r.expected_period > periods[0] else 0
            if i < len(periods):
                inc[r.material_id][i] += float(r.qty)
    return inc


def build_plan(decision: date, budget_per_period: float | None = None, events: bool = True) -> dict:
    """Load everything from the DB and plan all materials. No writes, no LLM. `events`: event overlay."""
    demand = data.latest_forecasts("demand", decision)
    if demand.empty:
        raise RuntimeError(f"No live demand forecast for decision period {decision} (run `bp forecast` first).")
    needs = material_needs(demand)
    periods = sorted(p for p in needs["period"].unique() if p >= decision)[: config.HORIZON]
    sup = load_supplier_inputs(decision, periods)
    applied, by_sup = [], {}
    if events:
        from . import events as events_mod

        applied, by_sup = events_mod.overlay_for(decision, periods, sup)
    stock = data.current_stock()
    inc = incoming_by_material(periods)
    plans = {}
    for m in refdata.materials():
        n = needs[needs["material_id"] == m.material_id].set_index("period").reindex(periods).fillna(0)
        plans[m.material_id] = plan_material(
            m,
            periods,
            n["need_p50"].to_numpy(),
            n["need_p90"].to_numpy(),
            stock.get(m.material_id, 0.0),
            inc[m.material_id],
            sup.get(m.material_id, []),
        )
        plans[m.material_id]["suppliers"] = sup.get(m.material_id, [])
    orders = [o for p in plans.values() for o in p["orders"]]
    orders = apply_budget(orders, budget_per_period)
    from . import events as events_mod

    events_mod.tag_orders(orders, by_sup, applied)
    run_ids = set(demand["run_id"])
    for target in ("price", "volume"):
        run_ids |= set(data.latest_forecasts(target, decision)["run_id"])
    return {
        "periods": periods,
        "plans": plans,
        "orders": orders,
        "stock": stock,
        "incoming": inc,
        "events": applied,
        "demand": demand,
        "forecast_run_ids": sorted(run_ids),
        "inventory_as_of": config.HISTORY_END,  # data.current_stock() default snapshot
    }


def _proposal_id(run_id: str, o: dict, i: int) -> str:
    key = f"{run_id}|{o['material_id']}|{o['supplier_id']}|{o['order_period']}|{o['reason_code']}|{i}"
    return "P-" + hashlib.sha1(key.encode()).hexdigest()[:10]


def propose(
    run_id: str | None,
    decision: date | None = None,
    *,
    explain: bool = True,
    budget_per_period: float | None = config.BUDGET_EUR_PER_PERIOD_CAP,
    write: bool = True,
    events: bool = True,
) -> pd.DataFrame:
    """Plan, explain (Mistral Large 4, traced in Langfuse), write `procurement_proposals` rows and publish the
    plan (publish.py: requirements, inventory projections, risks). plan_id = run_id."""
    decision = decision or config.LIVE_DECISION
    run_id = run_id or tracing.new_session_id("propose")
    plan = build_plan(decision, budget_per_period, events=events)
    orders = plan["orders"]
    for i, o in enumerate(orders):
        o["proposal_id"] = _proposal_id(run_id, o, i)
    from . import explain as explain_mod

    explain_mod.explain_orders(orders, plan, run_id=run_id, decision=decision, use_llm=explain)
    now = datetime.now(timezone.utc)
    df = pd.DataFrame(
        [
            {
                "proposal_id": o["proposal_id"],
                "run_id": run_id,
                "material_id": o["material_id"],
                "supplier_id": o["supplier_id"],
                "order_period": o["order_period"],
                "delivery_period": o["delivery_period"],
                "qty": float(o["qty"]),
                "expected_unit_price": float(o["expected_unit_price"]),
                "expected_cost": float(o["expected_cost"]),
                "reason_code": o["reason_code"],
                "explanation": o.get("explanation", ""),
                "langfuse_trace_id": o.get("langfuse_trace_id") or "",
                "created_at": now,
                "events": json.dumps(o.get("events", []), ensure_ascii=False),
                "event_adjusted": int(bool(o.get("event_adjusted"))),
            }
            for o in orders
        ],
        columns=PROPOSAL_COLUMNS,
    )
    if write:
        from . import publish

        db.insert_df("procurement_proposals", df)
        publish.write(run_id, decision, plan, df, now)
    return df


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "propose":
        argv = argv[1:]
    ap = argparse.ArgumentParser(prog="bp propose", description="Purchase proposals + Mistral explanations")
    ap.add_argument(
        "--decision",
        type=date.fromisoformat,
        default=config.LIVE_DECISION,
        help="first period of the plan (default: config.LIVE_DECISION)",
    )
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--no-llm", action="store_true", help="templated explanations, no Mistral call")
    ap.add_argument("--dry-run", action="store_true", help="do not write to the database")
    ap.add_argument("--budget", type=float, default=config.BUDGET_EUR_PER_PERIOD_CAP, help="EUR cap per order period")
    ap.add_argument("--no-events", action="store_true", help="no event overlay (model forecasts only)")
    a = ap.parse_args(argv)
    db.init_schema()
    df = propose(
        a.run_id,
        a.decision,
        explain=not a.no_llm,
        budget_per_period=a.budget,
        write=not a.dry_run,
        events=not a.no_events,
    )
    if df.empty:
        print("No proposal (stock and open orders are sufficient).")
        return 0
    print(f"run_id={df['run_id'].iloc[0]}  {len(df)} proposals, EUR {df['expected_cost'].sum():,.0f} in total\n")
    mats = refdata.materials_by_id()
    for r in df.itertuples():
        m = mats[r.material_id]
        print(
            f"[{r.proposal_id}] {m.name}: {r.qty:,.0f} {m.unit} from {r.supplier_id} — order {r.order_period}, "
            f"delivery {r.delivery_period}, EUR {r.expected_cost:,.0f} ({r.reason_code})"
        )
        if r.event_adjusted:
            print(f"    events: {', '.join(e['name'] for e in json.loads(r.events))}")
        print(f"    {r.explanation}")
        if r.langfuse_trace_id:
            try:
                print(f"    trace: {tracing.trace_url(r.langfuse_trace_id)}")
            except Exception:  # noqa: BLE001 - URL is a convenience
                pass
    tracing.langfuse().flush()
    return 0
