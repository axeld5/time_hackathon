// Static reference data mirrored from the backend configuration (recipe, import flows, dates).
// Used for labels and by the mock layer. The live API remains the source of truth.

import type { BacktestMethod, ReasonCode, RiskLevel, Target, VariableStatus } from "./types";

export const DISCLAIMER =
  "Supply and national production data: Eurostat (public). Company sales, stocks and supplier terms are synthetic. Use case inspired by the Biscuiterie de Quimper.";

/** Monthly time step: every period is the first day of its month. Models read history from 2015-01 (config.HISTORY_START). */
export const HISTORY_START = "2015-01-01";
export const AS_OF = "2026-11-30";
export const LIVE_DECISION = "2026-11-01"; // backend config.LIVE_DECISION
export const HORIZON_MONTHS = 6;
/** Backtest holdout: a past 6-month window never scored by the tuner (Mar → Aug 2026, reports/backtests.csv). */
export const HOLDOUT_DECISION = "2026-03-01";
/** Validation folds the tuner scores on (reports/vibe_tuning_log.md). */
export const VALIDATION_DECISIONS = ["2024-09-01", "2025-03-01", "2025-09-01"];

export const SITE = {
  site_id: "quimper",
  name: "Biscuiterie de Quimper (use case, synthetic data)",
  city: "Quimper",
  lat: 47.996,
  lon: -4.102,
};

export const PRODUCT = { product_id: "choc_hazelnut_biscuit", name: "Chocolate-hazelnut biscuit" };

export const CHANNELS: { channel_id: string; name: string }[] = [
  { channel_id: "retail_west", name: "Supermarkets (western France)" },
  { channel_id: "delicatessen", name: "Delicatessens (national)" },
  { channel_id: "own_shops", name: "Own shops (Quimper + coast)" },
  { channel_id: "ecommerce", name: "E-commerce" },
  { channel_id: "export", name: "Export" },
];

export interface MaterialRef {
  material_id: string;
  name: string;
  unit: "kg";
  shelf_life_months: number;
}

const mat = (material_id: string, name: string, shelf_life_months: number): MaterialRef => ({
  material_id,
  name,
  unit: "kg",
  shelf_life_months,
});

/** Recipe ingredients (shell first, then filling-only ingredients). Quantities in kg. */
export const MATERIALS: MaterialRef[] = [
  mat("wheat_flour", "Wheat flour", 9),
  mat("cane_sugar", "Cane sugar", 24),
  mat("palm_oil", "Palm oil", 12),
  mat("palm_kernel_oil", "Palm kernel oil", 12),
  mat("lactose", "Lactose", 24),
  mat("wheat_bran", "Wheat bran", 6),
  mat("milk_powder", "Milk powder", 12),
  mat("honey", "Honey", 24),
  mat("raising_agents", "Raising agents", 24),
  mat("malted_barley_flour", "Malted barley flour", 9),
  mat("fat_reduced_cocoa", "Fat-reduced cocoa", 24),
  mat("salt", "Salt", 60),
  mat("malt_extract", "Malt extract", 12),
  mat("wheat_starch", "Wheat starch", 24),
  mat("soy_lecithin", "Soy lecithin", 18),
  mat("vanillin", "Vanillin", 36),
  mat("sugar", "Sugar", 24),
  mat("hazelnuts", "Hazelnuts", 9),
  mat("skimmed_milk_powder", "Skimmed milk powder", 12),
];
export const MATERIAL_IDS = MATERIALS.map((m) => m.material_id);
export const MATERIALS_BY_ID = Object.fromEntries(MATERIALS.map((m) => [m.material_id, m]));

/**
 * Mock-only copy of the bill of materials as a tree (output <- input, ratio = input per unit of
 * output, same unit). One tonne of biscuit = 600 kg of shell + 400 kg of filling; each component's
 * ingredients are its recipe kg divided by the component's kg. Shared ingredients (palm oil,
 * fat-reduced cocoa, soy lecithin, vanillin) appear under both. The real app never computes needs
 * in the browser: the API returns them.
 */
export interface BomEdge {
  output: string;
  input: string;
  ratio: number;
}

export const ROOT_ITEM = "choc_hazelnut_biscuit";
export const ITEMS: { item_code: string; name: string }[] = [
  { item_code: "choc_hazelnut_biscuit", name: "Chocolate-hazelnut biscuit" },
  { item_code: "shell", name: "Shell" },
  { item_code: "filling", name: "Filling" },
];

/** Recipe in kg per tonne of finished product, per component. */
export const RECIPE_KG_PER_TONNE: Record<"shell" | "filling", Record<string, number>> = {
  shell: {
    wheat_flour: 325,
    cane_sugar: 85,
    palm_oil: 98,
    palm_kernel_oil: 25,
    lactose: 18,
    wheat_bran: 14,
    milk_powder: 11,
    honey: 8,
    raising_agents: 4.5,
    malted_barley_flour: 3,
    fat_reduced_cocoa: 2.5,
    salt: 2,
    malt_extract: 2,
    wheat_starch: 1.5,
    soy_lecithin: 0.4,
    vanillin: 0.1,
  },
  filling: {
    sugar: 200,
    palm_oil: 81.8,
    hazelnuts: 52,
    skimmed_milk_powder: 34.8,
    fat_reduced_cocoa: 29.6,
    soy_lecithin: 1.75,
    vanillin: 0.05,
  },
};
const COMPONENT_KG = { shell: 600, filling: 400 } as const;

export const BOM_EDGES: BomEdge[] = [
  { output: ROOT_ITEM, input: "shell", ratio: COMPONENT_KG.shell / 1000 },
  { output: ROOT_ITEM, input: "filling", ratio: COMPONENT_KG.filling / 1000 },
  ...(Object.keys(RECIPE_KG_PER_TONNE) as ("shell" | "filling")[]).flatMap((component) =>
    Object.entries(RECIPE_KG_PER_TONNE[component]).map(([input, kg]) => ({
      output: component,
      input,
      ratio: kg / COMPONENT_KG[component],
    })),
  ),
];

/** Back-propagate 1 unit of `root` through the tree (topological order) -> leaf quantity per unit. */
export function unitRequirements(root: string = ROOT_ITEM, edges: BomEdge[] = BOM_EDGES): Record<string, number> {
  const children = new Map<string, BomEdge[]>();
  const indeg = new Map<string, number>();
  for (const e of edges) {
    children.set(e.output, [...(children.get(e.output) ?? []), e]);
    indeg.set(e.input, (indeg.get(e.input) ?? 0) + 1);
    if (!indeg.has(e.output)) indeg.set(e.output, 0);
  }
  const queue = [...indeg].filter(([, d]) => d === 0).map(([n]) => n);
  const req: Record<string, number> = { [root]: 1 };
  while (queue.length) {
    const node = queue.shift() as string;
    for (const e of children.get(node) ?? []) {
      req[e.input] = (req[e.input] ?? 0) + (req[node] ?? 0) * e.ratio;
      const d = (indeg.get(e.input) ?? 1) - 1;
      indeg.set(e.input, d);
      if (d === 0) queue.push(e.input);
    }
  }
  return Object.fromEntries(Object.entries(req).filter(([k]) => !children.has(k)));
}

// ---------------------------------------------------------------- import-flow suppliers
/** Country centroids (approximate) and nominal lead time to Quimper, in days. */
export const COUNTRIES: Record<string, { name: string; lat: number; lon: number; lead_days: number }> = {
  BE: { name: "Belgium", lat: 50.64, lon: 4.67, lead_days: 5 },
  DE: { name: "Germany", lat: 51.1, lon: 10.4, lead_days: 7 },
  DK: { name: "Denmark", lat: 56.0, lon: 9.3, lead_days: 9 },
  ES: { name: "Spain", lat: 40.2, lon: -3.6, lead_days: 9 },
  GB: { name: "United Kingdom", lat: 53.0, lon: -1.6, lead_days: 10 },
  GE: { name: "Georgia", lat: 42.2, lon: 43.5, lead_days: 40 },
  IT: { name: "Italy", lat: 43.0, lon: 12.5, lead_days: 12 },
  NL: { name: "Netherlands", lat: 52.2, lon: 5.6, lead_days: 6 },
  TR: { name: "Turkey", lat: 39.0, lon: 35.2, lead_days: 35 },
  UA: { name: "Ukraine", lat: 49.0, lon: 31.4, lead_days: 21 },
  US: { name: "United States", lat: 39.8, lon: -98.6, lead_days: 42 },
};

let regionNames: Intl.DisplayNames | null = null;

/** Display name for an ISO2 country code (known origins first, then Intl, then the code). */
export function countryName(code: string): string {
  if (COUNTRIES[code]) return COUNTRIES[code].name;
  try {
    regionNames ??= new Intl.DisplayNames(["en-GB"], { type: "region" });
    return regionNames.of(code) ?? code;
  } catch {
    return code;
  }
}

export interface SupplierRef {
  supplier_id: string;
  name: string;
  material_id: string;
  country: string;
  city: string;
  lat: number;
  lon: number;
  nominal_lead_days: number;
}

/** Main origin countries of French imports per ingredient (Eurostat, Sep 2025 → Aug 2026). */
const ORIGINS: Record<string, string[]> = {
  wheat_flour: ["DE", "BE"],
  cane_sugar: ["DE", "NL"],
  palm_oil: ["NL", "ES"],
  palm_kernel_oil: ["NL", "BE"],
  lactose: ["DE", "DK"],
  wheat_bran: ["DE", "BE"],
  milk_powder: ["DE", "BE"],
  honey: ["ES", "UA"],
  raising_agents: ["ES", "DE"],
  malted_barley_flour: ["BE", "DE"],
  fat_reduced_cocoa: ["NL", "DE", "BE"],
  salt: ["ES", "DE"],
  malt_extract: [], // no clean product code, hence no import flow
  wheat_starch: ["BE", "NL"],
  soy_lecithin: ["NL", "IT"],
  vanillin: ["US", "DE"],
  sugar: ["DE", "BE"],
  hazelnuts: ["TR", "IT", "GE"],
  skimmed_milk_powder: ["GB", "DE"],
};

export const SUPPLIERS: SupplierRef[] = MATERIALS.flatMap((m) =>
  (ORIGINS[m.material_id] ?? []).map((iso) => {
    const c = COUNTRIES[iso];
    return {
      supplier_id: `${m.material_id}__${iso}`,
      name: `${m.name} — ${c.name} (import flow)`,
      material_id: m.material_id,
      country: iso,
      city: c.name,
      lat: c.lat,
      lon: c.lon,
      nominal_lead_days: c.lead_days,
    };
  }),
);
export const SUPPLIERS_BY_ID = Object.fromEntries(SUPPLIERS.map((s) => [s.supplier_id, s]));

// ---------------------------------------------------------------- English labels
export const RISK_LABEL: Record<RiskLevel, string> = { low: "Low", medium: "Medium", high: "High" };

export const REASON_LABEL: Record<ReasonCode, string> = {
  replenish: "Replenishment",
  forward_buy: "Forward buy",
  supplier_switch: "Supplier switch",
  safety_stock: "Safety stock",
};

export const STATUS_LABEL: Record<string, string> = {
  pending: "Pending",
  approved: "Approved",
  modified: "Modified",
  rejected: "Rejected",
};

export const TARGET_LABEL: Record<Target, string> = {
  demand: "Demand",
  price: "Prices",
  delay: "Delays",
  volume: "Volumes",
};

export const TARGET_DESCRIPTION: Record<Target, string> = {
  demand: "Monthly biscuit demand per sales channel (t/month)",
  price: "Import unit value of each of the 71 Comext import flows (€/kg)",
  delay: "Average delivery delay per supplier (days)",
  volume: "Import volume of each of the 71 Comext import flows (t/month)",
};

export const VARIABLE_STATUS_LABEL: Record<VariableStatus, string> = {
  kept: "Kept",
  dropped: "Dropped",
  never_tried: "Never tried",
  discovered: "Discovered (H agent)",
};

export const METHOD_LABEL: Record<BacktestMethod, string> = {
  seasonal_naive: "Seasonal naive (last year)",
  timestral_history_only: "Timestral — history only",
  timestral_vibe: "Timestral + Vibe variables",
  timestral_enriched: "Timestral + Vibe + H agent signals",
};

export function materialName(id: string): string {
  return MATERIALS_BY_ID[id]?.name ?? id;
}
