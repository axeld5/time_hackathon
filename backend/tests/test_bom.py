"""Bill of materials as a tree: validation and back-propagation of requirements."""

import numpy as np
import pandas as pd
import pytest

from biscuitpilot.prescribe import bom


def edges(rows):
    return pd.DataFrame(rows, columns=["output_code", "input_code", "ratio"])


ITEMS = pd.DataFrame([
    {"item_code": "A", "item_type": "finished"}, {"item_code": "B", "item_type": "finished"},
    {"item_code": "S", "item_type": "semi"}, {"item_code": "T", "item_type": "semi"},
    {"item_code": "x", "item_type": "material"}, {"item_code": "y", "item_type": "material"},
])


def test_chain_ratios_multiply():
    e = edges([("A", "S", 2.0), ("S", "x", 0.5)])
    assert bom.explode({"A": 10.0}, e) == {"x": pytest.approx(10.0)}


def test_shared_subassembly_accumulates_from_all_parents():
    # A and B both use S; S is processed only after both parents pushed their requirement
    e = edges([("A", "S", 1.0), ("B", "S", 2.0), ("A", "y", 0.1), ("S", "x", 3.0), ("B", "T", 1.0),
               ("T", "x", 1.0)])
    out = bom.explode({"A": 1.0, "B": 1.0}, e)
    assert out["x"] == pytest.approx((1.0 + 2.0) * 3.0 + 1.0)
    assert out["y"] == pytest.approx(0.1)
    full = bom.explode({"A": 1.0, "B": 1.0}, e, leaves_only=False)
    assert full["S"] == pytest.approx(3.0)


def test_vector_demand_is_exploded_per_period():
    e = edges([("A", "S", 2.0), ("S", "x", 0.5)])
    np.testing.assert_allclose(bom.explode({"A": np.array([1.0, 2.0, 3.0])}, e)["x"], [1.0, 2.0, 3.0])


def test_cycle_is_rejected():
    with pytest.raises(bom.BomError, match="cycle"):
        bom.topological_order(edges([("A", "S", 1.0), ("S", "T", 1.0), ("T", "S", 1.0)]))


def test_validation_rules():
    with pytest.raises(bom.BomError, match="> 0"):
        bom.validate(edges([("A", "x", 0.0)]), ITEMS)
    with pytest.raises(bom.BomError, match="leaves"):
        bom.validate(edges([("A", "S", 1.0)]), ITEMS)          # S has no inputs but is not a material
    with pytest.raises(bom.BomError, match="unknown"):
        bom.validate(edges([("A", "zz", 1.0)]), ITEMS)
    bom.validate(edges([("A", "S", 1.0), ("S", "x", 1.0)]), ITEMS)


def test_master_data_is_valid_and_flattens_to_the_recipe():
    from biscuitpilot import refdata

    frames = bom.frames_for_db()                                  # validates
    assert set(frames) == {"items", "bom"}
    per_t = bom.unit_requirements("choc_hazelnut_biscuit", bom.edges_from_csv())
    assert set(per_t) == {m.material_id for m in refdata.materials()}   # every material reached
    kg = {k: v * 1000 for k, v in per_t.items()}                         # kg per tonne of biscuit
    assert kg["wheat_flour"] == pytest.approx(325)                       # published
    assert kg["cane_sugar"] == pytest.approx(85)                         # published
    assert kg["hazelnuts"] == pytest.approx(52)                          # published (13 % of the filling)
    # shared ingredients are summed over shell and filling
    assert kg["palm_oil"] == pytest.approx(98 + 81.8)
    assert kg["fat_reduced_cocoa"] == pytest.approx(2.5 + 29.6)
    assert kg["soy_lecithin"] == pytest.approx(0.4 + 1.75)
    assert kg["vanillin"] == pytest.approx(0.1 + 0.05)
    assert sum(kg.values()) == pytest.approx(1000)                       # 600 kg shell + 400 kg filling
    full = bom.explode({"choc_hazelnut_biscuit": 1.0}, bom.edges_from_csv(), leaves_only=False)
    assert full["shell"] == pytest.approx(0.6) and full["filling"] == pytest.approx(0.4)


def test_unit_conversion():
    from biscuitpilot import refdata

    assert refdata.convert(1.5, "t", "kg") == pytest.approx(1500)
    assert refdata.convert(250, "kg", "t") == pytest.approx(0.25)
