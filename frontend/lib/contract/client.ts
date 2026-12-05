// Client of the company-scoped API (docs/API_CONTRACT.md, /api/companies/{company_id}/...).
// Same switch as lib/api.ts: the HTTP client when NEXT_PUBLIC_API_URL is set, the in-memory mock otherwise.

import { API_BASE, ApiError, USE_MOCKS } from "../api";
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

async function call<T>(path: string, init?: { method?: string; json?: unknown }): Promise<T> {
  const res = await fetch(`${API_BASE}/api${path}`, {
    method: init?.method ?? "GET",
    headers: { Accept: "application/json", ...(init?.json !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: init?.json !== undefined ? JSON.stringify(init.json) : undefined,
    cache: "no-store",
  });
  const text = await res.text();
  const body: unknown = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const detail = body && typeof body === "object" && "detail" in body ? JSON.stringify((body as { detail: unknown }).detail) : res.statusText;
    throw new ApiError(`${res.status} ${detail}`, res.status, body);
  }
  return body as T;
}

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
