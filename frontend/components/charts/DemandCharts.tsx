"use client";

import { Area, AreaChart, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmtInt, fmtPeriod, fmtQty } from "@/lib/format";
import type { ChannelDemand, DemandTotalPoint } from "@/lib/types";
import { ChartLegend, DataTable, GRID, INK, SERIES, axisProps, makeTooltip, yAxisProps } from "./common";

type TotalRow = DemandTotalPoint & { band: [number, number] };

const totalTooltip = makeTooltip<TotalRow>((d) => [
  { label: "Forecast P50", value: fmtQty(d.p50, "t"), color: SERIES[0] },
  { label: "P10–P90 range", value: `${fmtInt(d.p10)} – ${fmtInt(d.p90)} t`, color: SERIES[0], kind: "band" },
  ...(d.last_year != null ? [{ label: "Last year", value: fmtQty(d.last_year, "t"), color: SERIES[1], kind: "dash" as const }] : []),
  ...(d.actual != null ? [{ label: "Actual", value: fmtQty(d.actual, "t"), color: INK }] : []),
]);

export function DemandTotalChart({ data, height = 300 }: { data: DemandTotalPoint[]; height?: number }) {
  const rows: TotalRow[] = data.map((d) => ({ ...d, band: [d.p10, d.p90] }));
  const hasActual = data.some((d) => d.actual != null);
  const hasLastYear = data.some((d) => d.last_year != null);
  return (
    <div>
      <ChartLegend
        items={[
          { label: "Forecast P50", color: SERIES[0] },
          { label: "P10–P90 range", color: SERIES[0], kind: "band" },
          ...(hasLastYear ? [{ label: "Last year (same months)", color: SERIES[1], kind: "dash" as const }] : []),
          ...(hasActual ? [{ label: "Actual", color: INK }] : []),
        ]}
      />
      <div style={{ height }} role="img" aria-label="Forecast total monthly demand, in tonnes, with P10–P90 range and previous year">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="period" {...axisProps} tickFormatter={fmtPeriod} minTickGap={16} />
            <YAxis {...yAxisProps} />
            <Tooltip content={totalTooltip} cursor={{ stroke: "#1c1a17", strokeWidth: 1 }} />
            <Area dataKey="band" stroke="none" fill={SERIES[0]} fillOpacity={0.14} isAnimationActive={false} activeDot={false} />
            {hasLastYear && (
              <Line dataKey="last_year" stroke={SERIES[1]} strokeWidth={2} strokeDasharray="5 4" dot={false} isAnimationActive={false} />
            )}
            <Line dataKey="p50" stroke={SERIES[0]} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: "#fff", strokeWidth: 2 }} isAnimationActive={false} />
            {hasActual && <Line dataKey="actual" stroke={INK} strokeWidth={2} dot={false} isAnimationActive={false} connectNulls={false} />}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <DataTable
        caption="Total monthly demand (t)"
        columns={["Month", "P10", "P50", "P90", "Last year"]}
        rows={data.map((d) => [fmtPeriod(d.period), fmtInt(d.p10), fmtInt(d.p50), fmtInt(d.p90), fmtInt(d.last_year)])}
      />
    </div>
  );
}

type StackRow = Record<string, number | string>;

export function ChannelStackChart({ channels, height = 280 }: { channels: ChannelDemand[]; height?: number }) {
  const periods = channels[0]?.series.map((p) => p.period) ?? [];
  const rows: StackRow[] = periods.map((period, i) => {
    const r: StackRow = { period };
    channels.forEach((c) => (r[c.channel_id] = c.series[i]?.p50 ?? 0));
    return r;
  });
  const color = (i: number) => SERIES[i % SERIES.length];
  const tooltip = makeTooltip<StackRow>((d) => {
    const items = channels.map((c, i) => ({ label: c.name, value: fmtQty(Number(d[c.channel_id]), "t"), color: color(i), kind: "bar" as const }));
    const total = channels.reduce((s, c) => s + Number(d[c.channel_id]), 0);
    return [...items.reverse(), { label: "Total (P50)", value: fmtQty(total, "t") }];
  });
  return (
    <div>
      <ChartLegend items={channels.map((c, i) => ({ label: c.name, color: color(i), kind: "bar" as const }))} />
      <div style={{ height }} role="img" aria-label="Forecast P50 demand per channel, stacked, in tonnes per month">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="period" {...axisProps} tickFormatter={fmtPeriod} minTickGap={16} />
            <YAxis {...yAxisProps} />
            <Tooltip content={tooltip} cursor={{ stroke: "#1c1a17", strokeWidth: 1 }} />
            {channels.map((c, i) => (
              <Area
                key={c.channel_id}
                dataKey={c.channel_id}
                stackId="1"
                stroke="#fbf8f2"
                strokeWidth={1.5}
                fill={color(i)}
                fillOpacity={0.85}
                isAnimationActive={false}
              />
            ))}
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <DataTable
        caption="P50 demand per channel (t/month)"
        columns={["Month", ...channels.map((c) => c.name)]}
        rows={rows.map((r) => [fmtPeriod(String(r.period)), ...channels.map((c) => fmtInt(Number(r[c.channel_id])))])}
      />
    </div>
  );
}
