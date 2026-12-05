from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from biscuitpilot import config
from biscuitpilot.forecast import features

D = date(2025, 3, 3)
H = 26


def test_available_variables(loaded_db):
    names = {v["name"] for v in features.available_variables("demand", D)}
    assert {"christmas_season", "temperature_quimper", "festival_cornouaille"} <= names
    assert "cocoa_index" not in names                       # not a demand variable
    price = {v["name"] for v in features.available_variables("price", D)}
    assert {"cocoa_index", "sugar_index", "wheat_index"} <= price


def test_external_signals_filtered_by_announced_on(loaded_db):
    # frost announced 2025-04-14, port strike announced 2025-10-01 (after the holdout decision)
    assert "turkey_hazelnut_frost" not in {v["name"] for v in features.available_variables("price", D)}
    at_holdout = {v["name"] for v in features.available_variables("price", config.HOLDOUT_DECISION)}
    assert "turkey_hazelnut_frost" in at_holdout
    assert "port_strike_france" not in at_holdout
    assert "port_strike_france" in {v["name"] for v in features.available_variables("price", date(2025, 10, 6))}
    with pytest.raises(ValueError):
        features.build_inputs("price", ["port_strike_france"], config.HOLDOUT_DECISION, H)


def test_build_inputs_shapes(loaded_db):
    x = features.build_inputs("demand", ["christmas_season", "gms_promo", "temperature_quimper", "rain_quimper"], D, H)
    B, T = len(config.CHANNELS), (D - config.HISTORY_START).days // 7
    assert x["series_ids"] == list(config.CHANNELS)
    assert x["context"].shape == (B, 1, T)
    assert x["past_covariates"].shape == (B, 2, T)
    assert x["known_covariates"].shape == (B, 2, T + H)
    assert x["actuals"].shape == (B, H)
    assert len(x["history_index"]) == T and len(x["future_index"]) == H
    assert x["history_index"][-1] == pd.Timestamp(D - timedelta(weeks=1))
    assert x["future_index"][0] == pd.Timestamp(D)
    assert np.isfinite(x["past_covariates"]).all() and np.isfinite(x["known_covariates"]).all()


def test_history_only_has_no_covariates(loaded_db):
    x = features.build_inputs("delay", [], D, H)
    assert x["past_covariates"] is None and x["known_covariates"] is None
    assert x["context"].shape[0] == len(config.SUPPLIERS)


def test_context_is_strictly_before_decision_and_actuals_after(loaded_db):
    x = features.build_inputs("demand", [], D, H)
    y = features.target_frame("demand", config.HISTORY_START, D + timedelta(weeks=H))
    hist = y[y.index < pd.Timestamp(D)][x["series_ids"]].to_numpy().T
    fut = y[y.index >= pd.Timestamp(D)][x["series_ids"]].to_numpy().T
    np.testing.assert_allclose(x["context"][:, 0, :], hist.astype(np.float32), rtol=1e-6)
    np.testing.assert_allclose(x["actuals"], fut)


def test_past_covariates_never_read_beyond_decision(loaded_db, monkeypatch):
    seen = []
    real = features.db.query_df

    def spy(sql, params=None):
        seen.append((sql, dict(params or {})))
        return real(sql, params)

    monkeypatch.setattr(features.db, "query_df", spy)
    x = features.build_inputs("demand", ["temperature_quimper", "social_mentions"], D, H)
    cuts = [p["cut"] for s, p in seen if "weekly_features" in s and "cut" in p]
    assert cuts and all(c <= D for c in cuts)
    assert x["past_covariates"].shape[-1] == len(x["history_index"])
    # raw reader: nothing at or after the decision week
    full = x["history_index"].append(x["future_index"])
    raw = features._weekly_feature("temperature_quimper", full, D)
    assert np.isnan(raw[len(x["history_index"]):]).all()
    assert np.isfinite(raw[: len(x["history_index"])]).all()


def test_monthly_index_published_one_month_later(loaded_db):
    idx = features.history_index(D)
    v = features._monthly_index("cocoa_index", idx, D)
    raw = features.db.query_df("SELECT month, value FROM {db}.real_indices WHERE index_id = 'cocoa_index' ORDER BY month")
    raw["month"] = pd.to_datetime(raw["month"])
    # the last context week (2025-02-24) may only use January 2025 (published 2025-02-01)
    jan = raw[raw["month"] == pd.Timestamp("2025-01-01")]["value"].iloc[0]
    assert v[-1] == pytest.approx(jan)


def test_signal_scope_applies_to_the_right_series(loaded_db):
    x = features.build_inputs("price", ["turkey_hazelnut_frost"], config.HOLDOUT_DECISION, H)
    k = x["known_covariates"][:, 0, :]
    hazel = [i for i, s in enumerate(x["series_ids"]) if config.SUPPLIERS_BY_ID[s].material_id == "noisettes"]
    others = [i for i in range(len(x["series_ids"])) if i not in hazel]
    assert k[hazel].sum() > 0 and k[others].sum() == 0
