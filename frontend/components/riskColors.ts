import type { RiskLevel } from "@/lib/types";

/** Status colors (fixed, never reused for series) — always paired with size + label. */
export const RISK_COLOR: Record<RiskLevel, string> = { high: "var(--map-high)", medium: "var(--map-medium)", low: "var(--map-low)" };
export const RISK_RADIUS: Record<RiskLevel, number> = { high: 11, medium: 8.5, low: 6.5 };
