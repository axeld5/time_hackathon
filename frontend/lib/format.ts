// English (en-GB) number / date formatting helpers. Currency EUR, metric units (kg, t).

const LOCALE = "en-GB";

const nf0 = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 1, minimumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 2, minimumFractionDigits: 2 });
const nfCompact = new Intl.NumberFormat(LOCALE, { notation: "compact", maximumFractionDigits: 1 });
const eur0 = new Intl.NumberFormat(LOCALE, { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
const eur2 = new Intl.NumberFormat(LOCALE, { style: "currency", currency: "EUR", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const eurCompact = new Intl.NumberFormat(LOCALE, { style: "currency", currency: "EUR", notation: "compact", maximumFractionDigits: 1 });

const dLong = new Intl.DateTimeFormat(LOCALE, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const dTime = new Intl.DateTimeFormat(LOCALE, {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Europe/Paris",
});

const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

export const fmtInt = (v: number | null | undefined) => (isNum(v) ? nf0.format(v) : "—");
export const fmtDec1 = (v: number | null | undefined) => (isNum(v) ? nf1.format(v) : "—");
export const fmtDec2 = (v: number | null | undefined) => (isNum(v) ? nf2.format(v) : "—");
export const fmtCompact = (v: number | null | undefined) => (isNum(v) ? nfCompact.format(v) : "—");
export const fmtEur = (v: number | null | undefined) => (isNum(v) ? eur0.format(v) : "—");
export const fmtEur2 = (v: number | null | undefined) => (isNum(v) ? eur2.format(v) : "—");
export const fmtEurCompact = (v: number | null | undefined) => (isNum(v) ? eurCompact.format(v) : "—");
export const fmtNumber = (v: number, maxDigits: number) => v.toLocaleString(LOCALE, { maximumFractionDigits: maxDigits });

/** Unit label as displayed: "kg", "t", or "units". */
export const unitLabel = (unit: string) => (unit === "unit" ? "units" : unit);

/** Quantity with its unit, e.g. "1,250 kg" or "820 t". */
export function fmtQty(v: number | null | undefined, unit: string): string {
  if (!isNum(v)) return "—";
  return `${nf0.format(v)} ${unitLabel(unit)}`;
}

/** Tonnes, e.g. "812 t". */
export const fmtTonnes = (v: number | null | undefined) => fmtQty(v, "t");

/** Days, e.g. "3.5 days". */
export const fmtDays = (v: number | null | undefined) => (isNum(v) ? `${nf1.format(v)} days` : "—");

/** Months, e.g. "1.4 months". */
export const fmtMonths = (v: number | null | undefined) => (isNum(v) ? `${nf1.format(v)} ${v === 1 ? "month" : "months"}` : "—");

/** A value already expressed in percent (e.g. 6.2 -> "+6.2%"). */
export function fmtPct(v: number | null | undefined, signed = false): string {
  if (!isNum(v)) return "—";
  const s = `${nf1.format(Math.abs(v))}%`;
  if (!signed) return v < 0 ? `−${s}` : s;
  return v > 0 ? `+${s}` : v < 0 ? `−${s}` : s;
}

/**
 * WAPE / bias / coverage / fill rate are ratios (0.12 = 12%). Tolerates a backend that already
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

/** Difference of ratios in percentage points, e.g. -0.041 -> "−4.1 pp". */
export function fmtPoints(v: number | null | undefined): string {
  if (!isNum(v)) return "—";
  const pts = Math.abs(v) > 1 ? v : v * 100;
  const s = `${nf1.format(Math.abs(pts))} pp`;
  return pts > 0 ? `+${s}` : pts < 0 ? `−${s}` : s;
}

function parseIso(iso: string): Date {
  return new Date(iso.length === 10 ? `${iso}T00:00:00Z` : iso);
}

export const fmtDate = (iso: string | null | undefined) => (iso ? dLong.format(parseIso(iso)) : "—");
export const fmtDateTime = (iso: string | null | undefined) => (iso ? dTime.format(parseIso(iso)) : "—");

/** Fixed three-letter month names (en-GB `Intl` would print "Sept"). */
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** A monthly period (`YYYY-MM-01`) as "Dec 2026". */
export function fmtPeriod(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = parseIso(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
}

/** "Dec 2026 → May 2027" */
export const fmtPeriodRange = (a: string | null | undefined, b: string | null | undefined) => `${fmtPeriod(a)} → ${fmtPeriod(b)}`;
