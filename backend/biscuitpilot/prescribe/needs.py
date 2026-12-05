"""
Material needs from the demand forecast, by back-propagating it through the bill-of-materials tree
(`biscuitpilot.bom.explode`: finished good -> semi-finished goods -> purchased materials, ratios
including losses and yields). The BOM is data (tables `items` / `bom`), never hard-coded here.

Aggregating channel quantiles into a total-demand quantile
-----------------------------------------------------------
Quantiles do not add up. For the weekly total across channels we use:

    P50_total = sum_c P50_c
    P90_total = P50_total + sqrt( sum_c (P90_c - P50_c)^2 )
    P10_total = P50_total - sqrt( sum_c (P50_c - P10_c)^2 )

i.e. each channel's upper (lower) spread is treated as a scaled standard deviation and channels as
independent, so spreads add in quadrature. This is exact for independent Gaussian channels and
lies between "fully independent" and "fully correlated" (sum of P90s) for skewed ones; it slightly
under-states the total spread when channels move together (e.g. a national promotion), which the
safety stock in procurement.py partly absorbs. Needs are linear in demand, so the same quantiles
carry through the BOM (explosion is linear in demand).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .. import bom, config


def aggregate_demand(demand_forecast: pd.DataFrame) -> pd.DataFrame:
    """Channel forecasts (series_id, week, p10, p50, p90) -> total per week (week, p10, p50, p90)."""
    if demand_forecast is None or demand_forecast.empty:
        return pd.DataFrame(columns=["week", "p10", "p50", "p90"])
    df = demand_forecast.copy()
    df["up2"] = (df["p90"] - df["p50"]).clip(lower=0) ** 2
    df["dn2"] = (df["p50"] - df["p10"]).clip(lower=0) ** 2
    g = df.groupby("week", sort=True).agg(p50=("p50", "sum"), up2=("up2", "sum"), dn2=("dn2", "sum"))
    out = pd.DataFrame({
        "week": g.index,
        "p10": (g["p50"] - np.sqrt(g["dn2"])).clip(lower=0).to_numpy(),
        "p50": g["p50"].to_numpy(),
        "p90": (g["p50"] + np.sqrt(g["up2"])).to_numpy(),
    })
    return out.reset_index(drop=True)


def material_needs(demand_forecast: pd.DataFrame) -> pd.DataFrame:
    """Demand forecast per channel -> needs per week & material.

    Input: columns series_id (channel), week, p10, p50, p90 (kg of finished biscuit).
    Output: columns week, material_id, need_p50, need_p90 (material unit: kg or unit).
    """
    total = aggregate_demand(demand_forecast)
    if total.empty:
        return pd.DataFrame(columns=["week", "material_id", "need_p50", "need_p90"])
    edges = bom.load_edges()
    root = config.PRODUCT_ID           # demand is forecast for the finished good
    p50 = bom.explode({root: total["p50"].to_numpy()}, edges)
    p90 = bom.explode({root: total["p90"].to_numpy()}, edges)
    rows = [pd.DataFrame({"week": total["week"].to_numpy(), "material_id": m,
                          "need_p50": p50[m], "need_p90": p90[m]})
            for m in sorted(p50)]
    return pd.concat(rows, ignore_index=True)
