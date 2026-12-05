// In-memory mock implementation of the HTTP contract (CONTRACTS.md, "API HTTP").
// Data are illustrative ("données de démonstration"); mutations update this in-memory state only.

import {
  AS_OF,
  DISCLAIMER,
  HORIZON_WEEKS,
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
  MaterialSummary,
  MaterialWeek,
  Proposal,
  ProposalStatus,
  ReasonCode,
  RiskLevel,
  SupplierSummary,
  Target,
  VariableInfo,
} from "../types";
import { buildBacktest } from "./backtest";
import { buildExperiments, trace } from "./experiments";
import { HORIZON, buildDemand, buildSupplierSeries, materialNeeds, priceAt, totalDemand } from "./forecasts";
import { addWeeks, clone, round, sleep } from "./util";

// ---------------------------------------------------------------- static forecasts
const demand = buildDemand();
const total = totalDemand(demand);
const supplierSeries = buildSupplierSeries();
const needs = Object.fromEntries(MATERIALS.map((m) => [m.material_id, materialNeeds(total, m.material_id)]));
const backtest = buildBacktest();

// ---------------------------------------------------------------- inventory state
interface Inventory {
  stock: number;
  onOrder: { week: string; qty: number; supplier_id: string }[];
  risk: RiskLevel;
  riskMessage: string;
}

const inventory: Record<string, Inventory> = {
  farine: { stock: 9500, onOrder: [{ week: "2026-12-14", qty: 4000, supplier_id: "minoterie_finistere" }], risk: "low", riskMessage: "" },
  beurre: {
    stock: 2300,
    onOrder: [{ week: "2026-12-14", qty: 1500, supplier_id: "beurrerie_bretonne" }],
    risk: "medium",
    riskMessage: "Pic de Noël : besoin P90 de ~1 900 kg/sem. et DLUO de 8 semaines limitant l'achat anticipé. Prix du beurre AOP prévu +9 à +11 %.",
  },
  sucre: { stock: 14000, onOrder: [], risk: "low", riskMessage: "" },
  chocolat: {
    stock: 3600,
    onOrder: [{ week: "2026-12-28", qty: 2000, supplier_id: "chocolatier_rhone" }],
    risk: "medium",
    riskMessage: "Indice cacao haussier : prix P50 +12 à +14 % sur l'horizon ; taux de service de la Chocolaterie du Rhône P10 à ~79 % en hiver.",
  },
  noisettes: {
    stock: 2400,
    onOrder: [{ week: "2027-01-18", qty: 2000, supplier_id: "noisettes_turquie" }],
    risk: "high",
    riskMessage:
      "Gel 2025 en mer Noire : taux de service prévu de Fındık Karadeniz ~45 % (P50) et prix +52 % ; grève portuaire attendue en janvier (+6 j de retard). Rupture projetée début janvier sans action.",
  },
  oeufs: { stock: 700, onOrder: [{ week: "2026-12-14", qty: 250, supplier_id: "oeufs_bretagne" }], risk: "low", riskMessage: "" },
  sachets: { stock: 180000, onOrder: [{ week: "2027-01-04", qty: 100000, supplier_id: "emballages_rennes" }], risk: "low", riskMessage: "" },
  cartons: { stock: 12000, onOrder: [], risk: "low", riskMessage: "" },
};

// ---------------------------------------------------------------- proposals
function proposal(
  n: number,
  material_id: string,
  supplier_id: string,
  order_week: string,
  qty: number,
  reason_code: ReasonCode,
  explanation: string,
  status: ProposalStatus = "pending",
): Proposal {
  const m = MATERIALS_BY_ID[material_id];
  const s = SUPPLIERS_BY_ID[supplier_id];
  const delivery_week = addWeeks(order_week, s.nominal_lead_weeks);
  const unit = priceAt(supplierSeries[supplier_id], delivery_week);
  return {
    proposal_id: `prop-2026w50-${String(n).padStart(3, "0")}`,
    material_id,
    material_name: m.name,
    unit: m.unit,
    supplier_id,
    supplier_name: s.name,
    order_week,
    delivery_week,
    qty,
    expected_unit_price: unit,
    expected_cost: round(qty * unit, 2),
    reason_code,
    explanation,
    status,
    qty_override: null,
    langfuse_url: trace(`mistral-explain-prop-${String(n).padStart(3, "0")}`),
  };
}

const proposals: Proposal[] = [
  proposal(1, "noisettes", "noisettes_piemont", "2026-12-07", 2400, "supplier_switch",
    "Le taux de service prévu de Fındık Karadeniz tombe à 45 % (P50) après le gel d'avril 2025 sur les vergers de la mer Noire : la commande turque en cours (2 000 kg, livraison le 18 janv.) ne livrerait que ~900 kg. Basculer 2 400 kg vers Noisettes du Piémont (4 semaines) couvre la demande P90 de janvier, pour un prix unitaire ~30 % plus élevé mais un risque de rupture fortement réduit."),
  proposal(2, "noisettes", "noisettes_piemont", "2026-12-14", 1800, "forward_buy",
    "Timestral prévoit +22 % sur le prix du Piémont d'ici juin (P50) et +52 % côté turc. Acheter dès maintenant 1 800 kg (≈ 10 semaines de besoin après Noël, DLUO 39 semaines) évite environ 5 000 € de surcoût attendu, pour un coût de stockage de ~0,06 %/semaine."),
  proposal(3, "chocolat", "chocolatier_rhone", "2026-12-07", 3000, "forward_buy",
    "L'indice cacao reste haussier : prix P50 de la Chocolaterie du Rhône +14 % à 26 semaines. Un achat anticipé de 3 000 kg (≈ 4 mois de besoin, DLUO 52 semaines) coûte moins en stockage que la hausse attendue."),
  proposal(4, "chocolat", "chocolatier_basque", "2026-12-14", 800, "safety_stock",
    "Taux de service P10 de la Chocolaterie du Rhône à ~79 % en janvier : un stock de sécurité de 800 kg chez un second fournisseur protège le pic de Pâques (semaine du 22 mars) en cas de livraison partielle."),
  proposal(5, "beurre", "beurrerie_bretonne", "2026-12-07", 1600, "replenish",
    "Pic de Noël : besoin P90 d'environ 1 900 kg la semaine du 14 déc. Sans cette commande, le stock projeté passe sous zéro dès la semaine du 21 déc. Quantité plafonnée par la DLUO du beurre (8 semaines)."),
  proposal(6, "beurre", "laiterie_normande", "2026-12-14", 2000, "replenish",
    "Couverture de janvier (besoin P50 ≈ 800 kg/semaine). La Laiterie Normande est ~5 % moins chère que la Beurrerie Bretonne pour un taux de service prévu équivalent (95 %)."),
  proposal(7, "farine", "minoterie_finistere", "2026-12-14", 8000, "replenish",
    "Réassort courant : couverture projetée de 1,6 semaine fin décembre. La Minoterie du Finistère (1 semaine, circuit court) est retenue malgré un prix +10 % vs Beauce : délai et fiabilité priment pendant le pic."),
  proposal(8, "sucre", "sucrerie_picardie", "2027-01-11", 6000, "replenish",
    "Couverture actuelle confortable (≈ 11 semaines). Commande calée sur la tendance baissière du sucre (−2 % prévu) : pas d'achat anticipé."),
  proposal(9, "oeufs", "oeufs_bretagne", "2026-12-07", 700, "replenish",
    "Ovoproduits à DLUO courte (4 semaines) : commande ajustée au pic de Noël (besoin P90 ≈ 380 kg la semaine du 14 déc.)."),
  proposal(10, "sachets", "emballages_rennes", "2027-01-25", 150000, "safety_stock",
    "Pâques 2027 (28 mars) puis promotion GMS fin avril : besoin P90 jusqu'à 52 000 sachets/semaine. Stock de sécurité constitué 6 semaines avant le pic."),
  proposal(11, "cartons", "cartonnerie_vannes", "2026-12-07", 6000, "replenish",
    "Réassort standard des cartons x24 pour les expéditions GMS de janvier.", "approved"),
  proposal(12, "noisettes", "noisettes_turquie", "2026-12-07", 1000, "replenish",
    "Réassort chez le fournisseur habituel (prix le plus bas), malgré un taux de service prévu de 45 %.", "rejected"),
];

const executed = new Map<string, string>();

// ---------------------------------------------------------------- derived views
function cover(stock: number, weekly: { need_p50: number }[]): number {
  let left = stock;
  for (let i = 0; i < weekly.length; i++) {
    const need = weekly[i].need_p50;
    if (left < need) return round(i + left / need, 1);
    left -= need;
  }
  return weekly.length;
}

function effectiveQty(p: Proposal) {
  return p.status === "modified" && p.qty_override != null ? p.qty_override : p.qty;
}

function weekly(materialId: string): MaterialWeek[] {
  const inv = inventory[materialId];
  let stock = inv.stock;
  return needs[materialId].map((n) => {
    // Expected deliveries are discounted by the supplier's forecast fill rate (P50) for that week.
    const fill = (supplierId: string) => supplierSeries[supplierId].fill_rate.find((f) => f.week === n.week)?.p50 ?? 1;
    let incoming = inv.onOrder.filter((o) => o.week === n.week).reduce((s, o) => s + o.qty * fill(o.supplier_id), 0);
    incoming += proposals
      .filter((p) => p.material_id === materialId && (p.status === "approved" || p.status === "modified") && p.delivery_week === n.week)
      .reduce((s, p) => s + effectiveQty(p) * fill(p.supplier_id), 0);
    stock = stock + incoming - n.need_p50;
    return { week: n.week, need_p50: n.need_p50, need_p90: n.need_p90, projected_stock: round(stock), incoming: round(incoming) };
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
    cover_weeks: cover(inv.stock, n),
    risk: inv.risk,
    pending_proposals: proposals.filter((p) => p.material_id === materialId && p.status === "pending").length,
  };
}

const SUPPLIER_RISK: Record<string, RiskLevel> = {
  noisettes_turquie: "high",
  noisettes_piemont: "medium",
  chocolatier_rhone: "medium",
  laiterie_normande: "medium",
  beurrerie_bretonne: "medium",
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
    lat: s.lat,
    lon: s.lon,
    nominal_lead_weeks: s.nominal_lead_weeks,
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
  return round(((h % 5) - 3) / 1000 - 0.0005, 4); // between -0.35 and +0.15 pt
}

const PCT = (r: number) => `${(r * 100).toFixed(1).replace(".", ",")} %`;

const NEW_SIGNALS: { target: string; variable: VariableInfo }[] = [
  {
    target: "price",
    variable: {
      name: "secheresse_cacao_cote_ivoire",
      description: "Déficit de pluie sur la campagne cacao 2026/27 (Côte d'Ivoire, Ghana)",
      status: "discovered",
      delta_wape: null,
      note: "Découvert par l'agent H — à évaluer.",
    },
  },
  {
    target: "demand",
    variable: {
      name: "salon_agriculture_2027",
      description: "Salon international de l'agriculture (Paris, fin février) — stand Bretagne",
      status: "discovered",
      delta_wape: null,
      note: "Découvert par l'agent H — à évaluer.",
    },
  },
];

// ---------------------------------------------------------------- client
const latency = () => sleep(120);

function findProposal(id: string): Proposal {
  const p = proposals.find((x) => x.proposal_id === id);
  if (!p) throw new Error(`Proposition introuvable : ${id}`);
  return p;
}

export const mockApi: ApiClient = {
  async getOverview() {
    await latency();
    const mats = MATERIALS.map((m) => materialSummary(m.material_id));
    const kg = total.reduce((s, t) => s + t.p50, 0);
    const ly = total.reduce((s, t) => s + (t.last_year ?? 0), 0);
    const budget = MATERIALS.reduce((s, m) => {
      const prices = SUPPLIERS.filter((x) => x.material_id === m.material_id).map((x) => {
        const series = supplierSeries[x.supplier_id].price;
        return series.reduce((a, p) => a + p.p50, 0) / series.length;
      });
      return s + materialSummary(m.material_id).need_horizon_p50 * Math.min(...prices);
    }, 0);
    const order: Record<RiskLevel, number> = { high: 0, medium: 1, low: 2 };
    return clone({
      as_of: AS_OF,
      decision_week: LIVE_DECISION,
      horizon_weeks: HORIZON_WEEKS,
      site: SITE,
      product: PRODUCT,
      kpis: {
        demand_next_horizon_kg: round(kg),
        demand_vs_last_year_pct: round((kg / ly - 1) * 100, 1),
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
    if (!MATERIALS_BY_ID[materialId]) throw new Error(`Matière inconnue : ${materialId}`);
    const detail: MaterialDetail = {
      material: materialSummary(materialId),
      weekly: weekly(materialId),
      suppliers: SUPPLIERS.filter((s) => s.material_id === materialId).map((s) => ({
        supplier_id: s.supplier_id,
        name: s.name,
        nominal_lead_weeks: s.nominal_lead_weeks,
        ...supplierSeries[s.supplier_id],
      })),
      proposals: proposals.filter((p) => p.material_id === materialId),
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
    if (!(body.qty > 0)) throw new Error("La quantité doit être positive.");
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
      throw new Error("Proposition non approuvée : exécution refusée (NotApprovedError).");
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
    if (!t || !v) throw new Error(`Variable inconnue : ${target}/${name}`);
    const base = t.frozen ? t.experiments.find((e) => e.vars.join() === t.frozen!.vars.join())?.wape : undefined;
    const ref = base ?? t.experiments[t.experiments.length - 1]?.wape ?? 0.15;
    const delta = retuneDelta(v);
    const after = round(ref + delta, 4);
    const job_id = newJob(
      "retune",
      [
        `Réintégration de « ${name} » dans la configuration « ${TARGET_LABEL[target as Target] ?? target} ».`,
        "Mistral Vibe : relance du tuning sur les 3 plis de validation (Timestral-28M).",
        `Pli 2024-03-04 : WAPE ${PCT(after + 0.004)}.`,
        `Pli 2024-09-02 : WAPE ${PCT(after - 0.003)}.`,
        `Pli 2025-03-03 : WAPE ${PCT(after - 0.001)}.`,
        "Holdout (décision 2025-09-01) non consulté — garde-fou assert_tuning_allowed actif.",
        delta < 0
          ? `Résultat : WAPE ${PCT(after)} vs ${PCT(ref)} → variable retenue.`
          : `Résultat : WAPE ${PCT(after)} vs ${PCT(ref)} → variable de nouveau écartée.`,
      ],
      () => {
        v.status = delta < 0 ? "kept" : "dropped";
        v.delta_wape = delta;
        v.note = delta < 0 ? "Réintégrée par l'utilisateur : gain confirmé." : "Réintégrée par l'utilisateur : pas de gain, écartée à nouveau.";
        const vars = [...(t.frozen?.vars ?? []), name];
        const n = t.experiments.length + 1;
        t.experiments.push({
          run_id: `${target}-r${String(n).padStart(2, "0")}`,
          ts: nowTs(),
          fold: "cv 2024-03-04 · 2024-09-02 · 2025-03-03",
          vars,
          wape: after,
          note: `Réintégration manuelle de ${name} : ${delta < 0 ? "gain" : "dégradation"} de ${Math.abs(delta * 100).toFixed(1).replace(".", ",")} pt.`,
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
        `Agent H : demande « ${query} ».`,
        "Ouverture du navigateur, recherche « récolte noisette Turquie gel 2025 ».",
        "Lecture : communiqué du conseil de la noisette (Giresun) — production 2025 en baisse de ~40 %.",
        "Recherche « préavis grève port janvier 2027 » : préavis relevés à Marseille-Fos et au Havre.",
        "Recherche « Festival de Cornouaille 2027 dates » : 21–26 juillet 2027, Quimper.",
        "Recherche « campagne cacao 2026/27 pluviométrie » : déficit de pluie en Côte d'Ivoire.",
        "Enregistrement des signaux dans external_signals (date d'annonce < semaine de décision).",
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
          signals: ["gel_noisette_turquie_2025", "greve_ports", "festival_cornouaille", ...added],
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
    if (!mj) throw new Error(`Job inconnu : ${jobId}`);
    advance(mj);
    return clone(mj.job);
  },
};

export const MOCK_HORIZON = HORIZON;
