"use client";

import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fmtDec1, fmtEur2, fmtInt, fmtNumber, fmtPct, fmtPeriod, fmtQty } from "@/lib/format";
import type { MaterialPeriod, QuantilePoint } from "@/lib/types";
import { ACT, CHART_HOVER, ChartLegend, DataTable, GRID, INK, PAPER, SERIES, WATCH, axisProps, makeTooltip, yAxisProps } from "./common";

export function MaterialFlowChart({ periods, unit, height = 320 }: { periods: MaterialPeriod[]; unit: string; height?: number }) {
  const tooltip = makeTooltip<MaterialPeriod>((d) => [
    { label: "Need P50", value: fmtQty(d.need_p50, unit), color: INK },
    { label: "Need P90", value: fmtQty(d.need_p90, unit), color: INK, kind: "dash" },
    { label: "Expected deliveries", value: fmtQty(d.incoming, unit), color: WATCH, kind: "bar" },
    { label: "Projected stock", value: fmtQty(d.projected_stock, unit), color: ACT },
  ]);
  const firstShortage = periods.find((w) => w.projected_stock < 0);
  // Keep the near-term flows readable: a long run-off without future orders is clipped and stated in text.
  const top = Math.max(1, ...periods.map((w) => Math.max(w.need_p90, w.incoming, w.projected_stock)));
  const minStock = Math.min(0, ...periods.map((w) => w.projected_stock));
  const floor = -top * 0.75;
  const clipped = minStock < floor;
  const last = periods.at(-1);
  return (
    <div>
      <ChartLegend
        items={[
          { label: "Need P50", color: INK },
          { label: "Need P90 (service level)", color: INK, kind: "dash" },
          { label: "Expected deliveries", color: WATCH, kind: "bar" },
          { label: "Projected stock", color: ACT },
        ]}
      />
      <div style={{ height }} role="img" aria-label={`Need, deliveries and projected stock per month (${unit})`}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={periods} margin={{ top: 22, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="period" {...axisProps} tickFormatter={fmtPeriod} minTickGap={16} />
            <YAxis {...yAxisProps} domain={clipped ? [floor, "auto"] : [minStock < 0 ? "auto" : 0, "auto"]} allowDataOverflow={clipped} />
            <Tooltip content={tooltip} cursor={{ fill: CHART_HOVER }} />
            <ReferenceLine y={0} stroke={INK} strokeWidth={1} />
            {firstShortage && (
              <ReferenceLine
                x={firstShortage.period}
                stroke={ACT}
                strokeWidth={1}
                strokeDasharray="2 3"
                label={{ value: "■ STOCK-OUT", position: "top", fill: ACT, fontSize: 11, fontFamily: "var(--font-geist-mono), monospace" }}
              />
            )}
            <Bar dataKey="incoming" fill={WATCH} maxBarSize={28} isAnimationActive={false} />
            <Line dataKey="need_p90" stroke={INK} strokeWidth={1.5} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
            <Line dataKey="need_p50" stroke={INK} strokeWidth={1.5} dot={false} isAnimationActive={false} />
            <Line dataKey="projected_stock" stroke={ACT} strokeWidth={2} dot={false} activeDot={{ r: 3.5, stroke: PAPER, strokeWidth: 2 }} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      {firstShortage && (
        <p className="mt-3 flex items-baseline gap-2 font-mono text-[12px] text-ink">
          <span aria-hidden className="inline-block h-2.5 w-2.5 shrink-0 translate-y-[1px] bg-act" />
          Stock runs out in {fmtPeriod(firstShortage.period)} without a new order
          {last && last.projected_stock < 0 ? `; cumulative shortfall of ${fmtQty(-last.projected_stock, unit)} at the end of the horizon` : ""}
          {clipped ? " (axis truncated to keep the flows readable)" : ""}.
        </p>
      )}
      <DataTable
        caption={`Monthly flows (${unit})`}
        columns={["Month", "Need P50", "Need P90", "Deliveries", "Projected stock"]}
        rows={periods.map((w) => [fmtPeriod(w.period), fmtInt(w.need_p50), fmtInt(w.need_p90), fmtInt(w.incoming), fmtInt(w.projected_stock)])}
      />
    </div>
  );
}

export type BandKind = "price" | "delay" | "fill";

const BAND_FMT: Record<BandKind, (v: number | null) => string> = {
  price: (v) => fmtEur2(v),
  delay: (v) => (v == null ? "—" : `${fmtDec1(v)} days`),
  fill: (v) => (v == null ? "—" : fmtPct(v * 100)),
};

const BAND_TICK: Record<BandKind, (v: number) => string> = {
  price: (v) => (v < 1 ? fmtNumber(v, 3) : fmtNumber(v, 1)),
  delay: (v) => `${fmtInt(v)} d`,
  fill: (v) => `${Math.round(v * 100)}%`,
};

/** Small single-series quantile band (P10–P90 + P50). Single series: the card title names it. */
export function BandMiniChart({ data, kind, height = 120, color = SERIES[0] }: { data: QuantilePoint[]; kind: BandKind; height?: number; color?: string }) {
  const rows = data.map((d) => ({ ...d, band: [d.p10, d.p90] as [number, number] }));
  const fmt = BAND_FMT[kind];
  const tooltip = makeTooltip<(typeof rows)[number]>((d) => [
    { label: "P50", value: fmt(d.p50), color },
    { label: "P10 – P90", value: `${fmt(d.p10)} – ${fmt(d.p90)}`, color, kind: "band" },
    ...(d.actual != null ? [{ label: "Actual", value: fmt(d.actual), color: INK }] : []),
  ]);
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={rows} margin={{ top: 4, right: 6, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="period" {...axisProps} tick={{ ...axisProps.tick, fontSize: 10 }} tickFormatter={fmtPeriod} minTickGap={24} />
          <YAxis
            {...yAxisProps}
            width={54}
            tick={{ ...yAxisProps.tick, fontSize: 10 }}
            tickFormatter={BAND_TICK[kind]}
            domain={kind === "fill" ? [0, 1] : ["auto", "auto"]}
            tickCount={4}
          />
          <Tooltip content={tooltip} cursor={{ stroke: INK, strokeWidth: 1 }} />
          <Area dataKey="band" stroke="none" fill={color} fillOpacity={0.16} isAnimationActive={false} activeDot={false} />
          <Line dataKey="p50" stroke={color} strokeWidth={2} dot={false} activeDot={{ r: 3.5, stroke: PAPER, strokeWidth: 2 }} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
