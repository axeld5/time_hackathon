"""
Business context injected by the harness into agent prompts and traces.

Prompts are generic templates: they never hard-code the company, its location, or any event we expect
an agent to find (that would be prompt overfitting, and would make "discovery" circular). The harness
builds the context from config (or from the environment, so another customer is just a different
config), renders a neutral profile into the prompt, and attaches the full context — company name
included — to the Langfuse trace as metadata.

Override the displayed company name with BP_COMPANY_NAME.
"""

from __future__ import annotations

import os
from collections import defaultdict

from . import config


def business_context() -> dict:
    site = config.SITES[0]
    sourcing: dict[str, set[str]] = defaultdict(set)
    for s in config.SUPPLIERS:
        sourcing[config.MATERIALS_BY_ID[s.material_id].name].add(s.country)
    return {
        "company_name": os.environ.get("BP_COMPANY_NAME", site.name),
        "site_id": site.site_id,
        "site_city": site.city,
        "site_region": site.region,
        "site_country": site.country,
        "product": config.PRODUCT_NAME,
        "materials": [m.name for m in config.MATERIALS],
        "sourcing_countries": {mat: sorted(c) for mat, c in sourcing.items()},
        "sales_channels": list(config.CHANNELS.values()),
        "granularity": "weekly",
        "data": "synthetic",
    }


def render_profile(ctx: dict | None = None, lang: str = "en") -> str:
    """Neutral profile for a prompt: location, product, materials, sourcing, channels. No company name."""
    ctx = ctx or business_context()
    where = ", ".join(x for x in (ctx["site_city"], ctx["site_region"], ctx["site_country"]) if x)
    sourcing = "; ".join(f"{m}: {', '.join(c)}" for m, c in ctx["sourcing_countries"].items())
    if lang == "fr":
        return (f"Site de production : {where}. Produit : {ctx['product']}.\n"
                f"Matières premières et pays d'approvisionnement : {sourcing}.\n"
                f"Canaux de vente : {', '.join(ctx['sales_channels'])}.")
    return (f"Production site: {where}. Product: {ctx['product']}.\n"
            f"Raw materials and sourcing countries: {sourcing}.\n"
            f"Sales channels: {', '.join(ctx['sales_channels'])}.")


def trace_metadata(ctx: dict | None = None) -> dict[str, str]:
    """Flat string metadata for Langfuse (company name lives here, not in the prompt)."""
    ctx = ctx or business_context()
    return {f"ctx_{k}": (", ".join(v) if isinstance(v, list) else str(v)) for k, v in ctx.items()
            if k != "sourcing_countries"}
