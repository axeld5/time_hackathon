"""
Publish a plan: persist what `build_plan` computed so the API only reads it (docs/API_CONTRACT.md, plans).

- `plans`: one row (scope, decision period, horizon, supporting forecast runs, inventory snapshot date);
- `plan_requirements`: gross requirement of every BOM input caused by each output (finished good and
  intermediates) per period, P50/P90, in the input's unit;
- `plan_inventory_projections`: per purchased material and period, needs, incoming supply, receipts the
  plan schedules, safety stock, projected stock, shortfall and cover;
- `plan_risks`: procurement risks with a level and an explanation (rules below).

Risk rules (per purchased material; thresholds are the ones the dashboard used):
- shortage: projected shortfall despite the plan; high inside the proposal window, medium after it
  (later orders are re-planned next month);
- unmet_need: the suppliers' capacity cannot cover the net need (high);
- no_reliable_supplier: no supplier with a forecast availability >= FILL_HIGH (high);
- supplier_availability: a supplier's near-term availability < FILL_HIGH (high) or < FILL_MEDIUM (medium);
- price_increase: a supplier's P50 price path rises more than PRICE_TREND_RISK % over the horizon (medium);
- late_delivery: an order cannot arrive when needed (medium);
- event: a verified external event adjusted the inputs of the material's proposals (medium).
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime
from enum import StrEnum

import numpy as np
import pandas as pd

from .. import config, db, refdata
from . import bom
from .needs import aggregate_demand
from .procurement import PROPOSAL_WINDOW_PERIODS, SupplierInput

FILL_HIGH, FILL_MEDIUM = 0.70, 0.85
PRICE_TREND_RISK = 15.0  # % over the horizon
NEAR = 3  # periods averaged for near-term availability and cover


class RiskKind(StrEnum):
    SHORTAGE = "shortage"
    UNMET_NEED = "unmet_need"
    NO_RELIABLE_SUPPLIER = "no_reliable_supplier"
    SUPPLIER_AVAILABILITY = "supplier_availability"
    PRICE_INCREASE = "price_increase"
    LATE_DELIVERY = "late_delivery"
    EVENT = "event"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


PLAN_TABLES = ("plans", "plan_requirements", "plan_inventory_projections", "plan_risks")


# --------------------------------------------------------------------------- requirements
def requirements(plan_id: str, plan: dict) -> pd.DataFrame:
    periods = plan["periods"]
    total = aggregate_demand(plan["demand"]).set_index("period").reindex(periods).fillna(0.0)
    edges = bom.load_edges()
    root = config.PRODUCT_ID
    p50 = bom.explode({root: total["p50"].to_numpy()}, edges, leaves_only=False)
    p90 = bom.explode({root: total["p90"].to_numpy()}, edges, leaves_only=False)
    units = _units()
    frames = []
    for out, inp, ratio in zip(edges["output_code"], edges["input_code"], edges["ratio"]):
        if out not in p50:
            continue
        to_unit = units.get(inp, config.PRODUCT_UNIT)
        frames.append(
            pd.DataFrame(
                {
                    "plan_id": plan_id,
                    "output_product_id": out,
                    "product_id": inp,
                    "period": periods,
                    "qty_p50": refdata.convert(p50[out] * float(ratio), config.PRODUCT_UNIT, to_unit),
                    "qty_p90": refdata.convert(p90[out] * float(ratio), config.PRODUCT_UNIT, to_unit),
                    "unit": to_unit,
                }
            )
        )
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _units() -> dict[str, str]:
    df = db.query_df("SELECT item_code, unit FROM {db}.items FINAL")
    return dict(zip(df["item_code"], df["unit"]))


# --------------------------------------------------------------------------- inventory projections
def projections(plan_id: str, plan: dict) -> pd.DataFrame:
    frames = []
    for material_id, mp in plan["plans"].items():
        per = mp["periodic"]
        if per.empty:
            continue
        existing = np.asarray(plan["incoming"].get(material_id, np.zeros(len(per))), float)[: len(per)]
        need = per["need_p50"].to_numpy(float)
        proj = per["projected_stock"].to_numpy(float)
        cover = []
        for t in range(len(per)):
            avg = float(np.mean(need[t + 1 : t + 1 + NEAR])) if t + 1 < len(need) else float(need[t])
            cover.append(round(proj[t] / avg, 2) if avg > 0 else None)
        frames.append(
            pd.DataFrame(
                {
                    "plan_id": plan_id,
                    "product_id": material_id,
                    "period": per["period"].to_numpy(),
                    "need_p50": need,
                    "need_p90": per["need_p90"].to_numpy(float),
                    "incoming_qty": existing,
                    "planned_qty": (per["incoming"].to_numpy(float) - existing).clip(min=0),
                    "safety_stock": per["safety_stock"].to_numpy(float),
                    "projected_qty": proj,
                    "shortfall_qty": per["shortfall"].to_numpy(float),
                    "cover_months": pd.array(cover, dtype="Float64"),
                    "unit": mp["context"]["unit"],
                }
            )
        )
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


# --------------------------------------------------------------------------- risks
def _trend_pct(a: np.ndarray) -> float:
    a = np.asarray(a, float)
    if len(a) < 2 or not np.isfinite(a).all():
        return 0.0
    k = 2 if len(a) >= 4 else 1
    base = float(np.mean(a[:k]))
    return float((np.mean(a[-k:]) / base - 1) * 100) if base else 0.0


def _near_fill(si: SupplierInput) -> float:
    n = min(NEAR, len(si.fill_p50))
    return float(np.mean(si.fill_p50[:n])) if n else 1.0


def material_risks(material: refdata.Material, mp: dict, orders: list[dict], periods: list[date]) -> list[dict]:
    """Risks of one material from its plan (`plan_material` output + its suppliers)."""
    out: list[dict] = []
    unit = material.unit
    sup_names = {s.supplier_id: s.name for s in refdata.suppliers()}

    def add(kind: RiskKind, level: RiskLevel, message: str, supplier_id: str = "", period: date | None = None):
        out.append({"kind": kind, "level": level, "message": message, "supplier_id": supplier_id, "period": period})

    per = mp["periodic"]
    short = per[per["shortfall"] > 1e-6]
    if len(short):
        first = short.iloc[0]
        in_window = periods.index(first["period"]) < PROPOSAL_WINDOW_PERIODS
        add(
            RiskKind.SHORTAGE,
            RiskLevel.HIGH if in_window else RiskLevel.MEDIUM,
            f"shortage expected from {first['period']:%B %Y} despite the plan "
            f"({short['shortfall'].sum():,.0f} {unit} missing over the horizon)",
            period=first["period"],
        )
    unmet = mp["context"].get("unmet_need", 0.0)
    if unmet > 1e-6:
        add(RiskKind.UNMET_NEED, RiskLevel.HIGH, f"supplier capacity leaves {unmet:,.0f} {unit} uncovered")

    sis: list[SupplierInput] = mp.get("suppliers", [])
    fills = {si.supplier_id: _near_fill(si) for si in sis}
    if sis and not any(f >= FILL_HIGH for f in fills.values()):
        add(
            RiskKind.NO_RELIABLE_SUPPLIER,
            RiskLevel.HIGH,
            f"no supplier with a forecast availability >= {FILL_HIGH:.0%}",
        )
    for si in sis:
        name = sup_names.get(si.supplier_id, si.supplier_id)
        f = fills[si.supplier_id]
        if f < FILL_MEDIUM:
            level = RiskLevel.HIGH if f < FILL_HIGH else RiskLevel.MEDIUM
            add(
                RiskKind.SUPPLIER_AVAILABILITY,
                level,
                f"{name}: forecast availability {f:.0%} of normal",
                si.supplier_id,
            )
        trend = _trend_pct(si.price_p50)
        if trend > PRICE_TREND_RISK:
            add(
                RiskKind.PRICE_INCREASE,
                RiskLevel.MEDIUM,
                f"{name}: price forecast {trend:+.0f} % over the horizon",
                si.supplier_id,
            )

    for o in mp.get("all_orders", []):
        if o.get("late"):
            add(
                RiskKind.LATE_DELIVERY,
                RiskLevel.MEDIUM,
                f"order to {sup_names.get(o['supplier_id'], o['supplier_id'])} arrives late ({o['delivery_period']:%B %Y})",
                o["supplier_id"],
                o["delivery_period"],
            )
            break
    events = {e["name"]: e for o in orders if o["material_id"] == material.material_id for e in o.get("events", [])}
    for e in events.values():
        eff = "availability" if e["effect"] == "supply" else "price"
        add(RiskKind.EVENT, RiskLevel.MEDIUM, f"event {e['name']} ({e['source_url']}): {eff} adjusted as a scenario")
    return out


def risks(plan_id: str, plan: dict) -> pd.DataFrame:
    rows = []
    mats = refdata.materials_by_id()
    for material_id, mp in plan["plans"].items():
        for r in material_risks(mats[material_id], mp, plan["orders"], plan["periods"]):
            key = f"{plan_id}|{material_id}|{r['supplier_id']}|{r['kind']}"
            rows.append(
                {
                    "plan_id": plan_id,
                    "risk_id": "R-" + hashlib.sha1(key.encode()).hexdigest()[:12],
                    "product_id": material_id,
                    **{**r, "kind": r["kind"].value, "level": r["level"].value},
                }
            )
    df = pd.DataFrame(
        rows, columns=["plan_id", "risk_id", "product_id", "supplier_id", "kind", "level", "period", "message"]
    )
    return df.drop_duplicates("risk_id")


# --------------------------------------------------------------------------- publish
def plan_row(plan_id: str, decision: date, plan: dict, proposals: pd.DataFrame, created_at: datetime) -> pd.DataFrame:
    site = next(s for s in config.SITES if s.site_id == config.MAIN_SITE)
    return pd.DataFrame(
        [
            {
                "plan_id": plan_id,
                "company_id": site.company_id,
                "site_id": site.site_id,
                "product_id": config.PRODUCT_ID,
                "decision_period": decision,
                "horizon_months": len(plan["periods"]),
                "forecast_run_ids": sorted(plan.get("forecast_run_ids", [])),
                "inventory_as_of": plan.get("inventory_as_of", config.HISTORY_END),
                "proposal_count": len(proposals),
                "expected_cost_eur": float(proposals["expected_cost"].sum()) if len(proposals) else 0.0,
                "created_at": created_at,
            }
        ]
    ).astype({"horizon_months": "uint16", "proposal_count": "uint32"})


def frames(plan_id: str, decision: date, plan: dict, proposals: pd.DataFrame, created_at: datetime) -> dict:
    return {
        "plans": plan_row(plan_id, decision, plan, proposals, created_at),
        "plan_requirements": requirements(plan_id, plan),
        "plan_inventory_projections": projections(plan_id, plan),
        "plan_risks": risks(plan_id, plan),
    }


def write(plan_id: str, decision: date, plan: dict, proposals: pd.DataFrame, created_at: datetime) -> dict:
    """Persist the plan's results; the `plans` row goes last so a reader never sees a half-written plan."""
    out = frames(plan_id, decision, plan, proposals, created_at)
    for name in PLAN_TABLES[1:]:
        db.insert_df(name, out[name])
    db.insert_df("plans", out["plans"])
    return out
