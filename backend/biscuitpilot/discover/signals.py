"""
One rule for when an external signal (`external_signals`) may be used at a decision, shared by every
consumer: the model covariates (forecast/features.py: `bp vars`, `bp search-vars`, `bp experiment`, the
backtest's `timestral_enriched` method, the variables report) and the live event overlay
(prescribe/events.py).

A signal is usable at decision d only if
  1. `verification_status == 'verified'` (`bp verify-signals`: page found, on topic, dated), and
  2. `announced_on <= d`, and
  3. the publication date read on the source page (`source_published`), when known, is `<= d` too
     (conservative: the page we checked must have existed at the decision).
"""

from __future__ import annotations

from datetime import date

import pandas as pd

VERIFIED = "verified"


def _day(x) -> date | None:
    if x is None or x is pd.NaT or (isinstance(x, float) and x != x):
        return None
    try:
        return pd.Timestamp(x).date()
    except (TypeError, ValueError):
        return None


def status(verification_status: str | None, announced_on, source_published, decision) -> str:
    """'usable', 'not_verified' or 'announced_after_decision' (rules above). Pure."""
    if (verification_status or "") != VERIFIED:
        return "not_verified"
    d, ann, pub = _day(decision), _day(announced_on), _day(source_published)
    if ann is None or ann > d or (pub is not None and pub > d):
        return "announced_after_decision"
    return "usable"


def usable(verification_status: str | None, announced_on, source_published, decision) -> bool:
    return status(verification_status, announced_on, source_published, decision) == "usable"


def usable_mask(df: pd.DataFrame, decision) -> pd.Series:
    """Boolean mask of the usable rows of an `external_signals` frame (missing columns = not verified)."""
    if df.empty:
        return pd.Series([], dtype=bool, index=df.index)
    ver = df["verification_status"] if "verification_status" in df else pd.Series("", index=df.index)
    pub = df["source_published"] if "source_published" in df else pd.Series(None, index=df.index)
    return pd.Series(
        [usable(v, a, p, decision) for v, a, p in zip(ver, df["announced_on"], pub)], index=df.index, dtype=bool
    )
