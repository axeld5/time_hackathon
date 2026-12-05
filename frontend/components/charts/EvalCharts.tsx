"use client";

import { useState } from "react";
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  LabelList,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { asRatio, fmtDate, fmtDateShort, fmtDateTime, fmtPct, fmtRatioPct } from "@/lib/format";
import { METHOD_LABEL } from "@/lib/reference";
import type { BacktestMethod, BacktestMethodScore, BacktestPoint, Experiment } from "@/lib/types";
import { CHRISTMAS_FILL, ChartLegend, DataTable, GRID, INK, METHOD_COLOR, NEUTRAL, SERIES, axisProps, makeTooltip, yAxisProps } from "./common";

const methodLabel = (m: string) => METHOD_LABEL[m as BacktestMethod] ?? m;

export function WapeBars({ methods, height }: { methods: BacktestMethodScore[]; height?: number }) {
  const rows = methods.map((m) => ({ ...m, label: methodLabel(m.method), pct: (asRatio(m.wape) ?? 0) * 100 }));
  const tooltip = makeTooltip<(typeof rows)[number]>(
    (d) => [
      { label: "WAPE", value: fmtPct(d.pct) },
      { label: "Biais", value: fmtRatioPct(d.bias, true) },
      ...(d.method !== "seasonal_naive" ? [{ label: "Couverture P10–P90", value: fmtRatioPct(d.coverage) }] : []),
    ],
    (d) => d.label,
  );
  return (
    <div style={{ height: height ?? rows.length * 52 + 30 }} role="img" aria-label="WAPE par méthode sur le holdout (plus bas = meilleur)">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 56, bottom: 4, left: 0 }} barCategoryGap={10}>
          <CartesianGrid horizontal={false} stroke={GRID} />
          <XAxis type="number" {...axisProps} tickFormatter={(v: number) => `${v} %`} domain={[0, "auto"]} />
          <YAxis type="category" dataKey="label" tick={{ fill: INK, fontSize: 12 }} tickLine={false} axisLine={false} width={170} />
          <Tooltip content={tooltip} cursor={{ fill: "rgba(22,32,46,0.04)" }} />
          <Bar dataKey="pct" maxBarSize={24} radius={[0, 4, 4, 0]} isAnimationActive={false}>
            {rows.map((r) => (
              <Cell key={r.method} fill={METHOD_COLOR[r.method] ?? NEUTRAL} />
            ))}
            <LabelList dataKey="pct" position="right" formatter={(v: unknown) => fmtPct(Number(v))} fill={INK} fontSize={12} fontWeight={600} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

const METHODS: BacktestMethod[] = ["seasonal_naive", "timestral_history_only", "timestral_vibe", "timestral_enriched"];

export function HoldoutChart({
  series,
  valueFmt,
  highlight,
  height = 340,
}: {
  series: BacktestPoint[];
  valueFmt: (v: number | null) => string;
  highlight?: { x1: string; x2: string; label: string };
  height?: number;
}) {
  const [visible, setVisible] = useState<Record<string, boolean>>({
    seasonal_naive: true,
    timestral_history_only: true,
    timestral_vibe: true,
    timestral_enriched: true,
  });
  const rows = series.map((d) => ({ ...d, band: d.p10 != null && d.p90 != null ? ([d.p10, d.p90] as [number, number]) : null }));
  const hasBand = rows.some((r) => r.band);
  const tooltip = makeTooltip<(typeof rows)[number]>((d) => [
    { label: "Réel", value: valueFmt(d.actual), color: INK },
    ...METHODS.filter((m) => visible[m]).map((m) => ({
      label: methodLabel(m),
      value: valueFmt(d[m]),
      color: METHOD_COLOR[m],
      kind: m === "seasonal_naive" ? ("dash" as const) : ("line" as const),
    })),
    ...(d.p10 != null ? [{ label: "P10 – P90", value: `${valueFmt(d.p10)} – ${valueFmt(d.p90)}`, color: SERIES[0], kind: "band" as const }] : []),
  ]);
  const toggle = (m: string) => setVisible((v) => ({ ...v, [m]: !v[m] }));
  return (
    <div>
      <ChartLegend
        items={[
          { label: "Réel", color: INK },
          ...METHODS.map((m) => ({
            label: methodLabel(m),
            color: METHOD_COLOR[m],
            kind: m === "seasonal_naive" ? ("dash" as const) : ("line" as const),
            active: visible[m],
            onToggle: () => toggle(m),
          })),
          ...(hasBand ? [{ label: "P10–P90 (Timestral enrichi)", color: SERIES[0], kind: "band" as const }] : []),
        ]}
      />
      <div style={{ height }} role="img" aria-label="Holdout : réel contre prévisions des quatre méthodes">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 18, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={GRID} />
            <XAxis dataKey="week" {...axisProps} tickFormatter={fmtDateShort} minTickGap={28} />
            <YAxis {...yAxisProps} domain={["auto", "auto"]} />
            <Tooltip content={tooltip} cursor={{ stroke: "#9aa1ab", strokeWidth: 1 }} />
            {highlight && (
              <ReferenceArea
                x1={highlight.x1}
                x2={highlight.x2}
                fill={CHRISTMAS_FILL}
                fillOpacity={0.14}
                stroke="none"
                label={{ value: highlight.label, position: "insideTop", fill: "#8a4f14", fontSize: 12, fontWeight: 600 }}
              />
            )}
            {hasBand && <Area dataKey="band" stroke="none" fill={SERIES[0]} fillOpacity={0.1} isAnimationActive={false} activeDot={false} />}
            {METHODS.map((m) =>
              visible[m] ? (
                <Line
                  key={m}
                  dataKey={m}
                  stroke={METHOD_COLOR[m]}
                  strokeWidth={m === "timestral_enriched" ? 2.25 : 1.75}
                  strokeDasharray={m === "seasonal_naive" ? "5 4" : undefined}
                  dot={false}
                  isAnimationActive={false}
                />
              ) : null,
            )}
            <Line dataKey="actual" stroke={INK} strokeWidth={2.5} dot={{ r: 2.5, fill: INK, stroke: "#fff", strokeWidth: 1 }} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <DataTable
        caption="Holdout : réel et prévisions"
        columns={["Semaine", "Réel", ...METHODS.map(methodLabel)]}
        rows={series.map((d) => [fmtDateShort(d.week), valueFmt(d.actual), ...METHODS.map((m) => valueFmt(d[m]))])}
      />
    </div>
  );
}

export function ExperimentTimeline({ experiments, frozenVars, height = 220 }: { experiments: Experiment[]; frozenVars?: string[]; height?: number }) {
  const frozenKey = frozenVars ? [...frozenVars].sort().join("|") : null;
  const rows = experiments.map((e, i) => ({
    ...e,
    idx: `#${i + 1}`,
    pct: (asRatio(e.wape) ?? 0) * 100,
    frozen: frozenKey != null && [...e.vars].sort().join("|") === frozenKey,
  }));
  const tooltip = makeTooltip<(typeof rows)[number]>(
    (d) => [
      { label: "WAPE (validation)", value: fmtPct(d.pct) },
      { label: "Variables", value: d.vars.length ? String(d.vars.length) : "aucune" },
      ...(d.frozen ? [{ label: "Configuration", value: "gelée" }] : []),
    ],
    (d) => `${d.idx} · ${fmtDateTime(d.ts)}`,
  );
  if (!rows.length) return null;
  return (
    <div style={{ height }} role="img" aria-label="WAPE de validation par essai, dans l'ordre chronologique">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={rows} margin={{ top: 16, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="idx" {...axisProps} />
          <YAxis {...yAxisProps} tickFormatter={(v: number) => `${v.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} %`} domain={["auto", "auto"]} />
          <Tooltip content={tooltip} cursor={{ stroke: "#9aa1ab", strokeWidth: 1 }} />
          <Line
            dataKey="pct"
            stroke={SERIES[0]}
            strokeWidth={2}
            isAnimationActive={false}
            dot={(p: { cx?: number; cy?: number; index?: number }) => {
              const r = rows[p.index ?? 0];
              return (
                <circle
                  key={`dot-${p.index}`}
                  cx={p.cx}
                  cy={p.cy}
                  r={r?.frozen ? 6 : 4}
                  fill={r?.frozen ? "#c98a3e" : SERIES[0]}
                  stroke="#fff"
                  strokeWidth={2}
                />
              );
            }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export const fmtWeekRange = (a: string, b: string) => `${fmtDate(a)} → ${fmtDate(b)}`;
