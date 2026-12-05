"""
French explanations of purchase proposals by Mistral Large 4, grounded only on the planner's numbers.

One chat call per material (all its proposals in one JSON answer), each traced in Langfuse as a
`generation` (model, input messages, output, token usage) in its own trace, all traces of a
`bp propose` run sharing the session id = run_id. The trace id is stored on each proposal.
If the API fails (or no key), a templated explanation is used and marked as such.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import numpy as np

from .. import config, context, tracing

TEMPLATE_MARK = "[Explication automatique — Mistral indisponible] "
OFFLINE_MARK = "[Explication automatique] "

REASONS_FR = {
    "replenish": "réapprovisionnement : sans cette commande le stock projeté passe sous zéro",
    "safety_stock": "maintien du stock de sécurité (le stock projeté passerait sous le stock de sécurité)",
    "supplier_switch": "bascule vers un fournisseur plus fiable : le moins cher a un taux de service prévu trop bas",
    "forward_buy": "achat anticipé : la hausse de prix prévue dépasse le coût de stockage",
}

# Generic: the harness appends the business profile (context.render_profile); no company name here.
SYSTEM_PROMPT = """Tu es l'assistant achats d'un industriel agroalimentaire dont le profil est donné ci-dessous.
Un moteur de planification déterministe a calculé des propositions de commandes de matières premières.
Pour CHAQUE proposition, rédige une explication courte en français (2 à 4 phrases, ton professionnel, destinée
à l'acheteur qui doit approuver) : pourquoi cette quantité, pourquoi cette semaine de commande, pourquoi ce
fournisseur, et les risques éventuels (retard, taux de service, hausse de prix, péremption, capacité).
Règles strictes :
- N'utilise QUE les chiffres et faits présents dans les données JSON fournies. N'invente aucun chiffre,
  aucun événement, aucune cause externe. Arrondis raisonnablement (ex. 2 340 kg, 11,6 €/kg).
- Les quantités sont dans l'unité de la matière ; les prix en € par unité ; les dates au format JJ/MM/AAAA.
- Explique le code motif (reason_code) avec les chiffres qui le justifient (details).
- Si "late" est vrai, ou si situation.shortfall_despite_plan n'est pas null, signale clairement le risque
  de rupture (quantité et semaine).
Réponds uniquement avec un objet JSON : {"explanations": [{"proposal_id": "...", "explanation": "..."}]}"""


def _r(x, nd=2):
    if x is None:
        return None
    x = float(x)
    return round(x, nd) if abs(x) < 100 else round(x)


def _trend(a: np.ndarray) -> float:
    a = np.asarray(a, float)
    if len(a) == 0 or a[0] == 0:
        return 0.0
    return float(np.mean(a[-4:]) / np.mean(a[:4]) - 1) * 100 if len(a) >= 8 else float(a[-1] / a[0] - 1) * 100


def material_facts(material_id: str, orders: list[dict], plan: dict) -> dict:
    """Everything the LLM may cite, as plain numbers."""
    m = config.MATERIALS_BY_ID[material_id]
    p = plan["plans"][material_id]
    wk = p["weekly"].head(8)
    weeks = plan["weeks"]
    sups = []
    for s in p.get("suppliers", []):
        sups.append({
            "supplier_id": s.supplier_id, "name": s.name, "nominal_lead_weeks": s.nominal_lead_weeks,
            "lead_weeks_with_p90_delay": s.lead(0), "min_order": s.min_order,
            "price_p50_now": _r(s.price_p50[0], 3), "price_p50_end_horizon": _r(s.price_p50[-1], 3),
            "price_trend_pct_horizon": _r(_trend(s.price_p50), 1),
            "delay_days_p50": _r(np.mean(s.delay_p50[:8]), 1), "delay_days_p90": _r(np.mean(s.delay_p90[:8]), 1),
            "fill_rate_p50": _r(np.mean(s.fill_p50[:8]), 2), "fill_rate_p10": _r(np.mean(s.fill_p10[:8]), 2),
            "capacity_per_week": _r(s.capacity_week) if s.capacity_week else None, "notes": s.notes,
        })
    return {
        "decision_week": weeks[0].isoformat() if weeks else None,
        "material": {"material_id": m.material_id, "name": m.name, "unit": m.unit,
                     "shelf_life_weeks": m.shelf_life_weeks, "holding_cost_pct_per_week": m.holding_cost_pct_week},
        "situation": {
            "stock_now": _r(p["context"]["stock"]),
            "safety_stock_now": _r(p["context"]["safety_stock_week0"]),
            "cover_period_weeks": p["context"]["cover_period_weeks"],
            "shortfall_despite_plan": {
                "total": _r(p["context"]["shortfall_total"]),
                "first_week": p["context"]["first_shortfall_week"],
                "why": "aucune commande passée aujourd'hui ne peut arriver avant le délai du fournisseur le plus rapide",
            } if p["context"]["shortfall_total"] > 0 else None,
            "next_8_weeks": [{"week": r.week.isoformat(), "need_p50": _r(r.need_p50), "need_p90": _r(r.need_p90),
                              "incoming": _r(r.incoming), "projected_stock": _r(r.projected_stock)}
                             for r in wk.itertuples()],
        },
        "suppliers": sups,
        "proposals": [{
            "proposal_id": o["proposal_id"], "supplier_id": o["supplier_id"],
            "supplier_name": config.SUPPLIERS_BY_ID[o["supplier_id"]].name if o["supplier_id"] in config.SUPPLIERS_BY_ID else o["supplier_id"],
            "order_week": o["order_week"].isoformat(), "delivery_week": o["delivery_week"].isoformat(),
            "qty": _r(o["qty"]), "unit_price_eur": _r(o["expected_unit_price"], 3), "cost_eur": _r(o["expected_cost"]),
            "reason_code": o["reason_code"], "reason_meaning": REASONS_FR.get(o["reason_code"], ""),
            "details": o.get("details", {}),
        } for o in orders],
        "planning_rules": {
            "fill_rate_switch_threshold": 0.7, "service_quantile": config.SERVICE_QUANTILE,
            "lead_time": "délai nominal + retard P90 (arrondi à la semaine)",
            "quantity": "besoin net / taux de service P50, arrondi au lot et au minimum de commande",
        },
    }


def _fmt_date(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _n(x: float) -> str:
    return f"{x:,.0f}".replace(",", "\u202f")


def template_explanation(o: dict, mark: str = OFFLINE_MARK) -> str:
    m = config.MATERIALS_BY_ID[o["material_id"]]
    s = config.SUPPLIERS_BY_ID.get(o["supplier_id"])
    d = o.get("details", {})
    price = f"{o['expected_unit_price']:.3g}".replace(".", ",")
    txt = (f"Commander {_n(o['qty'])} {m.unit} de {m.name.lower()} chez {s.name if s else o['supplier_id']} "
           f"semaine du {_fmt_date(o['order_week'])} pour livraison le {_fmt_date(o['delivery_week'])} "
           f"({price} €/{m.unit}, {_n(o['expected_cost'])} €). "
           f"Motif : {REASONS_FR.get(o['reason_code'], o['reason_code'])}.")
    risks = []
    if o.get("late"):
        risks.append("livraison après la semaine de besoin, risque de rupture")
    if d.get("fill_rate_p50") is not None and d["fill_rate_p50"] < 0.85:
        risks.append(f"taux de service prévu {d['fill_rate_p50']:.0%}")
    if d.get("capped_by_capacity"):
        risks.append("quantité limitée par la capacité du fournisseur")
    if d.get("budget_exceeded_eur"):
        risks.append("budget hebdomadaire dépassé")
    if risks:
        txt += " Risques : " + " ; ".join(risks) + "."
    return mark + txt


def _client():
    try:
        from mistralai.client import Mistral
    except ImportError:  # older SDK layout
        from mistralai import Mistral
    return Mistral(api_key=os.environ["MISTRAL_API_KEY"], timeout_ms=90_000)


def _call_mistral(messages: list[dict]):
    return _client().chat.complete(model=config.MISTRAL_MODEL, messages=messages, temperature=0.2,
                                   response_format={"type": "json_object"})


def explain_material(material_id: str, orders: list[dict], plan: dict, run_id: str) -> None:
    """One traced Mistral Large 4 call for all proposals of one material (sets explanation fields)."""
    facts = material_facts(material_id, orders, plan)
    ctx = context.business_context()
    messages = [{"role": "system", "content": SYSTEM_PROMPT + "\n\nProfil :\n" + context.render_profile(ctx, lang="fr")},
                {"role": "user", "content": json.dumps(facts, ensure_ascii=False, default=str)}]
    lf = tracing.langfuse()
    with tracing.session(run_id, trace_name=f"explain-{material_id}", tags=["propose", "explain", material_id],
                         metadata={"run_id": run_id, "material_id": material_id, "n_proposals": len(orders),
                                   **context.trace_metadata(ctx)}):
        with lf.start_as_current_observation(
            as_type="generation", name=f"explain-{material_id}", model=config.MISTRAL_MODEL, input=messages,
            model_parameters={"temperature": 0.2, "response_format": "json_object"},
            metadata={"proposal_ids": [o["proposal_id"] for o in orders]},
        ) as gen:
            trace_id = lf.get_current_trace_id()
            got: dict[str, str] = {}
            try:
                if not os.environ.get("MISTRAL_API_KEY"):
                    raise RuntimeError("MISTRAL_API_KEY absent")
                resp = _call_mistral(messages)
                content = resp.choices[0].message.content
                content = content if isinstance(content, str) else "".join(getattr(c, "text", "") for c in content)
                parsed = json.loads(content)
                got = {e["proposal_id"]: str(e["explanation"]).strip()
                       for e in parsed.get("explanations", []) if e.get("proposal_id") and e.get("explanation")}
                u = resp.usage
                gen.update(output=parsed, usage_details={"input": u.prompt_tokens, "output": u.completion_tokens})
                missing = [o["proposal_id"] for o in orders if o["proposal_id"] not in got]
                if missing:
                    gen.update(level="WARNING", status_message=f"explications manquantes: {missing}")
            except Exception as e:  # noqa: BLE001 - any API/parse failure -> template
                gen.update(level="ERROR", status_message=f"{type(e).__name__}: {e}"[:500])
    for o in orders:
        o["langfuse_trace_id"] = trace_id or ""
        if o["proposal_id"] in got:
            o["explanation"], o["explanation_source"] = got[o["proposal_id"]], "mistral"
        else:
            o["explanation"], o["explanation_source"] = template_explanation(o, TEMPLATE_MARK), "template"


def explain_orders(orders: list[dict], plan: dict, run_id: str, decision_week: date, use_llm: bool = True) -> None:
    by_mat: dict[str, list[dict]] = {}
    for o in orders:
        by_mat.setdefault(o["material_id"], []).append(o)
    if use_llm:
        # one call per material, a few in parallel (each call is its own Langfuse trace in the session)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda kv: explain_material(kv[0], kv[1], plan, run_id), by_mat.items()))
    else:
        for os_ in by_mat.values():
            for o in os_:
                o["explanation"], o["explanation_source"], o["langfuse_trace_id"] = template_explanation(o), "template", ""
    if use_llm and by_mat:
        tracing.langfuse().flush()
