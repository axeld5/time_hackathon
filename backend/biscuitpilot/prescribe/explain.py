"""
English explanations of purchase proposals by Mistral Large 4, grounded only on the planner's numbers.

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

from .. import config, context, refdata, tracing

TEMPLATE_MARK = "[Automatic explanation — Mistral unavailable] "
OFFLINE_MARK = "[Automatic explanation] "

REASONS = {
    "replenish": "replenishment: without this order the projected stock goes below zero",
    "safety_stock": "safety stock: the projected stock would fall below the safety stock",
    "supplier_switch": "switch to a more available origin: the cheapest one has a forecast availability that is too low",
    "forward_buy": "forward buy: the forecast price increase exceeds the holding cost",
}

# Generic: the harness appends the business profile (context.render_profile); no company name here.
SYSTEM_PROMPT = """You are the purchasing assistant of a food manufacturer whose profile is given below.
A deterministic planning engine has computed raw-material purchase proposals.
For EACH proposal, write a short explanation in English (2 to 4 sentences, professional tone, for the
buyer who must approve it): why this quantity, why this order month, why this supplier (a supplier is an
origin country of the material's imports), and the risks if any (availability of the origin, price
increase, shelf life, capacity, late delivery).
Strict rules:
- Use ONLY the numbers and facts in the JSON data. Do not invent any number, event or external cause.
  Round sensibly (e.g. 2,340 kg, EUR 11.6/kg).
- Quantities are in the material's unit; prices in EUR per unit; months as "Month YYYY".
- "availability" is the forecast import volume from that origin divided by its normal level (1 = normal).
- Explain the reason_code with the numbers that justify it (details).
- If "late" is true, or if situation.shortfall_despite_plan is not null, clearly flag the shortage risk
  (quantity and month).
- "events" lists verified external events applied to this plan as a scenario on top of the forecast
  (effect "supply": availability of the listed suppliers multiplied by "factor"; "price": price path
  multiplied by "factor", over "months"). When a proposal has event_adjusted = true, mention each such event
  by its description, with its source (the URL's site name) and announcement date, and how it changed the
  decision. Cite only these events, nothing else.
Answer only with a JSON object: {"explanations": [{"proposal_id": "...", "explanation": "..."}]}"""


def _r(x, nd=2):
    if x is None:
        return None
    x = float(x)
    if not np.isfinite(x):
        return None
    return round(x, nd) if abs(x) < 100 else round(x)


def _trend(a: np.ndarray) -> float:
    a = np.asarray(a, float)
    if len(a) == 0 or a[0] == 0:
        return 0.0
    k = 2 if len(a) >= 4 else 1
    return float(np.mean(a[-k:]) / np.mean(a[:k]) - 1) * 100


def material_facts(material_id: str, orders: list[dict], plan: dict) -> dict:
    """Everything the LLM may cite, as plain numbers."""
    m = refdata.materials_by_id()[material_id]
    p = plan["plans"][material_id]
    rows = p["periodic"]
    periods = plan["periods"]
    sups = []
    for s in p.get("suppliers", []):
        sups.append(
            {
                "supplier_id": s.supplier_id,
                "name": s.name,
                "nominal_lead_days": s.nominal_lead_days,
                "lead_months": s.lead(0),
                "min_order": s.min_order,
                "price_p50_now": _r(s.price_p50[0], 3),
                "price_p50_end_horizon": _r(s.price_p50[-1], 3),
                "price_trend_pct_horizon": _r(_trend(s.price_p50), 1),
                "availability_p50": _r(np.mean(s.fill_p50[:3]), 2),
                "availability_p10": _r(np.mean(s.fill_p10[:3]), 2),
                "capacity_per_month": _r(s.capacity_period) if s.capacity_period else None,
                "notes": s.notes,
            }
        )
    names = {s.supplier_id: s.name for s in p.get("suppliers", [])}
    return {
        "decision_month": periods[0].isoformat() if periods else None,
        "material": {
            "material_id": m.material_id,
            "name": m.name,
            "unit": m.unit,
            "shelf_life_months": m.shelf_life_months,
            "holding_cost_pct_per_month": m.holding_cost_pct_month,
        },
        "situation": {
            "stock_now": _r(p["context"]["stock"]),
            "safety_stock_now": _r(p["context"]["safety_stock_now"]),
            "cover_months": p["context"]["cover_months"],
            "shortfall_despite_plan": {
                "total": _r(p["context"]["shortfall_total"]),
                "first_month": p["context"]["first_shortfall_period"],
                "why": "no order placed today can arrive before the lead time of the fastest supplier",
            }
            if p["context"]["shortfall_total"] > 0
            else None,
            "months": [
                {
                    "month": r.period.isoformat(),
                    "need_p50": _r(r.need_p50),
                    "need_p90": _r(r.need_p90),
                    "incoming": _r(r.incoming),
                    "projected_stock": _r(r.projected_stock),
                }
                for r in rows.itertuples()
            ],
        },
        "suppliers": sups,
        "events": [
            {
                k: e[k]
                for k in (
                    "name",
                    "description",
                    "source_url",
                    "announced_on",
                    "effect",
                    "factor",
                    "months",
                    "supplier_ids",
                )
            }
            for e in (a.public() for a in plan.get("events", []))
            if e["status"] == "applied" and set(e["supplier_ids"]) & {s.supplier_id for s in p.get("suppliers", [])}
        ],
        "proposals": [
            {
                "proposal_id": o["proposal_id"],
                "supplier_id": o["supplier_id"],
                "supplier_name": names.get(o["supplier_id"], o["supplier_id"]),
                "order_month": o["order_period"].isoformat(),
                "delivery_month": o["delivery_period"].isoformat(),
                "qty": _r(o["qty"]),
                "unit_price_eur": _r(o["expected_unit_price"], 3),
                "cost_eur": _r(o["expected_cost"]),
                "reason_code": o["reason_code"],
                "reason_meaning": REASONS.get(o["reason_code"], ""),
                "details": o.get("details", {}),
                "event_adjusted": bool(o.get("event_adjusted")),
            }
            for o in orders
        ],
        "planning_rules": {
            "availability_switch_threshold": 0.7,
            "service_quantile": config.SERVICE_QUANTILE,
            "lead_time": "nominal lead time in days, rounded to whole months",
            "quantity": "net need / availability P50, rounded to the lot and the minimum order",
        },
    }


def _fmt_month(d: date) -> str:
    return d.strftime("%B %Y")


def _n(x: float) -> str:
    return f"{x:,.0f}"


def template_explanation(o: dict, mark: str = OFFLINE_MARK) -> str:
    m = refdata.materials_by_id()[o["material_id"]]
    s = refdata.suppliers_by_id().get(o["supplier_id"])
    d = o.get("details", {})
    txt = (
        f"Order {_n(o['qty'])} {m.unit} of {m.name.lower()} from {s.name if s else o['supplier_id']} "
        f"in {_fmt_month(o['order_period'])} for delivery in {_fmt_month(o['delivery_period'])} "
        f"(EUR {o['expected_unit_price']:.3g}/{m.unit}, EUR {_n(o['expected_cost'])}). "
        f"Reason: {REASONS.get(o['reason_code'], o['reason_code'])}."
    )
    risks = []
    if o.get("late"):
        risks.append("delivery after the month of need, shortage risk")
    if d.get("availability_p50") is not None and d["availability_p50"] < 0.85:
        risks.append(f"forecast availability of this origin {d['availability_p50']:.0%}")
    if d.get("capped_by_capacity"):
        risks.append("quantity capped by the origin's capacity")
    if d.get("budget_exceeded_eur"):
        risks.append("monthly budget exceeded")
    if risks:
        txt += " Risks: " + "; ".join(risks) + "."
    if o.get("events"):
        txt += (
            " Event scenario applied: "
            + "; ".join(
                f"{e['name']} ({e['effect']}, announced {e['announced_on']}, source {e['source_url']})"
                for e in o["events"]
            )
            + "."
        )
    return mark + txt


def _client():
    try:
        from mistralai.client import Mistral
    except ImportError:  # older SDK layout
        from mistralai import Mistral
    return Mistral(api_key=os.environ["MISTRAL_API_KEY"], timeout_ms=300_000)  # the model may think at length


def _call_mistral(messages: list[dict]):
    return _client().chat.complete(
        model=config.MISTRAL_MODEL, messages=messages, temperature=0.2, response_format={"type": "json_object"}
    )


def split_content(content) -> tuple[str, str]:
    """(answer text, reasoning text) of a Mistral message content: a string, or chunks where
    Mistral Large 4 puts its reasoning in ThinkChunks before the TextChunk of the answer."""
    if content is None:
        return "", ""
    if isinstance(content, str):
        return content, ""
    text, think = [], []
    for c in content:
        kind = getattr(c, "type", "text")
        if kind == "thinking":
            think += [t.text for t in getattr(c, "thinking", None) or [] if isinstance(getattr(t, "text", None), str)]
        elif kind == "text" and isinstance(getattr(c, "text", None), str):
            text.append(c.text)
    return "".join(text), "\n".join(think).strip()


def trace_input(messages: list[dict], facts: dict) -> list[dict]:
    """The messages as Langfuse shows them: same system prompt, and the planner data pretty-printed in a
    JSON code block (the model receives the same JSON, compact)."""
    pretty = json.dumps(facts, ensure_ascii=False, default=str, indent=2)
    return [
        messages[0],
        {"role": "user", "content": f"Planner data (sent to the model as compact JSON):\n\n```json\n{pretty}\n```"},
    ]


def render_explanations(material_id: str, orders: list[dict]) -> str:
    """Markdown shown as the generation's output in Langfuse: one section per proposal, its key numbers,
    then the explanation the buyer will read (Mistral's, or the template's when it failed)."""
    m = refdata.materials_by_id()[material_id]
    sups = refdata.suppliers_by_id()
    lines = [f"## {m.name}: {len(orders)} proposal{'s' if len(orders) != 1 else ''}"]
    for i, o in enumerate(orders, 1):
        s = sups.get(o["supplier_id"])
        head = (
            f"### {i}. {_n(o['qty'])} {m.unit} from {s.name if s else o['supplier_id']}, "
            f"order {_fmt_month(o['order_period'])}, delivery {_fmt_month(o['delivery_period'])}"
        )
        facts = [
            f"EUR {_n(o['expected_cost'])} at EUR {o['expected_unit_price']:.3g}/{m.unit}",
            f"reason `{o['reason_code']}`",
        ]
        if o.get("event_adjusted"):
            facts.append("event-adjusted")
        if o.get("late"):
            facts.append("late delivery")
        source = "" if o.get("explanation_source") == "mistral" else " _(template: no Mistral answer)_"
        lines += ["", head, "", " · ".join(facts) + source, "", o.get("explanation", "")]
    return "\n".join(lines)


def explain_material(material_id: str, orders: list[dict], plan: dict, run_id: str) -> None:
    """One traced Mistral Large 4 call for all proposals of one material (sets explanation fields)."""
    facts = material_facts(material_id, orders, plan)
    ctx = context.business_context()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT + "\n\nProfile:\n" + context.render_profile(ctx)},
        {"role": "user", "content": json.dumps(facts, ensure_ascii=False, default=str)},
    ]
    lf = tracing.langfuse()
    with tracing.session(
        run_id,
        trace_name=f"explain-{material_id}",
        tags=["propose", "explain", material_id],
        metadata={
            "run_id": run_id,
            "material_id": material_id,
            "n_proposals": len(orders),
            **context.trace_metadata(ctx),
        },
    ):
        with lf.start_as_current_observation(
            as_type="generation",
            name=f"explain-{material_id}",
            model=config.MISTRAL_MODEL,
            input=trace_input(messages, facts),
            model_parameters={"temperature": 0.2, "response_format": "json_object"},
            metadata={"proposal_ids": [o["proposal_id"] for o in orders]},
        ) as gen:
            trace_id = lf.get_current_trace_id()
            got: dict[str, str] = {}
            try:
                if not os.environ.get("MISTRAL_API_KEY"):
                    raise RuntimeError("MISTRAL_API_KEY missing")
                resp = _call_mistral(messages)
                # Mistral Large 4 may return [ThinkChunk, TextChunk]: the answer is in the text chunks
                content, reasoning = split_content(resp.choices[0].message.content)
                if reasoning:
                    gen.start_observation(name="reasoning", output=reasoning).end()
                u = resp.usage
                # cached prompt tokens are part of prompt_tokens; the API reports them only on a cache hit
                cached = getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", None)
                gen.update(
                    usage_details={"input": u.prompt_tokens, "output": u.completion_tokens},
                    cost_details=tracing.generation_cost(u.prompt_tokens, u.completion_tokens, cached),
                    metadata={"raw_answer": content},
                )
                parsed = json.loads(content)
                got = {
                    e["proposal_id"]: str(e["explanation"]).strip()
                    for e in parsed.get("explanations", [])
                    if e.get("proposal_id") and e.get("explanation")
                }
                missing = [o["proposal_id"] for o in orders if o["proposal_id"] not in got]
                if missing:
                    gen.update(level="WARNING", status_message=f"missing explanations: {missing}")
            except Exception as e:  # noqa: BLE001 - any API/parse failure -> template
                gen.update(level="ERROR", status_message=f"{type(e).__name__}: {e}"[:500])
            for o in orders:
                o["langfuse_trace_id"] = trace_id or ""
                if o["proposal_id"] in got:
                    o["explanation"], o["explanation_source"] = got[o["proposal_id"]], "mistral"
                else:
                    o["explanation"], o["explanation_source"] = template_explanation(o, TEMPLATE_MARK), "template"
            gen.update(output=render_explanations(material_id, orders))


def explain_orders(orders: list[dict], plan: dict, run_id: str, decision: date, use_llm: bool = True) -> None:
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
                o["explanation"], o["explanation_source"], o["langfuse_trace_id"] = (
                    template_explanation(o),
                    "template",
                    "",
                )
    if use_llm and by_mat:
        tracing.langfuse().flush()
