// Mock external signals (H agent -> `external_signals`) evaluated the way backend prescribe/events.py does
// for the live decision (2026-12-01): applied, or why not. Illustrative demo data.

import { LIVE_DECISION, SUPPLIERS } from "../reference";
import type { MaterialEvent, ProposalEvent } from "../types";
import { HORIZON } from "./forecasts";

interface MockSignal {
  signal_id: string;
  name: string;
  description: string;
  /** material id, supplier id or "all". */
  scope: string;
  /** ISO2 codes named in the signal (narrows a material scope to those suppliers). */
  countries?: string[];
  effect: "supply" | "price" | "none";
  magnitude: number;
  start_period: string;
  end_period: string;
  announced_on: string;
  source_url: string;
  verification_status: "verified" | "unverified";
}

// Real signals found and source-checked by the H agent on 2026-12-05 (`bp discover` + `bp verify-signals`),
// copied from the backend's external_signals table; statuses are re-evaluated for this mock decision.
const SIGNALS: MockSignal[] = [
  {
    signal_id: "sig-ge-hazelnut-crop",
    name: "georgian_hazelnut_crop_damage",
    description:
      "Heavy August rainfall and stink bug damage cut Georgia's 2026 hazelnut crop by ~18-20%; kernel exports forecast at 10,000-12,000 t vs 18,500 t last season.",
    scope: "hazelnuts",
    countries: ["GE"],
    effect: "supply",
    magnitude: 0.3,
    start_period: "2026-08-01",
    end_period: "2027-08-01",
    announced_on: "2026-10-29",
    source_url: "https://commodity-board.com/georgian-hazelnuts-squeezed-between-weather-damage-and-cheaper-turkish-offers",
    verification_status: "verified",
  },
  {
    signal_id: "sig-tr-hazelnut-kernel-prices",
    name: "turkish_hazelnut_kernel_prices_elevated",
    description:
      "Turkish hazelnut kernel prices remain at historically elevated levels (EUR 6.8-7.4/kg FOB) with a tight supply of export-ready kernels.",
    scope: "hazelnuts",
    countries: ["TR"],
    effect: "price",
    magnitude: 0.5,
    start_period: "2025-04-01",
    end_period: "2027-04-01",
    announced_on: "2026-12-04",
    source_url: "https://commodity-board.com/turkish-hazelnut-prices-diverge-as-meal-strengthens-kernels-ease",
    verification_status: "verified",
  },
  {
    signal_id: "sig-el-nino-palm",
    name: "palm_oil_el_nino_2027",
    description:
      "El Nino-driven dry weather projected to cut Indonesian and Malaysian palm oil production by ~3% in 2027.",
    scope: "palm_oil",
    effect: "supply",
    magnitude: 0.03,
    start_period: "2026-11-01",
    end_period: "2027-10-01",
    announced_on: "2026-09-28",
    source_url:
      "https://indonesiabusinesspost.com/7448/energy-and-resources/indonesian-and-malaysian-palm-oil-production-threatened-by-el-nino-driving-cpo-prices-up",
    verification_status: "verified",
  },
  {
    signal_id: "sig-id-b50",
    name: "indonesia_palm_oil_b50_biodiesel_2027_supply_tightness",
    description:
      "Indonesia's B50 biodiesel mandate absorbs domestic palm oil supply, tightening global availability from 2027.",
    scope: "palm_oil",
    effect: "supply",
    magnitude: 0.3,
    start_period: "2027-01-01",
    end_period: "2027-12-01",
    announced_on: "2026-10-06",
    source_url: "https://gapki.id/en/news/2026/10/06/indonesian-palm-oil-will-be-facing-4-big-challenges-in-2027/",
    verification_status: "verified",
  },
  {
    signal_id: "sig-ua-honey",
    name: "ukrainian_honey_supply_disruption",
    description:
      "Harsh winter losses and hostilities disrupted Ukrainian honey harvests; exports down 10-20% in 2026 and prices up from EUR 1.90 to ~3.20/kg.",
    scope: "honey",
    countries: ["UA"],
    effect: "supply",
    magnitude: 0.3,
    start_period: "2026-01-01",
    end_period: "2026-12-01",
    announced_on: "2026-04-15",
    source_url: "https://agroreview.com/en/newsen/crops/ukrainian-honey-exports-may-decrease/",
    verification_status: "verified",
  },
  {
    signal_id: "sig-red-sea",
    name: "red_sea_shipping_disruptions",
    description:
      "Red Sea shipping disruptions rerouting Asia-Europe cargo. Rejected by source verification: the cited article dates from 2023, not 2026.",
    scope: "all",
    effect: "supply",
    magnitude: 0.4,
    start_period: "2026-12-01",
    end_period: "2027-04-01",
    announced_on: "2026-12-15",
    source_url: "https://www.straitstimes.com/world/middle-east/red-sea-attacks-force-rerouting-of-vessels-disrupting-supply-chains",
    verification_status: "unverified",
  },
];

function evaluate(s: MockSignal): MaterialEvent {
  const months = HORIZON.filter((p) => p >= s.start_period && p <= s.end_period);
  const inScope = SUPPLIERS.filter((x) => x.material_id === s.scope);
  const named = inScope.filter((x) => s.countries?.includes(x.country));
  const supplier_ids = (named.length ? named : inScope).map((x) => x.supplier_id);
  const factor = s.effect === "supply" ? 1 - s.magnitude : s.effect === "price" ? 1 + s.magnitude : 1;
  const status =
    s.verification_status !== "verified"
      ? "not_verified"
      : s.announced_on > LIVE_DECISION
        ? "announced_after_decision"
        : !months.length
          ? "outside_horizon"
          : s.effect === "none"
            ? "no_effect"
            : !supplier_ids.length
              ? "no_supplier"
              : "applied";
  return {
    signal_id: s.signal_id,
    name: s.name,
    source_url: s.source_url,
    announced_on: s.announced_on,
    effect: s.effect,
    magnitude: s.magnitude,
    start_period: s.start_period,
    end_period: s.end_period,
    description: s.description,
    verification_status: s.verification_status,
    status,
    supplier_ids,
    months,
    factor: Math.round(factor * 10000) / 10000,
  };
}

const EVALUATED: [materialId: string, event: MaterialEvent][] = SIGNALS.map((s) => [s.scope, evaluate(s)]);

/** GET /api/materials/{id} `events`: every signal of the material, any status. */
export function materialEvents(materialId: string): MaterialEvent[] {
  return EVALUATED.filter(([m]) => m === materialId).map(([, e]) => ({ ...e, supplier_ids: [...e.supplier_ids], months: [...e.months] }));
}

/** Proposal `events`: the applied signals of the proposal's material. */
export function proposalEvents(materialId: string): ProposalEvent[] {
  return materialEvents(materialId)
    .filter((e) => e.status === "applied")
    .map(({ name, source_url, announced_on, effect, magnitude, supplier_ids }) => ({ name, source_url, announced_on, effect, magnitude, supplier_ids }));
}

/** Risk-message clause, same wording as the backend (api/views.py). */
export function eventRiskMessages(materialId: string): string[] {
  return materialEvents(materialId)
    .filter((e) => e.status === "applied")
    .map(
      (e) =>
        `event ${e.name} (announced ${e.announced_on}, ${e.source_url}): ${e.effect === "supply" ? "availability" : "price"} x${e.factor.toFixed(2)} applied as a scenario`,
    );
}
