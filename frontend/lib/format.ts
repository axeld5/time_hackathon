// French (fr-FR) number / date formatting helpers.

const nf0 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
const nfCompact = new Intl.NumberFormat("fr-FR", { notation: "compact", maximumFractionDigits: 1 });
const eur0 = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
const eur2 = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const eurCompact = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR", notation: "compact", maximumFractionDigits: 1 });

const dShort = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short", timeZone: "UTC" });
const dLong = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const dMonth = new Intl.DateTimeFormat("fr-FR", { month: "short", year: "2-digit", timeZone: "UTC" });
const dTime = new Intl.DateTimeFormat("fr-FR", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Europe/Paris",
});

const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

export const fmtInt = (v: number | null | undefined) => (isNum(v) ? nf0.format(v) : "—");
export const fmtDec1 = (v: number | null | undefined) => (isNum(v) ? nf1.format(v) : "—");
export const fmtCompact = (v: number | null | undefined) => (isNum(v) ? nfCompact.format(v) : "—");
export const fmtEur = (v: number | null | undefined) => (isNum(v) ? eur0.format(v) : "—");
export const fmtEur2 = (v: number | null | undefined) => (isNum(v) ? eur2.format(v) : "—");
export const fmtEurCompact = (v: number | null | undefined) => (isNum(v) ? eurCompact.format(v) : "—");

/** Quantity with its unit, e.g. "1 250 kg" or "12 000 u.". */
export function fmtQty(v: number | null | undefined, unit: string): string {
  if (!isNum(v)) return "—";
  return `${nf0.format(v)} ${unit === "unit" ? "u." : unit}`;
}

/** A value already expressed in percent (e.g. 6.2 -> "+6,2 %"). */
export function fmtPct(v: number | null | undefined, signed = false): string {
  if (!isNum(v)) return "—";
  const s = `${nf1.format(Math.abs(v))} %`;
  if (!signed) return v < 0 ? `−${s}` : s;
  return v > 0 ? `+${s}` : v < 0 ? `−${s}` : s;
}

/**
 * WAPE / bias / coverage / fill rate are ratios (0.12 = 12 %). Tolerates a backend that already
 * sends percentages (values > 1.5 are treated as percent).
 */
export function asRatio(v: number | null | undefined): number | null {
  if (!isNum(v)) return null;
  return Math.abs(v) > 1.5 ? v / 100 : v;
}

export function fmtRatioPct(v: number | null | undefined, signed = false): string {
  const r = asRatio(v);
  return r === null ? "—" : fmtPct(r * 100, signed);
}

/** Difference of ratios in percentage points, e.g. -0.041 -> "−4,1 pt". */
export function fmtPoints(v: number | null | undefined): string {
  if (!isNum(v)) return "—";
  const pts = Math.abs(v) > 1 ? v : v * 100;
  const s = `${nf1.format(Math.abs(pts))} pt`;
  return pts > 0 ? `+${s}` : pts < 0 ? `−${s}` : s;
}

function parseIso(iso: string): Date {
  return new Date(iso.length === 10 ? `${iso}T00:00:00Z` : iso);
}

export const fmtDate = (iso: string | null | undefined) => (iso ? dLong.format(parseIso(iso)) : "—");
export const fmtDateShort = (iso: string | null | undefined) => (iso ? dShort.format(parseIso(iso)) : "—");
export const fmtMonth = (iso: string | null | undefined) => (iso ? dMonth.format(parseIso(iso)) : "—");
export const fmtDateTime = (iso: string | null | undefined) => (iso ? dTime.format(parseIso(iso)) : "—");

/** "sem. du 7 déc. 2026" */
export const fmtWeek = (iso: string | null | undefined) => (iso ? `sem. du ${fmtDate(iso)}` : "—");
