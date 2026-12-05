// Types mirroring the JSON contract in CONTRACTS.md ("API HTTP" section).
// Dates are ISO `YYYY-MM-DD` strings, amounts in €, quantities in the material's unit.

export type RiskLevel = "low" | "medium" | "high";
export type ProposalStatus = "pending" | "approved" | "rejected" | "modified";
export type ProposalStatusFilter = ProposalStatus | "all";
export type ReasonCode = "replenish" | "forward_buy" | "supplier_switch" | "safety_stock";
export type Target = "demand" | "price" | "delay" | "volume";
export type VariableStatus = "kept" | "dropped" | "never_tried" | "discovered";
export type JobStatus = "queued" | "running" | "done" | "failed";
export type BacktestMethod =
  | "seasonal_naive"
  | "timestral_history_only"
  | "timestral_vibe"
  | "timestral_enriched";

export interface Site {
  site_id: string;
  name: string;
  city: string;
  lat: number;
  lon: number;
}

export interface Product {
  product_id: string;
  name: string;
}

/** A quantile forecast point; `actual` is null for future weeks. */
export interface QuantilePoint {
  week: string;
  p10: number;
  p50: number;
  p90: number;
  actual: number | null;
}

// ---------------------------------------------------------------- GET /api/overview
export interface OverviewKpis {
  demand_next_horizon_kg: number;
  demand_vs_last_year_pct: number;
  purchase_budget_eur: number;
  proposals_pending: number;
  materials_at_risk: number;
}

export interface Risk {
  material_id: string;
  level: RiskLevel;
  message: string;
}

export interface DemandTotalPoint extends QuantilePoint {
  last_year: number | null;
}

export interface Overview {
  as_of: string;
  decision_week: string;
  horizon_weeks: number;
  site: Site;
  product: Product;
  kpis: OverviewKpis;
  risks: Risk[];
  demand_total: DemandTotalPoint[];
  disclaimer: string;
}

// ---------------------------------------------------------------- GET /api/demand
export interface ChannelDemand {
  channel_id: string;
  name: string;
  series: QuantilePoint[];
}

export interface Demand {
  channels: ChannelDemand[];
}

// ---------------------------------------------------------------- GET /api/materials
export interface MaterialSummary {
  material_id: string;
  name: string;
  unit: string;
  need_horizon_p50: number;
  need_horizon_p90: number;
  stock: number;
  on_order: number;
  cover_weeks: number;
  risk: RiskLevel;
  pending_proposals: number;
}

export interface MaterialWeek {
  week: string;
  need_p50: number;
  need_p90: number;
  projected_stock: number;
  incoming: number;
}

export interface SupplierForecast {
  supplier_id: string;
  name: string;
  nominal_lead_weeks: number;
  price: QuantilePoint[];
  delay_days: QuantilePoint[];
  fill_rate: QuantilePoint[];
}

export interface Proposal {
  proposal_id: string;
  material_id: string;
  material_name: string;
  unit: string;
  supplier_id: string;
  supplier_name: string;
  order_week: string;
  delivery_week: string;
  qty: number;
  expected_unit_price: number;
  expected_cost: number;
  reason_code: ReasonCode;
  explanation: string;
  status: ProposalStatus;
  qty_override: number | null;
  langfuse_url: string;
}

// ---------------------------------------------------------------- GET /api/materials/{id}
export interface MaterialDetail {
  material: MaterialSummary;
  weekly: MaterialWeek[];
  suppliers: SupplierForecast[];
  proposals: Proposal[];
}

// ---------------------------------------------------------------- GET /api/suppliers
export interface SupplierSummary {
  supplier_id: string;
  name: string;
  material_id: string;
  city: string;
  lat: number;
  lon: number;
  nominal_lead_weeks: number;
  price_trend_pct: number;
  delay_days_p50: number;
  fill_rate_p50: number;
  risk: RiskLevel;
}

export interface Suppliers {
  site: Site;
  suppliers: SupplierSummary[];
}

// ---------------------------------------------------------------- proposals mutations
export interface DecisionBody {
  decided_by: string;
  comment?: string;
}

export interface ModifyBody extends DecisionBody {
  qty: number;
}

export interface ExecuteResult {
  po_id: string;
  status: "outbox" | string;
}

// ---------------------------------------------------------------- GET /api/backtest
export interface BacktestMethodScore {
  method: BacktestMethod | string;
  wape: number;
  bias: number;
  coverage: number;
  /** Weighted quantile loss over P10/P50/P90 (ratio, lower is better). */
  wql: number | null;
  /** Mean absolute scaled error vs seasonal naive (< 1 beats it). */
  mase: number | null;
  vars: string[];
}

export interface BacktestPoint {
  week: string;
  actual: number | null;
  seasonal_naive: number | null;
  timestral_history_only: number | null;
  timestral_vibe: number | null;
  timestral_enriched: number | null;
  p10: number | null;
  p90: number | null;
}

export interface BacktestTarget {
  target: Target | string;
  decision_week: string;
  methods: BacktestMethodScore[];
  series: BacktestPoint[];
}

export interface Backtest {
  targets: BacktestTarget[];
}

// ---------------------------------------------------------------- GET /api/experiments
export interface FrozenConfig {
  vars: string[];
  rationale: string;
  frozen_at: string;
  langfuse_url: string;
}

export interface Experiment {
  run_id: string;
  ts: string;
  fold: string;
  vars: string[];
  wape: number;
  wql?: number | null;
  mase?: number | null;
  note: string;
  langfuse_url: string;
}

export interface VariableInfo {
  name: string;
  description: string;
  status: VariableStatus;
  /** WAPE change (points) when the variable is added; negative = improvement. Null if never measured. */
  delta_wape: number | null;
  note: string;
}

export interface ExperimentTarget {
  target: Target | string;
  frozen: FrozenConfig | null;
  experiments: Experiment[];
  variables: VariableInfo[];
}

export interface Experiments {
  targets: ExperimentTarget[];
}

// ---------------------------------------------------------------- jobs
export interface JobRef {
  job_id: string;
}

export interface Job {
  job_id: string;
  kind: string;
  status: JobStatus;
  log: string[];
  result: Record<string, unknown> | null;
}

// ---------------------------------------------------------------- client interface (HTTP or mocks)
export interface ApiClient {
  getOverview(): Promise<Overview>;
  getDemand(): Promise<Demand>;
  getMaterials(): Promise<MaterialSummary[]>;
  getMaterial(materialId: string): Promise<MaterialDetail>;
  getSuppliers(): Promise<Suppliers>;
  getProposals(status?: ProposalStatusFilter): Promise<Proposal[]>;
  approveProposal(id: string, body: DecisionBody): Promise<Proposal>;
  modifyProposal(id: string, body: ModifyBody): Promise<Proposal>;
  rejectProposal(id: string, body: DecisionBody): Promise<Proposal>;
  executeProposal(id: string): Promise<ExecuteResult>;
  getBacktest(): Promise<Backtest>;
  getExperiments(): Promise<Experiments>;
  addVariable(body: { target: string; name: string }): Promise<JobRef>;
  discover(body: { query: string }): Promise<JobRef>;
  getJob(jobId: string): Promise<Job>;
}
