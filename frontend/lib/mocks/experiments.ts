// Mock tuning history (Mistral Vibe) and variable registry per forecast target. Illustrative only.

import { VALIDATION_DECISIONS } from "../reference";
import type { Experiment, ExperimentTarget, VariableInfo } from "../types";

export const LANGFUSE_DEMO = "https://cloud.langfuse.com/project/biscuitpilot-demo/traces";
export const trace = (id: string) => `${LANGFUSE_DEMO}/${id}`;

export const FOLDS = `cv ${VALIDATION_DECISIONS.join(" · ")}`;

function runs(target: string, rows: [string, string[], number, string][]): Experiment[] {
  return rows.map(([ts, vars, wape, note], i) => ({
    run_id: `${target}-r${String(i + 1).padStart(2, "0")}`,
    ts,
    fold: FOLDS,
    vars,
    wape,
    // illustrative: quantile loss tracks the point error; MASE is relative to the seasonal naive
    wql: Math.round(wape * 0.82 * 10000) / 10000,
    mase: Math.round((wape / (rows[0][2] * 1.35)) * 1000) / 1000,
    note,
    langfuse_url: trace(`vibe-${target}-r${String(i + 1).padStart(2, "0")}`),
  }));
}

const v = (name: string, description: string, status: VariableInfo["status"], delta_wape: number | null, note: string): VariableInfo => ({
  name,
  description,
  status,
  delta_wape,
  note,
});

const DEMAND_KEPT = ["weekdays", "christmas_season", "easter", "retail_promo", "list_price"];

export function buildExperiments(): ExperimentTarget[] {
  return [
    {
      target: "demand",
      frozen: {
        vars: DEMAND_KEPT,
        rationale:
          "Frozen after 9 runs on the 3 validation folds: working days per month, Christmas, Easter, planned retail promotions and list price cut the WAPE from 11.8% to 7.4%. Weather variables and social media mentions degrade the out-of-sample forecast, so they are dropped. The holdout (decision Sep 2025) was never accessed during tuning.",
        frozen_at: "2026-11-24T16:40:00Z",
        langfuse_url: trace("vibe-demand-freeze"),
      },
      experiments: runs("demand", [
        ["2026-11-20T09:12:00Z", [], 0.118, "Baseline: Timestral on history alone."],
        ["2026-11-20T09:31:00Z", ["weekdays"], 0.104, "Working days per month (Eurostat calendar): −1.4 pp, as on the national biscuit index."],
        ["2026-11-20T10:02:00Z", ["weekdays", "christmas_season"], 0.087, "Christmas explains most of the November–December peak."],
        ["2026-11-20T10:40:00Z", ["weekdays", "christmas_season", "retail_promo"], 0.081, "Planned retail promotions capture the February and April peaks."],
        ["2026-11-21T08:15:00Z", DEMAND_KEPT, 0.074, "Easter + list price: small but stable gain on all 3 folds."],
        ["2026-11-21T09:02:00Z", [...DEMAND_KEPT, "wind_quimper"], 0.079, "Wind: +0.5 pp, spurious correlation on a single fold → dropped."],
        ["2026-11-21T09:44:00Z", [...DEMAND_KEPT, "social_mentions"], 0.078, "Social mentions: noisy, unknown over the horizon → dropped."],
        ["2026-11-24T14:20:00Z", [...DEMAND_KEPT, "temperature_quimper"], 0.077, "Temperature: no gain outside summer → dropped."],
        ["2026-11-24T16:35:00Z", [...DEMAND_KEPT, "festival_cornouaille"], 0.071, "Signal discovered by the H agent: −0.3 pp (own shops, July). Tested outside the frozen configuration."],
      ]),
      variables: [
        v("christmas_season", "Christmas season (Nov–Dec ramp)", "kept", -0.017, "Largest gain, all channels."),
        v("weekdays", "Working days per month (Mon–Fri)", "kept", -0.014, "Known in advance; also improves the national biscuit index."),
        v("retail_promo", "Planned retail promotions", "kept", -0.006, "Known over the horizon (retailer calendars)."),
        v("list_price", "Catalogue list price (€/kg)", "kept", -0.004, "Stable price effect."),
        v("easter", "Easter month", "kept", -0.003, "Easter peak (28 March 2027)."),
        v("wind_quimper", "Wind in Quimper (observed)", "dropped", 0.005, "Degrades out-of-sample WAPE."),
        v("social_mentions", "Social media mentions", "dropped", 0.004, "Noisy, unknown over the horizon."),
        v("temperature_quimper", "Mean temperature in Quimper (observed)", "dropped", 0.003, "No significant gain."),
        v("school_holidays_b", "School holidays (zone B)", "never_tried", null, "Redundant with the tourist season?"),
        v("summer_tourism", "Brittany tourist season", "never_tried", null, ""),
        v("festival_cornouaille", "Festival de Cornouaille (Quimper, late July), announced dates", "discovered", -0.003, "Discovered by the H agent, known over the horizon."),
      ],
    },
    {
      target: "price",
      frozen: {
        vars: ["cocoa_index", "sugar_index", "wheat_index"],
        rationale:
          "Real commodity indices (FRED: cocoa, sugar, wheat) explain the drift of supplier prices. The H agent's “2025 Turkish hazelnut frost” signal strongly improves hazelnuts and is proposed for the next configuration.",
        frozen_at: "2026-11-25T10:05:00Z",
        langfuse_url: trace("vibe-price-freeze"),
      },
      experiments: runs("price", [
        ["2026-11-22T08:00:00Z", [], 0.112, "Baseline: price history alone."],
        ["2026-11-22T08:41:00Z", ["cocoa_index"], 0.084, "Cocoa index: −2.8 pp (mostly fat-reduced cocoa)."],
        ["2026-11-22T09:20:00Z", ["cocoa_index", "sugar_index"], 0.078, "Sugar index: −0.6 pp."],
        ["2026-11-22T10:02:00Z", ["cocoa_index", "sugar_index", "wheat_index"], 0.074, "Wheat index: −0.4 pp (flour, bran, starch)."],
        ["2026-11-25T09:50:00Z", ["cocoa_index", "sugar_index", "wheat_index", "turkey_hazelnut_frost_2025"], 0.051, "2025 frost (H agent): −2.3 pp on Turkish hazelnuts."],
      ]),
      variables: [
        v("cocoa_index", "FRED PCOCOUSDM (real)", "kept", -0.028, "Fat-reduced cocoa."),
        v("sugar_index", "FRED PSUGAISAUSDM (real)", "kept", -0.006, "Sugar and cane sugar."),
        v("wheat_index", "FRED PWHEAMTUSDM (real)", "kept", -0.004, "Wheat flour, bran and starch."),
        v("turkey_hazelnut_frost_2025", "Late April 2025 frost on Black Sea hazelnut orchards (Giresun, Ordu)", "discovered", -0.023, "Discovered by the H agent."),
      ],
    },
    {
      target: "delay",
      frozen: {
        vars: ["winter"],
        rationale: "Winter lengthens lead times from distant origins. Port strike notices (H agent) explain the January delays on Turkish flows: to be added.",
        frozen_at: "2026-11-25T11:30:00Z",
        langfuse_url: trace("vibe-delay-freeze"),
      },
      experiments: runs("delay", [
        ["2026-11-23T08:00:00Z", [], 0.38, "Baseline: delay history."],
        ["2026-11-23T08:52:00Z", ["winter"], 0.307, "Winter: −7.3 pp."],
        ["2026-11-25T11:10:00Z", ["winter", "port_strikes"], 0.265, "Port strikes (H agent): −4.2 pp on Turkish hazelnuts."],
      ]),
      variables: [
        v("winter", "Winter (Dec–Feb)", "kept", -0.073, ""),
        v("port_strikes", "Port strike notices (Marseille-Fos, Le Havre)", "discovered", -0.042, "Discovered by the H agent."),
      ],
    },
    {
      target: "volume",
      frozen: {
        vars: ["winter", "cocoa_index"],
        rationale:
          "Fill rates drop in winter and when cocoa is under pressure. The 2025 frost explains why Turkish hazelnut arrivals ran at about 60% of the forecast while Italian arrivals doubled.",
        frozen_at: "2026-11-25T14:00:00Z",
        langfuse_url: trace("vibe-volume-freeze"),
      },
      experiments: runs("volume", [
        ["2026-11-23T13:00:00Z", [], 0.086, "Baseline: fill rate history."],
        ["2026-11-23T13:40:00Z", ["winter"], 0.077, "Winter: −0.9 pp."],
        ["2026-11-23T14:22:00Z", ["winter", "cocoa_index"], 0.066, "Cocoa pressure: −1.1 pp (cocoa flows)."],
        ["2026-11-25T13:45:00Z", ["winter", "cocoa_index", "turkey_hazelnut_frost_2025"], 0.048, "2025 frost: −1.8 pp (hazelnuts)."],
      ]),
      variables: [
        v("winter", "Winter (Dec–Feb)", "kept", -0.009, ""),
        v("cocoa_index", "FRED PCOCOUSDM (real)", "kept", -0.011, ""),
        v("turkey_hazelnut_frost_2025", "Late April 2025 frost on Black Sea hazelnut orchards", "discovered", -0.018, "Discovered by the H agent."),
      ],
    },
  ];
}
