"use client";

// Building blocks shared by the five executive UI concepts. Each concept arranges them differently
// (information architecture); the blocks keep one reading of the data across concepts.

import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import { cx } from "@/components/ui";
import {
  DECISION_KIND_LABEL,
  INDICATORS_BY_NAME,
  INDICATOR_STATUS_LABEL,
  SCORES_BY_ID,
  SIGNALS,
  SIGNAL_KIND_LABEL,
  SIGNAL_STATUS_LABEL,
  VALUE,
  scoresFor,
  type Decision,
  type Indicator,
  type MarketSignal,
  type SupplierScore,
} from "@/lib/concepts/intel";
import { fmtDate, fmtDateTime, fmtEur, fmtEur2, fmtEurCompact, fmtPct, fmtPeriod } from "@/lib/format";
import { useMaterials, useProposals } from "@/lib/hooks";
import { companyOf, placeOf } from "@/lib/concepts/companies";
import { REASON_LABEL, countryName, materialName } from "@/lib/reference";
import type { Proposal, RiskLevel } from "@/lib/types";

// ---------------------------------------------------------------- decision state (local to the mockup)
type Verdict = "approved" | "rejected" | "deferred";
interface DecisionState {
  verdicts: Record<string, Verdict>;
  decide: (id: string, v: Verdict) => void;
  reset: (id: string) => void;
}
const DecisionCtx = createContext<DecisionState | null>(null);

/** Decisions taken in a concept stay in memory only: the mockup never writes to the API. */
export function DecisionProvider({ children }: { children: ReactNode }) {
  const [verdicts, setVerdicts] = useState<Record<string, Verdict>>({});
  const value = useMemo<DecisionState>(
    () => ({
      verdicts,
      decide: (id, v) => setVerdicts((s) => ({ ...s, [id]: v })),
      reset: (id) =>
        setVerdicts((s) => {
          const { [id]: _omit, ...rest } = s;
          void _omit;
          return rest;
        }),
    }),
    [verdicts],
  );
  return <DecisionCtx.Provider value={value}>{children}</DecisionCtx.Provider>;
}

export function useDecisions(): DecisionState {
  const ctx = useContext(DecisionCtx);
  if (!ctx) throw new Error("useDecisions outside DecisionProvider");
  return ctx;
}

/** Proposals by id (all statuses), from the regular API client (mocks or HTTP). */
export function useProposalMap(): Map<string, Proposal> {
  const { data } = useProposals("all");
  return useMemo(() => new Map((data ?? []).map((p) => [p.proposal_id, p])), [data]);
}

/** Cover (months) per material from GET /api/materials. */
export function useCoverMap(): Map<string, number> {
  const { data } = useMaterials();
  return useMemo(() => new Map((data ?? []).map((m) => [m.material_id, m.cover_months])), [data]);
}

// ---------------------------------------------------------------- small atoms
const SEV: Record<RiskLevel, { dot: string; chip: string; label: string; icon: string }> = {
  high: { dot: "bg-crit-ink", chip: "bg-crit-bg text-crit-ink ring-crit-ink/20", label: "High", icon: "▲" },
  medium: { dot: "bg-[#c98a00]", chip: "bg-warn-bg text-warn-ink ring-warn-ink/20", label: "Medium", icon: "◆" },
  low: { dot: "bg-good-ink", chip: "bg-good-bg text-good-ink ring-good-ink/20", label: "Low", icon: "●" },
};

export function Sev({ level, label }: { level: RiskLevel; label?: string }) {
  const s = SEV[level];
  return (
    <span className={cx("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset", s.chip)}>
      <span aria-hidden className="text-[0.6rem]">
        {s.icon}
      </span>
      {label ?? s.label}
    </span>
  );
}

export function Chip({ children, tone = "neutral", className }: { children: ReactNode; tone?: "neutral" | "navy" | "caramel" | "good" | "warn" | "crit"; className?: string }) {
  const tones = {
    neutral: "bg-bg text-muted ring-line",
    navy: "bg-navy-50 text-navy-700 ring-navy-700/15",
    caramel: "bg-caramel-100 text-caramel-700 ring-caramel-700/20",
    good: "bg-good-bg text-good-ink ring-good-ink/20",
    warn: "bg-warn-bg text-warn-ink ring-warn-ink/20",
    crit: "bg-crit-bg text-crit-ink ring-crit-ink/20",
  };
  return <span className={cx("inline-flex items-center gap-1 whitespace-nowrap rounded-md px-1.5 py-0.5 text-[0.7rem] font-medium ring-1 ring-inset", tones[tone], className)}>{children}</span>;
}

const GRADE_TONE: Record<SupplierScore["grade"], string> = {
  A: "bg-good-ink text-white",
  B: "bg-[#4f8f3a] text-white",
  C: "bg-[#c98a00] text-white",
  D: "bg-[#d9682d] text-white",
  E: "bg-crit-ink text-white",
};

export function Grade({ grade, size = "md" }: { grade: SupplierScore["grade"]; size?: "sm" | "md" | "lg" }) {
  const sz = size === "lg" ? "h-10 w-10 text-lg" : size === "sm" ? "h-5 w-5 text-[0.7rem]" : "h-7 w-7 text-sm";
  return (
    <span className={cx("inline-flex shrink-0 items-center justify-center rounded-md font-bold", sz, GRADE_TONE[grade])} title={`Reliability grade ${grade}`}>
      {grade}
    </span>
  );
}

export function Trend({ trend }: { trend: SupplierScore["trend"] }) {
  if (trend === "degrading") return <span className="text-xs font-medium text-crit-ink">↘ degrading</span>;
  if (trend === "improving") return <span className="text-xs font-medium text-good-ink">↗ improving</span>;
  return <span className="text-xs text-muted">→ stable</span>;
}

export function Money({ v, tone }: { v: number; tone?: "crit" | "good" | "navy" }) {
  return <span className={cx("tabular font-semibold", tone === "crit" ? "text-crit-ink" : tone === "good" ? "text-good-ink" : "text-navy-900")}>{fmtEurCompact(v)}</span>;
}

/** Signed premium: red when we pay more, green when less. */
export function Premium({ pct, suffix = "" }: { pct: number | null; suffix?: string }) {
  if (pct == null) return <span className="text-muted">—</span>;
  const cls = pct > 2 ? "text-crit-ink font-medium" : pct < -1 ? "text-good-ink" : "text-ink";
  return (
    <span className={cx("tabular", cls)}>
      {fmtPct(pct, true)}
      {suffix}
    </span>
  );
}

// ---------------------------------------------------------------- tiny charts (SVG)
export function Spark({
  values,
  width = 96,
  height = 26,
  min,
  max,
  stroke = "var(--series-1)",
  refLine,
}: {
  values: number[];
  width?: number;
  height?: number;
  min?: number;
  max?: number;
  stroke?: string;
  refLine?: number;
}) {
  const lo = min ?? Math.min(...values, refLine ?? Infinity);
  const hi = max ?? Math.max(...values, refLine ?? -Infinity);
  const span = hi - lo || 1;
  const x = (i: number) => (i / Math.max(1, values.length - 1)) * (width - 2) + 1;
  const y = (v: number) => height - 2 - ((v - lo) / span) * (height - 4);
  const d = values.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden className="overflow-visible">
      {refLine != null && <line x1={0} x2={width} y1={y(refLine)} y2={y(refLine)} stroke="var(--axis)" strokeDasharray="3 3" />}
      <path d={d} fill="none" stroke={stroke} strokeWidth={1.6} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={x(values.length - 1)} cy={y(values[values.length - 1])} r={2.2} fill={stroke} />
    </svg>
  );
}

/** Horizontal bar of an actual value against a target (e.g. fill rate vs contract). */
export function VsBar({ value, target, max = 1, width = 120, label }: { value: number; target: number; max?: number; width?: number; label?: string }) {
  const pct = Math.max(0, Math.min(1, value / max));
  const tpct = Math.max(0, Math.min(1, target / max));
  const bad = value < target * 0.9;
  const warn = !bad && value < target;
  return (
    <div className="flex items-center gap-2" title={label}>
      <div className="relative h-2 rounded-full bg-bg ring-1 ring-inset ring-line" style={{ width }}>
        <div className={cx("absolute inset-y-0 left-0 rounded-full", bad ? "bg-crit-ink" : warn ? "bg-[#c98a00]" : "bg-good-ink")} style={{ width: `${pct * 100}%` }} />
        <div className="absolute -top-1 h-4 w-0.5 bg-navy-900" style={{ left: `calc(${tpct * 100}% - 1px)` }} />
      </div>
    </div>
  );
}

/** Indicator vs target, both normalised; the indicator is already shifted by its lag. */
export function CoMoveChart({ indicator, width = 300, height = 90 }: { indicator: Indicator; width?: number; height?: number }) {
  const s = indicator.series;
  const all = s.flatMap((p) => [p.indicator, p.target]);
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const x = (i: number) => 4 + (i / (s.length - 1)) * (width - 8);
  const y = (v: number) => height - 14 - ((v - lo) / (hi - lo || 1)) * (height - 22);
  const path = (k: "indicator" | "target") => s.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[k]).toFixed(1)}`).join(" ");
  return (
    <figure className="min-w-0">
      <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full" role="img" aria-label={`${indicator.label} against ${indicator.predicts}, shifted by ${indicator.lag_months} months`}>
        <line x1={4} x2={width - 4} y1={height - 14} y2={height - 14} stroke="var(--grid)" />
        <path d={path("target")} fill="none" stroke="var(--series-1)" strokeWidth={1.8} />
        <path d={path("indicator")} fill="none" stroke="var(--series-2)" strokeWidth={1.8} strokeDasharray="4 3" />
        <text x={4} y={height - 2} fontSize={9} fill="var(--muted)">
          {fmtPeriod(s[0].period)}
        </text>
        <text x={width - 4} y={height - 2} fontSize={9} fill="var(--muted)" textAnchor="end">
          {fmtPeriod(s[s.length - 1].period)}
        </text>
      </svg>
      <figcaption className="mt-1 flex flex-wrap gap-3 text-[0.7rem] text-muted">
        <span className="inline-flex items-center gap-1">
          <span className="inline-block h-0.5 w-4 bg-[var(--series-1)]" /> {indicator.predicts}
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="inline-block h-0 w-4 border-t-2 border-dashed border-[var(--series-2)]" /> {indicator.label}
          {indicator.lag_months ? `, ${indicator.lag_months} mo earlier` : ""}
          {indicator.correlation < 0 ? " (inverted)" : ""}
        </span>
      </figcaption>
    </figure>
  );
}

// ---------------------------------------------------------------- signals
const KIND_ICON: Record<MarketSignal["kind"], string> = {
  harvest: "🌰",
  logistics: "⚓",
  price: "€",
  weather: "☂",
  regulation: "§",
  demand_event: "★",
};

export function KindIcon({ kind }: { kind: MarketSignal["kind"] }) {
  return (
    <span aria-hidden className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-navy-50 text-sm text-navy-700">
      {KIND_ICON[kind]}
    </span>
  );
}

export function signalStatusTone(s: MarketSignal["status"]): "good" | "navy" | "caramel" | "neutral" {
  return s === "in_model" ? "good" : s === "testing" ? "navy" : s === "to_evaluate" ? "caramel" : "neutral";
}

const targetsLabel = (s: MarketSignal) => s.materials.map((m) => (m === "demand" ? "Demand" : materialName(m))).join(", ");

export function SignalRow({ signal, active, onClick }: { signal: MarketSignal; active?: boolean; onClick?: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cx(
        "flex w-full items-start gap-3 rounded-lg border px-3 py-2.5 text-left transition-colors",
        active ? "border-navy-600 bg-navy-50" : "border-transparent hover:border-line hover:bg-bg",
      )}
    >
      <KindIcon kind={signal.kind} />
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-center gap-1.5">
          <Sev level={signal.severity} label={signal.effect === "opportunity" ? "Opportunity" : undefined} />
          <span className="text-[0.7rem] text-muted">
            {targetsLabel(signal)} · {fmtDate(signal.detected_at)}
          </span>
        </span>
        <span className="mt-0.5 block text-sm font-medium leading-snug text-ink">{signal.title}</span>
      </span>
      {signal.impact_eur > 0 && (
        <span className="shrink-0 text-right text-xs">
          <Money v={signal.impact_eur} tone={signal.effect === "opportunity" ? "good" : "crit"} />
          <span className="block text-[0.65rem] text-muted">{signal.effect === "opportunity" ? "to gain" : "at risk"}</span>
        </span>
      )}
    </button>
  );
}

export function SignalDetail({ signal, onIndicator }: { signal: MarketSignal; onIndicator?: (name: string) => void }) {
  const ind = signal.indicator ? INDICATORS_BY_NAME[signal.indicator] : null;
  return (
    <div className="space-y-4">
      <div className="flex items-start gap-3">
        <KindIcon kind={signal.kind} />
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <Sev level={signal.severity} label={signal.effect === "opportunity" ? "Opportunity" : undefined} />
            <Chip>{SIGNAL_KIND_LABEL[signal.kind]}</Chip>
            <Chip tone={signalStatusTone(signal.status)}>{SIGNAL_STATUS_LABEL[signal.status]}</Chip>
          </div>
          <h3 className="mt-1 text-lg font-semibold leading-snug text-navy-900">{signal.title}</h3>
          <p className="mt-1 text-sm text-muted">
            {signal.source} · found by {signal.found_by} · {fmtDateTime(signal.detected_at)}
          </p>
        </div>
      </div>
      <p className="text-sm leading-relaxed text-ink">{signal.summary}</p>
      <ol className="grid gap-2 sm:grid-cols-3">
        <ChainStep n={1} title="Where">
          {signal.countries.map(countryName).join(", ")} → {targetsLabel(signal)}
        </ChainStep>
        <ChainStep n={2} title="When it hits">
          {signal.lead_months === 0 ? "Immediately" : `About ${signal.lead_months} month${signal.lead_months > 1 ? "s" : ""} after the signal`}
        </ChainStep>
        <ChainStep n={3} title={signal.effect === "opportunity" ? "What we can gain" : "Cost of inaction"}>
          <Money v={signal.impact_eur} tone={signal.effect === "opportunity" ? "good" : "crit"} /> — {signal.impact_note}
        </ChainStep>
      </ol>
      {ind ? (
        <div className="rounded-lg border border-line p-3">
          <p className="text-xs font-medium uppercase tracking-wide text-muted">Turned into a model indicator</p>
          <IndicatorSummary indicator={ind} onOpen={onIndicator ? () => onIndicator(ind.name) : undefined} />
        </div>
      ) : (
        <p className="rounded-lg bg-bg px-3 py-2 text-sm text-muted">Not a model variable: a dated event the H agent keeps watching.</p>
      )}
    </div>
  );
}

function ChainStep({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <li className="rounded-lg bg-bg p-3 text-sm">
      <p className="mb-1 flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-muted">
        <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-navy-800 text-[0.6rem] text-white">{n}</span>
        {title}
      </p>
      <p className="leading-snug text-ink">{children}</p>
    </li>
  );
}

// ---------------------------------------------------------------- indicators
export function LiftBadge({ delta }: { delta: number | null }) {
  if (delta == null) return <Chip tone="caramel">not measured yet</Chip>;
  const pts = delta * 100;
  if (pts < -0.05) return <Chip tone="good">−{Math.abs(pts).toFixed(1)} pts error</Chip>;
  return <Chip tone="crit">+{Math.abs(pts).toFixed(1)} pts error</Chip>;
}

export function IndicatorSummary({ indicator, onOpen }: { indicator: Indicator; onOpen?: () => void }) {
  return (
    <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
      <div className="min-w-0">
        <p className="font-medium text-ink">{indicator.label}</p>
        <p className="text-xs text-muted">
          predicts {indicator.predicts} · leads by {indicator.lag_months} mo · r = {indicator.correlation.toFixed(2)}
        </p>
      </div>
      <div className="flex items-center gap-2">
        <LiftBadge delta={indicator.delta_wape} />
        {onOpen && (
          <button type="button" onClick={onOpen} className="text-xs font-medium text-navy-600 underline underline-offset-2">
            See the proof
          </button>
        )}
      </div>
    </div>
  );
}

export function IndicatorProof({ indicator }: { indicator: Indicator }) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-1.5">
        <Chip tone={indicator.status === "kept" ? "good" : indicator.status === "dropped" ? "crit" : indicator.status === "testing" ? "navy" : "caramel"}>
          {INDICATOR_STATUS_LABEL[indicator.status]}
        </Chip>
        <Chip>found by {indicator.found_by}</Chip>
        <Chip>{indicator.source}</Chip>
      </div>
      <h3 className="text-lg font-semibold text-navy-900">{indicator.label}</h3>
      <p className="text-sm text-ink">{indicator.why}</p>
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Predicts" value={indicator.predicts} small />
        <Stat label="Leads by" value={`${indicator.lag_months} month${indicator.lag_months === 1 ? "" : "s"}`} />
        <Stat label="Correlation" value={indicator.correlation.toFixed(2)} />
        <Stat
          label="Forecast error"
          value={indicator.delta_wape == null ? "—" : `${indicator.delta_wape < 0 ? "−" : "+"}${Math.abs(indicator.delta_wape * 100).toFixed(1)} pts`}
          tone={indicator.delta_wape == null ? undefined : indicator.delta_wape < 0 ? "good" : "crit"}
          detail={indicator.folds_improved == null ? "to be tested" : `better on ${indicator.folds_improved} of 3 folds`}
        />
      </dl>
      <CoMoveChart indicator={indicator} />
    </div>
  );
}

export function Stat({ label, value, detail, tone, small }: { label: string; value: ReactNode; detail?: ReactNode; tone?: "good" | "crit"; small?: boolean }) {
  return (
    <div className="min-w-0 rounded-lg bg-bg p-2.5">
      <dt className="text-[0.7rem] font-medium uppercase tracking-wide text-muted">{label}</dt>
      <dd className={cx("mt-0.5 font-semibold", small ? "text-sm" : "text-base", tone === "good" ? "text-good-ink" : tone === "crit" ? "text-crit-ink" : "text-navy-900")}>{value}</dd>
      {detail && <dd className="text-[0.7rem] text-muted">{detail}</dd>}
    </div>
  );
}

// ---------------------------------------------------------------- supplier benchmark
/** Side-by-side comparison of the origins of one material. */
export function SupplierBench({ materialId, highlight, onSelect }: { materialId: string; highlight?: string; onSelect?: (id: string) => void }) {
  const rows = scoresFor(materialId);
  if (!rows.length) return <p className="text-sm text-muted">No import flow for this material.</p>;
  return (
    <div className="-mx-1 overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <thead>
          <tr className="text-left text-[0.7rem] uppercase tracking-wide text-muted">
            <th className="px-1 py-1.5 font-medium">Supplier</th>
            <th className="px-1 py-1.5 font-medium">Fill rate vs contract</th>
            <th className="px-1 py-1.5 font-medium">Late (days)</th>
            <th className="px-1 py-1.5 text-right font-medium">€/kg</th>
            <th className="px-1 py-1.5 text-right font-medium">vs market</th>
            <th className="px-1 py-1.5 text-right font-medium">Share</th>
            <th className="px-1 py-1.5 font-medium">12 months</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.supplier_id}
              onClick={onSelect ? () => onSelect(r.supplier_id) : undefined}
              className={cx("border-t border-line", r.supplier_id === highlight && "bg-navy-50", onSelect && "cursor-pointer hover:bg-bg")}
            >
              <td className="px-1 py-2">
                <span className="flex items-center gap-2">
                  <Grade grade={r.grade} size="sm" />
                  <span className="min-w-0">
                    <span className="block font-medium leading-tight">{r.company}</span>
                    <span className="block text-[0.7rem] text-muted">
                      {r.city}, {countryName(r.country)}
                    </span>
                  </span>
                </span>
              </td>
              <td className="px-1 py-2">
                <span className="flex items-center gap-2">
                  <VsBar value={r.fill_12m} target={r.fill_contract} width={90} label={`${Math.round(r.fill_12m * 100)}% delivered vs ${Math.round(r.fill_contract * 100)}% contract`} />
                  <span className="tabular text-xs">{Math.round(r.fill_12m * 100)}%</span>
                </span>
              </td>
              <td className="tabular px-1 py-2 text-xs">
                <span className={r.delay_12m_days > 6 ? "font-medium text-crit-ink" : ""}>{r.delay_12m_days.toFixed(1)}</span>
                <span className="text-muted"> / {r.delay_nominal_days} nominal</span>
              </td>
              <td className="tabular px-1 py-2 text-right">{fmtEur2(r.price_eur_kg)}</td>
              <td className="px-1 py-2 text-right">
                <Premium pct={r.price_vs_market_pct} />
              </td>
              <td className="tabular px-1 py-2 text-right">{r.share_pct}%</td>
              <td className="px-1 py-2">
                <Spark values={r.fill_history} min={0.4} max={1} refLine={r.fill_contract} width={84} height={22} stroke={r.grade === "D" || r.grade === "E" ? "#ac2224" : "var(--series-1)"} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-[0.7rem] text-muted">
        Fill rate = share of ordered volume delivered over the last 12 months; black tick = contract (95%). Market = Eurostat import unit value for that origin.
      </p>
    </div>
  );
}

/** Why a supplier is (un)reliable, with the facts to quote. */
export function ScoreReasons({ score }: { score: SupplierScore }) {
  if (!score.reasons.length) return <p className="text-sm text-muted">No issue detected: delivers to contract at market price.</p>;
  return (
    <ul className="space-y-2">
      {score.reasons.map((r) => (
        <li key={r.label} className="flex gap-2 text-sm">
          <span className={cx("mt-1.5 h-2 w-2 shrink-0 rounded-full", SEV[r.severity].dot)} aria-hidden />
          <span>
            <span className="font-medium text-ink">{r.label}.</span> <span className="text-muted">{r.evidence}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

/** A negotiation brief the buyer can take into the call. */
export function RenegoBrief({ score }: { score: SupplierScore }) {
  const [copied, setCopied] = useState(false);
  const alts = score.alternatives.map((id) => SCORES_BY_ID[id]).filter(Boolean);
  const text = [
    `Renegotiation brief — ${score.company} (${score.origin})`,
    `Spend (12 months): ${fmtEur(score.spend_12m_eur)} · share ${score.share_pct}% of ${score.material}`,
    `Facts:`,
    ...score.reasons.map((r) => `- ${r.label}: ${r.evidence}`),
    `Asks:`,
    ...score.levers.map((l) => `- ${l}`),
    score.target_price_eur_kg ? `Target price: ${fmtEur2(score.target_price_eur_kg)}/kg (today ${fmtEur2(score.price_eur_kg)}/kg)` : "",
    alts.length ? `Fallback: ${alts.map((a) => `${a.company}, ${countryName(a.country)} (grade ${a.grade}, ${fmtEur2(a.price_eur_kg)}/kg)`).join("; ")}` : "",
    `Potential: ${fmtEur(score.renego_potential_eur)} over 12 months`,
  ]
    .filter(Boolean)
    .join("\n");
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <Grade grade={score.grade} size="lg" />
          <div>
            <h3 className="text-lg font-semibold text-navy-900">{score.company}</h3>
            <p className="text-sm text-muted">{score.origin} · fictional company, behaviour from the real Eurostat import flow</p>
            <p className="text-sm text-muted">
              Reliability {score.reliability}/100 · <Trend trend={score.trend} /> · spend {fmtEurCompact(score.spend_12m_eur)} / 12 months
            </p>
          </div>
        </div>
        <div className="text-right">
          <p className="text-xs uppercase tracking-wide text-muted">Recoverable</p>
          <p className="text-2xl font-semibold text-good-ink">{fmtEurCompact(score.renego_potential_eur)}</p>
          <p className="text-xs text-muted">over 12 months</p>
        </div>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        <div className="rounded-lg border border-line p-3">
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">The facts (to quote)</p>
          <ScoreReasons score={score} />
        </div>
        <div className="rounded-lg border border-line p-3">
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">What we ask</p>
          <ul className="list-disc space-y-1.5 pl-4 text-sm">
            {score.levers.length ? score.levers.map((l) => <li key={l}>{l}</li>) : <li className="text-muted">Nothing to ask: keep as reference supplier.</li>}
          </ul>
          {score.target_price_eur_kg && (
            <p className="mt-3 text-sm">
              Target price <span className="font-semibold text-good-ink">{fmtEur2(score.target_price_eur_kg)}/kg</span>{" "}
              <span className="text-muted">(today {fmtEur2(score.price_eur_kg)}/kg)</span>
            </p>
          )}
        </div>
      </div>
      {alts.length > 0 && (
        <div className="rounded-lg bg-bg p-3">
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Our fallback if they refuse</p>
          <div className="flex flex-wrap gap-2">
            {alts.map((a) => (
              <span key={a.supplier_id} className="inline-flex items-center gap-2 rounded-lg bg-surface px-2.5 py-1.5 text-sm ring-1 ring-line">
                <Grade grade={a.grade} size="sm" />
                {a.company_short} ({a.country}) · {fmtEur2(a.price_eur_kg)}/kg · {Math.round(a.fill_12m * 100)}% delivered
              </span>
            ))}
          </div>
        </div>
      )}
      <button
        type="button"
        onClick={() => {
          void navigator.clipboard?.writeText(text).then(() => setCopied(true));
          setTimeout(() => setCopied(false), 1800);
        }}
        className="inline-flex items-center gap-1.5 rounded-lg bg-navy-800 px-3 py-1.5 text-sm font-medium text-white hover:bg-navy-700"
      >
        {copied ? "Copied ✓" : "Copy the brief"}
      </button>
    </div>
  );
}

// ---------------------------------------------------------------- decisions
export function DecisionActions({ decision, compact }: { decision: Decision; compact?: boolean }) {
  const { verdicts, decide, reset } = useDecisions();
  const v = verdicts[decision.id];
  if (v)
    return (
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Chip tone={v === "approved" ? "good" : v === "rejected" ? "crit" : "neutral"}>
          {v === "approved" ? (decision.kind === "renegotiate" ? "Renegotiation opened" : "Approved") : v === "rejected" ? "Rejected" : "Deferred"}
        </Chip>
        <button type="button" onClick={() => reset(decision.id)} className="text-xs text-navy-600 underline underline-offset-2">
          Undo
        </button>
      </div>
    );
  const primary = decision.kind === "renegotiate" ? "Open renegotiation" : decision.kind === "batch" ? "Approve all" : decision.kind === "comply" ? "Send requests" : "Approve";
  return (
    <div className="flex flex-wrap gap-2">
      <button type="button" onClick={() => decide(decision.id, "approved")} className="rounded-lg bg-navy-800 px-3 py-1.5 text-sm font-medium text-white hover:bg-navy-700">
        {primary}
      </button>
      {!compact && (
        <>
          <button type="button" onClick={() => decide(decision.id, "deferred")} className="rounded-lg border border-line bg-surface px-3 py-1.5 text-sm font-medium hover:bg-bg">
            Defer
          </button>
          <button type="button" onClick={() => decide(decision.id, "rejected")} className="rounded-lg border border-crit-ink/30 bg-surface px-3 py-1.5 text-sm font-medium text-crit-ink hover:bg-crit-bg">
            Reject
          </button>
        </>
      )}
    </div>
  );
}

export function DecisionKind({ decision }: { decision: Decision }) {
  return <Chip tone={decision.kind === "renegotiate" ? "caramel" : decision.kind === "batch" ? "neutral" : "navy"}>{DECISION_KIND_LABEL[decision.kind]}</Chip>;
}

export function ProposalLines({ ids }: { ids: string[] }) {
  const map = useProposalMap();
  const rows = ids.map((id) => map.get(id)).filter((p): p is Proposal => !!p);
  if (!rows.length) return null;
  const total = rows.reduce((s, p) => s + p.expected_cost, 0);
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[520px] text-sm">
        <tbody>
          {rows.map((p) => (
            <tr key={p.proposal_id} className="border-t border-line first:border-t-0">
              <td className="py-1.5 pr-2">
                <span className="font-medium">{companyOf(p.supplier_id).company}</span> <span className="text-muted">· {p.material_name}, {placeOf(p.supplier_id)}</span>
              </td>
              <td className="py-1.5 pr-2 text-xs text-muted">{REASON_LABEL[p.reason_code]}</td>
              <td className="tabular py-1.5 pr-2 text-right">{Math.round(p.qty).toLocaleString("en-GB")} kg</td>
              <td className="py-1.5 pr-2 text-xs text-muted">
                order {fmtPeriod(p.order_period)} → {fmtPeriod(p.delivery_period)}
              </td>
              <td className="tabular py-1.5 text-right font-medium">{fmtEur(p.expected_cost)}</td>
            </tr>
          ))}
          <tr className="border-t border-line">
            <td colSpan={4} className="py-1.5 text-right text-xs text-muted">
              Total committed if approved
            </td>
            <td className="tabular py-1.5 text-right font-semibold">{fmtEur(total)}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}

/** Diagnosis → evidence → options → action, for one decision. */
export function DecisionDetail({
  decision,
  onSignal,
  onIndicator,
  onSupplier,
}: {
  decision: Decision;
  onSignal?: (id: string) => void;
  onIndicator?: (name: string) => void;
  onSupplier?: (id: string) => void;
}) {
  const signals = decision.signals.map((id) => SIGNALS.find((s) => s.id === id)).filter((s): s is MarketSignal => !!s);
  const indicators = decision.indicators.map((n) => INDICATORS_BY_NAME[n]).filter(Boolean);
  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <Sev level={decision.severity} />
            <DecisionKind decision={decision} />
            <Chip>due {fmtDate(decision.deadline)}</Chip>
            <Chip tone={decision.confidence === "high" ? "good" : "warn"}>{decision.confidence} confidence</Chip>
          </div>
          <h2 className="mt-1.5 text-xl font-semibold text-navy-900">{decision.title}</h2>
          <p className="mt-1 max-w-2xl text-sm text-ink">{decision.recommendation}</p>
          <p className="mt-1 text-xs text-muted">{decision.deadline_note}</p>
        </div>
        {decision.at_stake_eur > 0 && (
          <div className="text-right">
            <p className="text-xs uppercase tracking-wide text-muted">{decision.kind === "renegotiate" ? "Recoverable" : "Cost of inaction"}</p>
            <p className={cx("text-2xl font-semibold", decision.kind === "renegotiate" ? "text-good-ink" : "text-crit-ink")}>{fmtEurCompact(decision.at_stake_eur)}</p>
          </div>
        )}
      </header>

      <ol className="grid gap-2 md:grid-cols-3">
        <ChainStep n={1} title="What happened">
          {decision.what_happened}
        </ChainStep>
        <ChainStep n={2} title="Why it matters">
          {decision.why_it_matters}
        </ChainStep>
        <ChainStep n={3} title="How sure we are">
          {decision.what_we_know}
        </ChainStep>
      </ol>

      {(signals.length > 0 || indicators.length > 0) && (
        <div className="grid gap-3 lg:grid-cols-2">
          {signals.length > 0 && (
            <div>
              <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">Market signals behind it</p>
              <div className="space-y-1">
                {signals.map((s) => (
                  <SignalRow key={s.id} signal={s} onClick={onSignal ? () => onSignal(s.id) : undefined} />
                ))}
              </div>
            </div>
          )}
          {indicators.length > 0 && (
            <div>
              <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">Indicators in the forecast</p>
              <div className="space-y-2">
                {indicators.map((i) => (
                  <div key={i.name} className="rounded-lg border border-line px-3 py-2">
                    <IndicatorSummary indicator={i} onOpen={onIndicator ? () => onIndicator(i.name) : undefined} />
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {decision.material_id && decision.kind !== "batch" && (
        <div>
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">Options: {materialName(decision.material_id)} suppliers compared</p>
          <SupplierBench materialId={decision.material_id} highlight={decision.suppliers[0]} onSelect={onSupplier} />
        </div>
      )}

      {decision.proposals.length > 0 && (
        <div>
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">What gets ordered</p>
          <ProposalLines ids={decision.proposals} />
        </div>
      )}

      {decision.kind === "renegotiate" && SCORES_BY_ID[decision.suppliers[0]] && (
        <div className="rounded-xl border border-caramel-300 bg-caramel-50 p-4">
          <RenegoBrief score={SCORES_BY_ID[decision.suppliers[0]]} />
        </div>
      )}

      <DecisionActions decision={decision} />
    </div>
  );
}

// ---------------------------------------------------------------- proof of value
export function ProofStrip({ onOpen }: { onOpen?: () => void }) {
  const gain = (VALUE.demand_wape_naive - VALUE.demand_wape_agents) / VALUE.demand_wape_naive;
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <ProofTile
        label="Forecast error, demand"
        value={`${(VALUE.demand_wape_agents * 100).toFixed(1)}%`}
        detail={`vs ${(VALUE.demand_wape_naive * 100).toFixed(1)}% for last-year-same-month (−${Math.round(gain * 100)}%)`}
      />
      <ProofTile
        label="Indicators found by agents"
        value={`${VALUE.indicators_found_by_agents} kept`}
        detail={`supplier forecasts −${(VALUE.supply_wape_gain_pts * 100).toFixed(1)} pts of error`}
      />
      <ProofTile label="Stock-outs avoided (backtest)" value={fmtEurCompact(VALUE.stockouts_avoided_eur)} detail="Sep 2025 → Feb 2026 holdout, never seen in tuning" />
      <ProofTile label="Renegotiation potential" value={fmtEurCompact(VALUE.renego_potential_eur)} detail="SLA penalties + price gaps vs market" tone="good" onClick={onOpen} />
    </div>
  );
}

function ProofTile({ label, value, detail, tone, onClick }: { label: string; value: string; detail: string; tone?: "good"; onClick?: () => void }) {
  const body = (
    <>
      <p className="text-[0.7rem] font-medium uppercase tracking-wide text-muted">{label}</p>
      <p className={cx("mt-0.5 text-xl font-semibold", tone === "good" ? "text-good-ink" : "text-navy-900")}>{value}</p>
      <p className="text-xs text-muted">{detail}</p>
    </>
  );
  return onClick ? (
    <button type="button" onClick={onClick} className="rounded-xl border border-line bg-surface p-3 text-left shadow-sm hover:border-navy-100 hover:bg-navy-50/40">
      {body}
    </button>
  ) : (
    <div className="rounded-xl border border-line bg-surface p-3 shadow-sm">{body}</div>
  );
}

// ---------------------------------------------------------------- layout helpers
export function Panel({ title, subtitle, actions, children, className }: { title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx("min-w-0 rounded-xl border border-line bg-surface p-4 shadow-sm", className)}>
      {(title || actions) && (
        <header className="mb-3 flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            {title && <h2 className="text-sm font-semibold uppercase tracking-wide text-navy-800">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-muted">{subtitle}</p>}
          </div>
          {actions}
        </header>
      )}
      {children}
    </section>
  );
}

/** Slide-over panel for drill-downs (signal, indicator, supplier). */
export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 flex justify-end" role="dialog" aria-modal="true" aria-label={title}>
      <button type="button" aria-label="Close" onClick={onClose} className="absolute inset-0 bg-navy-900/30" />
      <div className="relative h-full w-full max-w-2xl overflow-y-auto bg-surface p-5 shadow-xl">
        <div className="mb-4 flex items-center justify-between">
          <p className="text-xs font-medium uppercase tracking-wide text-muted">{title}</p>
          <button type="button" onClick={onClose} className="rounded-md px-2 py-1 text-sm text-muted hover:bg-bg">
            Close ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

/** One drawer that can show a signal, an indicator or a supplier, with cross-links between them. */
export type DrillTarget = { type: "signal"; id: string } | { type: "indicator"; id: string } | { type: "supplier"; id: string } | null;

export function DrillDrawer({ target, onChange }: { target: DrillTarget; onChange: (t: DrillTarget) => void }) {
  if (!target) return null;
  const close = () => onChange(null);
  if (target.type === "signal") {
    const s = SIGNALS.find((x) => x.id === target.id);
    return (
      <Drawer open onClose={close} title="Market signal">
        {s && <SignalDetail signal={s} onIndicator={(id) => onChange({ type: "indicator", id })} />}
      </Drawer>
    );
  }
  if (target.type === "indicator") {
    const i = INDICATORS_BY_NAME[target.id];
    return (
      <Drawer open onClose={close} title="Indicator · proof of usefulness">
        {i && <IndicatorProof indicator={i} />}
      </Drawer>
    );
  }
  const sc = SCORES_BY_ID[target.id];
  return (
    <Drawer open onClose={close} title="Supplier file">
      {sc && (
        <div className="space-y-5">
          <RenegoBrief score={sc} />
          <div>
            <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">Benchmark: {sc.material} suppliers</p>
            <SupplierBench materialId={sc.material_id} highlight={sc.supplier_id} onSelect={(id) => onChange({ type: "supplier", id })} />
          </div>
        </div>
      )}
    </Drawer>
  );
}
