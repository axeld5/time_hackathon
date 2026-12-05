// Typed client for the BiscuitPilot HTTP API (CONTRACTS.md, "API HTTP", prefix /api).
// Uses in-memory mocks when NEXT_PUBLIC_API_URL is unset or NEXT_PUBLIC_USE_MOCKS=1.

import { mockApi } from "./mocks";
import type {
  ApiClient,
  Backtest,
  DecisionBody,
  Demand,
  ExecuteResult,
  Experiments,
  Job,
  JobRef,
  MaterialDetail,
  MaterialSummary,
  ModifyBody,
  Overview,
  Proposal,
  ProposalStatusFilter,
  Suppliers,
} from "./types";

const RAW_BASE = process.env.NEXT_PUBLIC_API_URL?.trim() ?? "";
export const API_BASE = RAW_BASE.replace(/\/+$/, "");
export const USE_MOCKS = !API_BASE || process.env.NEXT_PUBLIC_USE_MOCKS === "1";

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public body: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const { json, ...rest } = init ?? {};
  const res = await fetch(`${API_BASE}/api${path}`, {
    ...rest,
    headers: { Accept: "application/json", ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...rest.headers },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
    cache: "no-store",
  });
  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  if (!res.ok) {
    const detail =
      body && typeof body === "object" && "detail" in body ? String((body as { detail: unknown }).detail) : res.statusText;
    throw new ApiError(`${res.status} ${detail}`, res.status, body);
  }
  return body as T;
}

const enc = encodeURIComponent;

export const httpApi: ApiClient = {
  getOverview: () => request<Overview>("/overview"),
  getDemand: () => request<Demand>("/demand"),
  getMaterials: () => request<MaterialSummary[]>("/materials"),
  getMaterial: (id) => request<MaterialDetail>(`/materials/${enc(id)}`),
  getSuppliers: () => request<Suppliers>("/suppliers"),
  getProposals: (status: ProposalStatusFilter = "pending") => request<Proposal[]>(`/proposals?status=${enc(status)}`),
  approveProposal: (id, body: DecisionBody) =>
    request<Proposal>(`/proposals/${enc(id)}/approve`, { method: "POST", json: { comment: "", ...body } }),
  modifyProposal: (id, body: ModifyBody) =>
    request<Proposal>(`/proposals/${enc(id)}/modify`, { method: "POST", json: { comment: "", ...body } }),
  rejectProposal: (id, body: DecisionBody) =>
    request<Proposal>(`/proposals/${enc(id)}/reject`, { method: "POST", json: { comment: "", ...body } }),
  executeProposal: (id) => request<ExecuteResult>(`/proposals/${enc(id)}/execute`, { method: "POST" }),
  getBacktest: () => request<Backtest>("/backtest"),
  getExperiments: () => request<Experiments>("/experiments"),
  addVariable: (body) => request<JobRef>("/variables", { method: "POST", json: body }),
  discover: (body) => request<JobRef>("/discover", { method: "POST", json: body }),
  getJob: (jobId) => request<Job>(`/jobs/${enc(jobId)}`),
};

export const api: ApiClient = USE_MOCKS ? mockApi : httpApi;

/**
 * Purchase orders written to the outbox during this browser session (proposal_id -> po_id).
 * The Proposal contract has no "executed" field, so the UI remembers it client-side.
 */
export const executedOrders = new Map<string, string>();
