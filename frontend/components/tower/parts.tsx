"use client";

// Control Tower building blocks, BiscuitPilot design system: rules instead of cards, square corners,
// mono labels, big figures, and colour only for risk (Act / Watch; healthy stays neutral).

import {
  createContext,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { cx } from "@/components/ui";
import { companyOf, placeOf } from "@/lib/intel/companies";
import {
  DECISION_KIND_LABEL,
  INDICATORS_BY_NAME,
  INDICATOR_STATUS_LABEL,
  SCORES_BY_ID,
  SIGNALS,
  SIGNAL_KIND_LABEL,
  SIGNAL_STATUS_LABEL,
  scoresFor,
  type Decision,
  type Indicator,
  type MarketSignal,
  type SupplierScore,
} from "@/lib/intel/intel";
import {
  fmtDate,
  fmtDateTime,
  fmtEur,
  fmtEur2,
  fmtEurCompact,
  fmtPct,
  fmtPeriod,
} from "@/lib/format";
import { useProposals } from "@/lib/hooks";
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

/** Decisions taken in the mockup stay in memory only: it never writes to the API. */
export function DecisionProvider({ children }: { children: ReactNode }) {
  const [verdicts, setVerdicts] = useState<Record<string, Verdict>>({});
  const value = useMemo<DecisionState>(
    () => ({
      verdicts,
      decide: (id, v) => setVerdicts((s) => ({ ...s, [id]: v })),
      reset: (id) =>
        setVerdicts((s) => {
          const next = { ...s };
          delete next[id];
          return next;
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

function useProposalMap(): Map<string, Proposal> {
  const { data } = useProposals("all");
  return useMemo(
    () => new Map((data ?? []).map((p) => [p.proposal_id, p])),
    [data],
  );
}

// ---------------------------------------------------------------- atoms
export type Level = "act" | "watch" | "ok" | "na";
export const LEVEL_BG: Record<Level, string> = {
  act: "bg-act",
  watch: "bg-watch",
  ok: "bg-ok",
  na: "bg-transparent border border-line",
};
export const riskToLevel = (r: RiskLevel): Level =>
  r === "high" ? "act" : r === "medium" ? "watch" : "ok";

/** Filled square of the level's colour. No pills, no badges. */
export function Square({
  level,
  size = 8,
  className,
}: {
  level: Level;
  size?: 8 | 10;
  className?: string;
}) {
  return (
    <span
      aria-hidden
      className={cx(
        "inline-block shrink-0",
        size === 10 ? "h-2.5 w-2.5" : "h-2 w-2",
        LEVEL_BG[level],
        className,
      )}
    />
  );
}

/** Mono uppercase label (11px, +0.05em). */
export function Label({
  children,
  className,
  tone,
}: {
  children: ReactNode;
  className?: string;
  tone?: "act" | "ink";
}) {
  return (
    <span
      className={cx(
        "label",
        tone === "act" && "!text-act",
        tone === "ink" && "!text-ink",
        className,
      )}
    >
      {children}
    </span>
  );
}

/** Risk level: square + mono label. */
export function Sev({ level, label }: { level: RiskLevel; label?: string }) {
  const lv = riskToLevel(level);
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <Square level={lv} />
      <Label tone={lv === "act" ? "act" : "ink"}>
        {label ??
          (level === "high" ? "High" : level === "medium" ? "Medium" : "Low")}
      </Label>
    </span>
  );
}

/** Reliability grade A–E: square cell, mono letter. Healthy grades stay neutral. */
export function Grade({
  grade,
  size = "md",
}: {
  grade: SupplierScore["grade"];
  size?: "sm" | "md" | "lg";
}) {
  const tone =
    grade === "D" || grade === "E"
      ? "bg-act text-paper"
      : grade === "C"
        ? "bg-watch text-on-watch"
        : "bg-canvas text-ink";
  const sz =
    size === "lg"
      ? "h-11 w-11 text-[20px]"
      : size === "sm"
        ? "h-5 w-5 text-[11px]"
        : "h-7 w-7 text-[13px]";
  return (
    <span
      className={cx(
        "inline-flex shrink-0 items-center justify-center font-mono font-medium",
        sz,
        tone,
      )}
      title={`Reliability grade ${grade}`}
    >
      {grade}
    </span>
  );
}

export function Trend({ trend }: { trend: SupplierScore["trend"] }) {
  if (trend === "degrading")
    return (
      <span className="font-mono text-[11px] uppercase tracking-[0.05em] text-act">
        ↘ degrading
      </span>
    );
  if (trend === "improving")
    return (
      <span className="font-mono text-[11px] uppercase tracking-[0.05em] text-muted">
        ↗ improving
      </span>
    );
  return (
    <span className="font-mono text-[11px] uppercase tracking-[0.05em] text-muted-2">
      → stable
    </span>
  );
}

/** Signed premium vs market: Act when we pay more than 2% above. */
export function Premium({ pct }: { pct: number | null }) {
  if (pct == null) return <span className="text-muted-2">—</span>;
  return (
    <span
      className={cx("font-mono tabular", pct > 2 ? "text-act" : "text-ink")}
    >
      {fmtPct(pct, true)}
    </span>
  );
}

/** Big figure above a small muted label. */
export function Stat({
  value,
  label,
  level,
  size = 24,
}: {
  value: ReactNode;
  label: ReactNode;
  level?: Level;
  size?: 24 | 32;
}) {
  return (
    <div className="min-w-0">
      <p
        className={cx(
          "figure flex items-center gap-2 text-ink",
          size === 32 ? "text-[32px]" : "text-[24px]",
        )}
      >
        {level && level !== "ok" && level !== "na" && (
          <Square level={level} size={10} />
        )}
        {value}
      </p>
      <p className="mt-1 text-[12px] text-muted">{label}</p>
    </div>
  );
}

/** Section: 1px ink rule on top + mono label. The only container. */
export function Section({
  label,
  aside,
  children,
  className,
}: {
  label: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={cx("min-w-0 border-t border-ink pt-3", className)}>
      <header className="mb-2 flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="label">{label}</h2>
        {aside && <div className="text-[12px] text-muted">{aside}</div>}
      </header>
      {children}
    </section>
  );
}

// ---------------------------------------------------------------- tiny charts
export function Spark({
  values,
  width = 96,
  height = 24,
  min,
  max,
  refLine,
  level = "ok",
}: {
  values: number[];
  width?: number;
  height?: number;
  min?: number;
  max?: number;
  refLine?: number;
  level?: Level;
}) {
  const lo = min ?? Math.min(...values, refLine ?? Infinity);
  const hi = max ?? Math.max(...values, refLine ?? -Infinity);
  const span = hi - lo || 1;
  const x = (i: number) =>
    (i / Math.max(1, values.length - 1)) * (width - 2) + 1;
  const y = (v: number) => height - 2 - ((v - lo) / span) * (height - 4);
  const d = values
    .map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`)
    .join(" ");
  const stroke = level === "act" ? "var(--act)" : "var(--ink)";
  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      aria-hidden
      className="overflow-visible"
    >
      {refLine != null && (
        <line
          x1={0}
          x2={width}
          y1={y(refLine)}
          y2={y(refLine)}
          stroke="var(--muted-2)"
          strokeDasharray="2 3"
        />
      )}
      <path d={d} fill="none" stroke={stroke} strokeWidth={1.25} />
      <rect
        x={x(values.length - 1) - 2}
        y={y(values[values.length - 1]) - 2}
        width={4}
        height={4}
        fill={stroke}
      />
    </svg>
  );
}

/** Rate bar: 6px track, fill by level, 1px ink tick for the contractual target. */
export function RateBar({
  value,
  target,
  width = 96,
}: {
  value: number;
  target: number;
  width?: number;
}) {
  const level: Level =
    value < target * 0.9 ? "act" : value < target - 0.005 ? "watch" : "ok";
  return (
    <span
      className="relative inline-block h-1.5 bg-canvas align-middle"
      style={{ width }}
      title={`${Math.round(value * 100)}% delivered vs ${Math.round(target * 100)}% contract`}
    >
      <span
        className={cx("absolute inset-y-0 left-0", LEVEL_BG[level])}
        style={{ width: `${Math.min(1, value) * 100}%` }}
      />
      <span
        className="absolute -top-1 h-3.5 w-px bg-ink"
        style={{ left: `${target * 100}%` }}
      />
    </span>
  );
}

/** Indicator vs target, both normalised; the indicator is already shifted by its lag. */
function CoMoveChart({ indicator }: { indicator: Indicator }) {
  const W = 560;
  const H = 150;
  const s = indicator.series;
  const all = s.flatMap((p) => [p.indicator, p.target]);
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const x = (i: number) => 2 + (i / (s.length - 1)) * (W - 4);
  const y = (v: number) => H - 20 - ((v - lo) / (hi - lo || 1)) * (H - 30);
  const path = (k: "indicator" | "target") =>
    s
      .map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[k]).toFixed(1)}`)
      .join(" ");
  return (
    <figure>
      <div className="mb-3 flex flex-wrap gap-5 text-[11px] text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-[1.5px] w-4 bg-ink" />{" "}
          {indicator.predicts}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block w-4 border-t-[1.5px] border-dashed border-muted-2" />{" "}
          {indicator.label}
          {indicator.lag_months ? `, ${indicator.lag_months} mo earlier` : ""}
          {indicator.correlation < 0 ? " (inverted)" : ""}
        </span>
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="h-auto w-full"
        role="img"
        aria-label={`${indicator.label} against ${indicator.predicts}`}
      >
        {[0.25, 0.5, 0.75].map((f) => (
          <line
            key={f}
            x1={0}
            x2={W}
            y1={10 + f * (H - 30)}
            y2={10 + f * (H - 30)}
            stroke="var(--rule)"
          />
        ))}
        <line x1={0} x2={W} y1={H - 20} y2={H - 20} stroke="var(--ink)" />
        <path
          d={path("indicator")}
          fill="none"
          stroke="var(--muted-2)"
          strokeWidth={1.5}
          strokeDasharray="4 3"
        />
        <path
          d={path("target")}
          fill="none"
          stroke="var(--ink)"
          strokeWidth={1.5}
        />
        <text
          x={2}
          y={H - 4}
          fontSize={10}
          fill="var(--muted)"
          fontFamily="var(--font-geist-mono)"
        >
          {fmtPeriod(s[0].period).toUpperCase()}
        </text>
        <text
          x={W - 2}
          y={H - 4}
          fontSize={10}
          fill="var(--muted)"
          textAnchor="end"
          fontFamily="var(--font-geist-mono)"
        >
          {fmtPeriod(s[s.length - 1].period).toUpperCase()}
        </text>
      </svg>
    </figure>
  );
}

// ---------------------------------------------------------------- market signals
const KIND_TAG: Record<MarketSignal["kind"], string> = {
  harvest: "HRV",
  logistics: "LOG",
  price: "PRC",
  weather: "WTH",
  regulation: "REG",
  demand_event: "DEM",
};

function signalLevel(s: MarketSignal): Level {
  return s.effect === "opportunity" ? "ok" : riskToLevel(s.severity);
}

export function SignalRow({
  signal,
  onClick,
}: {
  signal: MarketSignal;
  onClick?: () => void;
}) {
  const lv = signalLevel(signal);
  return (
    <button
      type="button"
      onClick={onClick}
      className="grid w-full grid-cols-[36px_1fr_auto] items-baseline gap-3 border-b border-line py-2 text-left transition-colors hover:bg-paper-2"
    >
      <span className="font-mono text-[11px] text-muted">
        {KIND_TAG[signal.kind]}
      </span>
      <span className="min-w-0">
        <span className="flex items-center gap-2">
          <Square level={lv} />
          <Label tone={lv === "act" ? "act" : undefined}>
            {signal.effect === "opportunity" ? "Opportunity" : signal.severity}{" "}
            · {fmtDate(signal.detected_at)}
          </Label>
        </span>
        <span className="mt-0.5 block text-[13px] leading-snug text-ink">
          {signal.title}
        </span>
      </span>
      {signal.impact_eur > 0 && (
        <span className="text-right font-mono text-[12px] tabular text-ink">
          {signal.effect === "opportunity" ? "+" : "−"}
          {fmtEurCompact(signal.impact_eur)}
        </span>
      )}
    </button>
  );
}

function SignalDetail({
  signal,
  onIndicator,
}: {
  signal: MarketSignal;
  onIndicator?: (name: string) => void;
}) {
  const ind = signal.indicator ? INDICATORS_BY_NAME[signal.indicator] : null;
  const lv = signalLevel(signal);
  return (
    <div className="space-y-8">
      <div>
        <p className="flex items-center gap-2">
          <Square level={lv} />
          <Label tone={lv === "act" ? "act" : undefined}>
            {signal.effect === "opportunity" ? "Opportunity" : signal.severity}{" "}
            · {SIGNAL_KIND_LABEL[signal.kind]} ·{" "}
            {SIGNAL_STATUS_LABEL[signal.status]}
          </Label>
        </p>
        <h3 className="mt-3 text-[28px] font-medium leading-tight tracking-[-0.02em] text-ink">
          {signal.title}
        </h3>
        <p className="mt-2 font-mono text-[12px] text-muted">
          {signal.source} · found by {signal.found_by} ·{" "}
          {fmtDateTime(signal.detected_at)}
        </p>
        <p className="mt-4 text-[15px] leading-relaxed text-ink-2">
          {signal.summary}
        </p>
      </div>
      <div className="grid grid-cols-1 gap-8 border-t border-line pt-4 sm:grid-cols-3">
        <Stat
          value={signal.countries.map((c) => countryName(c)).join(", ")}
          label={`→ ${signal.materials.map((m) => (m === "demand" ? "Demand" : materialName(m))).join(", ")}`}
        />
        <Stat
          value={signal.lead_months === 0 ? "Now" : `+${signal.lead_months} mo`}
          label="until it hits our costs"
        />
        <Stat
          value={`${signal.effect === "opportunity" ? "+" : "−"}${fmtEurCompact(signal.impact_eur)}`}
          label={
            signal.effect === "opportunity" ? "to gain" : "cost of inaction"
          }
          level={lv}
        />
      </div>
      <p className="text-[13px] text-muted">{signal.impact_note}</p>
      {ind ? (
        <Section label="Turned into a model indicator">
          <IndicatorRow
            indicator={ind}
            onClick={onIndicator ? () => onIndicator(ind.name) : undefined}
          />
        </Section>
      ) : (
        <p className="border-t border-line pt-3 text-[13px] text-muted">
          Not a model variable: a dated event the H agent keeps watching.
        </p>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- indicators
function liftText(delta: number | null) {
  if (delta == null) return "not measured";
  const pts = Math.abs(delta * 100).toFixed(1);
  return delta < 0 ? `−${pts} pts error` : `+${pts} pts error`;
}

export function IndicatorRow({
  indicator,
  onClick,
}: {
  indicator: Indicator;
  onClick?: () => void;
}) {
  const pts = indicator.delta_wape == null ? 0 : -indicator.delta_wape * 100;
  return (
    <button
      type="button"
      onClick={onClick}
      className="grid w-full grid-cols-[1fr_72px_auto] items-center gap-3 border-b border-line py-2 text-left transition-colors hover:bg-paper-2"
    >
      <span className="min-w-0">
        <span className="block text-[13px] leading-snug text-ink">{indicator.label}</span>
        <span className="mt-0.5 block font-mono text-[11px] text-muted">
          {indicator.found_by} · leads {indicator.lag_months} mo · r{" "}
          {indicator.correlation.toFixed(2)}
        </span>
      </span>
      <span aria-hidden className="block h-1.5 bg-canvas">
        <span
          className="block h-1.5 bg-ink"
          style={{ width: `${Math.min(100, Math.max(0, pts) * 28)}%` }}
        />
      </span>
      <span
        className={cx(
          "w-24 text-right font-mono text-[11px] tabular",
          indicator.delta_wape != null && indicator.delta_wape > 0
            ? "text-act"
            : "text-ink",
        )}
      >
        {liftText(indicator.delta_wape)}
      </span>
    </button>
  );
}

function IndicatorProof({ indicator }: { indicator: Indicator }) {
  return (
    <div className="space-y-8">
      <div>
        <Label>
          {INDICATOR_STATUS_LABEL[indicator.status]} · found by{" "}
          {indicator.found_by}
        </Label>
        <h3 className="mt-3 text-[28px] font-medium leading-tight tracking-[-0.02em] text-ink">
          {indicator.label}
        </h3>
        <p className="mt-2 font-mono text-[12px] text-muted">
          {indicator.source}
        </p>
        <p className="mt-4 text-[15px] leading-relaxed text-ink-2">
          {indicator.why}
        </p>
      </div>
      <div className="grid grid-cols-2 gap-8 border-t border-line pt-4 sm:grid-cols-4">
        <Stat
          value={`${indicator.lag_months} mo`}
          label="leads the target by"
        />
        <Stat value={indicator.correlation.toFixed(2)} label="correlation" />
        <Stat
          value={
            indicator.delta_wape == null
              ? "—"
              : `${indicator.delta_wape < 0 ? "−" : "+"}${Math.abs(indicator.delta_wape * 100).toFixed(1)}`
          }
          label="pts of forecast error"
          level={
            indicator.delta_wape != null && indicator.delta_wape > 0
              ? "act"
              : undefined
          }
        />
        <Stat
          value={
            indicator.folds_improved == null
              ? "—"
              : `${indicator.folds_improved}/3`
          }
          label="validation folds improved"
        />
      </div>
      <Section label={`Predicts · ${indicator.predicts}`}>
        <CoMoveChart indicator={indicator} />
      </Section>
    </div>
  );
}

// ---------------------------------------------------------------- suppliers
/** Side-by-side comparison of the suppliers of one material (CSS grid table). */
export function SupplierBench({
  materialId,
  highlight,
  onSelect,
}: {
  materialId: string;
  highlight?: string;
  onSelect?: (id: string) => void;
}) {
  const rows = scoresFor(materialId);
  if (!rows.length)
    return (
      <p className="text-[13px] text-muted">
        No import flow for this material.
      </p>
    );
  const cols =
    "grid-cols-[minmax(150px,1.5fr)_minmax(110px,1fr)_62px_56px_56px_40px_72px]";
  return (
    <div className="-mx-1 overflow-x-auto px-1">
      <div className="min-w-[600px]">
        <div className={cx("grid gap-3 border-b border-line pb-1.5", cols)}>
          {[
            "Supplier",
            "Delivered vs contract",
            "Late",
            "€/kg",
            "vs market",
            "Share",
            "12 months",
          ].map((h, i) => (
            <span
              key={h}
              className={cx(
                "label !text-[10.5px]",
                i >= 3 && i <= 5 && "text-right",
              )}
            >
              {h}
            </span>
          ))}
        </div>
        {rows.map((r) => {
          const bad = r.grade === "D" || r.grade === "E";
          return (
            <div
              key={r.supplier_id}
              onClick={onSelect ? () => onSelect(r.supplier_id) : undefined}
              className={cx(
                "grid items-center gap-3 border-b border-line py-2 transition-colors",
                cols,
                r.supplier_id === highlight && "bg-paper-2",
                onSelect && "cursor-pointer hover:bg-paper-2",
              )}
            >
              <span className="flex min-w-0 items-center gap-2.5">
                <Grade grade={r.grade} size="sm" />
                <span className="min-w-0">
                  <span className="block truncate text-[13px] font-medium leading-tight text-ink">
                    {r.company}
                  </span>
                  <span className="block font-mono text-[11px] text-muted">
                    {r.city}, {countryName(r.country)}
                  </span>
                </span>
              </span>
              <span className="flex items-center gap-3">
                <RateBar
                  value={r.fill_12m}
                  target={r.fill_contract}
                  width={64}
                />
                <span className="font-mono text-[12px] tabular">
                  {Math.round(r.fill_12m * 100)}%
                </span>
              </span>
              <span className="whitespace-nowrap font-mono text-[12px] tabular">
                <span
                  className={r.delay_12m_days > 6 ? "text-act" : "text-ink"}
                >
                  {r.delay_12m_days.toFixed(1)}d
                </span>
                <span className="text-muted-2"> /{r.delay_nominal_days}</span>
              </span>
              <span className="text-right font-mono text-[12px] tabular">
                {fmtEur2(r.price_eur_kg)}
              </span>
              <span className="text-right text-[12px]">
                <Premium pct={r.price_vs_market_pct} />
              </span>
              <span className="text-right font-mono text-[12px] tabular">
                {r.share_pct}%
              </span>
              <Spark
                values={r.fill_history}
                min={0.4}
                max={1}
                refLine={r.fill_contract}
                width={72}
                height={22}
                level={bad ? "act" : "ok"}
              />
            </div>
          );
        })}
        <p className="mt-2 font-mono text-[10.5px] text-muted">
          Delivered = share of ordered volume received over 12 months; tick =
          contract (95%). Market = Eurostat import unit value. Late = days /
          nominal lead time.
        </p>
      </div>
    </div>
  );
}

function ScoreReasons({ score }: { score: SupplierScore }) {
  if (!score.reasons.length)
    return (
      <p className="text-[13px] text-muted">
        No issue detected: delivers to contract at market price.
      </p>
    );
  return (
    <ul>
      {score.reasons.map((r) => (
        <li
          key={r.label}
          className="grid grid-cols-[14px_1fr] gap-2 border-b border-line py-3 last:border-b-0"
        >
          <Square level={riskToLevel(r.severity)} className="mt-1.5" />
          <span className="text-[14px] leading-snug">
            <span className="font-medium text-ink">{r.label}.</span>{" "}
            <span className="text-ink-2">{r.evidence}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

/** Supplier file: the facts to quote, the asks, the fallback, and what it is worth. */
function SupplierFile({
  score,
  onSelect,
}: {
  score: SupplierScore;
  onSelect: (id: string) => void;
}) {
  const [copied, setCopied] = useState(false);
  const alts = score.alternatives.map((id) => SCORES_BY_ID[id]).filter(Boolean);
  const text = [
    `Renegotiation brief — ${score.company} (${score.origin})`,
    `Spend (12 months): ${fmtEur(score.spend_12m_eur)} · share ${score.share_pct}% of ${score.material}`,
    `Facts:`,
    ...score.reasons.map((r) => `- ${r.label}: ${r.evidence}`),
    `Asks:`,
    ...score.levers.map((l) => `- ${l}`),
    score.target_price_eur_kg
      ? `Target price: ${fmtEur2(score.target_price_eur_kg)}/kg (today ${fmtEur2(score.price_eur_kg)}/kg)`
      : "",
    alts.length
      ? `Fallback: ${alts.map((a) => `${a.company}, ${countryName(a.country)} (grade ${a.grade}, ${fmtEur2(a.price_eur_kg)}/kg)`).join("; ")}`
      : "",
    `Potential: ${fmtEur(score.renego_potential_eur)} over 12 months`,
  ]
    .filter(Boolean)
    .join("\n");
  return (
    <div className="space-y-10">
      <div className="flex items-start gap-4">
        <Grade grade={score.grade} size="lg" />
        <div className="min-w-0">
          <Label>Supplier · {score.material}</Label>
          <h3 className="mt-2 text-[28px] font-medium leading-tight tracking-[-0.02em] text-ink">
            {score.company}
          </h3>
          <p className="mt-1 font-mono text-[12px] text-muted">
            {score.city}, {countryName(score.country)} · fictional company,
            behaviour from the real Eurostat import flow
          </p>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-8 border-t border-line pt-4 sm:grid-cols-4">
        <Stat
          value={`${score.reliability}`}
          label="reliability /100"
          level={
            score.grade === "D" || score.grade === "E"
              ? "act"
              : score.grade === "C"
                ? "watch"
                : undefined
          }
        />
        <Stat
          value={`${Math.round(score.fill_12m * 100)}%`}
          label="delivered vs 95% contract"
        />
        <Stat
          value={fmtEurCompact(score.spend_12m_eur)}
          label={`spend, ${score.share_pct}% of ${score.material.toLowerCase()}`}
        />
        <Stat
          value={
            score.renego_potential_eur >= 1000
              ? fmtEurCompact(score.renego_potential_eur)
              : "—"
          }
          label="recoverable / 12 months"
        />
      </div>
      <div className="grid gap-10 md:grid-cols-2">
        <Section
          label="The facts to quote"
          aside={<Trend trend={score.trend} />}
        >
          <ScoreReasons score={score} />
        </Section>
        <Section label="What we ask">
          {score.levers.length ? (
            <ol className="space-y-0">
              {score.levers.map((l, i) => (
                <li
                  key={l}
                  className="grid grid-cols-[20px_1fr] gap-2 border-b border-line py-3 text-[14px] leading-snug text-ink last:border-b-0"
                >
                  <span className="font-mono text-[11px] text-muted">
                    {String(i + 1).padStart(2, "0")}
                  </span>
                  {l}
                </li>
              ))}
            </ol>
          ) : (
            <p className="text-[13px] text-muted">
              Nothing to ask: keep as reference supplier.
            </p>
          )}
          {score.target_price_eur_kg && (
            <p className="mt-4 flex items-baseline gap-3">
              <span className="figure text-[24px]">
                {fmtEur2(score.target_price_eur_kg)}
              </span>
              <span className="text-[12px] text-muted">
                target €/kg · today {fmtEur2(score.price_eur_kg)}
              </span>
            </p>
          )}
        </Section>
      </div>
      {alts.length > 0 && (
        <Section label="Fallback if they refuse">
          {alts.map((a) => (
            <button
              key={a.supplier_id}
              type="button"
              onClick={() => onSelect(a.supplier_id)}
              className="grid w-full grid-cols-[28px_1fr_auto] items-center gap-x-4 gap-y-1 border-b border-line py-3 text-left hover:bg-paper-2 sm:grid-cols-[28px_1fr_auto_auto]"
            >
              <Grade grade={a.grade} size="sm" />
              <span>
                <span className="block text-[14px] font-medium">
                  {a.company}
                </span>
                <span className="block font-mono text-[11px] text-muted">
                  {placeOf(a.supplier_id)}
                </span>
              </span>
              <span className="font-mono text-[12px] tabular">
                {fmtEur2(a.price_eur_kg)}/kg
              </span>
              <span className="col-start-2 font-mono text-[12px] tabular sm:col-start-auto">
                {Math.round(a.fill_12m * 100)}% delivered
              </span>
            </button>
          ))}
        </Section>
      )}
      {score.levers.length > 0 && (
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => {
              void navigator.clipboard
                ?.writeText(text)
                .then(() => setCopied(true));
              setTimeout(() => setCopied(false), 1800);
            }}
            className="h-11 bg-ink px-5 text-[14px] font-medium text-paper transition-colors hover:bg-act"
          >
            {copied ? "Copied" : "Copy the renegotiation brief"}
          </button>
        </div>
      )}
      <Section label={`Benchmark · ${score.material} suppliers`}>
        <SupplierBench
          materialId={score.material_id}
          highlight={score.supplier_id}
          onSelect={onSelect}
        />
      </Section>
    </div>
  );
}

// ---------------------------------------------------------------- decisions
const ACTION_LABEL: Record<Decision["kind"], string> = {
  buy: "Approve",
  renegotiate: "Open renegotiation",
  comply: "Send requests",
  batch: "Approve all",
};

export function DecisionActions({
  decision,
  compact,
}: {
  decision: Decision;
  compact?: boolean;
}) {
  const { verdicts, decide, reset } = useDecisions();
  const v = verdicts[decision.id];
  if (v)
    return (
      <span className="flex items-center gap-3">
        <span className="inline-flex items-center gap-1.5">
          <Square
            level={v === "rejected" ? "act" : v === "deferred" ? "watch" : "ok"}
          />
          <Label tone="ink">
            {v === "approved"
              ? decision.kind === "renegotiate"
                ? "Opened"
                : "Approved"
              : v}
          </Label>
        </span>
        <button
          type="button"
          onClick={() => reset(decision.id)}
          className="font-mono text-[12px] text-muted underline underline-offset-2 hover:text-ink"
        >
          Undo
        </button>
      </span>
    );
  // Buying is the final action that creates a PO: Act fill. Other first actions: ink.
  const primary =
    decision.kind === "buy" || decision.kind === "batch"
      ? "bg-act text-paper hover:bg-ink"
      : "bg-ink text-paper hover:bg-act";
  return (
    <span className="flex flex-wrap items-center gap-2">
      <button
        type="button"
        onClick={() => decide(decision.id, "approved")}
        className={cx(
          "h-9 whitespace-nowrap px-4 text-[13px] font-medium transition-colors",
          primary,
        )}
      >
        {ACTION_LABEL[decision.kind]}
      </button>
      {!compact && (
        <>
          <button
            type="button"
            onClick={() => decide(decision.id, "deferred")}
            className="h-9 border border-ink px-4 text-[13px] font-medium text-ink transition-colors hover:bg-paper-2"
          >
            Defer
          </button>
          <button
            type="button"
            onClick={() => decide(decision.id, "rejected")}
            className="h-9 px-2 font-mono text-[12px] text-muted underline underline-offset-2 hover:text-act"
          >
            Reject
          </button>
        </>
      )}
    </span>
  );
}

/** Mono meta line: "HIGH · PURCHASE · DUE 8 DEC 2026", in Act when high. */
export function DecisionMeta({ decision }: { decision: Decision }) {
  const lv = riskToLevel(decision.severity);
  return (
    <span className="flex items-center gap-2">
      <Square level={lv} />
      <Label tone={lv === "act" ? "act" : undefined}>
        {decision.severity} · {DECISION_KIND_LABEL[decision.kind]} · due{" "}
        {fmtDate(decision.deadline)}
      </Label>
    </span>
  );
}

function ProposalLines({ ids }: { ids: string[] }) {
  const map = useProposalMap();
  const rows = ids.map((id) => map.get(id)).filter((p): p is Proposal => !!p);
  if (!rows.length) return null;
  const total = rows.reduce((s, p) => s + p.expected_cost, 0);
  const cols = "grid-cols-[minmax(200px,1.5fr)_120px_110px_150px_110px]";
  return (
    <div className="-mx-1 overflow-x-auto px-1">
      <div className="min-w-[700px]">
        {rows.map((p) => (
          <div
            key={p.proposal_id}
            className={cx(
              "grid items-baseline gap-4 border-b border-line py-3",
              cols,
            )}
          >
            <span className="min-w-0">
              <span className="block text-[14px] font-medium text-ink">
                {companyOf(p.supplier_id).company}
              </span>
              <span className="block font-mono text-[11px] text-muted">
                {p.proposal_id} · {placeOf(p.supplier_id)}
              </span>
            </span>
            <span className="label">{REASON_LABEL[p.reason_code]}</span>
            <span className="text-right font-mono text-[12px] tabular">
              {Math.round(p.qty).toLocaleString("en-GB")} kg
            </span>
            <span className="font-mono text-[12px] text-muted">
              {fmtPeriod(p.order_period)} → {fmtPeriod(p.delivery_period)}
            </span>
            <span className="text-right font-mono text-[13px] tabular text-ink">
              {fmtEur(p.expected_cost)}
            </span>
          </div>
        ))}
        <div className={cx("grid gap-4 pt-3", cols)}>
          <span className="label col-span-4 text-right">
            Committed if approved
          </span>
          <span className="text-right font-mono text-[13px] font-medium tabular text-ink">
            {fmtEur(total)}
          </span>
        </div>
      </div>
    </div>
  );
}

/** Diagnosis → evidence → options → action, for one decision. */
export function DecisionDetail({
  decision,
  onDrill,
}: {
  decision: Decision;
  onDrill: (t: DrillTarget) => void;
}) {
  const signals = decision.signals
    .map((id) => SIGNALS.find((s) => s.id === id))
    .filter((s): s is MarketSignal => !!s);
  const indicators = decision.indicators
    .map((n) => INDICATORS_BY_NAME[n])
    .filter(Boolean);
  return (
    <div className="space-y-6">
      <div className="grid gap-8 sm:grid-cols-3">
        {(
          [
            ["What happened", decision.what_happened],
            ["Why it matters", decision.why_it_matters],
            ["How sure we are", decision.what_we_know],
          ] as const
        ).map(([t, body], i) => (
          <div key={t} className="border-t border-line pt-3">
            <Label>
              {String(i + 1).padStart(2, "0")} · {t}
            </Label>
            <p className="mt-2 text-[14px] leading-relaxed text-ink">{body}</p>
          </div>
        ))}
      </div>
      {(signals.length > 0 || indicators.length > 0) && (
        <div className="grid gap-6 lg:grid-cols-2">
          {signals.length > 0 && (
            <Section label={`Market signals · ${signals.length}`}>
              <div className="-mt-3">
                {signals.map((s) => (
                  <SignalRow
                    key={s.id}
                    signal={s}
                    onClick={() => onDrill({ type: "signal", id: s.id })}
                  />
                ))}
              </div>
            </Section>
          )}
          {indicators.length > 0 && (
            <Section
              label={`Indicators in the forecast · ${indicators.length}`}
            >
              <div className="-mt-3">
                {indicators.map((i) => (
                  <IndicatorRow
                    key={i.name}
                    indicator={i}
                    onClick={() => onDrill({ type: "indicator", id: i.name })}
                  />
                ))}
              </div>
            </Section>
          )}
        </div>
      )}
      {decision.material_id && decision.kind !== "batch" && (
        <Section
          label={`Options · ${materialName(decision.material_id)} suppliers`}
        >
          <SupplierBench
            materialId={decision.material_id}
            highlight={decision.suppliers[0]}
            onSelect={(id) => onDrill({ type: "supplier", id })}
          />
        </Section>
      )}
      {decision.proposals.length > 0 && (
        <Section label="What gets ordered">
          <ProposalLines ids={decision.proposals} />
        </Section>
      )}
      {decision.kind === "renegotiate" && decision.suppliers[0] && (
        <button
          type="button"
          onClick={() =>
            onDrill({ type: "supplier", id: decision.suppliers[0] })
          }
          className="font-mono text-[12px] text-muted underline underline-offset-2 hover:text-ink"
        >
          Open the renegotiation brief for{" "}
          {companyOf(decision.suppliers[0]).company} →
        </button>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- drill-down drawer
export type DrillTarget =
  | { type: "signal"; id: string }
  | { type: "indicator"; id: string }
  | { type: "supplier"; id: string }
  | null;

export function DrillDrawer({
  target,
  onChange,
}: {
  target: DrillTarget;
  onChange: (t: DrillTarget) => void;
}) {
  if (!target) return null;
  const title =
    target.type === "signal"
      ? "Market signal"
      : target.type === "indicator"
        ? "Indicator · proof of usefulness"
        : "Supplier file";
  const sig =
    target.type === "signal" ? SIGNALS.find((x) => x.id === target.id) : null;
  const ind =
    target.type === "indicator" ? INDICATORS_BY_NAME[target.id] : null;
  const sc = target.type === "supplier" ? SCORES_BY_ID[target.id] : null;
  return (
    <div
      className="fixed inset-0 z-40 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <button
        type="button"
        aria-label="Close"
        onClick={() => onChange(null)}
        className="absolute inset-0 bg-scrim/20"
      />
      <div className="relative h-full w-full max-w-[760px] overflow-y-auto border-l border-ink bg-paper px-5 py-8 sm:px-10">
        {/* Sticky so the drawer can be closed from anywhere in a long file; the negative top offsets the panel padding. */}
        <div className="sticky -top-8 z-10 -mt-8 mb-8 flex items-center justify-between gap-4 border-b border-line bg-paper pb-3 pt-8">
          <span className="flex items-baseline gap-3">
            <Label>{title}</Label>
            <span className="font-mono text-[10.5px] text-muted-2" title="Concept data from lib/intel, not computed by the backend yet">
              ◇ illustrative
            </span>
          </span>
          <button
            type="button"
            onClick={() => onChange(null)}
            className="-my-3 -mr-2 shrink-0 whitespace-nowrap px-2 py-3 font-mono text-[12px] text-muted underline underline-offset-2 hover:text-ink"
          >
            Close ✕
          </button>
        </div>
        {sig && (
          <SignalDetail
            signal={sig}
            onIndicator={(id) => onChange({ type: "indicator", id })}
          />
        )}
        {ind && <IndicatorProof indicator={ind} />}
        {sc && (
          <SupplierFile
            score={sc}
            onSelect={(id) => onChange({ type: "supplier", id })}
          />
        )}
      </div>
    </div>
  );
}
