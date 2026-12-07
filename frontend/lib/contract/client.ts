// Client of the company-scoped API (docs/API_CONTRACT.md, /api/companies/{company_id}/...).
// Same switch and the same fetch as lib/api.ts (proxy, direct URL or in-memory mock; ApiError on any failure).

import { apiFetch, USE_MOCKS } from "../api";
import { contractMock } from "./mock";
import type {
  CatalogProduct,
  Company,
  CompanySupplier,
  Decision,
  DecisionCreate,
  InventoryProjection,
  Page,
  Plan,
  PlanRisk,
  ProposalResource,
  PurchaseOrder,
} from "./types";

export interface ContractClient {
  companies(): Promise<Company[]>;
  materials(companyId: string): Promise<CatalogProduct[]>;
  suppliers(companyId: string): Promise<CompanySupplier[]>;
  /** Newest published plan first. */
  plans(companyId: string): Promise<Plan[]>;
  projections(companyId: string, planId: string): Promise<InventoryProjection[]>;
  risks(companyId: string, planId: string): Promise<PlanRisk[]>;
  proposals(companyId: string, planId: string): Promise<ProposalResource[]>;
  decide(companyId: string, proposalId: string, body: DecisionCreate): Promise<Decision>;
  order(companyId: string, proposalId: string): Promise<PurchaseOrder>;
}

const call = apiFetch;

/** Read a whole collection, following `next_cursor` (pages of 200, the contract's maximum). */
async function all<T>(path: string, params: Record<string, string> = {}): Promise<T[]> {
  const items: T[] = [];
  let cursor: string | null = null;
  do {
    const q = new URLSearchParams({ ...params, limit: "200", ...(cursor ? { cursor } : {}) });
    const page: Page<T> = await call<Page<T>>(`${path}?${q}`);
    items.push(...page.items);
    cursor = page.next_cursor;
  } while (cursor);
  return items;
}

const enc = encodeURIComponent;
const co = (companyId: string) => `/companies/${enc(companyId)}`;

export const contractHttp: ContractClient = {
  companies: () => all<Company>("/companies"),
  materials: (c) => all<CatalogProduct>(`${co(c)}/products`, { kind: "material" }),
  suppliers: (c) => all<CompanySupplier>(`${co(c)}/suppliers`),
  plans: (c) => all<Plan>(`${co(c)}/plans`),
  projections: (c, p) => all<InventoryProjection>(`${co(c)}/plans/${enc(p)}/inventory-projections`),
  risks: (c, p) => all<PlanRisk>(`${co(c)}/plans/${enc(p)}/risks`),
  proposals: (c, p) => all<ProposalResource>(`${co(c)}/proposals`, { plan_id: p }),
  decide: (c, id, body) => call<Decision>(`${co(c)}/proposals/${enc(id)}/decisions`, { method: "POST", json: body }),
  order: (c, id) => call<PurchaseOrder>(`${co(c)}/purchase-orders`, { method: "POST", json: { proposal_id: id } }),
};

export const contract: ContractClient = USE_MOCKS ? contractMock : contractHttp;
