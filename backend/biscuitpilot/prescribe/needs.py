"""
Material needs from the demand forecast, by back-propagating it through the bill-of-materials tree
(`biscuitpilot.prescribe.bom.explode`: finished good -> shell / filling -> purchased materials; ratios are mass
fractions). The BOM is data (tables `items` / `bom`), never hard-coded here. Demand is in tonnes of
finished product; needs are converted to each material's purchase unit (kg).

Aggregating channel quantiles into a total-demand quantile
-----------------------------------------------------------
Quantiles do not add up. For the total across channels (one channel today, the rule is kept for more):

    P50_total = sum_c P50_c
    P90_total = P50_total + sqrt( sum_c (P90_c - P50_c)^2 )
    P10_total = P50_total - sqrt( sum_c (P50_c - P10_c)^2 )

i.e. each channel's upper (lower) spread is treated as a scaled standard deviation and channels as
independent, so spreads add in quadrature. Needs are linear in demand, so the same quantiles carry
through the BOM.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .. import config, refdata
from . import bom


def aggregate_demand(demand_forecast: pd.DataFrame) -> pd.DataFrame:
    """Channel forecasts (series_id, period, p10, p50, p90) -> total per period (period, p10, p50, p90)."""
    if demand_forecast is None or demand_forecast.empty:
        return pd.DataFrame(columns=["period", "p10", "p50", "p90"])
    df = demand_forecast.copy()
    df["up2"] = (df["p90"] - df["p50"]).clip(lower=0) ** 2
    df["dn2"] = (df["p50"] - df["p10"]).clip(lower=0) ** 2
    g = df.groupby("period", sort=True).agg(p50=("p50", "sum"), up2=("up2", "sum"), dn2=("dn2", "sum"))
    out = pd.DataFrame(
        {
            "period": g.index,
            "p10": (g["p50"] - np.sqrt(g["dn2"])).clip(lower=0).to_numpy(),
            "p50": g["p50"].to_numpy(),
            "p90": (g["p50"] + np.sqrt(g["up2"])).to_numpy(),
        }
    )
    return out.reset_index(drop=True)


def material_needs(demand_forecast: pd.DataFrame, edges: pd.DataFrame | None = None) -> pd.DataFrame:
    """Demand forecast per channel -> needs per period & material.

    Input: columns series_id (channel), period, p10, p50, p90 (tonnes of finished product).
    `edges`: the BOM (bom.load_edges(), read here when not given).
    Output: columns period, material_id, need_p50, need_p90 (material unit, kg).
    """
    total = aggregate_demand(demand_forecast)
    if total.empty:
        return pd.DataFrame(columns=["period", "material_id", "need_p50", "need_p90"])
    edges = bom.load_edges() if edges is None else edges
    root = config.PRODUCT_ID  # demand is forecast for the finished good
    p50 = bom.explode({root: total["p50"].to_numpy()}, edges)
    p90 = bom.explode({root: total["p90"].to_numpy()}, edges)
    mats = refdata.materials_by_id()
    rows = [
        pd.DataFrame(
            {
                "period": total["period"].to_numpy(),
                "material_id": m,
                "need_p50": refdata.convert(p50[m], config.PRODUCT_UNIT, mats[m].unit),
                "need_p90": refdata.convert(p90[m], config.PRODUCT_UNIT, mats[m].unit),
            }
        )
        for m in sorted(p50)
    ]
    return pd.concat(rows, ignore_index=True)
