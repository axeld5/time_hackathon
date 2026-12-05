// Mock forecasts: monthly demand per channel (t), material needs (kg) and supplier behaviour over the
// live 6-month horizon. Illustrative values only (demo data).

import { CHANNELS, HORIZON_MONTHS, LIVE_DECISION, SUPPLIERS, unitRequirements } from "../reference";
import type { ChannelDemand, DemandTotalPoint, QuantilePoint } from "../types";
import { monthOf, mulberry32, noise, periodRange, round } from "./util";

export const HORIZON = periodRange(LIVE_DECISION, HORIZON_MONTHS);

/** Baseline demand per channel, tonnes of biscuit per month. */
const BASE_T: Record<string, number> = {
  retail_west: 420,
  delicatessen: 150,
  own_shops: 110,
  ecommerce: 60,
  export: 80,
};

/** Seasonal excess by calendar month (Christmas peak, January dip, Easter 2027 = 28 March). */
const MONTH_EXCESS: Record<number, number> = { 12: 0.3, 1: -0.15, 2: -0.08, 3: 0.06, 4: 0.02, 5: 0.03 };
const CHRISTMAS_SENSITIVITY: Record<string, number> = {
  retail_west: 0.85,
  delicatessen: 1.4,
  own_shops: 1.0,
  ecommerce: 1.5,
  export: 0.8,
};
const RETAIL_PROMO_MONTHS = new Set([2, 4]);

function seasonal(channel: string, period: string): number {
  const month = monthOf(period);
  const excess = MONTH_EXCESS[month] ?? 0;
  let m = 1 + excess * (month === 12 ? (CHRISTMAS_SENSITIVITY[channel] ?? 1) : 1);
  if (channel === "retail_west" && RETAIL_PROMO_MONTHS.has(month)) m *= 1.08;
  if (channel === "own_shops" && month === 5) m *= 1.12; // start of the tourist season
  return m;
}

function band(p50: number, i: number, extra = 0): { p10: number; p90: number } {
  const rel = 0.06 + 0.02 * i + extra;
  return { p10: p50 * (1 - rel * 1.1), p90: p50 * (1 + rel * 1.3) };
}

export function buildDemand(): ChannelDemand[] {
  const rng = mulberry32(7);
  return CHANNELS.map((c) => ({
    channel_id: c.channel_id,
    name: c.name,
    series: HORIZON.map((period, i): QuantilePoint => {
      const p50 = BASE_T[c.channel_id] * seasonal(c.channel_id, period) * (1 + noise(rng, 0.03));
      const { p10, p90 } = band(p50, i, monthOf(period) === 12 ? 0.03 : 0);
      return { period, p10: round(p10, 1), p50: round(p50, 1), p90: round(p90, 1), actual: null };
    }),
  }));
}

/** Aggregates channels: medians add up, spreads combine in quadrature (partially independent). */
export function totalDemand(channels: ChannelDemand[]): DemandTotalPoint[] {
  const rng = mulberry32(11);
  return HORIZON.map((period, i) => {
    let p50 = 0;
    let lo2 = 0;
    let hi2 = 0;
    for (const c of channels) {
      const pt = c.series[i];
      p50 += pt.p50;
      lo2 += (pt.p50 - pt.p10) ** 2;
      hi2 += (pt.p90 - pt.p50) ** 2;
    }
    const lastYear = (p50 / 1.041) * (1 + noise(rng, 0.035));
    return {
      period,
      p10: round(p50 - Math.sqrt(lo2) * 1.6, 1),
      p50: round(p50, 1),
      p90: round(p50 + Math.sqrt(hi2) * 1.6, 1),
      actual: null,
      last_year: round(lastYear, 1),
    };
  });
}

export interface NeedPeriod {
  period: string;
  need_p50: number;
  need_p90: number;
}

/** kg of material needed per month = tonnes of biscuit x kg of material per tonne (BOM back-propagation). */
export function materialNeeds(total: DemandTotalPoint[], materialId: string): NeedPeriod[] {
  const kgPerTonne = (unitRequirements()[materialId] ?? 0) * 1000;
  return total.map((t) => ({ period: t.period, need_p50: round(t.p50 * kgPerTonne), need_p90: round(t.p90 * kgPerTonne) }));
}

// ---------------------------------------------------------------- suppliers (import flows)
interface SupplierProfile {
  price: number; // € per kg at the decision month
  trend: number; // relative change at the end of the horizon
  priceVol: number; // relative uncertainty multiplier
  delay: number; // p50 delay in days
  fill: number; // p50 fill rate
  fillSpread: number;
}

/** Reference price per material, €/kg. */
const BASE_PRICE: Record<string, number> = {
  wheat_flour: 0.42,
  cane_sugar: 0.86,
  palm_oil: 1.15,
  palm_kernel_oil: 1.45,
  lactose: 1.1,
  wheat_bran: 0.22,
  milk_powder: 3.2,
  honey: 4.2,
  raising_agents: 1.3,
  malted_barley_flour: 0.9,
  fat_reduced_cocoa: 7.8,
  salt: 0.12,
  malt_extract: 1.6,
  wheat_starch: 0.6,
  soy_lecithin: 2.4,
  vanillin: 14,
  sugar: 0.72,
  hazelnuts: 9.5,
  skimmed_milk_powder: 2.6,
};

/** Story suppliers: Turkish hazelnut flows collapsed in 2025-26 while Italy grew; cocoa under tension. */
const OVERRIDES: Record<string, Partial<SupplierProfile>> = {
  hazelnuts__TR: { price: 8.9, trend: 0.35, priceVol: 3, delay: 12, fill: 0.6, fillSpread: 0.18 },
  hazelnuts__IT: { price: 11.4, trend: 0.12, priceVol: 2, delay: 3, fill: 0.93, fillSpread: 0.05 },
  hazelnuts__GE: { price: 9.8, trend: 0.18, priceVol: 2.5, delay: 8, fill: 0.84, fillSpread: 0.1 },
  fat_reduced_cocoa__NL: { price: 7.6, trend: 0.16, priceVol: 2.2, delay: 2, fill: 0.93, fillSpread: 0.06 },
  fat_reduced_cocoa__DE: { price: 7.95, trend: 0.14, priceVol: 2, delay: 2, fill: 0.95, fillSpread: 0.05 },
  fat_reduced_cocoa__BE: { price: 7.7, trend: 0.15, priceVol: 2.2, delay: 3, fill: 0.72, fillSpread: 0.12 },
  honey__UA: { price: 3.6, trend: 0.06, priceVol: 1.6, delay: 6, fill: 0.88, fillSpread: 0.08 },
  vanillin__US: { price: 13.2, trend: 0.03, priceVol: 1.2, delay: 4, fill: 0.95, fillSpread: 0.04 },
  skimmed_milk_powder__GB: { price: 2.55, trend: 0.05, priceVol: 1.3, delay: 3, fill: 0.93, fillSpread: 0.05 },
};

export function supplierProfile(supplierId: string, materialId: string, k: number): SupplierProfile {
  const base = BASE_PRICE[materialId] ?? 1;
  return {
    price: base * (1 + ((k % 3) - 1) * 0.03),
    trend: 0.01 + (k % 4) * 0.01,
    priceVol: 1,
    delay: 1 + (k % 3) * 0.5,
    fill: 0.97 - (k % 2) * 0.01,
    fillSpread: 0.03,
    ...OVERRIDES[supplierId],
  };
}

/** Port strike scenario (signal discovered by the H agent) on Turkish imports, Jan-Feb 2027. */
const PORT_STRIKE = new Set(["2027-01-01", "2027-02-01"]);

export interface SupplierSeries {
  price: QuantilePoint[];
  delay_days: QuantilePoint[];
  fill_rate: QuantilePoint[];
}

export function buildSupplierSeries(): Record<string, SupplierSeries> {
  const out: Record<string, SupplierSeries> = {};
  SUPPLIERS.forEach((s, k) => {
    const p = supplierProfile(s.supplier_id, s.material_id, k);
    const rng = mulberry32(100 + k);
    const n = HORIZON.length - 1;
    const price: QuantilePoint[] = [];
    const delay: QuantilePoint[] = [];
    const fill: QuantilePoint[] = [];
    HORIZON.forEach((period, i) => {
      // price: concave ramp toward the end-of-horizon trend
      const ramp = 1 + p.trend * Math.sqrt(i / n);
      const pr = p.price * ramp * (1 + noise(rng, 0.006));
      const rel = (0.02 + 0.012 * i) * p.priceVol;
      const digits = p.price < 1 ? 3 : 2;
      price.push({ period, p10: round(pr * (1 - rel), digits), p50: round(pr, digits), p90: round(pr * (1 + rel * 1.2), digits), actual: null });

      const winter = [12, 1, 2].includes(monthOf(period)) ? 1 : 0;
      const strike = s.country === "TR" && PORT_STRIKE.has(period) ? 6 : 0;
      const d = p.delay + winter * (p.delay >= 1 ? 1 : 0.5) + strike + noise(rng, 0.2);
      delay.push({ period, p10: round(Math.max(0, d * 0.4), 1), p50: round(Math.max(0, d), 1), p90: round(d * 1.9 + 1, 1), actual: null });

      const f = Math.min(0.995, p.fill - (winter ? 0.01 : 0) - (strike ? 0.06 : 0) + noise(rng, 0.008));
      fill.push({
        period,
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

export function priceAt(series: SupplierSeries, period: string): number {
  const pt = series.price.find((p) => p.period === period) ?? series.price[series.price.length - 1];
  return pt.p50;
}
