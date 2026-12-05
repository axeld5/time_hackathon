// Mock frozen backtest (holdout decision 2025-09-01, 26 weeks incl. Christmas 2025). Illustrative only.

import { HOLDOUT_DECISION } from "../reference";
import type { Backtest, BacktestMethodScore, BacktestPoint, BacktestTarget } from "../types";
import { biasOf, coverageOf, mulberry32, noise, round, wapeOf, weekRange } from "./util";

const WEEKS = weekRange(HOLDOUT_DECISION, 26);

const XMAS_2025: Record<string, number> = {
  "2025-11-24": 0.12,
  "2025-12-01": 0.38,
  "2025-12-08": 0.62,
  "2025-12-15": 0.8,
  "2025-12-22": 0.42,
  "2025-12-29": -0.22,
  "2026-01-05": -0.3,
  "2026-01-12": -0.2,
};

type Gen = (week: string, i: number, rng: () => number) => number;

const ACTUAL: Record<string, Gen> = {
  demand: (w, i, rng) => {
    const tourism = i < 3 ? 0.08 : 0; // end of summer season
    return 4650 * (1 + (XMAS_2025[w] ?? 0) + tourism) * (1 + noise(rng, 0.05));
  },
  price: (_w, i, rng) => 8.1 * (1 + 0.32 * Math.min(1, i / 18)) * (1 + noise(rng, 0.015)), // hazelnut €/kg after 2025 frost
  delay: (w, i, rng) => {
    const strike = w >= "2025-10-13" && w <= "2025-10-27" ? 4.5 : 0;
    const winter = i > 12 ? 0.8 : 0;
    return 2.0 + strike + winter + noise(rng, 0.4);
  },
  volume: (w, i, rng) => {
    const shortage = i > 4 && i < 16 ? 0.09 : 0;
    return 0.93 - shortage + noise(rng, 0.012);
  },
};

/** target -> method -> target WAPE (ratio). */
const TARGET_WAPE: Record<string, Record<string, number>> = {
  demand: { seasonal_naive: 0.24, timestral_history_only: 0.17, timestral_vibe: 0.12, timestral_enriched: 0.1 },
  price: { seasonal_naive: 0.19, timestral_history_only: 0.11, timestral_vibe: 0.075, timestral_enriched: 0.052 },
  delay: { seasonal_naive: 0.47, timestral_history_only: 0.36, timestral_vibe: 0.3, timestral_enriched: 0.24 },
  volume: { seasonal_naive: 0.11, timestral_history_only: 0.082, timestral_vibe: 0.061, timestral_enriched: 0.048 },
};

const METHOD_VARS: Record<string, Record<string, string[]>> = {
  demand: {
    seasonal_naive: [],
    timestral_history_only: [],
    timestral_vibe: ["christmas_season", "easter", "gms_promo", "list_price", "summer_tourism"],
    timestral_enriched: ["christmas_season", "easter", "gms_promo", "list_price", "summer_tourism", "festival_cornouaille"],
  },
  price: {
    seasonal_naive: [],
    timestral_history_only: [],
    timestral_vibe: ["cocoa_index", "sugar_index", "wheat_index"],
    timestral_enriched: ["cocoa_index", "sugar_index", "wheat_index", "gel_noisette_turquie_2025"],
  },
  delay: {
    seasonal_naive: [],
    timestral_history_only: [],
    timestral_vibe: ["winter"],
    timestral_enriched: ["winter", "greve_ports"],
  },
  volume: {
    seasonal_naive: [],
    timestral_history_only: [],
    timestral_vibe: ["winter", "cocoa_index"],
    timestral_enriched: ["winter", "cocoa_index", "gel_noisette_turquie_2025"],
  },
};

const METHODS = ["seasonal_naive", "timestral_history_only", "timestral_vibe", "timestral_enriched"] as const;
const COVERAGE: Record<string, number | null> = {
  seasonal_naive: 0,
  timestral_history_only: 0.65,
  timestral_vibe: 0.77,
  timestral_enriched: 0.81,
};

function buildTarget(target: string, seed: number): BacktestTarget {
  const rng = mulberry32(seed);
  const digits = target === "volume" ? 3 : target === "demand" ? 0 : 2;
  const actual = WEEKS.map((w, i) => ACTUAL[target](w, i, rng));

  const preds: Record<string, number[]> = {};
  METHODS.forEach((m, k) => {
    const r = mulberry32(seed * 10 + k);
    // Structured error: naive misses level + Christmas timing, history-only smooths peaks, etc.
    const raw = actual.map((a, i) => {
      const xmas = target === "demand" ? (XMAS_2025[WEEKS[i]] ?? 0) : 0;
      const lag = m === "seasonal_naive" ? -0.6 * xmas - 0.08 : m === "timestral_history_only" ? -0.35 * xmas - 0.03 : -0.12 * xmas;
      return lag + noise(r, 1) * (m === "seasonal_naive" ? 0.6 : 0.3) + Math.sin(i / 3 + k) * 0.3;
    });
    const scaleTo = TARGET_WAPE[target][m];
    const w0 = wapeOf(actual, actual.map((a, i) => a * (1 + raw[i])));
    const s = w0 ? scaleTo / w0 : 0;
    preds[m] = actual.map((a, i) => a * (1 + raw[i] * s));
  });

  const best = preds.timestral_enriched;
  // ~80 % nominal coverage: the band covers the realised error on most weeks, not on every 5th one.
  const lo = best.map((p, i) => p * (1 - 0.02 - 0.002 * i) - Math.abs(best[i] - actual[i]) * (i % 5 === 0 ? 0 : 1.15));
  const hi = best.map((p, i) => p * (1 + 0.025 + 0.002 * i) + Math.abs(best[i] - actual[i]) * (i % 5 === 0 ? 0 : 1.15));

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

  const series: BacktestPoint[] = WEEKS.map((week, i) => ({
    week,
    actual: round(actual[i], digits),
    seasonal_naive: round(preds.seasonal_naive[i], digits),
    timestral_history_only: round(preds.timestral_history_only[i], digits),
    timestral_vibe: round(preds.timestral_vibe[i], digits),
    timestral_enriched: round(preds.timestral_enriched[i], digits),
    p10: round(lo[i], digits),
    p90: round(hi[i], digits),
  }));

  return { target, decision_week: HOLDOUT_DECISION, methods, series };
}

export function buildBacktest(): Backtest {
  return {
    targets: [buildTarget("demand", 21), buildTarget("price", 22), buildTarget("delay", 23), buildTarget("volume", 24)],
  };
}
