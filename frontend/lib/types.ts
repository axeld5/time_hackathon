// Types mirroring the JSON contract in CONTRACTS.md ("API HTTP" section), monthly time step.
// Checked against the generated contract by `make contract-frontend` (schemas/check/frontend-contract.ts):
// a value the backend may send as null is typed `| null` here.
// Dates are ISO `YYYY-MM-DD` strings; a period is the first day of its month (`YYYY-MM-01`).
// Amounts in €, material quantities in the material's unit (kg), biscuit demand in tonnes (t).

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

/** A quantile forecast point for one month; `actual` is null for future periods. */
export interface QuantilePoint {
  /** ISO `YYYY-MM-01`. */
  period: string;
  p10: number;
  p50: number;
  p90: number;
  actual: number | null;
}

// ---------------------------------------------------------------- GET /api/overview
export interface OverviewKpis {
  /** Biscuit demand over the horizon, P50, in tonnes. */
  demand_next_horizon_t: number;
  /** Null when last year's sales over the same months are unknown. */
  demand_vs_last_year_pct: number | null;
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
  decision_period: string;
  horizon_months: number;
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
  /**
   * Months of P50 need covered by the current stock. The API sends null when there is no need: still typed
   * `number` until the screens that compare it (MaterialView, ProcurementView) handle null.
   */
  cover_months: number;
  risk: RiskLevel;
  pending_proposals: number;
}

export interface MaterialPeriod {
  period: string;
  need_p50: number;
  need_p90: number;
  projected_stock: number;
  incoming: number;
}

export interface SupplierForecast {
  supplier_id: string;
  name: string;
  nominal_lead_days: number;
  price: QuantilePoint[];
  delay_days: QuantilePoint[];
  fill_rate: QuantilePoint[];
}

// ---------------------------------------------------------------- external events (prescribe/events.py)
/** supply: availability × (1 − magnitude); price: price × (1 + magnitude); none: shown, not applied. */
export type EventEffect = "supply" | "price" | "none";
/** Why a signal applies to the live plan or not. */
export type EventStatus =
  | "applied"
  | "not_verified"
  | "announced_after_decision"
  | "outside_horizon"
  | "no_effect"
  | "no_supplier";

/** An external event (found by the H agent) applied to the inputs of a proposal's material. */
export interface ProposalEvent {
  /** Signal name, snake_case, e.g. `georgian_hazelnut_crop_damage`. */
  name: string;
  source_url: string;
  /** ISO `YYYY-MM-DD`. */
  announced_on: string;
  effect: EventEffect | string;
  /** m: availability × (1 − m) or price × (1 + m). */
  magnitude: number;
  supplier_ids: string[];
}

/** Every external signal scoped to a material, its suppliers or "all", with why it applies or not. */
export interface MaterialEvent extends ProposalEvent {
  signal_id: string;
  start_period: string;
  end_period: string;
  description: string;
  verification_status: "verified" | "unverified" | string;
  status: EventStatus | string;
  /** Horizon months covered by the event. */
  months: string[];
  /** Multiplier applied to availability (supply) or price. */
  factor: number;
}

export interface Proposal {
  proposal_id: string;
  material_id: string;
  material_name: string;
  unit: string;
  supplier_id: string;
  supplier_name: string;
  order_period: string;
  delivery_period: string;
  qty: number;
  expected_unit_price: number;
  expected_cost: number;
  reason_code: ReasonCode;
  explanation: string;
  status: ProposalStatus;
  qty_override: number | null;
  langfuse_url: string | null;
  /** A supplier of the material had its inputs adjusted by an external event (optional: older APIs omit it). */
  event_adjusted?: boolean;
  events?: ProposalEvent[];
}

// ---------------------------------------------------------------- GET /api/materials/{id}
export interface MaterialDetail {
  material: MaterialSummary;
  /** Per-month flows (the API's key). */
  monthly?: MaterialPeriod[];
  /** @deprecated Old name of `monthly`, still sent by the in-memory mocks; read `monthly ?? weekly`. */
  weekly?: MaterialPeriod[];
  suppliers: SupplierForecast[];
  proposals: Proposal[];
  /** External events for this material, any status (optional: older APIs omit it). */
  events?: MaterialEvent[];
}

// ---------------------------------------------------------------- GET /api/suppliers
export interface SupplierSummary {
  supplier_id: string;
  name: string;
  material_id: string;
  city: string;
  /** ISO 3166-1 alpha-2 origin country of the import flow. */
  country: string;
  lat: number;
  lon: number;
  nominal_lead_days: number;
  price_trend_pct: number;
  /** Delivery delays have no public data: always null today. */
  delay_days_p50: number | null;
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
  wape: number | null;
  bias: number | null;
  coverage: number | null;
  /** Weighted quantile loss over P10/P50/P90 (ratio, lower is better). */
  wql: number | null;
  /** Mean absolute scaled error vs seasonal naive (< 1 beats it). */
  mase: number | null;
  vars: string[];
}

export interface BacktestPoint {
  period: string;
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
  decision_period: string;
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
  langfuse_url: string | null;
}

export interface Experiment {
  run_id: string;
  ts: string;
  fold: string;
  vars: string[];
  /** The API sends null for a failed run: still typed `number` until ExperimentsView handles null. */
  wape: number;
  wql?: number | null;
  mase?: number | null;
  note: string;
  langfuse_url: string | null;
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

// ---------------------------------------------------------------- GET /api/live-signals
/** An applied event with its material, for the cross-material "Live signals" lists. */
export interface LiveSignal extends MaterialEvent {
  material_id: string;
  material_name: string;
}

// ---------------------------------------------------------------- client interface (HTTP or mocks)
export interface ApiClient {
  getOverview(): Promise<Overview>;
  getDemand(): Promise<Demand>;
  getMaterials(): Promise<MaterialSummary[]>;
  getMaterial(materialId: string): Promise<MaterialDetail>;
  /**
   * Applied external events across materials, most recently announced first (GET /api/live-signals).
   * Optional so the in-memory mocks need no change: lib/api.ts derives it for them.
   */
  getLiveSignals?(): Promise<LiveSignal[]>;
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
