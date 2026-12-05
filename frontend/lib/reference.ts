// Static reference data mirrored from backend/biscuitpilot/config.py.
// Used for labels and by the mock layer. The live API remains the source of truth.

import type { BacktestMethod, ReasonCode, RiskLevel, Target, VariableStatus } from "./types";

export const DISCLAIMER = "Données synthétiques — cas d'usage inspiré de la Biscuiterie de Quimper.";

export const LIVE_DECISION = "2026-12-07";
export const AS_OF = "2026-11-30";
export const HOLDOUT_DECISION = "2025-09-01";
export const HORIZON_WEEKS = 26;

export const SITE = {
  site_id: "quimper",
  name: "Biscuiterie de Quimper (cas d'usage, données synthétiques)",
  city: "Quimper",
  lat: 47.996,
  lon: -4.102,
};

export const PRODUCT = { product_id: "petit_choco_noisette", name: "Petit biscuit chocolat-noisette" };

export const CHANNELS: { channel_id: string; name: string }[] = [
  { channel_id: "gms_ouest", name: "GMS Grand Ouest" },
  { channel_id: "epiceries_fines", name: "Épiceries fines (national)" },
  { channel_id: "boutiques", name: "Boutiques propres (Quimper + littoral)" },
  { channel_id: "ecommerce", name: "E-commerce" },
  { channel_id: "export", name: "Export" },
];

export interface MaterialRef {
  material_id: string;
  name: string;
  unit: "kg" | "unit";
  shelf_life_weeks: number;
}

export const MATERIALS: MaterialRef[] = [
  { material_id: "farine", name: "Farine de blé", unit: "kg", shelf_life_weeks: 26 },
  { material_id: "beurre", name: "Beurre AOP", unit: "kg", shelf_life_weeks: 8 },
  { material_id: "sucre", name: "Sucre", unit: "kg", shelf_life_weeks: 104 },
  { material_id: "chocolat", name: "Chocolat noir 55%", unit: "kg", shelf_life_weeks: 52 },
  { material_id: "noisettes", name: "Noisettes torréfiées", unit: "kg", shelf_life_weeks: 39 },
  { material_id: "oeufs", name: "Œufs (ovoproduits)", unit: "kg", shelf_life_weeks: 4 },
  { material_id: "sachets", name: "Sachets 150 g", unit: "unit", shelf_life_weeks: 104 },
  { material_id: "cartons", name: "Cartons x24", unit: "unit", shelf_life_weeks: 104 },
];
export const MATERIAL_IDS = MATERIALS.map((m) => m.material_id);
export const MATERIALS_BY_ID = Object.fromEntries(MATERIALS.map((m) => [m.material_id, m]));

/**
 * Mock-only copy of backend/biscuitpilot/master/bom.csv: the bill of materials as a tree
 * (output <- input, ratio = input per unit of output, losses included). The real app never
 * computes needs in the browser: the API returns them.
 */
export interface BomEdge {
  output: string;
  input: string;
  ratio: number;
}

export const ROOT_ITEM = "petit_choco_noisette";
export const BOM_EDGES: BomEdge[] = [
  { output: "petit_choco_noisette", input: "biscuit_nu", ratio: 1.0 },
  { output: "petit_choco_noisette", input: "sachets", ratio: 6.666667 },
  { output: "petit_choco_noisette", input: "cartons", ratio: 0.277778 },
  { output: "biscuit_nu", input: "pate_sablee", ratio: 0.842105 },
  { output: "biscuit_nu", input: "garniture_choco_noisette", ratio: 0.210526 },
  { output: "pate_sablee", input: "farine", ratio: 0.44 },
  { output: "pate_sablee", input: "beurre", ratio: 0.25 },
  { output: "pate_sablee", input: "sucre", ratio: 0.17 },
  { output: "pate_sablee", input: "oeufs", ratio: 0.05 },
  { output: "garniture_choco_noisette", input: "chocolat", ratio: 0.6 },
  { output: "garniture_choco_noisette", input: "noisettes", ratio: 0.4 },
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

export interface SupplierRef {
  supplier_id: string;
  name: string;
  material_id: string;
  city: string;
  lat: number;
  lon: number;
  nominal_lead_weeks: number;
  min_order: number;
}

export const SUPPLIERS: SupplierRef[] = [
  { supplier_id: "minoterie_finistere", name: "Minoterie du Finistère (fictif)", material_id: "farine", city: "Châteaulin", lat: 48.197, lon: -4.09, nominal_lead_weeks: 1, min_order: 500 },
  { supplier_id: "moulin_beauce", name: "Moulins de Beauce (fictif)", material_id: "farine", city: "Chartres", lat: 48.446, lon: 1.489, nominal_lead_weeks: 2, min_order: 1000 },
  { supplier_id: "beurrerie_bretonne", name: "Beurrerie Bretonne (fictif)", material_id: "beurre", city: "Landerneau", lat: 48.45, lon: -4.25, nominal_lead_weeks: 1, min_order: 200 },
  { supplier_id: "laiterie_normande", name: "Laiterie Normande (fictif)", material_id: "beurre", city: "Isigny-sur-Mer", lat: 49.318, lon: -1.102, nominal_lead_weeks: 2, min_order: 500 },
  { supplier_id: "sucrerie_picardie", name: "Sucrerie de Picardie (fictif)", material_id: "sucre", city: "Roye", lat: 49.7, lon: 2.79, nominal_lead_weeks: 2, min_order: 1000 },
  { supplier_id: "sucrerie_champagne", name: "Sucrerie de Champagne (fictif)", material_id: "sucre", city: "Bazancourt", lat: 49.37, lon: 4.17, nominal_lead_weeks: 2, min_order: 1000 },
  { supplier_id: "chocolatier_rhone", name: "Chocolaterie du Rhône (fictif)", material_id: "chocolat", city: "Tain-l'Hermitage", lat: 45.07, lon: 4.85, nominal_lead_weeks: 3, min_order: 200 },
  { supplier_id: "chocolatier_basque", name: "Chocolaterie Basque (fictif)", material_id: "chocolat", city: "Bayonne", lat: 43.49, lon: -1.47, nominal_lead_weeks: 3, min_order: 200 },
  { supplier_id: "noisettes_piemont", name: "Noisettes du Piémont (fictif)", material_id: "noisettes", city: "Alba (IT)", lat: 44.7, lon: 8.03, nominal_lead_weeks: 4, min_order: 100 },
  { supplier_id: "noisettes_turquie", name: "Fındık Karadeniz (fictif)", material_id: "noisettes", city: "Giresun (TR)", lat: 40.91, lon: 38.39, nominal_lead_weeks: 8, min_order: 500 },
  { supplier_id: "oeufs_bretagne", name: "Ovoproduits de Bretagne (fictif)", material_id: "oeufs", city: "Loudéac", lat: 48.18, lon: -2.75, nominal_lead_weeks: 1, min_order: 100 },
  { supplier_id: "emballages_rennes", name: "Emballages de Rennes (fictif)", material_id: "sachets", city: "Rennes", lat: 48.11, lon: -1.68, nominal_lead_weeks: 3, min_order: 10000 },
  { supplier_id: "cartonnerie_vannes", name: "Cartonnerie de Vannes (fictif)", material_id: "cartons", city: "Vannes", lat: 47.66, lon: -2.76, nominal_lead_weeks: 2, min_order: 1000 },
];
export const SUPPLIERS_BY_ID = Object.fromEntries(SUPPLIERS.map((s) => [s.supplier_id, s]));

// ---------------------------------------------------------------- French labels
export const RISK_LABEL: Record<RiskLevel, string> = { low: "Faible", medium: "Moyen", high: "Élevé" };

export const REASON_LABEL: Record<ReasonCode, string> = {
  replenish: "Réapprovisionnement",
  forward_buy: "Achat anticipé",
  supplier_switch: "Changement de fournisseur",
  safety_stock: "Stock de sécurité",
};

export const STATUS_LABEL: Record<string, string> = {
  pending: "En attente",
  approved: "Approuvée",
  modified: "Modifiée",
  rejected: "Refusée",
};

export const TARGET_LABEL: Record<Target, string> = {
  demand: "Demande",
  price: "Prix",
  delay: "Retards",
  volume: "Volumes",
};

export const TARGET_DESCRIPTION: Record<Target, string> = {
  demand: "Demande hebdomadaire de biscuits par canal (kg/semaine)",
  price: "Prix d'achat par fournisseur (€/unité)",
  delay: "Retard moyen de livraison par fournisseur (jours)",
  volume: "Taux de service fournisseur (part de la commande livrée)",
};

export const VARIABLE_STATUS_LABEL: Record<VariableStatus, string> = {
  kept: "Retenue",
  dropped: "Écartée",
  never_tried: "Jamais testée",
  discovered: "Découverte (agent H)",
};

export const METHOD_LABEL: Record<BacktestMethod, string> = {
  seasonal_naive: "Naïf saisonnier (N-1)",
  timestral_history_only: "Timestral — historique seul",
  timestral_vibe: "Timestral + variables Vibe",
  timestral_enriched: "Timestral + Vibe + signaux agent H",
};

export function unitLabel(unit: string): string {
  return unit === "unit" ? "u." : unit;
}

export function materialName(id: string): string {
  return MATERIALS_BY_ID[id]?.name ?? id;
}
