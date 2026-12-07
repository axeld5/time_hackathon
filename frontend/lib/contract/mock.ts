// In-memory mock of the company-scoped API, built on the existing mock dataset (lib/mocks): same demo story,
// shaped like the contract. Used when no API URL is configured (Vercel preview without backend).
// Risks here are a rough stand-in for the backend's rules (prescribe/publish.py); figures are illustrative.

import { companyOf } from "../intel/companies";
import { mockApi } from "../mocks";
import { HORIZON_MONTHS, LIVE_DECISION, SITE } from "../reference";
import type { Proposal } from "../types";
import type { ContractClient } from "./client";
import type { Decision, InventoryProjection, PlanRisk, ProposalResource, PurchaseOrder } from "./types";

const COMPANY_ID = "biscuiterie_demo";
const PLAN_ID = "demo-plan";
const decisions = new Map<string, Decision[]>();
const orders = new Map<string, PurchaseOrder>();

const now = () => new Date().toISOString();

function resource(p: Proposal): ProposalResource {
  const hist = decisions.get(p.proposal_id) ?? [];
  const po = orders.get(p.proposal_id);
  return {
    ...p,
    langfuse_url: p.langfuse_url || null,
    po_id: po?.purchase_order_id ?? null,
    event_adjusted: false,
    events: [],
    plan_id: PLAN_ID,
    current_decision: p.status === "pending" ? null : (hist.at(-1) ?? null),
    purchase_order_id: po?.purchase_order_id ?? null,
  };
}

async function findProposal(id: string): Promise<Proposal> {
  const p = (await mockApi.getProposals("all")).find((x) => x.proposal_id === id);
  if (!p) throw new Error(`404 unknown proposal: ${id}`);
  return p;
}

export const contractMock: ContractClient = {
  async companies() {
    return [{ company_id: COMPANY_ID, name: SITE.name, country: "FR", sector: "C1072", description: "Demo data (mock)" }];
  },

  async materials() {
    return (await mockApi.getMaterials()).map((m) => ({ product_id: m.material_id, name: m.name, kind: "material", unit: m.unit, has_recipe: false }));
  },

  async suppliers() {
    const { suppliers } = await mockApi.getSuppliers();
    return suppliers.map((s) => ({
      supplier_id: s.supplier_id,
      company_id: COMPANY_ID,
      // same fictional companies as the backend seed (master/supplier_companies.csv) when the mock has one
      name: companyOf(s.supplier_id).company !== s.supplier_id ? `${companyOf(s.supplier_id).company} — ${s.city}` : s.name,
      product_id: s.material_id,
      country: s.country,
      city: s.city,
      lat: s.lat,
      lon: s.lon,
      nominal_lead_days: s.nominal_lead_days,
      min_order: 0,
      unit: "kg",
      source: "comext",
    }));
  },

  async plans() {
    const props = await mockApi.getProposals("all");
    return [
      {
        plan_id: PLAN_ID,
        company_id: COMPANY_ID,
        site_id: SITE.site_id,
        product_id: "choc_hazelnut_biscuit",
        created_at: now(),
        decision_period: LIVE_DECISION,
        horizon_months: HORIZON_MONTHS,
        forecast_run_ids: [],
        inventory_as_of: LIVE_DECISION,
        proposal_count: props.length,
        expected_cost_eur: props.reduce((a, p) => a + p.expected_cost, 0),
      },
    ];
  },

  async projections() {
    const mats = await mockApi.getMaterials();
    const out: InventoryProjection[] = [];
    for (const m of mats) {
      const d = await mockApi.getMaterial(m.material_id);
      (d.monthly ?? d.weekly ?? []).forEach((w, i) =>
        out.push({
          product_id: m.material_id,
          period: w.period,
          need_p50: w.need_p50,
          need_p90: w.need_p90,
          incoming_qty: w.incoming,
          planned_qty: 0,
          safety_stock: 0,
          projected_qty: Math.max(0, w.projected_stock),
          shortfall_qty: Math.max(0, -w.projected_stock),
          cover_months: i === 0 ? m.cover_months : null,
          unit: m.unit,
        }),
      );
    }
    return out;
  },

  async risks() {
    const [mats, { suppliers }] = await Promise.all([mockApi.getMaterials(), mockApi.getSuppliers()]);
    const out: PlanRisk[] = [];
    for (const s of suppliers) {
      if (s.fill_rate_p50 < 0.85)
        out.push({
          risk_id: `R-${s.supplier_id}-avail`,
          product_id: s.material_id,
          supplier_id: s.supplier_id,
          kind: "supplier_availability",
          level: s.fill_rate_p50 < 0.7 ? "high" : "medium",
          period: null,
          message: `${s.name}: forecast availability ${Math.round(s.fill_rate_p50 * 100)} % of normal`,
        });
      if (s.price_trend_pct > 15)
        out.push({
          risk_id: `R-${s.supplier_id}-price`,
          product_id: s.material_id,
          supplier_id: s.supplier_id,
          kind: "price_increase",
          level: "medium",
          period: null,
          message: `${s.name}: price forecast +${Math.round(s.price_trend_pct)} % over the horizon`,
        });
    }
    for (const m of mats)
      if (m.cover_months < 1)
        out.push({ risk_id: `R-${m.material_id}-short`, product_id: m.material_id, supplier_id: null, kind: "shortage", level: "high", period: LIVE_DECISION, message: `${m.name}: stock covers less than a month of need` });
    return out;
  },

  async proposals() {
    return (await mockApi.getProposals("all")).map(resource);
  },

  async decide(_c, id, body) {
    const by = { decided_by: body.decided_by, comment: body.comment ?? "" };
    if (orders.has(id)) throw new Error(`409 proposal ${id} already executed`);
    if (body.decision === "approved") await mockApi.approveProposal(id, by);
    else if (body.decision === "rejected") await mockApi.rejectProposal(id, by);
    else await mockApi.modifyProposal(id, { ...by, qty: body.quantity ?? 0 });
    const d: Decision = {
      decision_id: `D-${id}-${(decisions.get(id)?.length ?? 0) + 1}`,
      proposal_id: id,
      decision: body.decision,
      quantity: body.decision === "modified" ? (body.quantity ?? null) : null,
      decided_by: body.decided_by,
      comment: body.comment ?? "",
      decided_at: now(),
    };
    decisions.set(id, [...(decisions.get(id) ?? []), d]);
    return d;
  },

  async order(_c, id) {
    const existing = orders.get(id);
    if (existing) return existing;
    const p = await findProposal(id);
    const { po_id } = await mockApi.executeProposal(id);
    const po: PurchaseOrder = {
      purchase_order_id: po_id,
      proposal_id: id,
      supplier_id: p.supplier_id,
      product_id: p.material_id,
      quantity: p.status === "modified" && p.qty_override != null ? p.qty_override : p.qty,
      unit: p.unit,
      order_period: p.order_period,
      status: "outbox",
      created_at: now(),
    };
    orders.set(id, po);
    return po;
  },
};
