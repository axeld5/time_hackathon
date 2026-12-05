from datetime import date

import numpy as np
import pandas as pd
import pytest

from biscuitpilot import config, refdata
from biscuitpilot.forecast import features

D = date(2025, 9, 1)          # last validation fold
H = config.HORIZON


def test_available_variables(loaded_db):
    names = {v["name"] for v in features.available_variables("demand", D)}
    assert {"weekdays", "working_days_fr", "fr_bakery_index", "de_biscuit_index"} <= names
    assert "fr_food_index" not in names                     # no data for it in the fixture
    assert "cocoa_price" not in names                       # not a demand variable
    price = {v["name"] for v in features.available_variables("price", D)}
    assert "cocoa_price" in price and "weekdays" not in price


def test_external_signals_filtered_by_announced_on(loaded_db):
    # frost announced 2025-04-14; port strike announced 2026-04-01 (after the holdout decision)
    early = date(2025, 3, 1)
    assert "hazelnut_frost" not in {v["name"] for v in features.available_variables("price", early)}
    at_holdout = {v["name"] for v in features.available_variables("price", config.HOLDOUT_DECISION)}
    assert "hazelnut_frost" in at_holdout
    assert "port_strike" not in at_holdout
    assert "port_strike" in {v["name"] for v in features.available_variables("price", date(2026, 5, 1))}
    with pytest.raises(ValueError):
        features.build_inputs("price", ["port_strike"], config.HOLDOUT_DECISION, H)


def test_build_inputs_shapes_demand(loaded_db):
    x = features.build_inputs("demand", ["weekdays", "working_days_fr", "fr_bakery_index"], D, H)
    T = config.periods_between(config.HISTORY_START, D)                  # company data: no lag
    assert x["series_ids"] == list(config.CHANNELS)
    assert x["n_nowcast"] == 0
    assert x["context"].shape == (1, 1, T)
    assert x["past_covariates"].shape == (1, 1, T)
    assert x["known_covariates"].shape == (1, 2, T + H)
    assert x["actuals"].shape == (1, H)
    assert x["history_index"][-1] == pd.Timestamp(config.add_periods(D, -1))
    assert x["scored_index"][0] == pd.Timestamp(D) and len(x["scored_index"]) == H
    assert np.isfinite(x["past_covariates"]).all() and np.isfinite(x["known_covariates"]).all()


def test_publication_lag_for_import_targets(loaded_db):
    lag = config.target_lag("volume")
    assert lag == 2
    x = features.build_inputs("volume", ["weekdays"], D, H)
    cut = config.add_periods(D, -lag)
    T = config.periods_between(config.HISTORY_START, cut)
    B = len(refdata.suppliers()) - 1                                     # malt_extract has no flow
    assert x["context"].shape == (B, 1, T)
    assert x["history_index"][-1] == pd.Timestamp(config.add_periods(cut, -1))
    assert len(x["future_index"]) == lag + H and x["future_index"][0] == pd.Timestamp(cut)
    assert x["scored_index"][0] == pd.Timestamp(D)
    assert x["known_covariates"].shape == (B, 1, T + lag + H)
    assert x["actuals"].shape == (B, H)


def test_context_is_strictly_before_cut_and_actuals_after_decision(loaded_db):
    x = features.build_inputs("volume", [], D, H)
    cut = config.add_periods(D, -config.target_lag("volume"))
    y = features.target_frame("volume", config.HISTORY_START, config.add_periods(D, H))
    hist = y[y.index < pd.Timestamp(cut)][x["series_ids"]].to_numpy().T
    fut = y[y.index >= pd.Timestamp(D)][x["series_ids"]].to_numpy().T
    np.testing.assert_allclose(x["context"][:, 0, :], hist.astype(np.float32), rtol=1e-6)
    np.testing.assert_allclose(x["actuals"], fut)


def test_past_index_never_read_beyond_publication(loaded_db, monkeypatch):
    seen = []
    real = features.db.query_df

    def spy(sql, params=None):
        seen.append((sql, dict(params or {})))
        return real(sql, params)

    monkeypatch.setattr(features.db, "query_df", spy)
    x = features.build_inputs("demand", ["fr_bakery_index"], D, H)
    cuts = [p["cut"] for s, p in seen if "real_indices" in s and "cut" in p]
    assert cuts and all(c <= config.add_periods(D, -config.index_lag("FR/C107")) for c in cuts)
    raw = features._index_values("FR/C107", x["history_index"], D)
    assert np.isnan(raw[-1]) and np.isfinite(raw[-2])      # D-1 not published yet (Eurostat lag 1)


def test_signal_scope_applies_to_the_right_series(loaded_db):
    x = features.build_inputs("price", ["hazelnut_frost"], config.HOLDOUT_DECISION, H)
    k = x["known_covariates"][:, 0, :]
    sups = refdata.suppliers_by_id()
    hazel = [i for i, s in enumerate(x["series_ids"]) if sups[s].material_id == "hazelnuts"]
    others = [i for i in range(len(x["series_ids"])) if i not in hazel]
    assert hazel and k[hazel].sum() > 0 and k[others].sum() == 0
