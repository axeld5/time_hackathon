// Mock tuning history (Mistral Vibe) and variable registry per forecast target, from the real 2026-12-05 runs
// (lib/mocks/reports.ts, generated from reports/). Scores and Langfuse links are real; the mock's re-tune job
// (lib/mocks/index.ts) is illustrative.

import { VALIDATION_DECISIONS } from "../reference";
import type { ExperimentTarget, VariableInfo } from "../types";
import { REPORTS, type ReportTarget } from "./reports";

/** Langfuse project of the hackathon runs (traces are real). */
export const LANGFUSE_PROJECT = "https://cloud.langfuse.com/project/cmx9g3jus01tpad0e05ozlwcv";
/** Mock-only trace link (re-tune jobs and proposals the mock invents): points at the project's trace list. */
export const trace = (id: string) => `${LANGFUSE_PROJECT}/traces?search=${encodeURIComponent(id)}`;

export const FOLDS = `cv ${VALIDATION_DECISIONS.join(" · ")}`;

const NOTES: Partial<Record<VariableInfo["status"], string>> = {
  kept: "In the frozen configuration.",
  discovered: "Found by the H agent.",
};

/** The score printed per fold in each experiment line: the metric each target is tuned on (reports/frozen_configs.csv). */
const FOLD_METRIC: Record<keyof typeof REPORTS, string> = { demand: "WAPE", price: "WAPE", volume: "MASE" };

function target(name: keyof typeof REPORTS, r: ReportTarget): ExperimentTarget {
  return {
    target: name,
    frozen: { vars: r.frozen.vars, rationale: r.frozen.rationale, frozen_at: r.frozen.frozen_at, langfuse_url: r.frozen.langfuse },
    experiments: r.experiments.map((e, i) => ({
      run_id: `${name}-r${String(i + 1).padStart(2, "0")}`,
      ts: e.ts,
      fold: FOLDS,
      vars: e.vars,
      wape: e.wape,
      wql: e.wql,
      mase: e.mase,
      note: `${e.note} · ${FOLD_METRIC[name]} per fold ${e.folds}`,
      langfuse_url: e.trace,
    })),
    variables: r.variables.map((v) => ({ name: v.name, description: v.desc, status: v.status, delta_wape: v.delta, note: NOTES[v.status] ?? "" })),
  };
}

export function buildExperiments(): ExperimentTarget[] {
  return (Object.keys(REPORTS) as (keyof typeof REPORTS)[]).map((name) => target(name, REPORTS[name]));
}
