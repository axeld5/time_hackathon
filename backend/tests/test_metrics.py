import math

import numpy as np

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
