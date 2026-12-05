import math

import numpy as np
import pytest

from biscuitpilot.forecast.metrics import bias, coverage, wape


def test_wape():
    assert wape([10, 10], [12, 8]) == 0.2
    assert wape([100, 0], [90, 5]) == 0.15
    assert math.isnan(wape([0, 0], [1, 1]))


def test_nan_ignored():
    assert wape([10, np.nan, 10], [12, 99, 8]) == 0.2
    assert coverage([1, np.nan], [0, 0], [2, 2]) == 1.0


def test_bias_sign():
    assert bias([10, 10], [12, 12]) == 0.2
    assert bias([10, 10], [8, 8]) == -0.2


def test_coverage():
    assert coverage([1, 5, 10, 20], [0, 0, 0, 0], [10, 10, 10, 10]) == 0.75


# ---------------------------------------------------------------- quantile loss & MASE
def test_pinball_is_asymmetric():
    from biscuitpilot.forecast import metrics as M

    # under-forecast at q=0.9 costs 0.9 per unit, over-forecast costs 0.1
    assert M.pinball([10.0], [8.0], 0.9) == pytest.approx(1.8)
    assert M.pinball([10.0], [12.0], 0.9) == pytest.approx(0.2)


def test_weighted_quantile_loss_by_hand():
    from biscuitpilot.forecast import metrics as M

    a, lo, md, hi = [10.0, 20.0], [8.0, 15.0], [10.0, 18.0], [12.0, 22.0]
    # pinball sums: q.1 -> 0.1*2 + 0.1*5 = 0.7 ; q.5 -> 0 + 0.5*2 = 1.0 ; q.9 -> 0.1*2 + 0.1*2 = 0.4
    assert M.weighted_quantile_loss(a, lo, md, hi) == pytest.approx(2 * (0.7 + 1.0 + 0.4) / (3 * 30))
    assert M.weighted_quantile_loss(a, a, a, a) == 0.0


def test_mase_scales_each_series_by_its_seasonal_naive_error():
    from biscuitpilot.forecast import metrics as M

    season = 4
    hist_small = np.tile([1.0, 2.0, 3.0, 4.0], 3) + np.repeat([0.0, 1.0, 2.0], 4)   # seasonal diff = 1
    hist_big = hist_small * 100                                                     # same shape, x100
    actual = np.array([[5.0, 6.0], [500.0, 600.0]])
    pred = np.array([[6.0, 7.0], [600.0, 700.0]])                                   # error = 1 scale unit
    # each series: MAE / naive scale = 1/1 and 100/100 -> both 1.0, i.e. scale-free
    assert M.mase(actual, pred, np.vstack([hist_small, hist_big]), season) == pytest.approx(1.0)


def test_summarize_includes_wql_and_mase_when_history_given():
    from biscuitpilot.forecast import metrics as M

    a = np.array([[10.0, 12.0]])
    m = M.summarize(a, a * 0.9, a, a * 1.1, history=np.array([[8.0, 9.0, 10.0, 11.0]]), season=2)
    assert m["wape"] == 0.0 and m["mase"] == 0.0 and m["wql"] > 0
    assert np.isnan(M.summarize(a, a, a, a)["mase"])                                # no history -> NaN
