"""Pure planning math: needs through the BOM, safety stock, supplier switch, min order, shelf life,
capacity, forward buying, budget."""

import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from biscuitpilot import bom, config
from biscuitpilot.prescribe import procurement as P
from biscuitpilot.prescribe.needs import aggregate_demand, material_needs

W0 = date(2026, 12, 7)
WEEKS = config.weeks(W0, 26)
H = len(WEEKS)


def sup(sid, price, fill=0.97, lead=2, min_order=100.0, cap=None, drift=0.0, delay90=0.0, fill_p10=None):
    p = price * (1 + drift * np.arange(H) / (H - 1))
    return P.SupplierInput(
        supplier_id=sid, name=sid, nominal_lead_weeks=lead, min_order=min_order,
        price_p10=p * 0.97, price_p50=p, price_p90=p * 1.03,
        delay_p50=np.full(H, delay90 / 2), delay_p90=np.full(H, float(delay90)),
        fill_p10=np.full(H, fill if fill_p10 is None else fill_p10), fill_p50=np.full(H, fill),
        capacity_week=cap)


def mat(shelf=52, hold=0.06, unit="kg"):
    return config.Material("x", "Matière test", unit, shelf, hold)


def plan(suppliers, need=100.0, stock=0.0, m=None, need90=None, window=26):
    n50 = np.full(H, need) if np.isscalar(need) else np.asarray(need, float)
    n90 = n50 * 1.0 if need90 is None else need90
    return P.plan_material(m or mat(), WEEKS, n50, n90, stock, np.zeros(H), suppliers, window_weeks=window)


# --------------------------------------------------------------------------- needs
def test_needs_bom_and_yield():
    fc = pd.DataFrame({"series_id": ["a"], "week": [W0], "p10": [900.0], "p50": [1000.0], "p90": [1100.0]})
    n = material_needs(fc).set_index("material_id")
    e = bom.edges_from_csv().set_index(["output_code", "input_code"])["ratio"]
    # back-propagated along the tree: finished -> biscuit_nu -> pate_sablee -> farine
    path = (e[("petit_choco_noisette", "biscuit_nu")] * e[("biscuit_nu", "pate_sablee")]
            * e[("pate_sablee", "farine")])
    assert n.loc["farine", "need_p50"] == pytest.approx(1000 * path)
    assert n.loc["sachets", "need_p50"] == pytest.approx(1000 / 0.150)        # packaging: no yield loss
    assert n.loc["cartons", "need_p90"] == pytest.approx(1100 / (0.150 * 24))
    assert set(n.index) == {m.material_id for m in config.MATERIALS}


def test_total_quantile_aggregation_in_quadrature():
    fc = pd.DataFrame({"series_id": ["a", "b"], "week": [W0, W0], "p10": [70.0, 170.0],
                       "p50": [100.0, 200.0], "p90": [130.0, 240.0]})
    t = aggregate_demand(fc).iloc[0]
    assert t.p50 == 300
    assert t.p90 == pytest.approx(300 + math.sqrt(30 ** 2 + 40 ** 2))         # 350, < sum of P90s (370)
    assert t.p10 == pytest.approx(300 - math.sqrt(30 ** 2 + 30 ** 2))


# --------------------------------------------------------------------------- stock / safety stock
def test_no_order_when_stock_covers_horizon():
    r = plan([sup("a", 1.0)], need=100, stock=100 * 40)
    assert r["all_orders"] == []
    assert (r["weekly"]["projected_stock"] > 0).all()


def test_projected_stock_stays_above_safety_stock_after_frozen_zone():
    r = plan([sup("a", 1.0, lead=2)], need=100, stock=250, need90=np.full(H, 130.0))
    w = r["weekly"]
    reachable = w.index >= 2
    assert (w.loc[reachable, "projected_stock"] >= w.loc[reachable, "safety_stock"] - 1e-6).all()
    assert w["safety_stock"].iloc[0] > 0                                       # demand uncertainty -> SS
    first = r["all_orders"][0]
    assert first["order_week"] >= W0
    assert first["delivery_week"] == date.fromordinal(first["order_week"].toordinal() + 14)


def test_lead_time_uses_p90_delay():
    s = sup("a", 1.0, lead=2, delay90=9.0)                                      # 9 days -> +2 weeks
    assert s.lead(0) == 4
    r = plan([s], need=100, stock=0)
    o = r["all_orders"][0]
    assert (o["delivery_week"] - o["order_week"]).days == 4 * 7


def test_fill_rate_grosses_up_quantity():
    r = plan([sup("a", 1.0, fill=0.8, min_order=1)], need=100, stock=0)
    o = r["all_orders"][0]
    assert o["qty"] >= o["details"]["net_need"] / 0.8 - 1e-6
    assert o["details"]["expected_delivered"] == pytest.approx(o["qty"] * 0.8, rel=1e-3)


# --------------------------------------------------------------------------- supplier choice
def test_supplier_switch_when_cheapest_has_low_fill_rate():
    cheap_unreliable = sup("cheap", 8.0, fill=0.45, lead=2)
    reliable = sup("reliable", 11.0, fill=0.95, lead=2)
    r = plan([cheap_unreliable, reliable], need=100, stock=0)
    assert r["all_orders"]
    assert {o["supplier_id"] for o in r["all_orders"]} == {"reliable"}
    assert all(o["reason_code"] in ("supplier_switch", "forward_buy") for o in r["all_orders"])


def test_cheapest_reliable_supplier_preferred():
    r = plan([sup("cheap", 8.0, fill=0.95), sup("dear", 11.0, fill=0.97)], need=100, stock=0)
    assert {o["supplier_id"] for o in r["all_orders"]} == {"cheap"}
    assert all(o["reason_code"] in ("replenish", "safety_stock") for o in r["all_orders"])


def test_capacity_cap_spills_to_second_supplier():
    a = sup("a", 1.0, cap=50.0, min_order=10)            # 50/week x 4-week cover = 200 per order
    b = sup("b", 1.2, min_order=10)
    r = plan([a, b], need=100, stock=0)
    qa = [o["qty"] for o in r["all_orders"] if o["supplier_id"] == "a"]
    assert qa and max(qa) <= 200 + 1e-6
    assert any(o["supplier_id"] == "b" for o in r["all_orders"])


# --------------------------------------------------------------------------- min order / lots
def test_min_order_and_lot_rounding():
    r = plan([sup("a", 1.0, min_order=500)], need=10, stock=0)
    assert r["all_orders"]
    for o in r["all_orders"]:
        assert o["qty"] >= 500
        assert o["qty"] % P.LOT["kg"] == 0


# --------------------------------------------------------------------------- forward buy / shelf life
def test_forward_buy_when_price_rises_faster_than_holding_cost():
    r = plan([sup("a", 10.0, drift=0.30)], need=100, stock=0)
    fb = [o for o in r["all_orders"] if o["reason_code"] == "forward_buy"]
    assert fb, "rising prices should trigger a forward buy"
    assert fb[0]["details"]["expected_saving_eur"] > 0


def test_no_forward_buy_with_flat_prices():
    r = plan([sup("a", 10.0, drift=0.0)], need=100, stock=0)
    assert not [o for o in r["all_orders"] if o["reason_code"] == "forward_buy"]


def test_forward_buy_bounded_by_shelf_life():
    m = mat(shelf=8, hold=0.01)
    r = plan([sup("a", 10.0, drift=0.6)], need=100, stock=0, m=m)
    assert P.cover_weeks(m) == 4
    for o in r["all_orders"]:
        if o["reason_code"] == "forward_buy":
            assert o["details"]["total_cover_weeks"] <= m.shelf_life_weeks - 1
            assert o["qty"] * 0.97 <= 100 * (m.shelf_life_weeks - 1 - P.cover_weeks(m)) + P.LOT["kg"]


def test_perishable_cover_period():
    assert P.cover_weeks(mat(shelf=4)) == 2
    assert P.cover_weeks(mat(shelf=104)) == P.DEFAULT_COVER_WEEKS


def test_forward_buy_capped_by_capacity():
    r = plan([sup("a", 10.0, drift=0.6, cap=150.0, min_order=10)], need=100, stock=0)
    by_week = {}
    for o in r["all_orders"]:
        if o["supplier_id"] == "a":
            by_week[o["order_week"]] = by_week.get(o["order_week"], 0) + o["qty"]
    assert max(by_week.values()) <= 150 * 4 + 1e-6


# --------------------------------------------------------------------------- budget
def test_budget_trims_forward_buys_only():
    r = plan([sup("a", 10.0, drift=0.30)], need=100, stock=0)
    orders = [dict(o, details=dict(o["details"])) for o in r["orders"]]
    first_week = min(o["order_week"] for o in orders)
    base = sum(o["expected_cost"] for o in orders if o["order_week"] == first_week and o["reason_code"] != "forward_buy")
    assert any(o["reason_code"] == "forward_buy" and o["order_week"] == first_week for o in orders)
    cap = base + 500
    out = P.apply_budget(orders, cap)
    wk = [o for o in out if o["order_week"] == first_week]
    assert sum(o["expected_cost"] for o in wk) <= cap + 1e-6
    assert sum(o["expected_cost"] for o in wk if o["reason_code"] != "forward_buy") == pytest.approx(base)


def test_budget_never_cuts_replenishment():
    r = plan([sup("a", 10.0)], need=100, stock=0)
    out = P.apply_budget([dict(o, details=dict(o["details"])) for o in r["orders"]], 1.0)
    assert len(out) == len(r["orders"])
    assert all("budget_exceeded_eur" in o["details"] for o in out)


def test_window_limits_proposals():
    r = plan([sup("a", 1.0)], need=100, stock=0, window=8)
    assert r["orders"] and all((o["order_week"] - W0).days < 8 * 7 for o in r["orders"])
    assert len(r["all_orders"]) >= len(r["orders"])
