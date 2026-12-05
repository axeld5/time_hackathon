"use client";

import { Area, AreaChart, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmtDateShort, fmtInt, fmtQty } from "@/lib/format";
import type { ChannelDemand, DemandTotalPoint } from "@/lib/types";
import { ChartLegend, DataTable, GRID, INK, SERIES, axisProps, makeTooltip, yAxisProps } from "./common";

type TotalRow = DemandTotalPoint & { band: [number, number] };

const totalTooltip = makeTooltip<TotalRow>((d) => [
  { label: "Prévision P50", value: fmtQty(d.p50, "kg"), color: SERIES[0] },
  { label: "Intervalle P10–P90", value: `${fmtInt(d.p10)} – ${fmtInt(d.p90)} kg`, color: SERIES[0], kind: "band" },
  ...(d.last_year != null ? [{ label: "Année N-1", value: fmtQty(d.last_year, "kg"), color: SERIES[1], kind: "dash" as const }] : []),
  ...(d.actual != null ? [{ label: "Réel", value: fmtQty(d.actual, "kg"), color: INK }] : []),
]);

export function DemandTotalChart({ data, height = 300 }: { data: DemandTotalPoint[]; height?: number }) {
  const rows: TotalRow[] = data.map((d) => ({ ...d, band: [d.p10, d.p90] }));
  const hasActual = data.some((d) => d.actual != null);
  const hasLastYear = data.some((d) => d.last_year != null);
  return (
    <div>
      <ChartLegend
        items={[
          { label: "Prévision P50", color: SERIES[0] },
          { label: "Intervalle P10–P90", color: SERIES[0], kind: "band" },
          ...(hasLastYear ? [{ label: "Année N-1 (mêmes semaines)", color: SERIES[1], kind: "dash" as const }] : []),
          ...(hasActual ? [{ label: "Réel", color: INK }] : []),
        ]}
      />
      <div style={{ height }} role="img" aria-label="Demande totale hebdomadaire prévue, en kg, avec intervalle P10–P90 et année précédente">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="week" {...axisProps} tickFormatter={fmtDateShort} minTickGap={28} />
            <YAxis {...yAxisProps} />
            <Tooltip content={totalTooltip} cursor={{ stroke: "#9aa1ab", strokeWidth: 1 }} />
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
        caption="Demande totale hebdomadaire (kg)"
        columns={["Semaine", "P10", "P50", "P90", "N-1"]}
        rows={data.map((d) => [fmtDateShort(d.week), fmtInt(d.p10), fmtInt(d.p50), fmtInt(d.p90), fmtInt(d.last_year)])}
      />
    </div>
  );
}

type StackRow = Record<string, number | string>;

export function ChannelStackChart({ channels, height = 280 }: { channels: ChannelDemand[]; height?: number }) {
  const weeks = channels[0]?.series.map((p) => p.week) ?? [];
  const rows: StackRow[] = weeks.map((week, i) => {
    const r: StackRow = { week };
    channels.forEach((c) => (r[c.channel_id] = c.series[i]?.p50 ?? 0));
    return r;
  });
  const color = (i: number) => SERIES[i % SERIES.length];
  const tooltip = makeTooltip<StackRow>((d) => {
    const items = channels.map((c, i) => ({ label: c.name, value: fmtQty(Number(d[c.channel_id]), "kg"), color: color(i), kind: "bar" as const }));
    const total = channels.reduce((s, c) => s + Number(d[c.channel_id]), 0);
    return [...items.reverse(), { label: "Total (P50)", value: fmtQty(total, "kg") }];
  });
  return (
    <div>
      <ChartLegend items={channels.map((c, i) => ({ label: c.name, color: color(i), kind: "bar" as const }))} />
      <div style={{ height }} role="img" aria-label="Demande prévue P50 par canal, empilée, en kg par semaine">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="week" {...axisProps} tickFormatter={fmtDateShort} minTickGap={28} />
            <YAxis {...yAxisProps} />
            <Tooltip content={tooltip} cursor={{ stroke: "#9aa1ab", strokeWidth: 1 }} />
            {channels.map((c, i) => (
              <Area
                key={c.channel_id}
                dataKey={c.channel_id}
                stackId="1"
                stroke="#ffffff"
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
        caption="Demande P50 par canal (kg/semaine)"
        columns={["Semaine", ...channels.map((c) => c.name)]}
        rows={rows.map((r) => [fmtDateShort(String(r.week)), ...channels.map((c) => fmtInt(Number(r[c.channel_id])))])}
      />
    </div>
  );
}
