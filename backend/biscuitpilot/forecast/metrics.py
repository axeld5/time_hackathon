"""Forecast metrics. All functions ignore positions where the actual (or a prediction) is NaN.

- wape      : point accuracy of the median, scale-free, pooled (readable: "6.5 % error").
- bias      : signed relative error of the median.
- coverage  : share of actuals inside [P10, P90] (nominal 0.8).
- wql       : weighted quantile loss over P10/P50/P90 = mean pinball loss scaled by sum|actual|.
              Scores the whole forecast distribution (what Timestral is trained on, and what matters
              when we plan purchases on P90).
- mase      : mean absolute scaled error of the median, per series, scaled by the in-sample seasonal
              naive error of that series' history, then averaged over series: comparable across series
              of very different magnitude (tonnes of biscuit vs EUR/kg vs tonnes imported). < 1 beats the
              seasonal naive baseline (season = config.SEASON_LENGTH = 12 months).
"""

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


QUANTILE_LEVELS = (0.1, 0.5, 0.9)


def pinball(actual, pred, q: float) -> float:
    """Mean pinball (quantile) loss at level q."""
    a, p = _clean(actual, pred)
    if len(a) == 0:
        return float("nan")
    d = a - p
    return float(np.mean(np.maximum(q * d, (q - 1) * d)))


def weighted_quantile_loss(actual, p10, p50, p90) -> float:
    """WQL = 2 * sum_q sum_t pinball_q / (|Q| * sum|a|), over the points where all are finite."""
    a, lo, md, hi = _clean(actual, p10, p50, p90)
    denom = np.abs(a).sum()
    if len(a) == 0 or denom == 0:
        return float("nan")
    total = 0.0
    for q, pred in zip(QUANTILE_LEVELS, (lo, md, hi)):
        d = a - pred
        total += np.maximum(q * d, (q - 1) * d).sum()
    return float(2 * total / (len(QUANTILE_LEVELS) * denom))


def _naive_scale(history: np.ndarray, season: int) -> float:
    h = np.asarray(history, dtype=float).ravel()
    h = h[np.isfinite(h)]
    s = season if len(h) > season else 1  # short history: fall back to the one-step naive
    if len(h) <= s:
        return float("nan")
    scale = float(np.mean(np.abs(h[s:] - h[:-s])))
    return scale if scale > 0 else float("nan")


def mase(actual, pred, history, season: int) -> float:
    """MASE of the median. 2-D inputs = one row per series (actual/pred: (B, H), history: (B, T)):
    each series is scaled by its own seasonal-naive in-sample error, then the series are averaged."""
    a2, p2, h2 = (np.atleast_2d(np.asarray(x, dtype=float)) for x in (actual, pred, history))
    scores = []
    for a, p, h in zip(a2, p2, h2):
        a, p = _clean(a, p)
        scale = _naive_scale(h, season)
        if len(a) and np.isfinite(scale):
            scores.append(np.mean(np.abs(a - p)) / scale)
    return float(np.mean(scores)) if scores else float("nan")


def summarize(actual, p10, p50, p90, history=None, season: int | None = None) -> dict:
    """All metrics. `history` (B, T) = each series' context before the decision, needed for MASE."""
    from .. import config

    out = {
        "wape": wape(actual, p50),
        "bias": bias(actual, p50),
        "coverage": coverage(actual, p10, p90),
        "wql": weighted_quantile_loss(actual, p10, p50, p90),
        "mase": float("nan"),
    }
    if history is not None:
        out["mase"] = mase(actual, p50, history, season or config.SEASON_LENGTH)
    return out


def context_history(inputs: dict) -> np.ndarray | None:
    """(B, T) history of the target for the MASE scale: build_inputs' full-history `scale_history` when the
    context was capped by BP_CONTEXT, else its context (B, V, T), first variate."""
    if inputs.get("scale_history") is not None:
        return np.asarray(inputs["scale_history"], dtype=float)
    ctx = inputs.get("context")
    if ctx is None:
        return None
    ctx = np.asarray(ctx, dtype=float)
    return ctx[:, 0, :] if ctx.ndim == 3 else ctx
