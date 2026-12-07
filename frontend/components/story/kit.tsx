// Small building blocks for the /how-it-works scenes. Every scene is a pure function of `t`, the time in
// milliseconds since the scene started: pausing, seeking (?at=) and reduced motion (t = end) all fall out of it.

import type { CSSProperties, ReactNode } from "react";
import { cx } from "@/components/ui";
import { clamp01, easeOutCubic, phase } from "@/lib/motion";

export interface SceneProps {
  /** Milliseconds since the scene started (already scaled by the playback speed). */
  t: number;
}

/** Fade + rise in from `start`, over `dur` ms. */
export function appear(t: number, start: number, dur = 500, dy = 14): CSSProperties {
  const p = phase(t, start, dur);
  return { opacity: p, transform: p < 1 ? `translateY(${((1 - p) * dy).toFixed(1)}px)` : undefined };
}

/** Same, for horizontal entries. */
export function slideIn(t: number, start: number, dur = 500, dx = 24): CSSProperties {
  const p = phase(t, start, dur);
  return { opacity: p, transform: p < 1 ? `translateX(${((1 - p) * dx).toFixed(1)}px)` : undefined };
}

/** The first characters of `text` typed at `cps` characters per second from `start`. */
export function typed(text: string, t: number, start: number, cps = 40): { shown: string; done: boolean } {
  const n = Math.max(0, Math.floor(((t - start) / 1000) * cps));
  return { shown: text.slice(0, n), done: n >= text.length };
}

/** Stroke-dashoffset for a path with pathLength=1, drawn from `start` over `dur` ms. */
export function drawn(t: number, start: number, dur: number): CSSProperties {
  const p = phase(t, start, dur, (x) => x);
  return { strokeDasharray: 1, strokeDashoffset: 1 - p };
}

export const linear = (t: number, start: number, dur: number) => clamp01((t - start) / dur);
export { easeOutCubic, phase };

export function linePath(points: [number, number][]): string {
  return points.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
}

/** Deterministic pseudo-random (mulberry32), for illustrative shapes. */
export function rng(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let x = a;
    x = Math.imul(x ^ (x >>> 15), x | 1);
    x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
  };
}

/** Mono label, optionally with a risk square (never colour alone: the text says the level). */
export function Tag({ children, level, className }: { children: ReactNode; level?: "act" | "watch" | "ink"; className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-1.5 whitespace-nowrap font-mono text-[10.5px] uppercase tracking-[0.07em]", className)}>
      {level && <span aria-hidden className={cx("inline-block h-2 w-2", level === "act" ? "bg-act" : level === "watch" ? "bg-watch" : "bg-ink")} />}
      {children}
    </span>
  );
}

/** A panel: 1px rule frame with a mono title bar. */
export function Panel({
  title,
  aside,
  children,
  className,
  style,
}: {
  title: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <div className={cx("flex min-h-0 flex-col border border-line bg-paper", className)} style={style}>
      <div className="flex items-center justify-between gap-3 border-b border-line px-3 py-2">
        <span className="label !text-[10.5px] !text-ink">{title}</span>
        {aside && <span className="font-mono text-[10.5px] text-muted">{aside}</span>}
      </div>
      <div className="min-h-0 flex-1">{children}</div>
    </div>
  );
}
