// Mock frozen backtest: holdout decision 2025-09-01, 6 monthly periods (Sep 2025 → Feb 2026, incl.
// Christmas 2025). Illustrative only.

import { HOLDOUT_DECISION, HORIZON_MONTHS } from "../reference";
import type { Backtest, BacktestMethodScore, BacktestPoint, BacktestTarget } from "../types";
import { biasOf, coverageOf, monthOf, mulberry32, noise, periodRange, round, wapeOf } from "./util";

const PERIODS = periodRange(HOLDOUT_DECISION, HORIZON_MONTHS);

/** Seasonal excess of the 2025 Christmas season by calendar month. */
const XMAS_2025: Record<number, number> = { 10: 0.05, 11: 0.12, 12: 0.3, 1: -0.15, 2: -0.08 };

type Gen = (period: string, i: number, rng: () => number) => number;

const ACTUAL: Record<string, Gen> = {
  // tonnes of biscuit per month
  demand: (p, _i, rng) => 815 * (1 + (XMAS_2025[monthOf(p)] ?? 0)) * (1 + noise(rng, 0.04)),
  // hazelnut €/kg as Turkish supply fell away
  price: (_p, i, rng) => 8.1 * (1 + 0.32 * Math.min(1, i / 4)) * (1 + noise(rng, 0.015)),
  delay: (p, i, rng) => {
    const strike = p === "2025-10-01" ? 4.5 : 0;
    const winter = i >= 3 ? 0.8 : 0;
    return 2.0 + strike + winter + noise(rng, 0.4);
  },
  volume: (_p, i, rng) => {
    const shortage = i >= 1 && i <= 4 ? 0.09 : 0;
    return 0.93 - shortage + noise(rng, 0.012);
  },
};

/** target -> method -> target WAPE (ratio). */
const TARGET_WAPE: Record<string, Record<string, number>> = {
  demand: { seasonal_naive: 0.14, timestral_history_only: 0.1, timestral_vibe: 0.072, timestral_enriched: 0.061 },
  price: { seasonal_naive: 0.19, timestral_history_only: 0.11, timestral_vibe: 0.075, timestral_enriched: 0.052 },
  delay: { seasonal_naive: 0.47, timestral_history_only: 0.36, timestral_vibe: 0.3, timestral_enriched: 0.24 },
  volume: { seasonal_naive: 0.11, timestral_history_only: 0.082, timestral_vibe: 0.061, timestral_enriched: 0.048 },
};

const METHOD_VARS: Record<string, Record<string, string[]>> = {
  demand: {
    seasonal_naive: [],
    timestral_history_only: [],
    timestral_vibe: ["weekdays", "christmas_season", "easter", "retail_promo", "list_price"],
    timestral_enriched: ["weekdays", "christmas_season", "easter", "retail_promo", "list_price", "festival_cornouaille"],
  },
  price: {
    seasonal_naive: [],
    timestral_history_only: [],
    timestral_vibe: ["cocoa_index", "sugar_index", "wheat_index"],
    timestral_enriched: ["cocoa_index", "sugar_index", "wheat_index", "turkey_hazelnut_frost_2025"],
  },
  delay: {
    seasonal_naive: [],
    timestral_history_only: [],
    timestral_vibe: ["winter"],
    timestral_enriched: ["winter", "port_strikes"],
  },
  volume: {
    seasonal_naive: [],
    timestral_history_only: [],
    timestral_vibe: ["winter", "cocoa_index"],
    timestral_enriched: ["winter", "cocoa_index", "turkey_hazelnut_frost_2025"],
  },
};

const METHODS = ["seasonal_naive", "timestral_history_only", "timestral_vibe", "timestral_enriched"] as const;
const COVERAGE: Record<string, number | null> = {
  seasonal_naive: 0,
  timestral_history_only: 0.67,
  timestral_vibe: 0.67,
  timestral_enriched: 0.83,
};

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
    const scaleTo = TARGET_WAPE[target][m];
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

  const naiveWape = wapeOf(actual, preds.seasonal_naive) || 1;
  const methods: BacktestMethodScore[] = METHODS.map((m) => ({
    method: m,
    wape: round(wapeOf(actual, preds[m]), 4),
    // illustrative: a calibrated band lowers the quantile loss below the point error
    wql: round(wapeOf(actual, preds[m]) * (m === "seasonal_naive" ? 1 : 0.8), 4),
    mase: round(wapeOf(actual, preds[m]) / naiveWape, 3),
    bias: round(biasOf(actual, preds[m]), 4),
    coverage: m === "timestral_enriched" ? round(coverageOf(actual, lo, hi), 3) : (COVERAGE[m] ?? 0),
    vars: METHOD_VARS[target][m],
  }));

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
    targets: [buildTarget("demand", 21), buildTarget("price", 22), buildTarget("delay", 23), buildTarget("volume", 24)],
  };
}
