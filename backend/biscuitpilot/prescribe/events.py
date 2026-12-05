"""
Event overlay: a prescription-side SCENARIO built from verified external signals (`external_signals`).

Why: recent events found by the H agent (crop damage, export disruption, ...) cannot be learnt by the
forecasting model (a covariate that is ~0 over all history has no estimable effect) and cannot be
validated (announced after every fold / test decision). They are therefore NOT model covariates here:
they adjust the procurement inputs of the LIVE plan, transparently, and every affected proposal is tagged.
The stored model forecasts are never modified.

Rules (generic, nothing specific to any event):
1. Usable signal: verification_status == 'verified' AND announced_on <= decision AND (the source page's
   publication date, when known, <= decision) -- discover/signals.py, the same rule as for the model
   covariates. Unverified signals are shown but never applied.
2. Overlap: [start_period, end_period] intersects the planning horizon; the adjustment applies only to the
   horizon months inside that window.
3. Effect (`effect` column if set by the reviewer, else from `kind`):
     supply_shock / supply / logistics -> 'supply'   availability x (1 - m)
     price                             -> 'price'    price P10/P50/P90 x (1 + m)
     anything else ('event', 'demand') -> 'none'     shown, not applied
   with m = value when 0 < value < 1 (a relative effect), else DEFAULT_EFFECT (on/off event).
4. Scope: a supplier_id -> that supplier; a material_id -> the suppliers of that material, narrowed to the
   suppliers whose country is named in the signal (name + description), if any; 'all' -> every supplier.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from .. import refdata
from ..discover import signals as signal_rule

DEFAULT_EFFECT = 0.30  # on/off event without a stated size: -30 % availability / +30 % price
EFFECT_BY_KIND = {"supply_shock": "supply", "supply": "supply", "logistics": "supply", "price": "price"}
SCENARIO_LABEL = "event scenario (prescription-side adjustment, model forecast unchanged)"


@dataclass
class Signal:
    signal_id: str
    name: str
    kind: str
    start_period: date
    end_period: date
    value: float
    scope: str
    announced_on: date
    source_url: str
    description: str = ""
    verification_status: str = "unverified"
    verification_note: str = ""
    source_published: date | None = None
    effect: str = ""

    @property
    def resolved_effect(self) -> str:
        return self.effect or EFFECT_BY_KIND.get(self.kind, "none")

    @property
    def magnitude(self) -> float:
        v = float(self.value or 0.0)
        return v if 0.0 < v < 1.0 else DEFAULT_EFFECT

    def public(self) -> dict:
        return {
            "signal_id": self.signal_id,
            "name": self.name,
            "source_url": self.source_url,
            "announced_on": self.announced_on.isoformat(),
            "effect": self.resolved_effect,
            "magnitude": round(self.magnitude, 3),
            "start_period": self.start_period.isoformat(),
            "end_period": self.end_period.isoformat(),
            "description": self.description,
            "verification_status": self.verification_status,
        }


@dataclass
class Applied:
    signal: Signal
    supplier_ids: list[str]
    months: list[str]
    factor: float  # multiplier applied (availability or price)
    status: str = (
        "applied"  # applied | not_verified | announced_after_decision | outside_horizon | no_effect | no_supplier
    )
    details: dict = field(default_factory=dict)

    def public(self) -> dict:
        return {
            **self.signal.public(),
            "status": self.status,
            "supplier_ids": self.supplier_ids,
            "months": self.months,
            "factor": round(self.factor, 4),
        }


def _d(x) -> date | None:
    if x is None or (isinstance(x, float) and np.isnan(x)) or x is pd.NaT:
        return None
    return pd.Timestamp(x).date()


def load_signals() -> list[Signal]:
    from .. import db

    try:
        df = db.query_df(
            "SELECT signal_id, name, kind, start_period, end_period, value, scope, announced_on, source_url, "
            "description, verification_status, verification_note, source_published, effect "
            "FROM {db}.external_signals FINAL"
        )
    except Exception:  # noqa: BLE001 - table / columns missing: no overlay
        return []
    out = []
    for r in df.to_dict("records"):
        out.append(
            Signal(
                signal_id=r["signal_id"],
                name=r["name"],
                kind=r["kind"],
                start_period=_d(r["start_period"]),
                end_period=_d(r["end_period"]),
                value=float(r["value"]),
                scope=r["scope"],
                announced_on=_d(r["announced_on"]),
                source_url=r["source_url"],
                description=r.get("description") or "",
                verification_status=r.get("verification_status") or "unverified",
                verification_note=r.get("verification_note") or "",
                source_published=_d(r.get("source_published")),
                effect=r.get("effect") or "",
            )
        )
    return out


def _country_stems(iso2: str) -> list[str]:
    """Country name stem (first 6 letters) so that "Georgia" matches "Georgian", "Ukraine" "Ukrainian"."""
    name = refdata.countries().get(iso2, {}).get("name", "") if iso2 else ""
    return [name.lower()[:6]] if name else []


def target_suppliers(sig: Signal, suppliers: list) -> list[str]:
    """supplier ids hit by the signal (see rule 4). `suppliers`: refdata.Supplier-like (supplier_id,
    material_id, country)."""
    if sig.scope == "all":
        return [s.supplier_id for s in suppliers]
    direct = [s.supplier_id for s in suppliers if s.supplier_id == sig.scope]
    if direct:
        return direct
    mat = [s for s in suppliers if s.material_id == sig.scope]
    text = f"{sig.name.replace('_', ' ')} {sig.description}".lower()
    named = [s for s in mat if any(re.search(r"\b" + re.escape(st), text) for st in _country_stems(s.country))]
    return [s.supplier_id for s in (named or mat)]


def evaluate(signals: list[Signal], decision: date, periods: list[date], suppliers: list) -> list[Applied]:
    """Status of every signal for this decision (applied or why not). Pure."""
    out = []
    for sig in signals:
        months = [p for p in periods if sig.start_period <= p <= sig.end_period]
        eff = sig.resolved_effect
        factor = (1 - sig.magnitude) if eff == "supply" else (1 + sig.magnitude) if eff == "price" else 1.0
        sids = target_suppliers(sig, suppliers)
        gate = signal_rule.status(sig.verification_status, sig.announced_on, sig.source_published, decision)
        if gate != "usable":
            status = gate  # not_verified | announced_after_decision
        elif not months:
            status = "outside_horizon"
        elif eff == "none":
            status = "no_effect"
        elif not sids:
            status = "no_supplier"
        else:
            status = "applied"
        out.append(Applied(sig, sids, [m.isoformat() for m in months], factor, status))
    return out


def apply_overlay(sup_inputs: dict[str, list], applied: list[Applied], periods: list[date]) -> dict[str, list[dict]]:
    """Scale the SupplierInput arrays in place for the 'applied' signals. Returns, per supplier_id, the
    list of signals applied to it (public dicts)."""
    by_sup: dict[str, list[dict]] = {}
    idx = {p.isoformat(): i for i, p in enumerate(periods)}
    for a in applied:
        if a.status != "applied":
            continue
        mask = np.zeros(len(periods), bool)
        for m in a.months:
            mask[idx[m]] = True
        for sis in sup_inputs.values():
            for si in sis:
                if si.supplier_id not in a.supplier_ids:
                    continue
                if a.signal.resolved_effect == "supply":
                    si.fill_p50 = np.where(mask, si.fill_p50 * a.factor, si.fill_p50)
                    si.fill_p10 = np.where(mask, si.fill_p10 * a.factor, si.fill_p10)
                    if si.capacity_period and mask[:3].any():  # capacity = share of the near-term flow
                        si.capacity_period = si.capacity_period * a.factor
                else:
                    for q in ("price_p10", "price_p50", "price_p90"):
                        setattr(si, q, np.where(mask, getattr(si, q) * a.factor, getattr(si, q)))
                si.notes.append(
                    f"{SCENARIO_LABEL}: {a.signal.name} ({a.signal.resolved_effect} x{a.factor:.2f}, "
                    f"announced {a.signal.announced_on.isoformat()}, {a.signal.source_url})"
                )
                by_sup.setdefault(si.supplier_id, []).append(a.public())
    return by_sup


def tag_orders(orders: list[dict], by_sup: dict[str, list[dict]], applied: list[Applied]) -> None:
    """Every proposal of a material touched by an applied signal carries the signal(s): the supplier's own
    ones, plus those on the material's other suppliers (a switch away from a hit supplier is event-driven)."""
    by_mat: dict[str, list[dict]] = {}
    sup_mat = {s.supplier_id: s.material_id for s in refdata.suppliers()}
    for sid, evs in by_sup.items():
        for e in evs:
            lst = by_mat.setdefault(sup_mat.get(sid, ""), [])
            if e["signal_id"] not in {x["signal_id"] for x in lst}:
                lst.append(e)
    for o in orders:
        evs = by_mat.get(o["material_id"], [])
        o["events"] = [
            {
                "name": e["name"],
                "source_url": e["source_url"],
                "announced_on": e["announced_on"],
                "effect": e["effect"],
                "magnitude": e["magnitude"],
                "supplier_ids": e["supplier_ids"],
            }
            for e in evs
        ]
        o["event_adjusted"] = bool(evs)


def events_for_material(material_id: str, applied: list[Applied], suppliers: list) -> list[dict]:
    """Signals relevant to a material (scope = the material, one of its suppliers, or 'all'), any status."""
    sids = {s.supplier_id for s in suppliers if s.material_id == material_id}
    return [a.public() for a in applied if a.signal.scope in ({material_id, "all"} | sids)]


def overlay_for(decision: date, periods: list[date], sup_inputs: dict[str, list]) -> tuple[list[Applied], dict]:
    """Load the signals, evaluate them for `decision` and scale `sup_inputs` in place."""
    sups = refdata.suppliers()
    applied = evaluate(load_signals(), decision, periods, sups)
    by_sup = apply_overlay(sup_inputs, applied, periods)
    return applied, by_sup
