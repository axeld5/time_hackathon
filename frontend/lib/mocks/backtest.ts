// Mock frozen backtest: holdout decision 2026-03-01, 6 monthly periods (Mar → Aug 2026), as in the real run.
// The method scores (WAPE, WQL, MASE, bias, coverage, variables) are the real ones from reports/backtests.csv
// (bt-20261205T144341-caa6f7, Timestral-209M); the monthly series are illustrative, scaled to the real WAPE.

import { HOLDOUT_DECISION, HORIZON_MONTHS } from "../reference";
import type { Backtest, BacktestMethodScore, BacktestPoint, BacktestTarget } from "../types";
import { monthOf, mulberry32, noise, periodRange, round, wapeOf } from "./util";

const PERIODS = periodRange(HOLDOUT_DECISION, HORIZON_MONTHS);

/** Seasonal excess of the 2025 Christmas season by calendar month. */
const XMAS_2025: Record<number, number> = { 10: 0.05, 11: 0.12, 12: 0.3, 1: -0.15, 2: -0.08 };

type Gen = (period: string, i: number, rng: () => number) => number;

const ACTUAL: Record<string, Gen> = {
  // tonnes of biscuit per month (synthetic company demand)
  demand: (p, _i, rng) => 815 * (1 + (XMAS_2025[monthOf(p)] ?? 0)) * (1 + noise(rng, 0.04)),
  // mean import unit value over the flows, €/kg
  price: (_p, i, rng) => 3.1 * (1 + 0.06 * Math.min(1, i / 4)) * (1 + noise(rng, 0.03)),
  // total import volume over the flows, t/month
  volume: (p, _i, rng) => 4200 * (1 + (monthOf(p) === 8 ? -0.18 : 0)) * (1 + noise(rng, 0.06)),
};

interface RealScore {
  wape: number;
  wql: number;
  mase: number;
  bias: number;
  coverage: number;
  vars: string[];
}

/** reports/backtests.csv, holdout 2026-03-01 (history_start 2015-01-01). Demand has no applicable event, so the
 *  enriched method equals Vibe's variables. */
const REAL: Record<string, Record<string, RealScore>> = {
  demand: {
    seasonal_naive: { wape: 0.0278, wql: 0.0278, mase: 0.43, bias: -0.0278, coverage: 0, vars: [] },
    timestral_history_only: { wape: 0.0543, wql: 0.0311, mase: 0.839, bias: -0.0255, coverage: 0.833, vars: [] },
    timestral_vibe: { wape: 0.0635, wql: 0.0335, mase: 0.981, bias: -0.0158, coverage: 1, vars: ["working_days_fr", "de_biscuit_index"] },
    timestral_enriched: { wape: 0.0635, wql: 0.0335, mase: 0.981, bias: -0.0158, coverage: 1, vars: ["working_days_fr", "de_biscuit_index"] },
  },
  price: {
    seasonal_naive: { wape: 0.3237, wql: 0.3237, mase: 1.259, bias: -0.1015, coverage: 0, vars: [] },
    timestral_history_only: { wape: 0.2184, wql: 0.1418, mase: 0.943, bias: -0.0489, coverage: 0.792, vars: [] },
    timestral_vibe: {
      wape: 0.2162,
      wql: 0.1402,
      mase: 0.941,
      bias: -0.0577,
      coverage: 0.803,
      vars: ["cocoa_price", "hs6_total_imports", "uv_151110_all@palm_oil", "uv_180500_all@fat_reduced_cocoa", "uv_040210_all@milk_powder"],
    },
    timestral_enriched: {
      wape: 0.2159,
      wql: 0.1425,
      mase: 0.953,
      bias: -0.0869,
      coverage: 0.818,
      vars: [
        "cocoa_price",
        "hs6_total_imports",
        "uv_151110_all@palm_oil",
        "uv_180500_all@fat_reduced_cocoa",
        "uv_040210_all@milk_powder",
        "cocoa_price_record_surge",
        "eu_wheat_production_decline_2024",
        "france_honey_production_plummet_2024",
        "palm_oil_supply_constraints_2025",
        "turkey_april_frost_hazelnut_crop_damage",
      ],
    },
  },
  volume: {
    seasonal_naive: { wape: 0.4087, wql: 0.4087, mase: 1.283, bias: 0.1118, coverage: 0.012, vars: [] },
    timestral_history_only: { wape: 0.271, wql: 0.177, mase: 0.932, bias: -0.0099, coverage: 0.756, vars: [] },
    timestral_vibe: { wape: 0.271, wql: 0.177, mase: 0.932, bias: -0.0099, coverage: 0.756, vars: [] },
    timestral_enriched: {
      wape: 0.2683,
      wql: 0.1751,
      mase: 0.933,
      bias: -0.0069,
      coverage: 0.805,
      vars: [
        "cocoa_price_record_surge",
        "eu_wheat_production_decline_2024",
        "france_honey_production_plummet_2024",
        "palm_oil_supply_constraints_2025",
        "turkey_april_frost_hazelnut_crop_damage",
      ],
    },
  },
};

const METHODS = ["seasonal_naive", "timestral_history_only", "timestral_vibe", "timestral_enriched"] as const;

function buildTarget(target: string, seed: number): BacktestTarget {
  const rng = mulberry32(seed);
  const digits = target === "volume" ? 3 : target === "demand" ? 1 : 2;
  const actual = PERIODS.map((p, i) => ACTUAL[target](p, i, rng));

  const preds: Record<string, number[]> = {};
  METHODS.forEach((m, k) => {
    const r = mulberry32(seed * 10 + k);
    // Structured error: naive misses level + Christmas timing, history-only smooths peaks, etc.
    const raw = actual.map((_a, i) => {
      const xmas = target === "demand" ? (XMAS_2025[monthOf(PERIODS[i])] ?? 0) : 0;
      const lag = m === "seasonal_naive" ? -0.6 * xmas - 0.08 : m === "timestral_history_only" ? -0.35 * xmas - 0.03 : -0.12 * xmas;
      return lag + noise(r, 1) * (m === "seasonal_naive" ? 0.6 : 0.3) + Math.sin(i + k) * 0.3;
    });
    const scaleTo = REAL[target][m].wape;
    const w0 = wapeOf(actual, actual.map((a, i) => a * (1 + raw[i])));
    const s = w0 ? scaleTo / w0 : 0;
    preds[m] = actual.map((a, i) => a * (1 + raw[i] * s));
  });

  const best = preds.timestral_enriched;
  // ~80% nominal coverage: the band covers the realised error on 5 of the 6 months and misses month 5.
  const MISS = 4;
  const lo = best.map((p, i) => p * (1 - 0.02 - 0.008 * i) - Math.abs(best[i] - actual[i]) * 1.15);
  const hi = best.map((p, i) => p * (1 + 0.025 + 0.008 * i) + Math.abs(best[i] - actual[i]) * 1.15);
  const gap = Math.max(Math.abs(actual[MISS] - best[MISS]), Math.abs(actual[MISS]) * 0.01);
  if (actual[MISS] >= best[MISS]) {
    hi[MISS] = actual[MISS] - gap * 0.4;
    lo[MISS] = Math.min(lo[MISS], hi[MISS] - gap);
  } else {
    lo[MISS] = actual[MISS] + gap * 0.4;
    hi[MISS] = Math.max(hi[MISS], lo[MISS] + gap);
  }

  const methods: BacktestMethodScore[] = METHODS.map((m) => ({ method: m, ...REAL[target][m] }));

  const series: BacktestPoint[] = PERIODS.map((period, i) => ({
    period,
    actual: round(actual[i], digits),
    seasonal_naive: round(preds.seasonal_naive[i], digits),
    timestral_history_only: round(preds.timestral_history_only[i], digits),
    timestral_vibe: round(preds.timestral_vibe[i], digits),
    timestral_enriched: round(preds.timestral_enriched[i], digits),
    p10: round(lo[i], digits),
    p90: round(hi[i], digits),
  }));

  return { target, decision_period: HOLDOUT_DECISION, methods, series };
}

export function buildBacktest(): Backtest {
  return {
    targets: [buildTarget("demand", 21), buildTarget("price", 22), buildTarget("volume", 24)],
  };
}
