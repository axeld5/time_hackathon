"use client";

import type { ReactNode } from "react";
import { fmtCompact, fmtPeriod } from "@/lib/format";
import { useReducedMotion } from "@/lib/motion";

/** BiscuitPilot: series are a neutral ink ramp; risk colours (ACT, WATCH) are reserved for risk. */
export const SERIES = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)", "var(--series-5)"] as const;
export const INK = "var(--ink)";
export const NEUTRAL = SERIES[2];
export const GRID = "var(--grid)";
export const AXIS = "var(--axis)";
export const TICK = { fill: "var(--muted)", fontSize: 11, fontFamily: "var(--font-geist-mono), ui-monospace, monospace" };
export const CHRISTMAS_FILL = "var(--reference)";
export const ACT = "var(--act)";
export const WATCH = "var(--watch)";
export const PAPER = "var(--paper)";
export const HALO = "var(--halo)";
export const CHART_HOVER = "var(--chart-hover)";

/** Backtest methods: naive baseline in neutral gray (dashed), Timestral variants on the ink ramp. */
export const METHOD_COLOR: Record<string, string> = {
  seasonal_naive: NEUTRAL,
  timestral_history_only: SERIES[1],
  timestral_vibe: SERIES[2],
  timestral_enriched: SERIES[0],
};

/** Entrance animation for the key charts (series draw in once); off with prefers-reduced-motion. */
export function useChartAnimation(delay = 0) {
  const reduced = useReducedMotion();
  return { isAnimationActive: !reduced, animationBegin: delay, animationDuration: 900, animationEasing: "ease-out" } as const;
}

export const axisProps = {
  tick: TICK,
  tickLine: false,
  axisLine: { stroke: AXIS },
} as const;

export const yAxisProps = {
  tick: TICK,
  tickLine: false,
  axisLine: false,
  width: 52,
  tickFormatter: (v: number) => fmtCompact(v),
} as const;

export interface LegendItem {
  label: string;
  color: string;
  kind?: "line" | "dash" | "band" | "bar" | "dot";
  active?: boolean;
  onToggle?: () => void;
}

function Swatch({ color, kind = "line" }: { color: string; kind?: LegendItem["kind"] }) {
  if (kind === "band") return <span aria-hidden className="inline-block h-2.5 w-4" style={{ background: color, opacity: 0.22 }} />;
  if (kind === "bar") return <span aria-hidden className="inline-block h-2.5 w-2.5" style={{ background: color }} />;
  if (kind === "dot") return <span aria-hidden className="inline-block h-2.5 w-2.5" style={{ background: color }} />;
  if (kind === "dash")
    return (
      <svg aria-hidden width="18" height="4" className="shrink-0">
        <line x1="0" y1="2" x2="18" y2="2" stroke={color} strokeWidth="2" strokeDasharray="4 3" />
      </svg>
    );
  return <span aria-hidden className="inline-block h-[1.5px] w-4" style={{ background: color }} />;
}

/** HTML legend placed above the plot (identity never relies on color alone). */
export function ChartLegend({ items }: { items: LegendItem[] }) {
  return (
    <ul className="mb-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[11px] text-muted">
      {items.map((it) => (
        <li key={it.label}>
          {it.onToggle ? (
            <button
              type="button"
              aria-pressed={it.active !== false}
              onClick={it.onToggle}
              className="inline-flex items-center gap-1.5 border border-line px-2 py-0.5 hover:bg-bg aria-[pressed=false]:opacity-45"
            >
              <Swatch color={it.color} kind={it.kind} />
              <span>{it.label}</span>
            </button>
          ) : (
            <span className="inline-flex items-center gap-1.5">
              <Swatch color={it.color} kind={it.kind} />
              <span>{it.label}</span>
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

export interface TooltipRow {
  label: string;
  value: string;
  color?: string;
  kind?: LegendItem["kind"];
}

interface TooltipLikeProps {
  active?: boolean;
  payload?: readonly { payload?: unknown }[];
  label?: unknown;
}

/** Generic tooltip: resolves the hovered datum and renders rows built by the caller. */
export function makeTooltip<T>(rows: (d: T) => TooltipRow[], title?: (d: T, label: unknown) => ReactNode) {
  function TooltipContent(props: TooltipLikeProps) {
    const { active, payload, label } = props;
    if (!active || !payload?.length) return null;
    const d = payload[0]?.payload as T | undefined;
    if (!d) return null;
    return (
      <div className="min-w-44 border border-ink bg-paper px-3 py-2 text-xs">
        <p className="label mb-1.5 text-ink">{title ? title(d, label) : fmtPeriod(String(label))}</p>
        <dl className="space-y-0.5">
          {rows(d).map((r) => (
            <div key={r.label} className="flex items-center justify-between gap-4">
              <dt className="flex items-center gap-1.5 text-muted">
                {r.color && <Swatch color={r.color} kind={r.kind} />}
                {r.label}
              </dt>
              <dd className="tabular font-mono text-ink">{r.value}</dd>
            </div>
          ))}
        </dl>
      </div>
    );
  }
  return TooltipContent;
}

/** Visually-hidden data table for screen readers, plus an optional visible toggle. */
export function DataTable({
  caption,
  columns,
  rows,
}: {
  caption: string;
  columns: string[];
  rows: (string | number)[][];
}) {
  return (
    <details className="mt-2 text-xs text-muted">
      <summary className="cursor-pointer select-none font-mono text-[12px] underline underline-offset-2 hover:text-ink">Show data (table)</summary>
      <div className="mt-2 max-h-64 overflow-auto border border-line">
        <table className="tabular w-full text-left">
          <caption className="sr-only">{caption}</caption>
          <thead className="sticky top-0 bg-bg text-ink">
            <tr>
              {columns.map((c) => (
                <th key={c} scope="col" className="px-2 py-1 font-medium">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-t border-line">
                {r.map((c, j) => (
                  <td key={j} className="whitespace-nowrap px-2 py-1">
                    {c}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
