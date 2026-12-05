"""Per-series (matched) covariates: each import flow gets the index of ITS material sector / origin
country / HS6 code, and nothing published after the decision."""

from datetime import date

import numpy as np
import pandas as pd

from biscuitpilot import config, refdata
from biscuitpilot.forecast import features

D = date(2025, 9, 1)
H = config.HORIZON
MATCHED = ["matched_sector_fr", "matched_sector_origin", "hs6_total_imports", "own_unit_price"]


def _sid(material, iso):
    return refdata.supplier_id(material, iso)


def test_nace_master_data_and_chain():
    mats = refdata.materials_by_id()
    assert all(m.nace for m in mats.values())
    assert mats["milk_powder"].nace.startswith("C105") and mats["wheat_flour"].nace.startswith("C106")
    assert refdata.nace_chain("C1061") == ["C1061", "C106", "C10"]


def test_matched_variables_are_registered_for_import_targets(loaded_db):
    vol = {v["name"] for v in features.available_variables("volume", D)}
    assert set(MATCHED) <= vol
    price = {v["name"] for v in features.available_variables("price", D)}
    assert "own_unit_price" not in price and "matched_sector_origin" in price      # price = the target itself
    assert not set(MATCHED) & {v["name"] for v in features.available_variables("demand", D)}
    assert {"fr_dairy_index", "fr_grain_mill_index"} & {v.name for v in config.BASE_VARIABLES}   # still candidates


def test_dairy_flow_gets_dairy_index_and_flour_flow_grain_mill(loaded_db):
    fr = features.matched_sources("matched_sector_fr", "volume", D)
    assert fr[_sid("milk_powder", "DE")] == "FR/C1051"
    assert fr[_sid("skimmed_milk_powder", "IT")] == "FR/C1051"
    assert fr[_sid("wheat_flour", "DE")] == "FR/C1061"
    assert fr[_sid("wheat_bran", "TR")] == "FR/C1061"
    assert fr[_sid("hazelnuts", "TR")] is None                     # no C1039 / C103 / C10 in the fixture

    origin = features.matched_sources("matched_sector_origin", "volume", D)
    assert origin[_sid("milk_powder", "DE")] == "DE/C105"         # C1051 not published in DE: parent
    assert origin[_sid("wheat_flour", "DE")] == "DE/C10"          # DE/C1061 is stale: parent of parent
    assert origin[_sid("milk_powder", "TR")] is None               # origin not covered: masked
    tot = features.matched_sources("hs6_total_imports", "volume", D)
    assert tot[_sid("hazelnuts", "TR")] == "COMEXT/080222"


def test_matched_values_differ_per_series_and_missing_rows_are_masked(loaded_db):
    x = features.build_inputs("volume", ["matched_sector_fr", "matched_sector_origin"], D, H)
    ids = x["series_ids"]
    pc = x["past_covariates"]
    assert pc.shape == (len(ids), 2, len(x["history_index"]))
    dairy, flour = ids.index(_sid("milk_powder", "DE")), ids.index(_sid("wheat_flour", "DE"))
    assert not np.allclose(pc[dairy, 0], pc[flour, 0])            # not one index for every flow
    same_material = ids.index(_sid("milk_powder", "IT"))
    np.testing.assert_allclose(pc[dairy, 0], pc[same_material, 0])  # same sector in France
    tr = ids.index(_sid("milk_powder", "TR"))
    assert np.isnan(pc[tr, 1]).all() and np.isfinite(pc[dairy, 1]).all()


def test_matched_covariates_respect_publication_lags(loaded_db, monkeypatch):
    seen = []
    real = features.db.query_df

    def spy(sql, params=None):
        seen.append((sql, dict(params or {})))
        return real(sql, params)

    monkeypatch.setattr(features.db, "query_df", spy)
    features.build_inputs("volume", MATCHED, D, H)
    cuts = {}
    for sql, p in seen:
        if "cut" in p and "ids" in p:
            key = "flows" if "supply_flows" in sql else ("comext" if "COMEXT/" in p["ids"]
                                                         else "eurostat")
            cuts.setdefault(key, set()).add(p["cut"])
    assert cuts["eurostat"] == {config.add_periods(D, -config.PUBLICATION_LAG["eurostat"])}
    assert cuts["comext"] == {config.add_periods(D, -config.PUBLICATION_LAG["comext"])}
    assert cuts["flows"] == {config.add_periods(D, -config.PUBLICATION_LAG["comext"])}


def test_matched_values_never_exceed_publication_cut(loaded_db):
    """The raw matrix over a window reaching past the decision has nothing after the cut."""
    idx = config.period_index(config.HISTORY_START, config.periods_between(config.HISTORY_START, D) + 3)
    var = config.BASE_VARIABLES_BY_NAME
    for name, lag in [("matched_sector_fr", "eurostat"), ("hs6_total_imports", "comext"),
                      ("own_unit_price", "comext")]:
        x, _ = features._per_series_matrix(var[name], features.series_ids_for("volume"), idx, D)
        last_ok = pd.Timestamp(config.add_periods(D, -1 - config.PUBLICATION_LAG[lag]))
        assert np.isnan(x[:, idx > last_ok]).all(), name
        assert np.isfinite(x[:, idx == last_ok]).any(), name
