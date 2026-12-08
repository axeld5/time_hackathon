// Typed client for the BiscuitPilot HTTP API (CONTRACTS.md, "API HTTP", prefix /api).
//
// Where the browser sends its calls, decided at build time:
//   1. NEXT_PUBLIC_USE_MOCKS=1    in-memory mocks (lib/mocks), no API (the demo build).
//   2. API_ORIGIN set at build    same-origin /api: app/api/[...path]/route.ts proxies each call to API_ORIGIN,
//                                 read at run time on the server (no CORS; the API URL never reaches the
//                                 browser). next.config.ts turns API_ORIGIN into NEXT_PUBLIC_API_PROXY=1.
//   3. NEXT_PUBLIC_API_URL        that origin, called directly from the browser (fallback; needs CORS).
//   4. none of these              mocks.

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
  LiveSignal,
  MaterialDetail,
  MaterialSummary,
  ModifyBody,
  Overview,
  Proposal,
  ProposalStatusFilter,
  Suppliers,
} from "./types";

const PROXY = process.env.NEXT_PUBLIC_API_PROXY === "1";
const DIRECT = (process.env.NEXT_PUBLIC_API_URL?.trim() ?? "").replace(/\/+$/, "");
export const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1" || (!PROXY && !DIRECT);
/** Prefix of every call: "" (same origin, through the proxy) or the API origin. */
export const API_BASE = PROXY ? "" : DIRECT;

/** Any failed API call. `status` 0 = the API could not be reached. */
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

function detailOf(body: unknown): string | null {
  if (!body || typeof body !== "object" || !("detail" in body)) return null;
  const d = (body as { detail: unknown }).detail;
  return typeof d === "string" ? d : JSON.stringify(d);
}

/**
 * One call to the API, JSON in and out. Throws ApiError on a network failure, an error status, or a body that
 * is not JSON (e.g. a proxy's HTML error page), never a bare SyntaxError.
 */
export async function apiFetch<T>(path: string, init: { method?: string; json?: unknown } = {}): Promise<T> {
  const { method = "GET", json } = init;
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api${path}`, {
      method,
      headers: { Accept: "application/json", ...(json !== undefined ? { "Content-Type": "application/json" } : {}) },
      body: json !== undefined ? JSON.stringify(json) : undefined,
      cache: "no-store",
    });
  } catch (e) {
    throw new ApiError(`API unreachable: ${e instanceof Error ? e.message : String(e)}`, 0, null);
  }
  const text = await res.text();
  let body: unknown = null;
  let isJson = true;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = text;
      isJson = false;
    }
  }
  if (!res.ok) throw new ApiError(`${res.status} ${detailOf(body) ?? (res.statusText || "error")}`, res.status, body);
  if (!isJson) throw new ApiError(`${res.status} the API answered with a non-JSON body`, res.status, text.slice(0, 200));
  return body as T;
}

/** Whether a failed GET is worth retrying: network errors, 5xx (502 from a proxy, 503 while busy), 408, 429. */
export function isRetryable(err: unknown): boolean {
  if (!(err instanceof ApiError)) return true;
  return err.status === 0 || err.status >= 500 || err.status === 408 || err.status === 429;
}

const request = apiFetch;
const enc = encodeURIComponent;

export const httpApi: Required<ApiClient> = {
  getOverview: () => request<Overview>("/overview"),
  getDemand: () => request<Demand>("/demand"),
  getMaterials: () => request<MaterialSummary[]>("/materials"),
  getMaterial: (id) => request<MaterialDetail>(`/materials/${enc(id)}`),
  // an API older than the endpoint answers 404: derive the list from the material details meanwhile
  getLiveSignals: () =>
    request<LiveSignal[]>("/live-signals").catch((e: unknown) => {
      if (e instanceof ApiError && e.status === 404) return liveSignalsFromDetails(httpApi);
      throw e;
    }),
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

/** Live signals derived from the material details, for a client without the endpoint (the mocks). */
async function liveSignalsFromDetails(client: ApiClient): Promise<LiveSignal[]> {
  const materials = await client.getMaterials();
  const atRisk = materials.filter((m) => m.risk !== "low");
  const details = await Promise.all(atRisk.map((m) => client.getMaterial(m.material_id)));
  const out: LiveSignal[] = details.flatMap((d, i) =>
    (d.events ?? [])
      .filter((e) => e.status === "applied")
      .map((e) => ({ ...e, material_id: atRisk[i].material_id, material_name: atRisk[i].name })),
  );
  return out.sort((a, b) => b.announced_on.localeCompare(a.announced_on));
}

export const api: Required<ApiClient> = USE_MOCKS
  ? { ...mockApi, getLiveSignals: () => mockApi.getLiveSignals?.() ?? liveSignalsFromDetails(mockApi) }
  : httpApi;

/**
 * Purchase orders written to the outbox during this browser session (proposal_id -> po_id).
 * The Proposal contract has no "executed" field, so the UI remembers it client-side.
 */
export const executedOrders = new Map<string, string>();
