"""Pure planning math: needs through the BOM, safety stock, supplier switch, min order, shelf life,
capacity, forward buying, budget (monthly buckets)."""

import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from biscuitpilot import config, refdata
from biscuitpilot.prescribe import bom
from biscuitpilot.prescribe import procurement as P
from biscuitpilot.prescribe.needs import aggregate_demand, material_needs

P0 = date(2026, 11, 1)
PERIODS = config.periods(P0, 12)
H = len(PERIODS)


def sup(sid, price, fill=0.97, lead_days=5, min_order=100.0, cap=None, drift=0.0, fill_p10=None):
    p = price * (1 + drift * np.arange(H) / (H - 1))
    return P.SupplierInput(
        supplier_id=sid,
        name=sid,
        nominal_lead_days=lead_days,
        min_order=min_order,
        price_p10=p * 0.97,
        price_p50=p,
        price_p90=p * 1.03,
        fill_p10=np.full(H, fill if fill_p10 is None else fill_p10),
        fill_p50=np.full(H, fill),
        capacity_period=cap,
    )


def mat(shelf=12, hold=0.3, unit="kg"):
    return refdata.Material("x", "Test material", unit, "000000", "test", shelf, hold, 100.0, 1.0)


def plan(suppliers, need=100.0, stock=0.0, m=None, need90=None, window=H):
    n50 = np.full(H, need) if np.isscalar(need) else np.asarray(need, float)
    n90 = n50 * 1.0 if need90 is None else need90
    return P.plan_material(m or mat(), PERIODS, n50, n90, stock, np.zeros(H), suppliers, window_periods=window)


# --------------------------------------------------------------------------- needs
def test_needs_bom_and_units():
    fc = pd.DataFrame({"series_id": ["a"], "period": [P0], "p10": [900.0], "p50": [1000.0], "p90": [1100.0]})
    n = material_needs(fc).set_index("material_id")  # 1000 t of biscuit -> kg of each material
    e = bom.edges_from_csv().set_index(["output_code", "input_code"])["ratio"]
    path = e[("choc_hazelnut_biscuit", "shell")] * e[("shell", "wheat_flour")]
    assert n.loc["wheat_flour", "need_p50"] == pytest.approx(1000 * path * 1000)
    assert n.loc["wheat_flour", "need_p50"] == pytest.approx(325_000)
    assert n.loc["hazelnuts", "need_p90"] == pytest.approx(1100 * 52)
    assert n.loc["palm_oil", "need_p50"] == pytest.approx(1000 * (98 + 81.8))
    assert set(n.index) == {m.material_id for m in refdata.materials()}


def test_total_quantile_aggregation_in_quadrature():
    fc = pd.DataFrame(
        {
            "series_id": ["a", "b"],
            "period": [P0, P0],
            "p10": [70.0, 170.0],
            "p50": [100.0, 200.0],
            "p90": [130.0, 240.0],
        }
    )
    t = aggregate_demand(fc).iloc[0]
    assert t.p50 == 300
    assert t.p90 == pytest.approx(300 + math.sqrt(30**2 + 40**2))
    assert t.p10 == pytest.approx(300 - math.sqrt(30**2 + 30**2))


# --------------------------------------------------------------------------- lead time / stock
def test_lead_days_round_to_periods():
    assert P.lead_periods(5) == 0  # delivered within the month
    assert P.lead_periods(20) == 1
    assert P.lead_periods(35) == 1
    assert P.lead_periods(50) == 2


def test_no_order_when_stock_covers_horizon():
    r = plan([sup("a", 1.0)], need=100, stock=100 * 40)
    assert r["all_orders"] == []
    assert (r["periodic"]["projected_stock"] > 0).all()


def test_projected_stock_stays_above_safety_stock_after_frozen_zone():
    r = plan([sup("a", 1.0, lead_days=35)], need=100, stock=150, need90=np.full(H, 130.0))
    w = r["periodic"]
    reachable = w.index >= 1
    assert (w.loc[reachable, "projected_stock"] >= w.loc[reachable, "safety_stock"] - 1e-6).all()
    assert w["safety_stock"].iloc[0] > 0  # demand uncertainty -> SS
    first = r["all_orders"][0]
    assert first["order_period"] >= P0
    assert first["delivery_period"] == config.add_periods(first["order_period"], 1)


def test_frozen_zone_shortfall_is_reported():
    r = plan([sup("a", 1.0, lead_days=35)], need=100, stock=0)
    assert r["context"]["shortfall_total"] >= 100 and r["context"]["first_shortfall_period"] == P0.isoformat()


def test_fill_rate_grosses_up_quantity():
    r = plan([sup("a", 1.0, fill=0.8, min_order=1)], need=100, stock=0)
    o = r["all_orders"][0]
    assert o["qty"] >= o["details"]["net_need"] / 0.8 - 1e-6
    assert o["details"]["expected_delivered"] == pytest.approx(o["qty"] * 0.8, rel=1e-3)


# --------------------------------------------------------------------------- supplier choice
def test_supplier_switch_when_cheapest_has_low_availability():
    r = plan([sup("cheap", 8.0, fill=0.45), sup("reliable", 11.0, fill=0.95)], need=100, stock=0)
    assert r["all_orders"]
    assert {o["supplier_id"] for o in r["all_orders"]} == {"reliable"}
    assert all(o["reason_code"] in ("supplier_switch", "forward_buy") for o in r["all_orders"])


def test_cheapest_reliable_supplier_preferred():
    r = plan([sup("cheap", 8.0, fill=0.95), sup("dear", 11.0, fill=0.97)], need=100, stock=0)
    assert {o["supplier_id"] for o in r["all_orders"]} == {"cheap"}
    assert all(o["reason_code"] in ("replenish", "safety_stock") for o in r["all_orders"])


def test_capacity_cap_spills_to_second_supplier():
    r = plan([sup("a", 1.0, cap=50.0, min_order=10), sup("b", 1.2, min_order=10)], need=100, stock=0)
    qa = [o["qty"] for o in r["all_orders"] if o["supplier_id"] == "a"]
    assert qa and max(qa) <= 50 + 1e-6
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
    m = mat(shelf=3, hold=0.1)
    r = plan([sup("a", 10.0, drift=0.6)], need=100, stock=0, m=m)
    assert P.cover_periods(m) == 1
    fbs = [o for o in r["all_orders"] if o["reason_code"] == "forward_buy"]
    assert fbs
    for o in fbs:
        assert o["details"]["total_cover_months"] <= m.shelf_life_months - 1
        assert o["qty"] * 0.97 <= 100 * (m.shelf_life_months - 1 - P.cover_periods(m)) + P.LOT["kg"]


def test_forward_buy_capped_by_capacity():
    r = plan([sup("a", 10.0, drift=0.6, cap=150.0, min_order=10)], need=100, stock=0)
    by_period = {}
    for o in r["all_orders"]:
        if o["supplier_id"] == "a":
            by_period[o["order_period"]] = by_period.get(o["order_period"], 0) + o["qty"]
    assert max(by_period.values()) <= 150 + 1e-6


# --------------------------------------------------------------------------- budget
def test_budget_trims_forward_buys_only():
    r = plan([sup("a", 10.0, drift=0.30)], need=100, stock=0)
    orders = [dict(o, details=dict(o["details"])) for o in r["orders"]]
    first = min(o["order_period"] for o in orders)
    base = sum(o["expected_cost"] for o in orders if o["order_period"] == first and o["reason_code"] != "forward_buy")
    assert any(o["reason_code"] == "forward_buy" and o["order_period"] == first for o in orders)
    cap = base + 500
    out = P.apply_budget(orders, cap)
    first_orders = [o for o in out if o["order_period"] == first]
    assert sum(o["expected_cost"] for o in first_orders) <= cap + 1e-6
    assert sum(o["expected_cost"] for o in first_orders if o["reason_code"] != "forward_buy") == pytest.approx(base)


def test_budget_never_cuts_replenishment():
    r = plan([sup("a", 10.0)], need=100, stock=0)
    out = P.apply_budget([dict(o, details=dict(o["details"])) for o in r["orders"]], 1.0)
    assert len(out) == len(r["orders"])
    assert all("budget_exceeded_eur" in o["details"] for o in out)


def test_window_limits_proposals():
    r = plan([sup("a", 1.0)], need=100, stock=0, window=2)
    assert r["orders"] and all(o["order_period"] < config.add_periods(P0, 2) for o in r["orders"])
    assert len(r["all_orders"]) >= len(r["orders"])
