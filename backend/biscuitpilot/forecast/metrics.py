"""Forecast metrics. All functions ignore positions where the actual (or a prediction) is NaN."""

from __future__ import annotations

import numpy as np


def _clean(*arrays):
    arrs = [np.asarray(a, dtype=float).ravel() for a in arrays]
    mask = np.ones_like(arrs[0], dtype=bool)
    for a in arrs:
        mask &= np.isfinite(a)
    return [a[mask] for a in arrs]


def wape(actual, pred) -> float:
    """Weighted absolute percentage error: sum|a - p| / sum|a| (pooled over all points)."""
    a, p = _clean(actual, pred)
    denom = np.abs(a).sum()
    if len(a) == 0 or denom == 0:
        return float("nan")
    return float(np.abs(a - p).sum() / denom)


def bias(actual, pred) -> float:
    """Signed relative bias: sum(p - a) / sum|a|. Positive = over-forecast."""
    a, p = _clean(actual, pred)
    denom = np.abs(a).sum()
    if len(a) == 0 or denom == 0:
        return float("nan")
    return float((p - a).sum() / denom)


def coverage(actual, p10, p90) -> float:
    """Share of actuals inside [P10, P90] (nominal 0.8)."""
    a, lo, hi = _clean(actual, p10, p90)
    if len(a) == 0:
        return float("nan")
    return float(((a >= lo) & (a <= hi)).mean())


def summarize(actual, p10, p50, p90) -> dict:
    return {"wape": wape(actual, p50), "bias": bias(actual, p50), "coverage": coverage(actual, p10, p90)}
