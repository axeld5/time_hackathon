"""
Purchase-order proposals: deterministic time-phased planning per material, then explained by
Mistral Large 4 (explain.py). Nothing is ordered here: proposals wait for a human decision
(approvals.py), and only approvals.execute() writes to the `purchase_orders` outbox.

Planning logic (per material, weekly buckets over the 26-week horizon, see `plan_material`)
------------------------------------------------------------------------------------------
Inputs: needs P50/P90 (needs.py), current stock, open orders + already-executed POs (incoming),
and per supplier the live forecasts of price (EUR/unit), delay (days late) and fill rate (share of
an order actually delivered), plus nominal lead time, min order and recent weekly capacity.

1. Effective lead time of supplier s for a delivery in week t:
       L_s(t) = nominal_lead_weeks + ceil(delay_P90(t) / 7)
   -> delay uncertainty is covered by ordering early enough for the P90 delay.
2. Safety stock in week t (service level config.SERVICE_QUANTILE):
       SS(t) = k * sqrt( sum_{w in [t, t+L+R)} (need_P90(w) - need_P50(w))^2 )     demand
             + mean(need_P50 over the cover) * R * (fill_P50 - fill_P10) / fill_P50 supply (fill rate)
   with k = z(SERVICE_QUANTILE) / z(0.9) (P90-P50 is ~1.28 sigma), L the lead time of the
   reference supplier and R the cover period. Flows are planned on P50 needs; the SS brings the
   protection up to the service quantile (summing weekly P90s would over-stock over 26 weeks).
3. Projected stock: on_hand(t) = on_hand(t-1) + incoming(t) + planned receipts(t) - need_P50(t)
   (floored at 0: a shortfall is lost production, reported as such).
   When on_hand(t) would fall below SS(t), an order is planned to arrive in week t covering R
   weeks: net = SS + need_P50[t..t+R) - available - other incoming in the cover.
   reason = 'replenish' if stock would go negative, else 'safety_stock'.
   Cover R = min(4, shelf_life // 2) weeks (eggs: 2, butter: 4).
4. Supplier choice / split: candidates ranked by (cannot deliver in time, fill_P50 < 0.7, price
   P50 at the order week). The net need is grossed up by the fill rate (order net / fill_P50),
   capped by the supplier's capacity (recent weekly `available_qty` x R) and the rest spills to
   the next supplier. If the cheapest supplier is skipped because its fill rate is below 0.7,
   the order to the reliable one gets reason 'supplier_switch'.
   order_week = t - L_s(t). No order is planned to arrive before the fastest supplier's lead time
   (frozen zone: a shortfall there is unavoidable and reported). If the chosen supplier still
   cannot make it in time, the order is placed now and arrives late (flag 'late' -> risk).
5. Forward buying: for the main on-time line, week j's need (j beyond the cover) is bought now
   when the price we would pay later (min reliable P50 price at j's normal order week) exceeds
   today's price plus holding cost  p_now * holding_pct_week * (j - t) (holding cost in % per week)
   by a margin of MIN_FORWARD_GAIN (1 %, forecast noise); bounded by shelf life (total cover
   <= shelf_life - 1 weeks), R + MAX_FORWARD_WEEKS and the supplier's capacity.
   The extra quantity is a separate proposal with reason 'forward_buy' (approved independently).
6. Quantities are rounded up to a lot (10 kg / 100 units) and to the supplier's min_order.
7. Budget (optional, config.BUDGET_EUR_PER_WEEK_CAP): per order week, forward buys are trimmed
   (largest first) until the total fits; replenishment is never cut (flagged instead).
8. Only orders to be placed within PROPOSAL_WINDOW_WEEKS are proposed (rolling plan, re-run weekly).
"""

from __future__ import annotations

import argparse
import hashlib
import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from statistics import NormalDist

import numpy as np
import pandas as pd

from .. import config, db, tracing
from . import data
from .needs import material_needs

FILL_RATE_SWITCH = 0.7          # below this forecast fill rate a supplier is avoided
DEFAULT_COVER_WEEKS = 4
PROPOSAL_WINDOW_WEEKS = 8       # propose orders to place in the next 8 weeks
MAX_FORWARD_WEEKS = 8
MIN_FORWARD_GAIN = 0.01         # forward buy only if the later price beats now + holding by >= 1 %
LOT = {"kg": 10.0, "unit": 100.0}

PROPOSAL_COLUMNS = [
    "proposal_id", "run_id", "material_id", "supplier_id", "order_week", "delivery_week", "qty",
    "expected_unit_price", "expected_cost", "reason_code", "explanation", "langfuse_trace_id", "created_at",
]


# --------------------------------------------------------------------------- inputs
@dataclass
class SupplierInput:
    """Forecasts of one supplier, arrays aligned on the planning weeks (length H)."""
    supplier_id: str
    name: str
    nominal_lead_weeks: int
    min_order: float
    price_p10: np.ndarray
    price_p50: np.ndarray
    price_p90: np.ndarray
    delay_p50: np.ndarray       # days
    delay_p90: np.ndarray
    fill_p10: np.ndarray        # 0..1
    fill_p50: np.ndarray
    capacity_week: float | None = None   # units/week, None = unconstrained
    notes: list = field(default_factory=list)

    def lead(self, t: int) -> int:
        t = min(max(t, 0), len(self.delay_p90) - 1)
        return int(self.nominal_lead_weeks + math.ceil(max(float(self.delay_p90[t]), 0.0) / 7.0))

    def at(self, arr: np.ndarray, t: int) -> float:
        return float(arr[min(max(t, 0), len(arr) - 1)])


def _lot(unit: str) -> float:
    return LOT.get(unit, 1.0)


def _round_up(q: float, lot: float) -> float:
    return math.ceil(q / lot - 1e-9) * lot


def _round_down(q: float, lot: float) -> float:
    return math.floor(q / lot + 1e-9) * lot


def cover_weeks(material: config.Material) -> int:
    return max(1, min(DEFAULT_COVER_WEEKS, material.shelf_life_weeks // 2))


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
        cap = s.capacity_week * R if s.capacity_week else math.inf
        cands.append({"s": s, "L": L, "order_idx": oi, "delivery_idx": di, "late": late,
                      "price": s.at(s.price_p50, oi), "fill": f, "fill_p10": s.at(s.fill_p10, di), "cap": cap})
    return cands


def _rank(cands: list[dict]) -> list[dict]:
    return sorted(cands, key=lambda c: (c["late"], c["fill"] < FILL_RATE_SWITCH, c["price"]))


def plan_material(
    material: config.Material,
    weeks: list[date],
    need_p50: np.ndarray,
    need_p90: np.ndarray,
    stock0: float,
    incoming: np.ndarray,
    suppliers: list[SupplierInput],
    window_weeks: int = PROPOSAL_WINDOW_WEEKS,
) -> dict:
    """Plan one material. Returns {"orders": [...], "weekly": DataFrame, "context": {...}}.

    `incoming[t]`: supply already on its way arriving in week t (open orders, executed POs).
    Each order: material_id, supplier_id, order_week, delivery_week, qty, expected_unit_price,
    expected_cost, reason_code, late, details (dict of the numbers behind the decision).
    """
    H = len(weeks)
    need_p50 = np.asarray(need_p50, float)
    need_p90 = np.asarray(need_p90, float)
    incoming = np.asarray(incoming, float)
    unit, lot = material.unit, _lot(material.unit)
    R = cover_weeks(material)
    h = material.holding_cost_pct_week / 100.0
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
            ss_fill = float(np.mean(need_p50[t:t + R])) * R * (f50 - f10) / f50
        ss[t] = ss_dem + ss_fill

    # Frozen zone: nothing ordered today can arrive before the fastest supplier's lead time; a
    # shortfall there is unavoidable (reported), ordering starts at the first reachable week.
    t_first = min((s.lead(0) for s in suppliers), default=0)
    planned = np.zeros(H + 64)           # expected delivered quantities by week index
    on_hand = float(stock0)
    orders: list[dict] = []
    proj, shortfall, planned_in = np.zeros(H), np.zeros(H), np.zeros(H)
    unmet_total = 0.0

    for t in range(H):
        avail = on_hand + incoming[t] + planned[t]
        if suppliers and t >= t_first and avail - need_p50[t] < ss[t]:
            future_in = float(incoming[t + 1:t + R].sum() + planned[t + 1:t + R].sum())
            net = ss[t] + float(need_p50[t:t + R].sum()) - avail - future_in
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
                    if (c["s"] is not cheapest["s"] and cheapest["fill"] < FILL_RATE_SWITCH
                            and c["fill"] >= FILL_RATE_SWITCH):
                        reason = "supplier_switch"
                    planned[c["delivery_idx"]] += delivered
                    order = _order(material, s, weeks, c, qty, reason, {
                        "net_need": round(float(net), 1), "safety_stock": round(float(ss[t]), 1),
                        "cover_weeks": R, "lead_weeks_p90": c["L"], "fill_rate_p50": round(c["fill"], 3),
                        "fill_rate_p10": round(c["fill_p10"], 3), "expected_delivered": round(delivered, 1),
                        "capacity_per_order": None if not math.isfinite(c["cap"]) else round(c["cap"], 1),
                        "cheapest_supplier": cheapest["s"].supplier_id,
                        "cheapest_fill_rate_p50": round(cheapest["fill"], 3),
                        "stock_before": round(float(avail), 1), "need_week": weeks[t].isoformat(),
                    })
                    orders.append(order)
                    if main_line is None and not c["late"] and c["fill"] >= FILL_RATE_SWITCH:
                        main_line = (c, qty)
                if rem > 1e-6:
                    unmet_total += rem
                if main_line:
                    fb = _forward_buy(material, weeks, need_p50, suppliers, t, R, h, main_line, lot)
                    if fb:
                        planned[main_line[0]["delivery_idx"]] += fb["qty"] * main_line[0]["fill"]
                        orders.append(fb)
                avail = on_hand + incoming[t] + planned[t]
        end = avail - need_p50[t]
        shortfall[t] = max(0.0, -end)
        on_hand = max(0.0, end)
        proj[t] = on_hand
        planned_in[t] = planned[t]

    window_end = weeks[0] + timedelta(weeks=window_weeks) if weeks else None
    in_window = [o for o in orders if window_end and o["order_week"] < window_end]
    weekly = pd.DataFrame({
        "week": weeks, "need_p50": need_p50, "need_p90": need_p90, "safety_stock": ss,
        "incoming": incoming[:H] + planned_in, "projected_stock": proj, "shortfall": shortfall,
    })
    context = {
        "material_id": material.material_id, "unit": unit, "stock": round(stock0, 1),
        "cover_period_weeks": R, "safety_stock_week0": round(float(ss[0]), 1) if H else 0,
        "unmet_need": round(unmet_total, 1), "shortfall_total": round(float(shortfall.sum()), 1),
        "first_shortfall_week": next((weeks[i].isoformat() for i in range(H) if shortfall[i] > 0), None),
    }
    return {"orders": in_window, "all_orders": orders, "weekly": weekly, "context": context}


def _order(material, s: SupplierInput, weeks, c: dict, qty: float, reason: str, details: dict) -> dict:
    def wk(i):
        return weeks[0] + timedelta(weeks=int(i))
    return {
        "material_id": material.material_id, "supplier_id": s.supplier_id,
        "order_week": wk(c["order_idx"]), "delivery_week": wk(c["delivery_idx"]),
        "qty": float(qty), "expected_unit_price": round(c["price"], 4),
        "expected_cost": round(float(qty) * c["price"], 2), "reason_code": reason,
        "late": bool(c["late"]), "details": {**details, "late": bool(c["late"])},
        "unit": material.unit, "min_order": float(s.min_order),
    }


def _forward_buy(material, weeks, need_p50, suppliers, t, R, h, main_line, lot) -> dict | None:
    """Extra quantity bought now on the main line when later prices beat price + holding cost."""
    c, base_qty = main_line
    s: SupplierInput = c["s"]
    H = len(weeks)
    p_now = c["price"]
    max_cover = min(material.shelf_life_weeks - 1, R + MAX_FORWARD_WEEKS)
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
    return _order(material, s, weeks, c, qty, "forward_buy", {
        "forward_weeks": n, "extra_need": round(float(extra), 1), "price_now": round(float(p_now), 4),
        "price_later_max": round(float(p_end), 4), "holding_cost_pct_week": material.holding_cost_pct_week,
        "expected_saving_eur": round(float(sum(gains) * qty * c["fill"] / extra), 2),
        "shelf_life_weeks": material.shelf_life_weeks, "total_cover_weeks": last_j - t + 1,
        "capped_by_capacity": capped, "base_qty": base_qty,
    })


def apply_budget(orders: list[dict], cap: float | None) -> list[dict]:
    """Trim forward buys per order week so total expected cost <= cap (replenishment kept)."""
    if not cap:
        return orders
    by_week: dict[date, list[dict]] = {}
    for o in orders:
        by_week.setdefault(o["order_week"], []).append(o)
    out = []
    for wk, os_ in by_week.items():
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
    return sorted(out, key=lambda o: (o["material_id"], o["order_week"], o["supplier_id"]))


# --------------------------------------------------------------------------- DB-backed
def _series(fc: pd.DataFrame, sid: str, weeks: list[date], col: str, default: float) -> np.ndarray:
    sub = fc[fc["series_id"] == sid].set_index("week")[col] if len(fc) else pd.Series(dtype=float)
    s = pd.Series(sub).reindex(weeks)
    if s.notna().any():
        return s.ffill().bfill().to_numpy(dtype=float)
    return np.full(len(weeks), float(default))


def load_supplier_inputs(decision_week: date, weeks: list[date]) -> dict[str, list[SupplierInput]]:
    """Per material, SupplierInput built from the latest live price/delay/volume forecasts.
    Missing forecasts fall back to: last observed price, 0 day delay, fill rate 1 (noted)."""
    price = data.latest_forecasts("price", decision_week)
    delay = data.latest_forecasts("delay", decision_week)
    vol = data.latest_forecasts("volume", decision_week)
    caps = data.supplier_capacity()
    last_p = data.last_prices()
    out: dict[str, list[SupplierInput]] = {}
    for s in config.SUPPLIERS:
        notes = []
        for name, fc in (("prix", price), ("retard", delay), ("taux de service", vol)):
            if not len(fc) or s.supplier_id not in set(fc["series_id"]):
                notes.append(f"prévision {name} manquante (valeur par défaut)")
        p0 = last_p.get(s.supplier_id, 0.0)
        si = SupplierInput(
            supplier_id=s.supplier_id, name=s.name, nominal_lead_weeks=s.nominal_lead_weeks, min_order=s.min_order,
            price_p10=_series(price, s.supplier_id, weeks, "p10", p0),
            price_p50=_series(price, s.supplier_id, weeks, "p50", p0),
            price_p90=_series(price, s.supplier_id, weeks, "p90", p0),
            delay_p50=_series(delay, s.supplier_id, weeks, "p50", 0.0).clip(min=0),
            delay_p90=_series(delay, s.supplier_id, weeks, "p90", 0.0).clip(min=0),
            fill_p10=_series(vol, s.supplier_id, weeks, "p10", 1.0).clip(0, 1),
            fill_p50=_series(vol, s.supplier_id, weeks, "p50", 1.0).clip(0, 1),
            capacity_week=caps.get(s.supplier_id), notes=notes,
        )
        out.setdefault(s.material_id, []).append(si)
    return out


def incoming_by_material(weeks: list[date]) -> dict[str, np.ndarray]:
    """Open orders + executed POs bucketed on planning weeks (overdue ones land in week 0)."""
    inc = {m.material_id: np.zeros(len(weeks)) for m in config.MATERIALS}
    if not weeks:
        return inc
    frames = [df for df in (data.open_orders(), data.committed_orders()) if len(df)]
    for df in frames:
        for r in df.itertuples():
            if r.material_id not in inc:
                continue
            i = max(0, (r.expected_week - weeks[0]).days // 7)
            if i < len(weeks):
                inc[r.material_id][i] += float(r.qty)
    return inc


def build_plan(decision_week: date, budget_per_week: float | None = None) -> dict:
    """Load everything from the DB and plan all materials. No writes, no LLM."""
    demand = data.latest_forecasts("demand", decision_week)
    if demand.empty:
        raise RuntimeError(f"Aucune prévision de demande 'live' pour la semaine de décision {decision_week} "
                           "(lancer `bp forecast` d'abord).")
    needs = material_needs(demand)
    weeks = sorted(w for w in needs["week"].unique() if w >= decision_week)[: config.HORIZON_WEEKS]
    sup = load_supplier_inputs(decision_week, weeks)
    stock = data.current_stock()
    inc = incoming_by_material(weeks)
    plans = {}
    for m in config.MATERIALS:
        n = needs[needs["material_id"] == m.material_id].set_index("week").reindex(weeks).fillna(0)
        plans[m.material_id] = plan_material(m, weeks, n["need_p50"].to_numpy(), n["need_p90"].to_numpy(),
                                             stock.get(m.material_id, 0.0), inc[m.material_id],
                                             sup.get(m.material_id, []))
        plans[m.material_id]["suppliers"] = sup.get(m.material_id, [])
    orders = [o for p in plans.values() for o in p["orders"]]
    orders = apply_budget(orders, budget_per_week)
    return {"weeks": weeks, "plans": plans, "orders": orders, "stock": stock, "incoming": inc}


def _proposal_id(run_id: str, o: dict, i: int) -> str:
    key = f"{run_id}|{o['material_id']}|{o['supplier_id']}|{o['order_week']}|{o['reason_code']}|{i}"
    return "P-" + hashlib.sha1(key.encode()).hexdigest()[:10]


def propose(run_id: str | None, decision_week: date | None = None, *, explain: bool = True,
            budget_per_week: float | None = config.BUDGET_EUR_PER_WEEK_CAP, write: bool = True) -> pd.DataFrame:
    """Plan, explain (Mistral Large 4, traced in Langfuse), write `procurement_proposals` rows."""
    decision_week = decision_week or config.LIVE_DECISION
    run_id = run_id or tracing.new_session_id("propose")
    plan = build_plan(decision_week, budget_per_week)
    orders = plan["orders"]
    for i, o in enumerate(orders):
        o["proposal_id"] = _proposal_id(run_id, o, i)
    from . import explain as explain_mod
    explain_mod.explain_orders(orders, plan, run_id=run_id, decision_week=decision_week, use_llm=explain)
    now = datetime.now(timezone.utc)
    df = pd.DataFrame([{
        "proposal_id": o["proposal_id"], "run_id": run_id, "material_id": o["material_id"],
        "supplier_id": o["supplier_id"], "order_week": o["order_week"], "delivery_week": o["delivery_week"],
        "qty": float(o["qty"]), "expected_unit_price": float(o["expected_unit_price"]),
        "expected_cost": float(o["expected_cost"]), "reason_code": o["reason_code"],
        "explanation": o.get("explanation", ""), "langfuse_trace_id": o.get("langfuse_trace_id") or "",
        "created_at": now,
    } for o in orders], columns=PROPOSAL_COLUMNS)
    if write and len(df):
        db.insert_df("procurement_proposals", df)
    return df


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    if argv and argv[0] == "propose":
        argv = argv[1:]
    ap = argparse.ArgumentParser(prog="bp propose", description="Propositions d'achat + explications Mistral")
    ap.add_argument("--decision-week", type=date.fromisoformat, default=config.LIVE_DECISION)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--no-llm", action="store_true", help="explications gabarit, sans appel Mistral")
    ap.add_argument("--dry-run", action="store_true", help="ne pas écrire en base")
    ap.add_argument("--budget", type=float, default=config.BUDGET_EUR_PER_WEEK_CAP, help="plafond €/semaine")
    a = ap.parse_args(argv)
    db.init_schema()
    df = propose(a.run_id, a.decision_week, explain=not a.no_llm, budget_per_week=a.budget, write=not a.dry_run)
    if df.empty:
        print("Aucune proposition (stocks et commandes en cours suffisants).")
        return 0
    print(f"run_id={df['run_id'].iloc[0]}  {len(df)} propositions, "
          f"{df['expected_cost'].sum():,.0f} € au total\n")
    for r in df.itertuples():
        m = config.MATERIALS_BY_ID[r.material_id]
        print(f"[{r.proposal_id}] {m.name}: {r.qty:,.0f} {m.unit} chez {r.supplier_id} — commande {r.order_week}, "
              f"livraison {r.delivery_week}, {r.expected_cost:,.0f} € ({r.reason_code})")
        print(f"    {r.explanation}")
        if r.langfuse_trace_id:
            try:
                print(f"    trace: {tracing.trace_url(r.langfuse_trace_id)}")
            except Exception:  # noqa: BLE001 - URL is a convenience
                pass
    tracing.langfuse().flush()
    return 0
