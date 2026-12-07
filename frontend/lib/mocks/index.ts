// In-memory mock implementation of the HTTP contract (CONTRACTS.md, "API HTTP"), monthly time step.
// Data are illustrative (demo data); mutations update this in-memory state only.

import {
  AS_OF,
  DISCLAIMER,
  HOLDOUT_DECISION,
  HORIZON_MONTHS,
  LIVE_DECISION,
  MATERIALS,
  MATERIALS_BY_ID,
  PRODUCT,
  SITE,
  SUPPLIERS,
  SUPPLIERS_BY_ID,
  TARGET_LABEL,
} from "../reference";
import type {
  ApiClient,
  ExperimentTarget,
  Job,
  MaterialDetail,
  MaterialPeriod,
  MaterialSummary,
  Proposal,
  ProposalStatus,
  ReasonCode,
  RiskLevel,
  SupplierSummary,
  Target,
  VariableInfo,
} from "../types";
import { buildBacktest } from "./backtest";
import { eventRiskMessages, materialEvents, proposalEvents } from "./events";
import { FOLDS, buildExperiments, trace } from "./experiments";
import { HORIZON, buildDemand, buildSupplierSeries, materialNeeds, priceAt, totalDemand } from "./forecasts";
import { addMonths, clone, round, sleep } from "./util";

// ---------------------------------------------------------------- static forecasts
const demand = buildDemand();
const total = totalDemand(demand);
const supplierSeries = buildSupplierSeries();
const needs = Object.fromEntries(MATERIALS.map((m) => [m.material_id, materialNeeds(total, m.material_id)]));
const backtest = buildBacktest();

/** Average monthly need over the horizon (kg). */
const avgNeed = (materialId: string, q: "need_p50" | "need_p90" = "need_p50") =>
  needs[materialId].reduce((s, n) => s + n[q], 0) / needs[materialId].length;

/** Round a kg quantity to a sensible order size. */
const roundQty = (v: number) => (v >= 10000 ? round(v, -2) : v >= 1000 ? round(v, -1) : v >= 10 ? round(v) : round(v, 1));

// ---------------------------------------------------------------- inventory state
interface Inventory {
  stock: number;
  onOrder: { period: string; qty: number; supplier_id: string }[];
  risk: RiskLevel;
  riskMessage: string;
}

interface InventorySpec {
  stockMonths: number;
  orders?: [periodIndex: number, monthsOfNeed: number, supplierId: string][];
  risk?: RiskLevel;
  message?: string;
}

const INVENTORY_SPEC: Record<string, InventorySpec> = {
  hazelnuts: {
    stockMonths: 1.3,
    orders: [[1, 1.2, "hazelnuts__TR"]],
    risk: "high",
    message:
      "Turkish hazelnut arrivals to France ran at about 60% of forecast from Sep 2025 to Aug 2026 (8 of 12 months below range) while Italian arrivals doubled. Forecast fill rate of the Turkish flow ~60% (P50), price +35% by May 2027, port strike risk in January (+6 days). Projected stock-out in January without action.",
  },
  fat_reduced_cocoa: {
    stockMonths: 1.4,
    orders: [[1, 1.0, "fat_reduced_cocoa__BE"]],
    risk: "medium",
    message:
      "Cocoa prices forecast +14 to +16% over the horizon. The Belgian flow fell below its forecast range in 8 of 12 months (P50 fill rate ~72%), so January deliveries may be partial; projected stock-out in February.",
  },
  malt_extract: { stockMonths: 2.2 },
  wheat_flour: { stockMonths: 0.9, orders: [[0, 0.5, "wheat_flour__DE"]] },
  sugar: { stockMonths: 1.8 },
  cane_sugar: { stockMonths: 1.2, orders: [[0, 0.6, "cane_sugar__DE"]] },
  palm_oil: {
    stockMonths: 1.0,
    orders: [[0, 0.4, "palm_oil__NL"]],
    message: "One month of cover only, and both import flows lose availability from January when Indonesia's B50 mandate diverts palm oil to biodiesel.",
  },
  honey: {
    stockMonths: 1.4,
    orders: [[1, 0.8, "honey__UA"]],
    message: "The open January order comes from the Ukrainian flow, whose deliveries are disrupted until March.",
  },
  skimmed_milk_powder: { stockMonths: 1.3 },
};

function buildInventory(materialId: string): Inventory {
  const spec: InventorySpec = INVENTORY_SPEC[materialId] ?? {
    stockMonths: 1.5,
    orders: SUPPLIERS.some((s) => s.material_id === materialId) ? [[1, 0.8, `${SUPPLIERS.find((s) => s.material_id === materialId)!.supplier_id}`]] : [],
  };
  const need = avgNeed(materialId);
  // As in the backend: applied external events are cited in the risk message and raise the risk to at least medium.
  const events = eventRiskMessages(materialId).map((m) => `${m[0].toUpperCase()}${m.slice(1)}.`);
  const risk = spec.risk ?? "low";
  return {
    stock: roundQty(need * spec.stockMonths),
    onOrder: (spec.orders ?? []).map(([i, months, supplier_id]) => ({ period: HORIZON[i], qty: roundQty(need * months), supplier_id })),
    risk: events.length && risk === "low" ? "medium" : risk,
    riskMessage: [spec.message ?? "", ...events].filter(Boolean).join(" "),
  };
}

const inventory: Record<string, Inventory> = Object.fromEntries(MATERIALS.map((m) => [m.material_id, buildInventory(m.material_id)]));

// ---------------------------------------------------------------- proposals
/** Delivery month = order month + lead time (rounded to whole months). */
const deliveryPeriod = (orderPeriod: string, leadDays: number) => addMonths(orderPeriod, Math.round(leadDays / 30));

function proposal(
  n: number,
  material_id: string,
  supplier_id: string,
  order_period: string,
  monthsOfNeed: number,
  reason_code: ReasonCode,
  explanation: string,
  status: ProposalStatus = "pending",
): Proposal {
  const m = MATERIALS_BY_ID[material_id];
  const s = SUPPLIERS_BY_ID[supplier_id];
  const delivery_period = deliveryPeriod(order_period, s.nominal_lead_days);
  const unit = priceAt(supplierSeries[supplier_id], delivery_period);
  const qty = roundQty(avgNeed(material_id, "need_p90") * monthsOfNeed);
  return {
    proposal_id: `prop-2026m12-${String(n).padStart(3, "0")}`,
    material_id,
    material_name: m.name,
    unit: m.unit,
    supplier_id,
    supplier_name: s.name,
    order_period,
    delivery_period,
    qty,
    expected_unit_price: unit,
    expected_cost: round(qty * unit, 2),
    reason_code,
    explanation,
    status,
    qty_override: null,
    langfuse_url: trace(`mistral-explain-prop-${String(n).padStart(3, "0")}`),
    // Every proposal of a material touched by an applied event carries the event(s) (backend tag_orders).
    event_adjusted: proposalEvents(material_id).length > 0,
    events: proposalEvents(material_id),
  };
}

const proposals: Proposal[] = [
  proposal(1, "hazelnuts", "hazelnuts__IT", "2026-12-01", 1.5, "supplier_switch",
    "Turkish hazelnut arrivals to France ran at about 60% of forecast from Sep 2025 to Aug 2026 (8 of 12 months below the forecast range), and the Timestral fill-rate forecast for the Turkish flow stays near 60% (P50). The Turkish order due in January would deliver only part of its volume. Switching about 1.5 months of P90 need to the Italian flow, which doubled over the same period, covers January and February for a unit price about a quarter higher but a much lower stock-out risk."),
  proposal(2, "hazelnuts", "hazelnuts__IT", "2027-01-01", 1.0, "forward_buy",
    "Timestral forecasts Turkish hazelnut prices +35% (P50) by May 2027 and Italian prices +12%. Buying one more month of P90 need in January (shelf life 9 months) avoids most of the expected increase for a small storage cost."),
  proposal(3, "hazelnuts", "hazelnuts__IT", "2026-12-01", 0.5, "safety_stock",
    "The half month of safety stock for the Easter peak (March 2027) was planned on the Georgian flow (P50 fill rate ~84%). The H agent found a report of crop damage in Georgia announced on 29 Oct 2026: in the event scenario the Georgian availability drops to ×0.70 (fill rate ~59%), below the 70% reliability threshold, so the safety stock moves to the Italian flow despite a higher unit price."),
  proposal(4, "fat_reduced_cocoa", "fat_reduced_cocoa__NL", "2026-12-01", 2.0, "forward_buy",
    "The cocoa index stays bullish: the Dutch flow's P50 price rises about 16% over the 6-month horizon. A forward buy of about 2 months of need (shelf life 24 months) costs less in storage than the expected increase. The Netherlands ships about 60% of French fat-reduced cocoa imports."),
  proposal(5, "fat_reduced_cocoa", "fat_reduced_cocoa__DE", "2027-01-01", 0.5, "safety_stock",
    "The Belgian flow fell below its forecast range in 8 of 12 months (P50 fill rate ~72%). Half a month of safety stock from the German flow protects the filling line if the January Belgian delivery is partial."),
  proposal(6, "wheat_flour", "wheat_flour__DE", "2026-12-01", 1.0, "replenish",
    "Routine replenishment: stock and the open December order run out in January, right after the December peak. The German flow (about two thirds of French wheat flour imports, 7-day lead time) is retained for its reliability."),
  proposal(7, "sugar", "sugar__DE", "2027-01-01", 1.0, "replenish",
    "Current stock covers well over a month of need. Order timed on the flat sugar price forecast: no forward buy."),
  proposal(8, "palm_oil", "palm_oil__NL", "2026-12-01", 1.0, "replenish",
    "Palm oil goes into both shell and filling (about 180 kg per tonne of biscuit). Replenishment sized on the P90 need of the December peak."),
  proposal(9, "skimmed_milk_powder", "skimmed_milk_powder__GB", "2027-01-01", 1.0, "replenish",
    "UK flow with customs checks (P50 delay ~3 days, fill rate ~93%): the order is placed one month ahead of the February need."),
  proposal(10, "cane_sugar", "cane_sugar__DE", "2026-12-01", 1.0, "replenish",
    "Standard replenishment of cane sugar for January shell production.", "approved"),
  proposal(11, "hazelnuts", "hazelnuts__TR", "2026-12-01", 1.0, "replenish",
    "Replenishment from the usual origin (lowest price), despite a forecast fill rate of about 60%.", "rejected"),
  proposal(12, "honey", "honey__ES", "2026-12-01", 1.0, "supplier_switch",
    "The H agent found a report of Ukrainian honey supply disruption (winter colony losses and hostilities; exports down 10-20% in 2026) announced on 15 Apr 2026. In the event scenario the Ukrainian flow's availability drops to ×0.70 for December, so the open order may arrive short. One month of P90 need is ordered from the Spanish flow (about 9 days lead time) to cover the shortfall."),
];

const executed = new Map<string, string>();

// ---------------------------------------------------------------- derived views
/** Months of P50 need covered by the stock. */
function cover(stock: number, monthly: { need_p50: number }[]): number {
  let left = stock;
  for (let i = 0; i < monthly.length; i++) {
    const need = monthly[i].need_p50;
    if (left < need) return round(i + left / need, 1);
    left -= need;
  }
  return monthly.length;
}

function effectiveQty(p: Proposal) {
  return p.status === "modified" && p.qty_override != null ? p.qty_override : p.qty;
}

function periodFlows(materialId: string): MaterialPeriod[] {
  const inv = inventory[materialId];
  let stock = inv.stock;
  return needs[materialId].map((n) => {
    // Expected deliveries are discounted by the supplier's forecast fill rate (P50) for that month.
    const fill = (supplierId: string) => supplierSeries[supplierId]?.fill_rate.find((f) => f.period === n.period)?.p50 ?? 1;
    let incoming = inv.onOrder.filter((o) => o.period === n.period).reduce((s, o) => s + o.qty * fill(o.supplier_id), 0);
    incoming += proposals
      .filter((p) => p.material_id === materialId && (p.status === "approved" || p.status === "modified") && p.delivery_period === n.period)
      .reduce((s, p) => s + effectiveQty(p) * fill(p.supplier_id), 0);
    stock = stock + incoming - n.need_p50;
    return { period: n.period, need_p50: n.need_p50, need_p90: n.need_p90, projected_stock: round(stock), incoming: round(incoming) };
  });
}

function materialSummary(materialId: string): MaterialSummary {
  const m = MATERIALS_BY_ID[materialId];
  const inv = inventory[materialId];
  const n = needs[materialId];
  return {
    material_id: materialId,
    name: m.name,
    unit: m.unit,
    need_horizon_p50: round(n.reduce((s, w) => s + w.need_p50, 0)),
    need_horizon_p90: round(n.reduce((s, w) => s + w.need_p90, 0)),
    stock: inv.stock,
    on_order: inv.onOrder.reduce((s, o) => s + o.qty, 0),
    cover_months: cover(inv.stock, n),
    risk: inv.risk,
    pending_proposals: proposals.filter((p) => p.material_id === materialId && p.status === "pending").length,
  };
}

const SUPPLIER_RISK: Record<string, RiskLevel> = {
  hazelnuts__TR: "high",
  fat_reduced_cocoa__BE: "high",
  hazelnuts__IT: "medium",
  hazelnuts__GE: "medium",
  fat_reduced_cocoa__NL: "medium",
  honey__UA: "medium",
};

function supplierSummary(id: string): SupplierSummary {
  const s = SUPPLIERS_BY_ID[id];
  const series = supplierSeries[id];
  const first = series.price[0].p50;
  const last = series.price[series.price.length - 1].p50;
  const median = (xs: number[]) => {
    const sorted = [...xs].sort((a, b) => a - b);
    return sorted[Math.floor(sorted.length / 2)];
  };
  return {
    supplier_id: id,
    name: s.name,
    material_id: s.material_id,
    city: s.city,
    country: s.country,
    lat: s.lat,
    lon: s.lon,
    nominal_lead_days: s.nominal_lead_days,
    price_trend_pct: round((last / first - 1) * 100, 1),
    delay_days_p50: round(median(series.delay_days.map((d) => d.p50)), 1),
    fill_rate_p50: round(median(series.fill_rate.map((d) => d.p50)), 3),
    risk: SUPPLIER_RISK[id] ?? "low",
  };
}

// ---------------------------------------------------------------- experiments & jobs
const experiments: ExperimentTarget[] = buildExperiments();

interface MockJob {
  job: Job;
  steps: string[];
  polls: number;
  onDone: () => Record<string, unknown>;
}
const jobs = new Map<string, MockJob>();
let jobCounter = 0;
let runCounter = 100;

function newJob(kind: string, steps: string[], onDone: () => Record<string, unknown>): string {
  jobCounter += 1;
  const job_id = `job-${kind}-${String(jobCounter).padStart(4, "0")}`;
  jobs.set(job_id, { job: { job_id, kind, status: "queued", log: [], result: null }, steps, polls: 0, onDone });
  return job_id;
}

function advance(mj: MockJob) {
  mj.polls += 1;
  if (mj.job.status === "done" || mj.job.status === "failed") return;
  if (mj.polls === 1) {
    mj.job.status = "running";
  }
  const next = mj.steps[mj.job.log.length];
  if (next) mj.job.log.push(next);
  if (mj.job.log.length >= mj.steps.length && mj.polls > mj.steps.length) {
    mj.job.result = mj.onDone();
    mj.job.status = "done";
  }
}

function nowTs(): string {
  // Deterministic "now" for mocks: the decision context (as_of + a minute per run).
  runCounter += 1;
  const d = new Date("2026-12-05T10:00:00Z");
  d.setUTCMinutes(d.getUTCMinutes() + runCounter - 100);
  return d.toISOString().replace(".000", "");
}

/** Deterministic re-tune outcome for a variable (ΔWAPE as a ratio). */
function retuneDelta(v: VariableInfo): number {
  if (v.delta_wape != null) return round(v.delta_wape * 0.8 + 0.0005, 4);
  const h = [...v.name].reduce((s, c) => s + c.charCodeAt(0), 0);
  return round(((h % 5) - 3) / 1000 - 0.0005, 4); // between -0.35 and +0.15 pp
}

const PCT = (r: number) => `${(r * 100).toFixed(1)}%`;

const NEW_SIGNALS: { target: string; variable: VariableInfo }[] = [
  {
    target: "price",
    variable: {
      name: "cocoa_drought_ivory_coast",
      description: "Rainfall deficit over the 2026/27 cocoa season (Ivory Coast, Ghana)",
      status: "discovered",
      delta_wape: null,
      note: "Discovered by the H agent, to be evaluated.",
    },
  },
  {
    target: "demand",
    variable: {
      name: "paris_agricultural_show_2027",
      description: "Paris International Agricultural Show (late February), Brittany stand",
      status: "discovered",
      delta_wape: null,
      note: "Discovered by the H agent, to be evaluated.",
    },
  },
];

// ---------------------------------------------------------------- client
const latency = () => sleep(120);

function findProposal(id: string): Proposal {
  const p = proposals.find((x) => x.proposal_id === id);
  if (!p) throw new Error(`Proposal not found: ${id}`);
  return p;
}

export const mockApi: ApiClient = {
  async getOverview() {
    await latency();
    const mats = MATERIALS.map((m) => materialSummary(m.material_id));
    const tonnes = total.reduce((s, t) => s + t.p50, 0);
    const ly = total.reduce((s, t) => s + (t.last_year ?? 0), 0);
    const budget = MATERIALS.reduce((s, m) => {
      const prices = SUPPLIERS.filter((x) => x.material_id === m.material_id).map((x) => {
        const series = supplierSeries[x.supplier_id].price;
        return series.reduce((a, p) => a + p.p50, 0) / series.length;
      });
      return prices.length ? s + materialSummary(m.material_id).need_horizon_p50 * Math.min(...prices) : s;
    }, 0);
    const order: Record<RiskLevel, number> = { high: 0, medium: 1, low: 2 };
    return clone({
      as_of: AS_OF,
      decision_period: LIVE_DECISION,
      horizon_months: HORIZON_MONTHS,
      site: SITE,
      product: PRODUCT,
      kpis: {
        demand_next_horizon_t: round(tonnes, 1),
        demand_vs_last_year_pct: round((tonnes / ly - 1) * 100, 1),
        purchase_budget_eur: round(budget),
        proposals_pending: proposals.filter((p) => p.status === "pending").length,
        materials_at_risk: mats.filter((m) => m.risk !== "low").length,
      },
      risks: mats
        .filter((m) => m.risk !== "low")
        .sort((a, b) => order[a.risk] - order[b.risk])
        .map((m) => ({ material_id: m.material_id, level: m.risk, message: inventory[m.material_id].riskMessage })),
      demand_total: total,
      disclaimer: DISCLAIMER,
    });
  },

  async getDemand() {
    await latency();
    return clone({ channels: demand });
  },

  async getMaterials() {
    await latency();
    return MATERIALS.map((m) => materialSummary(m.material_id));
  },

  async getMaterial(materialId) {
    await latency();
    if (!MATERIALS_BY_ID[materialId]) throw new Error(`Unknown material: ${materialId}`);
    const detail: MaterialDetail = {
      material: materialSummary(materialId),
      weekly: periodFlows(materialId),
      suppliers: SUPPLIERS.filter((s) => s.material_id === materialId).map((s) => ({
        supplier_id: s.supplier_id,
        name: s.name,
        nominal_lead_days: s.nominal_lead_days,
        ...supplierSeries[s.supplier_id],
      })),
      proposals: proposals.filter((p) => p.material_id === materialId),
      events: materialEvents(materialId),
    };
    return clone(detail);
  },

  async getSuppliers() {
    await latency();
    return { site: { ...SITE }, suppliers: SUPPLIERS.map((s) => supplierSummary(s.supplier_id)) };
  },

  async getProposals(status = "pending") {
    await latency();
    return clone(status === "all" ? proposals : proposals.filter((p) => p.status === status));
  },

  async approveProposal(id) {
    await latency();
    const p = findProposal(id);
    p.status = "approved";
    p.qty_override = null;
    return clone(p);
  },

  async modifyProposal(id, body) {
    await latency();
    const p = findProposal(id);
    if (!(body.qty > 0)) throw new Error("The quantity must be positive.");
    p.status = "modified";
    p.qty_override = body.qty;
    return clone(p);
  },

  async rejectProposal(id) {
    await latency();
    const p = findProposal(id);
    p.status = "rejected";
    return clone(p);
  },

  async executeProposal(id) {
    await latency();
    const p = findProposal(id);
    if (p.status !== "approved" && p.status !== "modified") {
      throw new Error("Proposal not approved: execution refused (NotApprovedError).");
    }
    const existing = executed.get(id);
    if (existing) return { po_id: existing, status: "outbox" };
    const po_id = `po-${id.replace("prop-", "")}`;
    executed.set(id, po_id);
    return { po_id, status: "outbox" };
  },

  async getBacktest() {
    await latency();
    return clone(backtest);
  },

  async getExperiments() {
    await latency();
    return clone({ targets: experiments });
  },

  async addVariable({ target, name }) {
    await latency();
    const t = experiments.find((x) => x.target === target);
    const v = t?.variables.find((x) => x.name === name);
    if (!t || !v) throw new Error(`Unknown variable: ${target}/${name}`);
    const base = t.frozen ? t.experiments.find((e) => e.vars.join() === t.frozen!.vars.join())?.wape : undefined;
    const ref = base ?? t.experiments[t.experiments.length - 1]?.wape ?? 0.15;
    const delta = retuneDelta(v);
    const after = round(ref + delta, 4);
    const folds = FOLDS.replace("cv ", "").split(" · ");
    const job_id = newJob(
      "retune",
      [
        `Adding “${name}” back into the “${TARGET_LABEL[target as Target] ?? target}” configuration.`,
        "Mistral Vibe: re-running the tuning on the 3 validation folds (Timestral).",
        `Fold ${folds[0]}: WAPE ${PCT(after + 0.004)}.`,
        `Fold ${folds[1]}: WAPE ${PCT(after - 0.003)}.`,
        `Fold ${folds[2]}: WAPE ${PCT(after - 0.001)}.`,
        `Holdout (decision ${HOLDOUT_DECISION}) not accessed: assert_tuning_allowed guard active.`,
        delta < 0
          ? `Result: WAPE ${PCT(after)} vs ${PCT(ref)} → variable kept.`
          : `Result: WAPE ${PCT(after)} vs ${PCT(ref)} → variable dropped again.`,
      ],
      () => {
        v.status = delta < 0 ? "kept" : "dropped";
        v.delta_wape = delta;
        v.note = delta < 0 ? "Added back by the user: gain confirmed." : "Added back by the user: no gain, dropped again.";
        const vars = [...(t.frozen?.vars ?? []), name];
        const n = t.experiments.length + 1;
        t.experiments.push({
          run_id: `${target}-r${String(n).padStart(2, "0")}`,
          ts: nowTs(),
          fold: FOLDS,
          vars,
          wape: after,
          wql: round(after * 0.82, 4),
          mase: null,
          note: `Manual re-add of ${name}: ${delta < 0 ? "gain" : "loss"} of ${Math.abs(delta * 100).toFixed(1)} pp.`,
          langfuse_url: trace(`vibe-${target}-retune-${name}`),
        });
        return { target, name, wape_before: ref, wape_after: after, kept: delta < 0 };
      },
    );
    return { job_id };
  },

  async discover({ query }) {
    await latency();
    const job_id = newJob(
      "discover",
      [
        `H agent: request “${query}”.`,
        "Opening the browser, searching “Turkey hazelnut frost April 2025”.",
        "Reading: April 2025 frost damage in the Black Sea orchards (announced 2025-08-10).",
        "Searching “Georgia hazelnut crop 2026”: crop damage reported, announced 2026-10-29.",
        "Searching “cocoa price record 2025”: record cocoa prices, announced 2025-02-06.",
        "bp verify-signals: source dates checked against the announcement (more than 45 days apart = rejected).",
        "Saving the verified signals to external_signals (announcement date before the decision month).",
      ],
      () => {
        const added: string[] = [];
        for (const s of NEW_SIGNALS) {
          const t = experiments.find((x) => x.target === s.target);
          if (t && !t.variables.some((v) => v.name === s.variable.name)) {
            t.variables.push({ ...s.variable });
            added.push(s.variable.name);
          }
        }
        return {
          signals: ["turkey_april_frost_hazelnut_crop_damage", "cocoa_price_record_surge", ...added],
          new_variables: added,
          langfuse_url: trace("h-agent-discover"),
        };
      },
    );
    return { job_id };
  },

  async getJob(jobId) {
    await sleep(60);
    const mj = jobs.get(jobId);
    if (!mj) throw new Error(`Unknown job: ${jobId}`);
    advance(mj);
    return clone(mj.job);
  },
};
