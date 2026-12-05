import type { Experiment } from "./types";

/** One tuning experiment: the API returns one row per validation fold, grouped back here by run_id. */
export interface ExperimentRun extends Experiment {
  folds: number;
}

function mean(xs: (number | null | undefined)[]): number | null {
  const v = xs.filter((x): x is number => typeof x === "number" && Number.isFinite(x));
  return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
}

/** Fold rows -> runs, in chronological order, with scores averaged over the folds (as the tuner scores them). */
export function groupRuns(experiments: Experiment[]): ExperimentRun[] {
  const byId = new Map<string, Experiment[]>();
  for (const e of experiments) {
    const g = byId.get(e.run_id);
    if (g) g.push(e);
    else byId.set(e.run_id, [e]);
  }
  return [...byId.values()]
    .map((rows) => {
      const first = rows.reduce((a, b) => (a.ts <= b.ts ? a : b));
      return {
        ...first,
        wape: mean(rows.map((r) => r.wape)) ?? NaN,
        wql: mean(rows.map((r) => r.wql)),
        mase: mean(rows.map((r) => r.mase)),
        folds: rows.length,
      };
    })
    .sort((a, b) => (a.ts < b.ts ? -1 : a.ts > b.ts ? 1 : 0));
}

/** "hypothesis: x" -> { label: "Hypothesis", text: "x" }; other notes are returned as they are. */
export function splitNote(note: string): { label: string | null; text: string } {
  const m = /^\s*(hypothesis|ablation|check|test)\s*:\s*/i.exec(note ?? "");
  if (!m) return { label: null, text: note ?? "" };
  const word = m[1].toLowerCase();
  return { label: word[0].toUpperCase() + word.slice(1), text: note.slice(m[0].length) };
}

export type RationaleKind = "kept" | "dropped" | "final" | "note";

export interface RationaleSection {
  kind: RationaleKind | null;
  items: string[];
}

// "KEPT:" anywhere, or "final ..." without a colon at the start of a sentence
const SECTION = /(?:\b(kept|dropped|final|note)\s*:|(?<=^|[.;]\s)(kept|dropped|final|note)\b)\s*/gi;
const VAR_ITEM = /^[a-z][a-z0-9_@]*\s*\(/i;

/** Split on `sep` outside parentheses, so "a (x; y); b" gives two items. */
function splitTop(text: string, sep: string): string[] {
  const out: string[] = [];
  let depth = 0;
  let cur = "";
  for (const ch of text) {
    if (ch === "(") depth++;
    if (ch === ")") depth = Math.max(0, depth - 1);
    if (ch === sep && depth === 0) {
      out.push(cur);
      cur = "";
    } else cur += ch;
  }
  out.push(cur);
  return out.map((s) => s.trim().replace(/[.;,]$/, "").trim()).filter(Boolean);
}

/** Dropped variables: "a (why); b (why)" or "a (why), b (why)"; a comma only splits before "name (". */
function splitItems(text: string): string[] {
  return splitTop(text, ";").flatMap((part) =>
    splitTop(part, ",").reduce<string[]>((acc, piece) => {
      if (acc.length && !VAR_ITEM.test(piece)) acc[acc.length - 1] += `, ${piece}`;
      else acc.push(piece);
      return acc;
    }, []),
  );
}

/**
 * The tuner's freeze rationale is one paragraph, "KEPT: ... DROPPED: a (why); b (why) ... FINAL: ...".
 * Returns its sections, one item per variable; text without those markers is one section.
 */
export function parseRationale(text: string): RationaleSection[] {
  const src = (text ?? "").trim();
  const marks = [...src.matchAll(SECTION)];
  if (!marks.length) return src ? [{ kind: null, items: [src] }] : [];
  const sections: RationaleSection[] = [];
  const lead = src.slice(0, marks[0].index).trim();
  if (lead) sections.push({ kind: null, items: [lead] });
  marks.forEach((m, i) => {
    const start = (m.index ?? 0) + m[0].length;
    const end = i + 1 < marks.length ? marks[i + 1].index : src.length;
    const body = src.slice(start, end).trim().replace(/[.\s]+$/, "");
    const kind = (m[1] ?? m[2]).toLowerCase() as RationaleKind;
    // "kept: none - <why>" reads better as one sentence than as a list
    const items = kind === "dropped" ? splitItems(body) : [body];
    if (body) sections.push({ kind, items });
  });
  return sections;
}

/** "name (why)" or "name: why" -> the leading variable name, when the item starts with one. */
export function leadingVariable(item: string): { name: string; rest: string } | null {
  const m = /^([a-z][a-z0-9_@]*)(?=\s*\(|\s*:|\s+[—–-]\s)/i.exec(item);
  if (!m || ["none", "wape", "wql", "mase", "vars"].includes(m[1].toLowerCase())) return null;
  return { name: m[1], rest: item.slice(m[1].length).trim() };
}
