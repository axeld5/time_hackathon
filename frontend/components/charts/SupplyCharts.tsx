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
import { fmtDateShort, fmtDec1, fmtEur2, fmtInt, fmtPct, fmtQty } from "@/lib/format";
import type { MaterialWeek, QuantilePoint } from "@/lib/types";
import { ChartLegend, DataTable, GRID, INK, SERIES, axisProps, makeTooltip, yAxisProps } from "./common";

export function MaterialFlowChart({ weekly, unit, height = 320 }: { weekly: MaterialWeek[]; unit: string; height?: number }) {
  const tooltip = makeTooltip<MaterialWeek>((d) => [
    { label: "Besoin P50", value: fmtQty(d.need_p50, unit), color: SERIES[1] },
    { label: "Besoin P90", value: fmtQty(d.need_p90, unit), color: SERIES[1], kind: "dash" },
    { label: "Livraisons attendues", value: fmtQty(d.incoming, unit), color: SERIES[2], kind: "bar" },
    { label: "Stock projeté", value: fmtQty(d.projected_stock, unit), color: SERIES[0] },
  ]);
  const firstShortage = weekly.find((w) => w.projected_stock < 0);
  // Keep the near-term flows readable: a long run-off without future orders is clipped and stated in text.
  const top = Math.max(1, ...weekly.map((w) => Math.max(w.need_p90, w.incoming, w.projected_stock)));
  const minStock = Math.min(0, ...weekly.map((w) => w.projected_stock));
  const floor = -top * 0.75;
  const clipped = minStock < floor;
  const last = weekly.at(-1);
  return (
    <div>
      <ChartLegend
        items={[
          { label: "Besoin P50", color: SERIES[1] },
          { label: "Besoin P90 (service)", color: SERIES[1], kind: "dash" },
          { label: "Livraisons attendues", color: SERIES[2], kind: "bar" },
          { label: "Stock projeté", color: SERIES[0] },
        ]}
      />
      <div style={{ height }} role="img" aria-label={`Besoin, livraisons et stock projeté par semaine (${unit})`}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={weekly} margin={{ top: 22, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="week" {...axisProps} tickFormatter={fmtDateShort} minTickGap={28} />
            <YAxis {...yAxisProps} domain={clipped ? [floor, "auto"] : [minStock < 0 ? "auto" : 0, "auto"]} allowDataOverflow={clipped} />
            <Tooltip content={tooltip} cursor={{ fill: "rgba(22,32,46,0.04)" }} />
            <ReferenceLine y={0} stroke={INK} strokeWidth={1} />
            {firstShortage && (
              <ReferenceLine
                x={firstShortage.week}
                stroke="#ac2224"
                strokeWidth={1}
                label={{ value: "Rupture projetée", position: "top", fill: "#ac2224", fontSize: 11 }}
              />
            )}
            <Bar dataKey="incoming" fill={SERIES[2]} maxBarSize={18} radius={[4, 4, 0, 0]} isAnimationActive={false} />
            <Line dataKey="need_p90" stroke={SERIES[1]} strokeWidth={1.5} strokeDasharray="5 4" dot={false} isAnimationActive={false} />
            <Line dataKey="need_p50" stroke={SERIES[1]} strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line dataKey="projected_stock" stroke={SERIES[0]} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: "#fff", strokeWidth: 2 }} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      {firstShortage && (
        <p className="mt-2 text-sm text-crit-ink">
          <span aria-hidden>▲ </span>
          Rupture projetée la semaine du {fmtDateShort(firstShortage.week)} sans nouvelle commande
          {last && last.projected_stock < 0 ? ` ; manque cumulé de ${fmtQty(-last.projected_stock, unit)} en fin d'horizon` : ""}
          {clipped ? " (axe tronqué pour garder les flux lisibles)" : ""}.
        </p>
      )}
      <DataTable
        caption={`Flux hebdomadaires (${unit})`}
        columns={["Semaine", "Besoin P50", "Besoin P90", "Livraisons", "Stock projeté"]}
        rows={weekly.map((w) => [fmtDateShort(w.week), fmtInt(w.need_p50), fmtInt(w.need_p90), fmtInt(w.incoming), fmtInt(w.projected_stock)])}
      />
    </div>
  );
}

export type BandKind = "price" | "delay" | "fill";

const BAND_FMT: Record<BandKind, (v: number | null) => string> = {
  price: (v) => fmtEur2(v),
  delay: (v) => (v == null ? "—" : `${fmtDec1(v)} j`),
  fill: (v) => (v == null ? "—" : fmtPct(v * 100)),
};

const BAND_TICK: Record<BandKind, (v: number) => string> = {
  price: (v) => (v < 1 ? v.toLocaleString("fr-FR", { maximumFractionDigits: 3 }) : v.toLocaleString("fr-FR", { maximumFractionDigits: 1 })),
  delay: (v) => `${fmtInt(v)} j`,
  fill: (v) => `${Math.round(v * 100)} %`,
};

/** Small single-series quantile band (P10–P90 + P50). Single series: the card title names it. */
export function BandMiniChart({ data, kind, height = 120, color = SERIES[0] }: { data: QuantilePoint[]; kind: BandKind; height?: number; color?: string }) {
  const rows = data.map((d) => ({ ...d, band: [d.p10, d.p90] as [number, number] }));
  const fmt = BAND_FMT[kind];
  const tooltip = makeTooltip<(typeof rows)[number]>((d) => [
    { label: "P50", value: fmt(d.p50), color },
    { label: "P10 – P90", value: `${fmt(d.p10)} – ${fmt(d.p90)}`, color, kind: "band" },
    ...(d.actual != null ? [{ label: "Réel", value: fmt(d.actual), color: INK }] : []),
  ]);
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={rows} margin={{ top: 4, right: 6, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="week" {...axisProps} tick={{ ...axisProps.tick, fontSize: 10 }} tickFormatter={fmtDateShort} minTickGap={36} />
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
