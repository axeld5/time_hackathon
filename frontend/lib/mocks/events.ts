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

const SIGNALS: MockSignal[] = [
  {
    signal_id: "sig-ge-hazelnut-crop",
    name: "georgian_hazelnut_crop_damage",
    description: "Hail and drought damage to the 2026 Georgian hazelnut crop; export volumes expected well below last season.",
    scope: "hazelnuts",
    countries: ["GE"],
    effect: "supply",
    magnitude: 0.3,
    start_period: "2026-11-01",
    end_period: "2027-08-01",
    announced_on: "2026-10-29",
    source_url: "https://www.fao.org/giews/countrybrief/country.jsp?code=GEO",
    verification_status: "verified",
  },
  {
    signal_id: "sig-tr-hazelnut-price",
    name: "turkish_hazelnut_purchase_price_increase",
    description: "Turkish Grain Board raises its hazelnut purchase price for the rest of the season.",
    scope: "hazelnuts",
    countries: ["TR"],
    effect: "price",
    magnitude: 0.12,
    start_period: "2026-12-01",
    end_period: "2027-08-01",
    announced_on: "2026-12-03",
    source_url: "https://www.tmo.gov.tr/en",
    verification_status: "verified",
  },
  {
    signal_id: "sig-el-nino-palm",
    name: "el_nino_palm_oil_yield_outlook",
    description: "El Niño watch: drier conditions in South-East Asia expected to trim palm oil yields slightly in 2027.",
    scope: "palm_oil",
    effect: "supply",
    magnitude: 0.03,
    start_period: "2026-12-01",
    end_period: "2027-06-01",
    announced_on: "2026-11-12",
    source_url: "https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso_advisory/ensodisc.shtml",
    verification_status: "verified",
  },
  {
    signal_id: "sig-id-b50",
    name: "indonesia_b50_biodiesel_mandate",
    description: "Indonesia confirms the B50 biodiesel blend from January 2027, diverting palm oil away from exports.",
    scope: "palm_oil",
    effect: "supply",
    magnitude: 0.3,
    start_period: "2027-01-01",
    end_period: "2027-12-01",
    announced_on: "2026-10-20",
    source_url: "https://www.esdm.go.id/en/media-center/news-archives",
    verification_status: "verified",
  },
  {
    signal_id: "sig-ua-honey",
    name: "ukrainian_honey_supply_disruption",
    description: "Ukrainian honey exports disrupted by logistics attacks on Black Sea and Danube ports.",
    scope: "honey",
    countries: ["UA"],
    effect: "supply",
    magnitude: 0.3,
    start_period: "2026-12-01",
    end_period: "2027-03-01",
    announced_on: "2026-11-18",
    source_url: "https://www.fao.org/giews/countrybrief/country.jsp?code=UKR",
    verification_status: "verified",
  },
  {
    signal_id: "sig-ci-cocoa-rain",
    name: "ivory_coast_cocoa_rainfall_deficit",
    description: "Rainfall deficit over the 2026/27 cocoa main crop in Ivory Coast and Ghana.",
    scope: "fat_reduced_cocoa",
    effect: "supply",
    magnitude: 0.3,
    start_period: "2027-01-01",
    end_period: "2027-06-01",
    announced_on: "2026-11-25",
    source_url: "https://www.icco.org/statistics/",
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
