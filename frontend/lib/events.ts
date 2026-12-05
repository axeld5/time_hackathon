// Labels for the external events overlay (backend prescribe/events.py): events found by the H agent
// adjust the inputs of the live plan as a scenario; the model forecasts themselves are never modified.

import type { EventStatus, MaterialEvent, ProposalEvent } from "./types";

/** `georgian_hazelnut_crop_damage` -> "Georgian hazelnut crop damage"; codes with digits upper-cased (b50 -> B50). */
export function humaniseEventName(name: string): string {
  const s = name
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\b(?=\w*\d)(?=\w*[a-z])\w+\b/gi, (w) => w.toUpperCase());
  return s ? s[0].toUpperCase() + s.slice(1) : name;
}

const pct = (m: number) => `${(Math.abs(m) * 100).toFixed(Math.abs(m) * 100 < 10 ? 1 : 0).replace(/\.0$/, "")}%`;

/** "availability ×0.70" (supply) or "price +12%" (price); `factor` wins over `magnitude` when given. */
export function eventEffectText(e: Pick<ProposalEvent, "effect" | "magnitude"> & { factor?: number }): string {
  if (e.effect === "supply") {
    const f = e.factor ?? 1 - e.magnitude;
    return `availability ×${f.toFixed(2)}`;
  }
  if (e.effect === "price") {
    const m = e.factor != null ? e.factor - 1 : e.magnitude;
    return `price ${m < 0 ? "−" : "+"}${pct(m)}`;
  }
  return "no effect on inputs";
}

export const EVENT_STATUS_LABEL: Record<EventStatus, string> = {
  applied: "Applied",
  not_verified: "Not verified",
  announced_after_decision: "Announced after the decision",
  outside_horizon: "Outside the horizon",
  no_effect: "No effect",
  no_supplier: "No supplier hit",
};

export const EVENT_STATUS_HELP: Record<EventStatus, string> = {
  applied: "Verified source, announced before the decision and overlapping the horizon: the plan uses the adjusted inputs.",
  not_verified: "The source page could not be verified (unreachable, or name or date not found on it): shown, never applied.",
  announced_after_decision: "Announced or published after the decision date: not usable for this decision.",
  outside_horizon: "Its period does not overlap the planning horizon: nothing to adjust.",
  no_effect: "Neither a supply nor a price effect: shown for context, not applied.",
  no_supplier: "None of this material's suppliers is in its scope.",
};

export const eventStatusLabel = (s: string) => EVENT_STATUS_LABEL[s as EventStatus] ?? humaniseEventName(s);
export const eventStatusHelp = (s: string) => EVENT_STATUS_HELP[s as EventStatus] ?? "";

/** Applied first, then most recently announced first. */
export function sortEvents<T extends Pick<MaterialEvent, "announced_on"> & { status?: string }>(events: T[]): T[] {
  return [...events].sort(
    (a, b) => Number(b.status === "applied") - Number(a.status === "applied") || b.announced_on.localeCompare(a.announced_on),
  );
}

/** An applied event with its material, for the cross-material "Live signals" lists. */
export interface LiveSignal extends MaterialEvent {
  material_id: string;
  material_name: string;
}
