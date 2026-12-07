// Mock "intelligence" layer behind the Control Tower (/control-tower): market signals picked up by the
// agents, the indicators they turned into model variables (with proof of lift), supplier reliability
// scorecards with renegotiation levers, and the decision queue. ILLUSTRATIVE VALUES ONLY (concept data, also
// shown in production): every screen that reads this file marks them with "◇ illustrative".
// consistent with the story in lib/mocks (Turkish hazelnut collapse, Belgian cocoa shortfalls).
// None of this is in the HTTP contract yet. Needed endpoints: /api/signals, /api/indicators,
// /api/suppliers/scorecards, /api/decisions (plus a supplier company name in the master data).

import { buildSupplierSeries } from "../mocks/forecasts";
import { mulberry32, round } from "../mocks/util";
import { MATERIALS_BY_ID, SUPPLIERS, countryName, unitRequirements } from "../reference";
import { companyOf } from "./companies";
import type { RiskLevel, Target } from "../types";

// ---------------------------------------------------------------- market signals (veille marché)
export type SignalKind = "harvest" | "logistics" | "price" | "weather" | "regulation" | "demand_event";
export type SignalStatus = "in_model" | "testing" | "to_evaluate" | "watch" | "dismissed";

export interface MarketSignal {
  id: string;
  detected_at: string;
  source: string;
  found_by: "H agent" | "Vibe" | "Market feed";
  kind: SignalKind;
  title: string;
  summary: string;
  countries: string[];
  /** material ids, or "demand" for biscuit demand. */
  materials: string[];
  severity: RiskLevel;
  /** Effect on us: "threat" raises cost or risk, "opportunity" lowers it. */
  effect: "threat" | "opportunity";
  /** Cost of inaction (threat) or available saving (opportunity), € over the horizon. */
  impact_eur: number;
  impact_note: string;
  /** How many months the signal leads its effect on prices / deliveries / sales. */
  lead_months: number;
  indicator: string | null;
  status: SignalStatus;
}

export const SIGNAL_KIND_LABEL: Record<SignalKind, string> = {
  harvest: "Harvest",
  logistics: "Logistics",
  price: "Market price",
  weather: "Weather",
  regulation: "Regulation",
  demand_event: "Demand event",
};

export const SIGNAL_STATUS_LABEL: Record<SignalStatus, string> = {
  in_model: "In the model",
  testing: "Being tested",
  to_evaluate: "To evaluate",
  watch: "Watch only",
  dismissed: "Dismissed",
};

export const SIGNALS: MarketSignal[] = [
  {
    id: "sig-tr-crop",
    detected_at: "2026-11-28T07:40:00Z",
    source: "Turkish Grain Board (TMO) + trade press",
    found_by: "H agent",
    kind: "harvest",
    title: "Turkish hazelnut crop estimate cut to 520 kt (−22% vs last year)",
    summary:
      "Late-spring frost on the Black Sea coast. Exporters already ration volumes to EU buyers; this is the leading indicator behind the 60% fill rate of our Turkish supplier, Karadeniz Fındık.",
    countries: ["TR"],
    materials: ["hazelnuts"],
    severity: "high",
    effect: "threat",
    impact_eur: 412_000,
    impact_note: "Karadeniz Fındık price +35% (P50) by May 2027, plus partial deliveries in Jan–Feb.",
    lead_months: 2,
    indicator: "tr_hazelnut_crop_estimate",
    status: "in_model",
  },
  {
    id: "sig-tr-strike",
    detected_at: "2026-11-27T15:05:00Z",
    source: "Port of Mersin union notice (via Lloyd's List)",
    found_by: "H agent",
    kind: "logistics",
    title: "Strike notice at Mersin and Ambarlı ports for January",
    summary: "Dockers' union filed a 10-day strike notice from 12 January. Containers already booked would slip 5 to 8 days.",
    countries: ["TR"],
    materials: ["hazelnuts"],
    severity: "high",
    effect: "threat",
    impact_eur: 184_000,
    impact_note: "Stock-out on the filling line in late January if the Turkish order is not covered elsewhere.",
    lead_months: 1,
    indicator: "tr_port_strike",
    status: "testing",
  },
  {
    id: "sig-cocoa-futures",
    detected_at: "2026-11-24T18:10:00Z",
    source: "ICE Futures Europe (London cocoa)",
    found_by: "Market feed",
    kind: "price",
    title: "London cocoa futures +11% in four weeks",
    summary: "Front-month contract at a 14-month high; processors pass increases through with a 1-month lag.",
    countries: ["CI", "GH"],
    materials: ["fat_reduced_cocoa"],
    severity: "medium",
    effect: "threat",
    impact_eur: 118_000,
    impact_note: "Avoidable with a 2-month forward buy from Zaanstad Cacao before January.",
    lead_months: 1,
    indicator: "ice_cocoa_front_month",
    status: "in_model",
  },
  {
    id: "sig-ci-rain",
    detected_at: "2026-11-25T09:20:00Z",
    source: "Météo-France / NOAA rainfall anomalies",
    found_by: "H agent",
    kind: "weather",
    title: "Ivory Coast rainfall 38% below normal: mid-crop at risk",
    summary: "Second dry month in a row over the cocoa belt. Usually precedes a futures rally by about 3 months.",
    countries: ["CI"],
    materials: ["fat_reduced_cocoa"],
    severity: "medium",
    effect: "threat",
    impact_eur: 95_000,
    impact_note: "Second leg of cocoa increase in spring 2027 if confirmed.",
    lead_months: 3,
    indicator: "cocoa_drought_ivory_coast",
    status: "to_evaluate",
  },
  {
    id: "sig-be-maint",
    detected_at: "2026-11-21T11:00:00Z",
    source: "Belgian trade press (De Tijd)",
    found_by: "H agent",
    kind: "logistics",
    title: "Cacaoterie Flandria (Ghent): line maintenance 12–30 January",
    summary: "Announced to the press, not to us. Confirms the shortfall pattern: Flandria missed its forecast range 8 months out of 12.",
    countries: ["BE"],
    materials: ["fat_reduced_cocoa"],
    severity: "medium",
    effect: "threat",
    impact_eur: 61_000,
    impact_note: "Partial January delivery; covered by the German safety-stock proposal.",
    lead_months: 1,
    indicator: "be_processor_maintenance",
    status: "testing",
  },
  {
    id: "sig-it-harvest",
    detected_at: "2026-11-20T08:30:00Z",
    source: "Piedmont hazelnut consortium",
    found_by: "H agent",
    kind: "harvest",
    title: "Italian hazelnut harvest +9%, Piedmont prices stable",
    summary: "Italian exporters have spare volume for Q1. Strengthens the case for switching part of the Turkish volume.",
    countries: ["IT"],
    materials: ["hazelnuts"],
    severity: "low",
    effect: "opportunity",
    impact_eur: 75_000,
    impact_note: "Room to negotiate a Q1 volume deal at about +20% instead of +25% vs Turkish price.",
    lead_months: 1,
    indicator: "it_hazelnut_harvest",
    status: "in_model",
  },
  {
    id: "sig-eudr",
    detected_at: "2026-11-18T10:45:00Z",
    source: "Official Journal of the EU",
    found_by: "H agent",
    kind: "regulation",
    title: "EU deforestation regulation applies to palm oil from 30 December",
    summary: "Importers must provide geolocated due diligence. Non-certified lots expected at a 3–5% premium or delayed.",
    countries: ["NL", "ES"],
    materials: ["palm_oil", "palm_kernel_oil"],
    severity: "medium",
    effect: "threat",
    impact_eur: 68_000,
    impact_note: "Ask both palm flows for EUDR certificates before the January order.",
    lead_months: 1,
    indicator: null,
    status: "watch",
  },
  {
    id: "sig-ua-honey",
    detected_at: "2026-11-15T13:30:00Z",
    source: "European Commission (trade)",
    found_by: "H agent",
    kind: "regulation",
    title: "EU raises the duty-free quota for Ukrainian honey",
    summary: "More volume and lower landed cost from Ukraine from February.",
    countries: ["UA"],
    materials: ["honey"],
    severity: "low",
    effect: "opportunity",
    impact_eur: 14_000,
    impact_note: "About −6% landed cost on the Ukrainian flow.",
    lead_months: 2,
    indicator: null,
    status: "watch",
  },
  {
    id: "sig-salon",
    detected_at: "2026-11-12T16:00:00Z",
    source: "Paris International Agricultural Show",
    found_by: "H agent",
    kind: "demand_event",
    title: "Paris Agricultural Show 2027: Brittany pavilion confirmed",
    summary: "Last edition lifted national delicatessen sales by about 4% in March.",
    countries: ["FR"],
    materials: ["demand"],
    severity: "low",
    effect: "opportunity",
    impact_eur: 22_000,
    impact_note: "Avoids a delicatessen stock-out in early March.",
    lead_months: 1,
    indicator: "paris_agricultural_show_2027",
    status: "to_evaluate",
  },
  {
    id: "sig-cornouaille",
    detected_at: "2026-11-10T09:00:00Z",
    source: "Festival de Cornouaille (Quimper)",
    found_by: "H agent",
    kind: "demand_event",
    title: "Festival de Cornouaille 2027 dates set (22–26 July)",
    summary: "Own-shop sales in Quimper peak during the festival week.",
    countries: ["FR"],
    materials: ["demand"],
    severity: "low",
    effect: "opportunity",
    impact_eur: 9_000,
    impact_note: "Better summer sizing for own shops.",
    lead_months: 8,
    indicator: "festival_cornouaille",
    status: "testing",
  },
  {
    id: "sig-beet",
    detected_at: "2026-11-06T12:00:00Z",
    source: "Eurostat crop statistics",
    found_by: "Vibe",
    kind: "harvest",
    title: "EU sugar beet yield −6%; white sugar spot firming",
    summary: "Tested as a predictor of our sugar prices: no gain out of sample (contract prices are fixed yearly).",
    countries: ["DE", "FR"],
    materials: ["sugar", "cane_sugar"],
    severity: "low",
    effect: "threat",
    impact_eur: 0,
    impact_note: "No action: annual contract price.",
    lead_months: 3,
    indicator: "eu_beet_yield",
    status: "dismissed",
  },
  {
    id: "sig-sps",
    detected_at: "2026-11-03T08:15:00Z",
    source: "UK Government (border checks)",
    found_by: "H agent",
    kind: "regulation",
    title: "UK–EU sanitary checks simplified from February",
    summary: "Expected to cut customs delay on dairy imports from the UK by about 2 days.",
    countries: ["GB"],
    materials: ["skimmed_milk_powder"],
    severity: "low",
    effect: "opportunity",
    impact_eur: 6_000,
    impact_note: "Lower safety stock on skimmed milk powder from March.",
    lead_months: 2,
    indicator: null,
    status: "watch",
  },
];

// ---------------------------------------------------------------- indicators (found by the agents)
export type IndicatorStatus = "kept" | "testing" | "to_evaluate" | "dropped";

export interface Indicator {
  name: string;
  label: string;
  target: Target;
  /** What it predicts, e.g. "Hazelnut price — Turkey". */
  predicts: string;
  material: string | null;
  found_by: "H agent" | "Vibe" | "Analyst";
  source: string;
  /** Months the indicator leads the target. */
  lag_months: number;
  /** Correlation with the target at that lag, on the training history. */
  correlation: number;
  /** WAPE change (points) on the 3 validation folds when added; negative = better. Null if not measured. */
  delta_wape: number | null;
  folds_improved: number | null;
  status: IndicatorStatus;
  why: string;
  /** 18 months of indicator vs target, both normalised (z-scores), indicator already shifted by its lag. */
  series: { period: string; indicator: number; target: number }[];
}

export const INDICATOR_STATUS_LABEL: Record<IndicatorStatus, string> = {
  kept: "Kept in the model",
  testing: "Being tested",
  to_evaluate: "To evaluate",
  dropped: "Dropped",
};

function coMovement(seed: number, r: number, shape: "season" | "trend" | "shock"): Indicator["series"] {
  const rng = mulberry32(seed);
  const out: Indicator["series"] = [];
  const noiseAmp = Math.sqrt(Math.max(0, 1 - r * r)) * 0.9;
  for (let i = 0; i < 18; i++) {
    const y = 2025 + Math.floor((5 + i) / 12);
    const m = ((5 + i) % 12) + 1;
    const base =
      shape === "season" ? Math.sin((i / 12) * Math.PI * 2) * 1.1 : shape === "trend" ? (i - 9) / 5 : i > 11 ? 1.6 - (i - 12) * 0.15 : -0.4 + (i % 3) * 0.1;
    const target = base + (rng() - 0.5) * 0.35;
    const indicator = Math.sign(r) * base + (rng() - 0.5) * 2 * noiseAmp;
    out.push({ period: `${y}-${String(m).padStart(2, "0")}-01`, indicator: round(indicator, 2), target: round(target, 2) });
  }
  return out;
}

const ind = (
  i: Omit<Indicator, "series">,
  seed: number,
  shape: "season" | "trend" | "shock",
): Indicator => ({ ...i, series: coMovement(seed, i.correlation, shape) });

export const INDICATORS: Indicator[] = [
  ind(
    {
      name: "tr_hazelnut_crop_estimate",
      label: "Turkish hazelnut crop estimate",
      target: "price",
      predicts: "Hazelnut price — Karadeniz Fındık (TR)",
      material: "hazelnuts",
      found_by: "H agent",
      source: "TMO monthly estimate, scraped and dated by the H agent",
      lag_months: 2,
      correlation: -0.71,
      delta_wape: -0.031,
      folds_improved: 3,
      status: "kept",
      why: "A smaller crop raises export prices about two months later. Biggest single gain on the hazelnut price forecast.",
    },
    21,
    "trend",
  ),
  ind(
    {
      name: "black_sea_frost_days",
      label: "Frost days, Black Sea hazelnut belt (Apr–May)",
      target: "volume",
      predicts: "Fill rate — Karadeniz Fındık (TR)",
      material: "hazelnuts",
      found_by: "H agent",
      source: "ERA5 reanalysis (Copernicus), Giresun–Ordu grid",
      lag_months: 4,
      correlation: -0.61,
      delta_wape: -0.015,
      folds_improved: 3,
      status: "kept",
      why: "Spring frost explains why Karadeniz Fındık delivered only ~60% of orders from September.",
    },
    22,
    "shock",
  ),
  ind(
    {
      name: "eur_try_fx",
      label: "EUR/TRY exchange rate",
      target: "price",
      predicts: "Hazelnut price — Karadeniz Fındık (TR)",
      material: "hazelnuts",
      found_by: "Vibe",
      source: "ECB reference rates",
      lag_months: 1,
      correlation: 0.66,
      delta_wape: -0.012,
      folds_improved: 2,
      status: "kept",
      why: "Turkish exporters reprice in euros with a one-month lag.",
    },
    23,
    "trend",
  ),
  ind(
    {
      name: "tr_port_strike",
      label: "Turkish port strike notices",
      target: "delay",
      predicts: "Delivery delay — Karadeniz Fındık (TR)",
      material: "hazelnuts",
      found_by: "H agent",
      source: "Union notices and shipping press, dated by the H agent",
      lag_months: 0,
      correlation: 0.64,
      delta_wape: -0.018,
      folds_improved: 2,
      status: "testing",
      why: "Two past strikes (Mar 2024, Oct 2025) added 5–8 days. Kept if the gain holds on the third fold.",
    },
    24,
    "shock",
  ),
  ind(
    {
      name: "ice_cocoa_front_month",
      label: "London cocoa futures (front month)",
      target: "price",
      predicts: "Fat-reduced cocoa price — all origins",
      material: "fat_reduced_cocoa",
      found_by: "Vibe",
      source: "ICE Futures Europe",
      lag_months: 1,
      correlation: 0.83,
      delta_wape: -0.024,
      folds_improved: 3,
      status: "kept",
      why: "Processors pass futures through to cocoa powder with about a one-month lag.",
    },
    25,
    "trend",
  ),
  ind(
    {
      name: "be_processor_maintenance",
      label: "Belgian processor maintenance windows",
      target: "volume",
      predicts: "Fill rate — Cacaoterie Flandria (BE)",
      material: "fat_reduced_cocoa",
      found_by: "H agent",
      source: "Supplier newsletters and press releases",
      lag_months: 0,
      correlation: 0.58,
      delta_wape: -0.011,
      folds_improved: 2,
      status: "testing",
      why: "Three of the eight Belgian shortfalls fall in announced maintenance windows.",
    },
    26,
    "shock",
  ),
  ind(
    {
      name: "cocoa_drought_ivory_coast",
      label: "Rainfall anomaly, Ivory Coast cocoa belt",
      target: "price",
      predicts: "Fat-reduced cocoa price — all origins",
      material: "fat_reduced_cocoa",
      found_by: "H agent",
      source: "NOAA CPC rainfall estimates",
      lag_months: 3,
      correlation: -0.52,
      delta_wape: null,
      folds_improved: null,
      status: "to_evaluate",
      why: "Discovered on 25 Nov. Vibe will test it on the 3 validation folds tonight.",
    },
    27,
    "season",
  ),
  ind(
    {
      name: "it_hazelnut_harvest",
      label: "Italian hazelnut harvest (Piedmont, Lazio)",
      target: "volume",
      predicts: "Fill rate — Tre Colline (IT)",
      material: "hazelnuts",
      found_by: "H agent",
      source: "Regional consortia reports",
      lag_months: 1,
      correlation: 0.55,
      delta_wape: -0.007,
      folds_improved: 2,
      status: "kept",
      why: "Explains why Italian arrivals doubled while Turkey collapsed.",
    },
    28,
    "trend",
  ),
  ind(
    {
      name: "christmas_season",
      label: "Christmas season ramp (Nov–Dec)",
      target: "demand",
      predicts: "Biscuit demand — all channels",
      material: null,
      found_by: "Vibe",
      source: "Calendar",
      lag_months: 0,
      correlation: 0.88,
      delta_wape: -0.017,
      folds_improved: 3,
      status: "kept",
      why: "Largest gain on demand, all channels.",
    },
    29,
    "season",
  ),
  ind(
    {
      name: "retail_promo",
      label: "Planned retail promotions",
      target: "demand",
      predicts: "Biscuit demand — supermarkets",
      material: null,
      found_by: "Analyst",
      source: "Sales team promotion calendar",
      lag_months: 0,
      correlation: 0.61,
      delta_wape: -0.006,
      folds_improved: 3,
      status: "kept",
      why: "Captures the February and April supermarket peaks.",
    },
    30,
    "season",
  ),
  ind(
    {
      name: "festival_cornouaille",
      label: "Festival de Cornouaille (July)",
      target: "demand",
      predicts: "Biscuit demand — own shops",
      material: null,
      found_by: "H agent",
      source: "Festival website",
      lag_months: 0,
      correlation: 0.47,
      delta_wape: -0.003,
      folds_improved: 2,
      status: "testing",
      why: "Small gain, own shops only. Tested outside the frozen configuration.",
    },
    31,
    "season",
  ),
  ind(
    {
      name: "eu_beet_yield",
      label: "EU sugar beet yield",
      target: "price",
      predicts: "Sugar price — Börde Rübenzucker (DE)",
      material: "sugar",
      found_by: "Vibe",
      source: "Eurostat crop statistics",
      lag_months: 3,
      correlation: -0.21,
      delta_wape: 0.002,
      folds_improved: 0,
      status: "dropped",
      why: "No gain out of sample: our sugar price is fixed in an annual contract.",
    },
    32,
    "trend",
  ),
  ind(
    {
      name: "wind_quimper",
      label: "Wind speed in Quimper",
      target: "demand",
      predicts: "Biscuit demand — own shops",
      material: null,
      found_by: "Vibe",
      source: "Météo-France",
      lag_months: 0,
      correlation: 0.12,
      delta_wape: 0.005,
      folds_improved: 1,
      status: "dropped",
      why: "Spurious correlation on a single fold. Dropped to protect out-of-sample accuracy.",
    },
    33,
    "season",
  ),
];

export const INDICATORS_BY_NAME = Object.fromEntries(INDICATORS.map((i) => [i.name, i]));

// ---------------------------------------------------------------- supplier scorecards (benchmark)
export interface ScoreReason {
  label: string;
  evidence: string;
  severity: RiskLevel;
}

export interface SupplierScore {
  supplier_id: string;
  material_id: string;
  material: string;
  country: string;
  /** Fictional supplier company behind the import flow. */
  company: string;
  company_short: string;
  city: string;
  /** Company name, e.g. "Karadeniz Fındık İhracat A.Ş.". */
  short: string;
  /** "Hazelnuts · Ordu, Turkey" */
  origin: string;
  /** 0–100, from fill rate vs contract, on-time deliveries and misses vs forecast range. */
  reliability: number;
  grade: "A" | "B" | "C" | "D" | "E";
  trend: "improving" | "stable" | "degrading";
  fill_contract: number;
  fill_12m: number;
  on_time_12m: number;
  delay_nominal_days: number;
  delay_12m_days: number;
  /** Months (of the last 12) with deliveries below the forecast range. */
  misses_12m: number;
  price_eur_kg: number;
  /** Premium vs the Eurostat import unit value for that origin (%). */
  price_vs_market_pct: number;
  /** Premium vs the cheapest other origin for the same material (%), null if single origin. */
  price_vs_best_pct: number | null;
  spend_12m_eur: number;
  share_pct: number;
  /** Fill rate per month over the last 12 months (Dec 2025 → Nov 2026). */
  fill_history: number[];
  reasons: ScoreReason[];
  levers: string[];
  /** € recoverable over 12 months if the levers land (price gap + SLA penalties). */
  renego_potential_eur: number;
  target_price_eur_kg: number | null;
  alternatives: string[];
}

/** Share of each origin in our purchases of the material. */
const SHARES: Record<string, number> = {
  hazelnuts__TR: 0.55,
  hazelnuts__IT: 0.33,
  hazelnuts__GE: 0.12,
  fat_reduced_cocoa__NL: 0.45,
  fat_reduced_cocoa__DE: 0.2,
  fat_reduced_cocoa__BE: 0.35,
};

interface ScoreSpec {
  fill_12m: number;
  on_time: number;
  delay_12m: number;
  misses: number;
  market_gap: number;
  trend: SupplierScore["trend"];
  reasons?: ScoreReason[];
  levers?: string[];
}

const SPECS: Record<string, Partial<ScoreSpec>> = {
  hazelnuts__TR: {
    fill_12m: 0.6,
    on_time: 0.58,
    delay_12m: 14,
    misses: 8,
    market_gap: 0.061,
    trend: "degrading",
    reasons: [
      { label: "Delivers 60% of orders", evidence: "Fill rate 60% vs 95% in the contract, 8 of 12 months below forecast range.", severity: "high" },
      { label: "Paid above market", evidence: "€8.90/kg vs €8.39/kg Eurostat import unit value for Turkey (+6.1%).", severity: "medium" },
      { label: "Late, and getting later", evidence: "14 days on average vs 35 nominal + 0; January strike notice adds 5–8 days.", severity: "high" },
    ],
    levers: [
      "Claim the SLA penalty on 8 months of shortfall (contract: 15% of the undelivered value).",
      "Re-base the price on the Eurostat unit value (−6%) or move 30% of the volume to Tre Colline (Italy).",
      "Make Q1 volume conditional on a delivery guarantee before the strike window.",
    ],
  },
  fat_reduced_cocoa__BE: {
    fill_12m: 0.72,
    on_time: 0.74,
    delay_12m: 4.5,
    misses: 8,
    market_gap: 0.048,
    trend: "degrading",
    reasons: [
      { label: "Short deliveries", evidence: "Fill rate 72% vs 95% contract; 8 of 12 months below forecast range.", severity: "high" },
      { label: "Paid above market", evidence: "€7.70/kg vs €7.35/kg Eurostat unit value for Belgium (+4.8%), and above Zaanstad Cacao.", severity: "medium" },
      { label: "Undeclared maintenance", evidence: "3 shortfalls fall in maintenance windows announced to the press, not to us.", severity: "medium" },
    ],
    levers: [
      "Price parity with Zaanstad Cacao (−1.3%), or volume moves to Zaanstad / Elbe Kakao.",
      "SLA penalty on 2026 shortfalls; maintenance calendar shared 60 days ahead.",
    ],
  },
  palm_oil__NL: {
    fill_12m: 0.97,
    on_time: 0.95,
    delay_12m: 1.5,
    misses: 1,
    market_gap: 0.064,
    trend: "stable",
    reasons: [
      { label: "Reliable but expensive", evidence: "€1.15/kg vs €1.08/kg Eurostat unit value (+6.4%), 4% above Aceites Bahía Sur.", severity: "medium" },
      { label: "EUDR exposure", evidence: "No deforestation due-diligence file received yet; rules apply from 30 Dec.", severity: "medium" },
    ],
    levers: ["Benchmark against Aceites Bahía Sur (−4%) for the January tender.", "Make EUDR certificates a condition of the next order."],
  },
  hazelnuts__GE: {
    fill_12m: 0.84,
    on_time: 0.8,
    delay_12m: 8,
    misses: 3,
    market_gap: 0.012,
    trend: "improving",
    reasons: [{ label: "Long lead time", evidence: "40 days nominal; useful as a third origin, not for urgent cover.", severity: "low" }],
    levers: ["Frame agreement for safety stock (half a month) at today's price."],
  },
  hazelnuts__IT: {
    fill_12m: 0.93,
    on_time: 0.94,
    delay_12m: 3,
    misses: 1,
    market_gap: 0.018,
    trend: "improving",
    reasons: [{ label: "Most reliable hazelnut origin", evidence: "Fill rate 93%, arrivals to France doubled in 12 months.", severity: "low" }],
    levers: ["Use the +9% Italian harvest to lock Q1 volume at +20% (not +25%) vs Turkey."],
  },
  honey__UA: {
    fill_12m: 0.88,
    on_time: 0.82,
    delay_12m: 6,
    misses: 3,
    market_gap: -0.02,
    trend: "stable",
    reasons: [{ label: "Irregular lead times", evidence: "6 days late on average; 3 months below range.", severity: "medium" }],
    levers: ["Higher EU quota from February: ask for −6% landed cost."],
  },
};

function grade(score: number): SupplierScore["grade"] {
  return score >= 90 ? "A" : score >= 80 ? "B" : score >= 70 ? "C" : score >= 60 ? "D" : "E";
}

/** Average monthly demand over the horizon (t of biscuit), consistent with the overview (5,131 t / 6). */
const MONTHLY_T = 855;

function buildScores(): SupplierScore[] {
  const series = buildSupplierSeries();
  const req = unitRequirements();
  const byMaterial = new Map<string, string[]>();
  for (const s of SUPPLIERS) byMaterial.set(s.material_id, [...(byMaterial.get(s.material_id) ?? []), s.supplier_id]);
  const price = (id: string) => series[id].price[0].p50;

  return SUPPLIERS.map((s, k) => {
    const rng = mulberry32(500 + k);
    const peers = byMaterial.get(s.material_id) ?? [];
    const spec: ScoreSpec = {
      fill_12m: round(0.955 + rng() * 0.035, 3),
      on_time: round(0.9 + rng() * 0.08, 2),
      delay_12m: round(s.nominal_lead_days * 0.1 + rng() * 1.5, 1),
      misses: Math.floor(rng() * 2),
      market_gap: round((rng() - 0.45) * 0.04, 3),
      trend: "stable",
      ...SPECS[s.supplier_id],
    };
    const share = SHARES[s.supplier_id] ?? (peers.length === 1 ? 1 : peers[0] === s.supplier_id ? 0.65 : 0.35);
    const kgYear = (req[s.material_id] ?? 0) * 1000 * MONTHLY_T * 12 * share;
    const p = price(s.supplier_id);
    const spend = kgYear * p;
    const others = peers.filter((id) => id !== s.supplier_id).map(price);
    const best = others.length ? Math.min(...others) : null;
    const score = Math.round(100 * (0.5 * Math.min(1, spec.fill_12m / 0.95) + 0.3 * spec.on_time + 0.2 * (1 - spec.misses / 12)));
    // Recoverable = price gap above market (only if > 2%) + SLA penalty on undelivered volume (only if
    // more than 3 points below contract): 15% of the value of what was ordered but not delivered.
    const shortfall = Math.max(0, 0.95 - spec.fill_12m);
    const priceGap = spec.market_gap > 0.02 ? spend * spec.market_gap : 0;
    const penalty = shortfall > 0.03 ? spend * (shortfall / spec.fill_12m) * 0.15 : 0;
    const potential = priceGap + penalty;
    const fillHist = Array.from({ length: 12 }, (_, i) =>
      round(Math.min(1, spec.fill_12m + (rng() - 0.5) * (1 - spec.fill_12m) * 1.2 + (spec.trend === "degrading" ? (6 - i) * 0.012 : 0)), 3),
    );
    return {
      supplier_id: s.supplier_id,
      material_id: s.material_id,
      material: MATERIALS_BY_ID[s.material_id]?.name ?? s.material_id,
      country: s.country,
      company: companyOf(s.supplier_id).company,
      company_short: companyOf(s.supplier_id).short,
      city: companyOf(s.supplier_id).city,
      short: companyOf(s.supplier_id).company,
      origin: `${MATERIALS_BY_ID[s.material_id]?.name ?? s.material_id} · ${companyOf(s.supplier_id).city}, ${countryName(s.country)}`,
      reliability: score,
      grade: grade(score),
      trend: spec.trend,
      fill_contract: 0.95,
      fill_12m: spec.fill_12m,
      on_time_12m: spec.on_time,
      delay_nominal_days: s.nominal_lead_days,
      delay_12m_days: spec.delay_12m,
      misses_12m: spec.misses,
      price_eur_kg: p,
      price_vs_market_pct: round(spec.market_gap * 100, 1),
      price_vs_best_pct: best ? round((p / best - 1) * 100, 1) : null,
      spend_12m_eur: round(spend, -2),
      share_pct: Math.round(share * 100),
      fill_history: fillHist,
      reasons: spec.reasons ?? [],
      levers: spec.levers ?? [],
      renego_potential_eur: round(potential, -2),
      target_price_eur_kg: spec.market_gap > 0.02 ? round(p / (1 + spec.market_gap), 2) : null,
      alternatives: peers.filter((id) => id !== s.supplier_id),
    };
  });
}

export const SCORES: SupplierScore[] = buildScores();
export const SCORES_BY_ID = Object.fromEntries(SCORES.map((s) => [s.supplier_id, s]));

/** Suppliers worth a renegotiation, best potential first. */
export const RENEGO_TARGETS = SCORES.filter((s) => s.renego_potential_eur >= 10_000 || s.grade === "D" || s.grade === "E").sort(
  (a, b) => b.renego_potential_eur - a.renego_potential_eur,
);

// ---------------------------------------------------------------- decision queue
export type DecisionKind = "buy" | "renegotiate" | "comply" | "batch";

export interface Decision {
  id: string;
  kind: DecisionKind;
  title: string;
  material_id: string | null;
  /** Cost of doing nothing (€ over the horizon). */
  at_stake_eur: number;
  deadline: string;
  deadline_note: string;
  severity: RiskLevel;
  /** One sentence: what we recommend. */
  recommendation: string;
  /** The diagnosis, in three short steps. */
  what_happened: string;
  why_it_matters: string;
  what_we_know: string;
  signals: string[];
  indicators: string[];
  suppliers: string[];
  proposals: string[];
  confidence: "high" | "medium";
}

export const DECISIONS: Decision[] = [
  {
    id: "dec-hazelnut-switch",
    kind: "buy",
    title: "Cover January hazelnuts from Tre Colline (Italy)",
    material_id: "hazelnuts",
    at_stake_eur: 640_000,
    deadline: "2026-12-08",
    deadline_note: "Italian lead time 12 days: order by 8 Dec to receive before the January gap.",
    severity: "high",
    recommendation: "Approve the switch of 1.5 months of need to Tre Colline, a January forward buy from them and a safety stock from Kolkheti Nuts (3 proposals, €1.74m).",
    what_happened: "Turkey's crop estimate was cut by 22% and a port strike is announced for January. Karadeniz Fındık already delivers only 60% of what we order.",
    why_it_matters: "Without action the filling line stops in late January: about €640k of sales at risk over Jan–Feb.",
    what_we_know: "Crop estimate and frost days are in the model and cut the hazelnut forecast error by 3.1 and 1.5 points; the strike variable is being tested.",
    signals: ["sig-tr-crop", "sig-tr-strike", "sig-it-harvest"],
    indicators: ["tr_hazelnut_crop_estimate", "black_sea_frost_days", "tr_port_strike"],
    suppliers: ["hazelnuts__TR", "hazelnuts__IT", "hazelnuts__GE"],
    proposals: ["prop-2026m12-001", "prop-2026m12-002", "prop-2026m12-003"],
    confidence: "high",
  },
  {
    id: "dec-tr-renego",
    kind: "renegotiate",
    title: "Renegotiate the Karadeniz Fındık contract",
    material_id: "hazelnuts",
    at_stake_eur: SCORES_BY_ID["hazelnuts__TR"]?.renego_potential_eur ?? 0,
    deadline: "2026-12-15",
    deadline_note: "Before the 2027 contract round.",
    severity: "high",
    recommendation: "Open a renegotiation: SLA penalty for 8 months of shortfall, price re-based on the Eurostat unit value.",
    what_happened: "Karadeniz Fındık delivered 60% of orders, 8 months out of 12 below range, while we paid 6% above the import market price.",
    why_it_matters: "The gap between what we pay and what we receive is recoverable: SLA penalties plus price re-basing.",
    what_we_know: "Shortfalls are explained by the frost and crop indicators, so they are structural for 2027, not a one-off.",
    signals: ["sig-tr-crop", "sig-tr-strike"],
    indicators: ["black_sea_frost_days", "tr_hazelnut_crop_estimate"],
    suppliers: ["hazelnuts__TR", "hazelnuts__IT"],
    proposals: [],
    confidence: "high",
  },
  {
    id: "dec-cocoa-forward",
    kind: "buy",
    title: "Forward-buy cocoa before the January increase",
    material_id: "fat_reduced_cocoa",
    at_stake_eur: 118_000,
    deadline: "2026-12-15",
    deadline_note: "Processors pass the futures rally through with a 1-month lag.",
    severity: "medium",
    recommendation: "Approve the 2-month forward buy from Zaanstad Cacao and a safety stock from Elbe Kakaowerke (2 proposals).",
    what_happened: "London cocoa futures rose 11% in four weeks; Cacaoterie Flandria announced a January maintenance stop.",
    why_it_matters: "Prices +14 to +16% over the horizon and a partial delivery from Flandria in January.",
    what_we_know: "Cocoa futures are the strongest price predictor (−2.4 points of error). The drought signal is not evaluated yet.",
    signals: ["sig-cocoa-futures", "sig-be-maint", "sig-ci-rain"],
    indicators: ["ice_cocoa_front_month", "be_processor_maintenance", "cocoa_drought_ivory_coast"],
    suppliers: ["fat_reduced_cocoa__NL", "fat_reduced_cocoa__DE", "fat_reduced_cocoa__BE"],
    proposals: ["prop-2026m12-004", "prop-2026m12-005"],
    confidence: "medium",
  },
  {
    id: "dec-be-renego",
    kind: "renegotiate",
    title: "Put Cacaoterie Flandria on notice",
    material_id: "fat_reduced_cocoa",
    at_stake_eur: SCORES_BY_ID["fat_reduced_cocoa__BE"]?.renego_potential_eur ?? 0,
    deadline: "2027-01-10",
    deadline_note: "Before the maintenance window.",
    severity: "medium",
    recommendation: "Ask Flandria for price parity with Zaanstad Cacao and a shared maintenance calendar, or move volume.",
    what_happened: "72% fill rate, 8 shortfall months, paid 4.8% above market.",
    why_it_matters: "Flandria supplies a third of our cocoa: its shortfalls drive the February stock-out risk.",
    what_we_know: "Maintenance windows explain 3 of the 8 shortfalls (variable being tested).",
    signals: ["sig-be-maint"],
    indicators: ["be_processor_maintenance"],
    suppliers: ["fat_reduced_cocoa__BE", "fat_reduced_cocoa__NL"],
    proposals: [],
    confidence: "medium",
  },
  {
    id: "dec-eudr",
    kind: "comply",
    title: "Secure EUDR certificates for palm oil",
    material_id: "palm_oil",
    at_stake_eur: 68_000,
    deadline: "2026-12-30",
    deadline_note: "The regulation applies to lots imported from 30 Dec.",
    severity: "medium",
    recommendation: "Make due-diligence files a condition of the January orders to Oliehaven and Bahía Sur; benchmark one against the other.",
    what_happened: "The EU deforestation regulation applies to palm oil from 30 December.",
    why_it_matters: "Non-certified lots expected at a 3–5% premium or held at the border.",
    what_we_know: "Not a model variable: a dated compliance event, watched by the H agent.",
    signals: ["sig-eudr"],
    indicators: [],
    suppliers: ["palm_oil__NL", "palm_oil__ES"],
    proposals: ["prop-2026m12-008"],
    confidence: "high",
  },
  {
    id: "dec-routine",
    kind: "batch",
    title: "Approve 4 routine replenishments",
    material_id: null,
    at_stake_eur: 0,
    deadline: "2026-12-10",
    deadline_note: "Standard monthly cycle.",
    severity: "low",
    recommendation: "Approve in one go: Breitenau (flour), Börde Rübenzucker (sugar), Oliehaven (palm oil), Pennine Dairy (milk powder). No signal, grade A suppliers.",
    what_happened: "Regular monthly needs from the demand forecast.",
    why_it_matters: "No risk detected; delaying only shortens the cover.",
    what_we_know: "Grade A suppliers, no market signal on these materials.",
    signals: [],
    indicators: [],
    suppliers: ["wheat_flour__DE", "sugar__DE", "palm_oil__NL", "skimmed_milk_powder__GB"],
    proposals: ["prop-2026m12-006", "prop-2026m12-007", "prop-2026m12-008", "prop-2026m12-009"],
    confidence: "high",
  },
];

export const DECISION_KIND_LABEL: Record<DecisionKind, string> = {
  buy: "Purchase",
  renegotiate: "Renegotiation",
  comply: "Compliance",
  batch: "Routine",
};

// ---------------------------------------------------------------- value proof (is the AI worth it?)
export const VALUE = {
  /** Sum of costs of inaction on open decisions (buy + comply). */
  exposure_eur: DECISIONS.filter((d) => d.kind !== "renegotiate").reduce((s, d) => s + d.at_stake_eur, 0),
  renego_potential_eur: RENEGO_TARGETS.reduce((s, x) => s + x.renego_potential_eur, 0),
  signals_7d: SIGNALS.filter((s) => s.detected_at >= "2026-11-23").length,
  signals_total: SIGNALS.length,
  indicators_kept: INDICATORS.filter((i) => i.status === "kept").length,
  indicators_found_by_agents: INDICATORS.filter((i) => i.found_by !== "Analyst" && i.status === "kept").length,
  /** Holdout WAPE on demand, 2026-03..08 (reports/backtests.csv): the seasonal naive wins on demand. */
  demand_wape_naive: 0.0278,
  demand_wape_agents: 0.0635,
  /** Error reduction on supplier forecasts attributable to agent-found indicators (points of WAPE). */
  supply_wape_gain_pts: 0.058,
  /** Illustrative: not back-tested (concept figure). */
  stockouts_avoided_eur: 410_000,
  overstock_avoided_eur: 96_000,
};

// ---------------------------------------------------------------- helpers
/** "Today" in the mock: first day of the decision month. */
export const TODAY = "2026-12-01";
export const daysUntil = (iso: string) => Math.round((Date.parse(iso) - Date.parse(TODAY)) / 86_400_000);

export function signalsFor(materialId: string): MarketSignal[] {
  return SIGNALS.filter((s) => s.materials.includes(materialId));
}
export function indicatorsFor(materialId: string): Indicator[] {
  return INDICATORS.filter((i) => i.material === materialId);
}
export function scoresFor(materialId: string): SupplierScore[] {
  return SCORES.filter((s) => s.material_id === materialId).sort((a, b) => b.reliability - a.reliability);
}
export function decisionsFor(materialId: string): Decision[] {
  return DECISIONS.filter((d) => d.material_id === materialId);
}
