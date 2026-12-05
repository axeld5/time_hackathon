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
import { ChartLegend, DataTable, GRID, INK, SERIES, axisProps, makeTooltip, yAxisProps } from "./common";

export function MaterialFlowChart({ periods, unit, height = 320 }: { periods: MaterialPeriod[]; unit: string; height?: number }) {
  const tooltip = makeTooltip<MaterialPeriod>((d) => [
    { label: "Need P50", value: fmtQty(d.need_p50, unit), color: SERIES[1] },
    { label: "Need P90", value: fmtQty(d.need_p90, unit), color: SERIES[1], kind: "dash" },
    { label: "Expected deliveries", value: fmtQty(d.incoming, unit), color: SERIES[2], kind: "bar" },
    { label: "Projected stock", value: fmtQty(d.projected_stock, unit), color: SERIES[0] },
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
          { label: "Need P50", color: SERIES[1] },
          { label: "Need P90 (service level)", color: SERIES[1], kind: "dash" },
          { label: "Expected deliveries", color: SERIES[2], kind: "bar" },
          { label: "Projected stock", color: SERIES[0] },
        ]}
      />
      <div style={{ height }} role="img" aria-label={`Need, deliveries and projected stock per month (${unit})`}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={periods} margin={{ top: 22, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="period" {...axisProps} tickFormatter={fmtPeriod} minTickGap={16} />
            <YAxis {...yAxisProps} domain={clipped ? [floor, "auto"] : [minStock < 0 ? "auto" : 0, "auto"]} allowDataOverflow={clipped} />
            <Tooltip content={tooltip} cursor={{ fill: "rgba(22,32,46,0.04)" }} />
            <ReferenceLine y={0} stroke={INK} strokeWidth={1} />
            {firstShortage && (
              <ReferenceLine
                x={firstShortage.period}
                stroke="#ac2224"
                strokeWidth={1}
                label={{ value: "Projected stock-out", position: "top", fill: "#ac2224", fontSize: 11 }}
              />
            )}
            <Bar dataKey="incoming" fill={SERIES[2]} maxBarSize={36} radius={[4, 4, 0, 0]} isAnimationActive={false} />
            <Line dataKey="need_p90" stroke={SERIES[1]} strokeWidth={1.5} strokeDasharray="5 4" dot={false} isAnimationActive={false} />
            <Line dataKey="need_p50" stroke={SERIES[1]} strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line dataKey="projected_stock" stroke={SERIES[0]} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: "#fff", strokeWidth: 2 }} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      {firstShortage && (
        <p className="mt-2 text-sm text-crit-ink">
          <span aria-hidden>▲ </span>
          Projected stock-out in {fmtPeriod(firstShortage.period)} without a new order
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
          <Tooltip content={tooltip} cursor={{ stroke: "#9aa1ab", strokeWidth: 1 }} />
          <Area dataKey="band" stroke="none" fill={color} fillOpacity={0.16} isAnimationActive={false} activeDot={false} />
          <Line dataKey="p50" stroke={color} strokeWidth={2} dot={false} activeDot={{ r: 3.5, stroke: "#fff", strokeWidth: 2 }} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
