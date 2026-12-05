// Mock forecasts: demand per channel, material needs and supplier behaviour over the live horizon.
// Illustrative values only (données de démonstration).

import { BOM, CHANNELS, HORIZON_WEEKS, LIVE_DECISION, PACKAGING, PRODUCTION_YIELD, SUPPLIERS } from "../reference";
import type { ChannelDemand, DemandTotalPoint, QuantilePoint } from "../types";
import { addWeeks, mulberry32, noise, round, weekRange } from "./util";

export const HORIZON = weekRange(LIVE_DECISION, HORIZON_WEEKS);

const BASE_KG: Record<string, number> = {
  gms_ouest: 2500,
  epiceries_fines: 900,
  boutiques: 700,
  ecommerce: 400,
  export: 500,
};

/** Christmas excess multiplier by week (applied as 1 + excess * channel sensitivity). */
const CHRISTMAS_EXCESS: Record<string, number> = {
  "2026-12-07": 0.55,
  "2026-12-14": 0.75,
  "2026-12-21": 0.45,
  "2026-12-28": -0.2,
  "2027-01-04": -0.3,
  "2027-01-11": -0.2,
  "2027-01-18": -0.15,
  "2027-01-25": -0.12,
};
const CHRISTMAS_SENSITIVITY: Record<string, number> = {
  gms_ouest: 0.85,
  epiceries_fines: 1.4,
  boutiques: 1.0,
  ecommerce: 1.5,
  export: 0.8,
};
/** Easter 2027 = 28 March. */
const EASTER: Record<string, number> = { "2027-03-15": 0.08, "2027-03-22": 0.25, "2027-03-29": 0.15, "2027-04-05": 0.05 };
const GMS_PROMO = new Set(["2027-02-08", "2027-02-15", "2027-04-26"]);

function seasonal(channel: string, week: string, i: number): number {
  let m = 1 + (CHRISTMAS_EXCESS[week] ?? 0) * (CHRISTMAS_SENSITIVITY[channel] ?? 1);
  if (i > 7 && i < 13) m *= 0.92; // February lull
  m *= 1 + (EASTER[week] ?? 0) * (channel === "export" ? 0.5 : 1);
  if (channel === "gms_ouest" && GMS_PROMO.has(week)) m *= 1.3;
  const month = Number(week.slice(5, 7));
  if (month >= 5 && month <= 6) {
    const tourism = channel === "boutiques" ? 0.35 : channel === "ecommerce" ? 0.05 : 0.08;
    m *= 1 + tourism * (month === 6 ? 1 : 0.5);
  }
  return m;
}

function band(p50: number, i: number, extra = 0): { p10: number; p90: number } {
  const rel = 0.07 + 0.005 * i + extra;
  return { p10: p50 * (1 - rel * 1.1), p90: p50 * (1 + rel * 1.3) };
}

export function buildDemand(): ChannelDemand[] {
  const rng = mulberry32(7);
  return CHANNELS.map((c) => ({
    channel_id: c.channel_id,
    name: c.name,
    series: HORIZON.map((week, i): QuantilePoint => {
      const p50 = BASE_KG[c.channel_id] * seasonal(c.channel_id, week, i) * (1 + noise(rng, 0.03));
      const xmas = (CHRISTMAS_EXCESS[week] ?? 0) > 0.3 ? 0.05 : 0;
      const { p10, p90 } = band(p50, i, xmas);
      return { week, p10: round(p10), p50: round(p50), p90: round(p90), actual: null };
    }),
  }));
}

/** Aggregates channels: medians add up, spreads combine in quadrature (partially independent). */
export function totalDemand(channels: ChannelDemand[]): DemandTotalPoint[] {
  const rng = mulberry32(11);
  return HORIZON.map((week, i) => {
    let p50 = 0;
    let lo2 = 0;
    let hi2 = 0;
    for (const c of channels) {
      const pt = c.series[i];
      p50 += pt.p50;
      lo2 += (pt.p50 - pt.p10) ** 2;
      hi2 += (pt.p90 - pt.p50) ** 2;
    }
    const lastYear = (p50 / 1.062) * (1 + noise(rng, 0.045));
    return {
      week,
      p10: round(p50 - Math.sqrt(lo2) * 1.6),
      p50: round(p50),
      p90: round(p50 + Math.sqrt(hi2) * 1.6),
      actual: null,
      last_year: round(lastYear),
    };
  });
}

export interface NeedWeek {
  week: string;
  need_p50: number;
  need_p90: number;
}

export function materialNeeds(total: DemandTotalPoint[], materialId: string): NeedWeek[] {
  const factor = BOM[materialId] / (PACKAGING.has(materialId) ? 1 : PRODUCTION_YIELD);
  return total.map((t) => ({ week: t.week, need_p50: round(t.p50 * factor), need_p90: round(t.p90 * factor) }));
}

// ---------------------------------------------------------------- suppliers
interface SupplierProfile {
  price: number; // € per unit at decision week
  trend: number; // relative change at end of horizon
  priceVol: number; // relative uncertainty multiplier
  delay: number; // p50 delay in days
  fill: number; // p50 fill rate
  fillSpread: number;
}

export const SUPPLIER_PROFILE: Record<string, SupplierProfile> = {
  minoterie_finistere: { price: 0.52, trend: 0.03, priceVol: 1, delay: 0.5, fill: 0.99, fillSpread: 0.02 },
  moulin_beauce: { price: 0.47, trend: 0.04, priceVol: 1, delay: 1.5, fill: 0.97, fillSpread: 0.03 },
  beurrerie_bretonne: { price: 7.4, trend: 0.09, priceVol: 1.6, delay: 0.5, fill: 0.95, fillSpread: 0.05 },
  laiterie_normande: { price: 7.05, trend: 0.11, priceVol: 1.6, delay: 1.5, fill: 0.95, fillSpread: 0.05 },
  sucrerie_picardie: { price: 0.82, trend: -0.02, priceVol: 1, delay: 1, fill: 0.98, fillSpread: 0.02 },
  sucrerie_champagne: { price: 0.8, trend: -0.01, priceVol: 1, delay: 1.5, fill: 0.97, fillSpread: 0.03 },
  chocolatier_rhone: { price: 9.8, trend: 0.14, priceVol: 2.2, delay: 2, fill: 0.92, fillSpread: 0.08 },
  chocolatier_basque: { price: 10.4, trend: 0.12, priceVol: 2, delay: 1.5, fill: 0.95, fillSpread: 0.05 },
  noisettes_piemont: { price: 13.2, trend: 0.22, priceVol: 2.5, delay: 3, fill: 0.86, fillSpread: 0.09 },
  noisettes_turquie: { price: 9.1, trend: 0.52, priceVol: 3.5, delay: 9, fill: 0.45, fillSpread: 0.18 },
  oeufs_bretagne: { price: 4.3, trend: 0.05, priceVol: 1.2, delay: 0.5, fill: 0.98, fillSpread: 0.03 },
  emballages_rennes: { price: 0.048, trend: 0.02, priceVol: 1, delay: 1, fill: 0.98, fillSpread: 0.02 },
  cartonnerie_vannes: { price: 0.64, trend: 0.03, priceVol: 1, delay: 1, fill: 0.98, fillSpread: 0.02 },
};

/** Port strike scenario (signal discovered by the H agent) on Turkish imports. */
const PORT_STRIKE = new Set(["2027-01-11", "2027-01-18", "2027-01-25", "2027-02-01"]);

export interface SupplierSeries {
  price: QuantilePoint[];
  delay_days: QuantilePoint[];
  fill_rate: QuantilePoint[];
}

export function buildSupplierSeries(): Record<string, SupplierSeries> {
  const out: Record<string, SupplierSeries> = {};
  SUPPLIERS.forEach((s, k) => {
    const p = SUPPLIER_PROFILE[s.supplier_id];
    const rng = mulberry32(100 + k);
    const n = HORIZON.length - 1;
    const price: QuantilePoint[] = [];
    const delay: QuantilePoint[] = [];
    const fill: QuantilePoint[] = [];
    HORIZON.forEach((week, i) => {
      // price: concave ramp toward the end-of-horizon trend
      const ramp = 1 + p.trend * Math.sqrt(i / n);
      const pr = p.price * ramp * (1 + noise(rng, 0.006));
      const rel = (0.015 + 0.0025 * i) * p.priceVol;
      const digits = p.price < 0.1 ? 4 : 2;
      price.push({ week, p10: round(pr * (1 - rel), digits), p50: round(pr, digits), p90: round(pr * (1 + rel * 1.2), digits), actual: null });

      const winter = Number(week.slice(5, 7)) <= 2 || week.slice(5, 7) === "12" ? 1 : 0;
      const strike = s.supplier_id === "noisettes_turquie" && PORT_STRIKE.has(week) ? 6 : 0;
      const d = p.delay + winter * (p.delay >= 1 ? 1 : 0.5) + strike + noise(rng, 0.2);
      delay.push({ week, p10: round(Math.max(0, d * 0.4), 1), p50: round(Math.max(0, d), 1), p90: round(d * 1.9 + 1, 1), actual: null });

      const f = Math.min(0.995, p.fill - (winter ? 0.01 : 0) - (strike ? 0.08 : 0) + noise(rng, 0.008));
      fill.push({
        week,
        p10: round(Math.max(0, f - p.fillSpread * 1.6), 3),
        p50: round(f, 3),
        p90: round(Math.min(1, f + p.fillSpread), 3),
        actual: null,
      });
    });
    out[s.supplier_id] = { price, delay_days: delay, fill_rate: fill };
  });
  return out;
}

export function priceAt(series: SupplierSeries, week: string): number {
  const pt = series.price.find((p) => p.week === week) ?? series.price[series.price.length - 1];
  return pt.p50;
}

export const weekAfter = addWeeks;
