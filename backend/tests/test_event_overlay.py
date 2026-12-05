"""Event overlay (prescribe/events.py): pure rules, no database."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pytest

from biscuitpilot.discover import verify
from biscuitpilot.prescribe import events
from biscuitpilot.prescribe.procurement import SupplierInput

DECISION = date(2026, 11, 1)
PERIODS = [date(2026, 11, 1), date(2026, 12, 1), date(2027, 1, 1), date(2027, 2, 1)]


@dataclass
class Sup:
    supplier_id: str
    material_id: str
    country: str


SUPS = [
    Sup("hazelnuts__TR", "hazelnuts", "TR"),
    Sup("hazelnuts__GE", "hazelnuts", "GE"),
    Sup("sugar__FR", "sugar", "FR"),
]


@pytest.fixture(autouse=True)
def _countries(monkeypatch):
    names = {"TR": "Turkey", "GE": "Georgia", "FR": "France"}
    monkeypatch.setattr(events.refdata, "countries", lambda: {k: {"name": v} for k, v in names.items()})


def sig(**kw) -> events.Signal:
    base = dict(
        signal_id="s",
        name="crop_damage",
        kind="supply_shock",
        start_period=date(2026, 8, 1),
        end_period=date(2027, 8, 1),
        value=0.3,
        scope="hazelnuts",
        announced_on=date(2026, 10, 29),
        source_url="https://example.org/a",
        verification_status="verified",
    )
    base.update(kw)
    return events.Signal(**base)


def si(sid, fill=0.9, price=10.0) -> SupplierInput:
    n = len(PERIODS)
    return SupplierInput(
        supplier_id=sid,
        name=sid,
        nominal_lead_days=10,
        min_order=0,
        price_p10=np.full(n, price * 0.9),
        price_p50=np.full(n, price),
        price_p90=np.full(n, price * 1.1),
        fill_p10=np.full(n, fill * 0.8),
        fill_p50=np.full(n, fill),
        capacity_period=1000.0,
    )


def test_scope_material_narrowed_to_named_country():
    s = sig(name="georgian_hazelnut_crop_damage", description="Georgia's crop cut by 20%")
    assert events.target_suppliers(s, SUPS) == ["hazelnuts__GE"]


def test_scope_material_without_country_hits_all_its_suppliers():
    assert events.target_suppliers(sig(), SUPS) == ["hazelnuts__TR", "hazelnuts__GE"]


def test_scope_supplier_and_all():
    assert events.target_suppliers(sig(scope="sugar__FR"), SUPS) == ["sugar__FR"]
    assert len(events.target_suppliers(sig(scope="all"), SUPS)) == 3


def test_announced_after_decision_not_applied():
    (a,) = events.evaluate([sig(announced_on=date(2026, 11, 26))], DECISION, PERIODS, SUPS)
    assert a.status == "announced_after_decision"
    (a,) = events.evaluate([sig(source_published=date(2026, 11, 21))], DECISION, PERIODS, SUPS)
    assert a.status == "announced_after_decision"
    (a,) = events.evaluate([sig(announced_on=DECISION)], DECISION, PERIODS, SUPS)
    assert a.status == "applied"


def test_unverified_not_applied():
    (a,) = events.evaluate([sig(verification_status="unverified")], DECISION, PERIODS, SUPS)
    assert a.status == "not_verified"
    inputs = {"hazelnuts": [si("hazelnuts__TR")]}
    assert events.apply_overlay(inputs, [a], PERIODS) == {}
    assert np.allclose(inputs["hazelnuts"][0].fill_p50, 0.9)


def test_outside_horizon_and_no_effect():
    a, b = events.evaluate([sig(end_period=date(2026, 10, 1)), sig(kind="event")], DECISION, PERIODS, SUPS)
    assert (a.status, b.status) == ("outside_horizon", "no_effect")
    (c,) = events.evaluate([sig(kind="demand", effect="supply")], DECISION, PERIODS, SUPS)  # reviewer override
    assert c.status == "applied"


def test_value_scaling_supply_and_months():
    s = sig(start_period=date(2026, 12, 1), end_period=date(2027, 1, 1), value=0.25)
    applied = events.evaluate([s], DECISION, PERIODS, SUPS)
    inputs = {"hazelnuts": [si("hazelnuts__TR"), si("hazelnuts__GE")]}
    by_sup = events.apply_overlay(inputs, applied, PERIODS)
    assert set(by_sup) == {"hazelnuts__TR", "hazelnuts__GE"}
    np.testing.assert_allclose(inputs["hazelnuts"][0].fill_p50, [0.9, 0.675, 0.675, 0.9])
    assert inputs["hazelnuts"][0].capacity_period == pytest.approx(750.0)


def test_on_off_value_uses_default_and_price_effect():
    s = sig(kind="price", value=1.0, scope="hazelnuts__TR")
    assert s.magnitude == events.DEFAULT_EFFECT
    inputs = {"hazelnuts": [si("hazelnuts__TR"), si("hazelnuts__GE")]}
    events.apply_overlay(inputs, events.evaluate([s], DECISION, PERIODS, SUPS), PERIODS)
    np.testing.assert_allclose(inputs["hazelnuts"][0].price_p50, 10 * (1 + events.DEFAULT_EFFECT))
    np.testing.assert_allclose(inputs["hazelnuts"][1].price_p50, 10.0)
    assert np.allclose(inputs["hazelnuts"][0].fill_p50, 0.9)


def test_tag_orders(monkeypatch):
    monkeypatch.setattr(events.refdata, "suppliers", lambda: SUPS)
    s = sig(name="georgian_hazelnut_crop_damage", description="Georgia")
    applied = events.evaluate([s], DECISION, PERIODS, SUPS)
    by_sup = events.apply_overlay({"hazelnuts": [si("hazelnuts__GE")]}, applied, PERIODS)
    orders = [
        {"material_id": "hazelnuts", "supplier_id": "hazelnuts__TR"},
        {"material_id": "sugar", "supplier_id": "sugar__FR"},
    ]
    events.tag_orders(orders, by_sup, applied)
    assert orders[0]["event_adjusted"] and orders[0]["events"][0]["source_url"] == "https://example.org/a"
    assert orders[0]["events"][0]["announced_on"] == "2026-10-29"
    assert not orders[1]["event_adjusted"] and orders[1]["events"] == []


def test_verify_check_page():
    raw = (
        '<html><script type="application/ld+json">{"datePublished":"2026-10-29T05:00:00Z"}</script>'
        "<body>Georgian hazelnut crop shrinks</body></html>"
    )
    ok = verify.check("georgian_hazelnut_crop_damage", date(2026, 10, 29), 200, raw)
    assert ok["status"] == "verified" and ok["source_published"] == date(2026, 10, 29)
    old = verify.check(
        "georgian_hazelnut_crop_damage", date(2026, 10, 29), 200, raw.replace("2026-10-29", "2023-12-18")
    )
    assert old["status"] == "unverified"
    assert verify.check("georgian_hazelnut_crop_damage", date(2026, 10, 29), 404, "")["status"] == "unverified"
    off = verify.check("red_sea_shipping", date(2026, 10, 29), 200, raw)
    assert off["status"] == "unverified"
