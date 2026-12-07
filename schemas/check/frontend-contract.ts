// Type-level check of the frontend's hand-written API types (frontend/lib/types.ts) against the contract
// generated from the backend (api.gen.ts <- openapi.json <- backend/biscuitpilot/api/schemas.py).
//
// Responses: what the API returns must be assignable to what the frontend reads.
// Requests: what the frontend sends must be assignable to what the API accepts.
// A type error below names the route and the field that drifted. Nothing under frontend/ is edited:
// the frontend team owns it and can adopt api.gen.ts directly whenever they want.
import type { components } from "../api.gen";
import type * as F from "../../frontend/lib/types";

type S = components["schemas"];
declare function api<T>(): T;

// ---- responses (API -> frontend)
export const overview: F.Overview = api<S["Overview"]>();
export const demand: F.Demand = api<S["Demand"]>();
export const materials: F.MaterialSummary[] = api<S["MaterialSummary"][]>();
export const material: F.MaterialDetail = api<S["MaterialDetail"]>();
export const liveSignals: F.LiveSignal[] = api<S["LiveSignal"][]>();
export const suppliers: F.Suppliers = api<S["Suppliers"]>();
export const proposals: F.Proposal[] = api<S["Proposal"][]>();
export const executed: F.ExecuteResult = api<S["ExecuteResult"]>();
export const backtest: F.Backtest = api<S["Backtest"]>();
export const experiments: F.Experiments = api<S["Experiments"]>();
export const jobRef: F.JobRef = api<S["JobRef"]>();
export const job: F.Job = api<S["Job"]>();

// ---- requests (frontend -> API)
export const decision: S["DecisionBody"] = api<F.DecisionBody>();
export const modify: S["ModifyBody"] = api<F.ModifyBody>();
