// Deterministic helpers for the mock layer (no Math.random / Date.now so prerendering stays stable).

export function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Symmetric noise in [-amp, amp]. */
export function noise(rng: () => number, amp: number): number {
  return (rng() * 2 - 1) * amp;
}

/** Shift a monthly period (`YYYY-MM-01`) by `n` months. */
export function addMonths(iso: string, n: number): string {
  const d = new Date(`${iso.slice(0, 7)}-01T00:00:00Z`);
  d.setUTCMonth(d.getUTCMonth() + n);
  return d.toISOString().slice(0, 10);
}

/** `n` consecutive monthly periods starting at `start`. */
export function periodRange(start: string, n: number): string[] {
  return Array.from({ length: n }, (_, i) => addMonths(start, i));
}

/** Month number (1-12) of a period. */
export const monthOf = (iso: string) => Number(iso.slice(5, 7));

export const round = (v: number, digits = 0) => {
  const f = 10 ** digits;
  return Math.round(v * f) / f;
};

export function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T;
}

export function wapeOf(actual: number[], pred: number[]): number {
  let num = 0;
  let den = 0;
  actual.forEach((a, i) => {
    num += Math.abs(a - pred[i]);
    den += Math.abs(a);
  });
  return den ? num / den : 0;
}

export function biasOf(actual: number[], pred: number[]): number {
  const den = actual.reduce((s, a) => s + Math.abs(a), 0);
  const num = actual.reduce((s, a, i) => s + (pred[i] - a), 0);
  return den ? num / den : 0;
}

export function coverageOf(actual: number[], lo: number[], hi: number[]): number {
  const inside = actual.filter((a, i) => a >= lo[i] && a <= hi[i]).length;
  return actual.length ? inside / actual.length : 0;
}

export function sleep(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms));
}
