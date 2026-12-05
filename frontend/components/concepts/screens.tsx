"use client";

// Full screens reused by several concepts (with different navigation around them).

import { useMemo, useState } from "react";
import { cx } from "@/components/ui";
import {
  INDICATORS,
  INDICATOR_STATUS_LABEL,
  SCORES,
  SIGNALS,
  SIGNAL_KIND_LABEL,
  type Indicator,
  type IndicatorStatus,
  type SignalKind,
} from "@/lib/concepts/intel";
import { fmtEur2, fmtEurCompact } from "@/lib/format";
import { useBacktest } from "@/lib/hooks";
import { METHOD_LABEL, TARGET_LABEL } from "@/lib/reference";
import type { BacktestMethod, Target } from "@/lib/types";
import { Chip, Grade, IndicatorProof, LiftBadge, Panel, Premium, ScoreReasons, SignalDetail, SignalRow, Spark, Trend, VsBar, type DrillTarget } from "./shared";

// ---------------------------------------------------------------- signals
export function SignalExplorer({ onDrill, initial }: { onDrill: (t: DrillTarget) => void; initial?: string }) {
  const [kind, setKind] = useState<SignalKind | "all">("all");
  const [effect, setEffect] = useState<"all" | "threat" | "opportunity">("all");
  const rows = useMemo(
    () => SIGNALS.filter((s) => (kind === "all" || s.kind === kind) && (effect === "all" || s.effect === effect)).sort((a, b) => b.detected_at.localeCompare(a.detected_at)),
    [kind, effect],
  );
  const [sel, setSel] = useState<string>(initial ?? SIGNALS[0].id);
  const current = SIGNALS.find((s) => s.id === sel) ?? rows[0];
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <Panel
        title={`Signals caught by the agents · ${rows.length}`}
        subtitle="H agent browses trade press, official journals, weather and exchanges every night; each signal is dated and linked to our materials."
      >
        <div className="mb-2 flex flex-wrap gap-1">
          {(["all", "threat", "opportunity"] as const).map((e) => (
            <FilterBtn key={e} active={effect === e} onClick={() => setEffect(e)}>
              {e === "all" ? "All" : e === "threat" ? "Threats" : "Opportunities"}
            </FilterBtn>
          ))}
          <span className="mx-1 w-px bg-line" />
          <FilterBtn active={kind === "all"} onClick={() => setKind("all")}>
            Any type
          </FilterBtn>
          {(Object.keys(SIGNAL_KIND_LABEL) as SignalKind[]).map((k) => (
            <FilterBtn key={k} active={kind === k} onClick={() => setKind(k)}>
              {SIGNAL_KIND_LABEL[k]}
            </FilterBtn>
          ))}
        </div>
        <div className="space-y-1">
          {rows.map((s) => (
            <SignalRow key={s.id} signal={s} active={s.id === current?.id} onClick={() => setSel(s.id)} />
          ))}
          {!rows.length && <p className="py-6 text-center text-sm text-muted">No signal for this filter.</p>}
        </div>
      </Panel>
      <Panel>{current && <SignalDetail signal={current} onIndicator={(id) => onDrill({ type: "indicator", id })} />}</Panel>
    </div>
  );
}

export function FilterBtn({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cx("rounded-md px-2 py-1 text-xs font-medium transition-colors", active ? "bg-navy-800 text-white" : "bg-bg text-muted hover:text-ink")}
    >
      {children}
    </button>
  );
}

// ---------------------------------------------------------------- suppliers
type LeagueSort = "reliability" | "potential" | "premium" | "spend";

export function SupplierLeague({ onDrill, defaultSort = "reliability", onlyIssues = false }: { onDrill: (t: DrillTarget) => void; defaultSort?: LeagueSort; onlyIssues?: boolean }) {
  const [sort, setSort] = useState<LeagueSort>(defaultSort);
  const [issues, setIssues] = useState(onlyIssues);
  const rows = useMemo(() => {
    const list = SCORES.filter((s) => !issues || s.reasons.length > 0);
    const key: Record<LeagueSort, (s: (typeof SCORES)[number]) => number> = {
      reliability: (s) => s.reliability,
      potential: (s) => -s.renego_potential_eur,
      premium: (s) => -s.price_vs_market_pct,
      spend: (s) => -s.spend_12m_eur,
    };
    return [...list].sort((a, b) => key[sort](a) - key[sort](b));
  }, [sort, issues]);
  return (
    <Panel
      title={`Supplier league · ${rows.length} import flows`}
      subtitle="Graded on the last 12 months: fill rate vs contract (50%), on-time deliveries (30%), months below forecast range (20%). Click a row for the renegotiation brief."
      actions={
        <div className="flex flex-wrap items-center gap-1">
          <FilterBtn active={issues} onClick={() => setIssues((v) => !v)}>
            Issues only
          </FilterBtn>
          <span className="mx-1 w-px self-stretch bg-line" />
          {(
            [
              ["reliability", "Least reliable"],
              ["potential", "€ recoverable"],
              ["premium", "Paid above market"],
              ["spend", "Spend"],
            ] as [LeagueSort, string][]
          ).map(([k, l]) => (
            <FilterBtn key={k} active={sort === k} onClick={() => setSort(k)}>
              {l}
            </FilterBtn>
          ))}
        </div>
      }
    >
      <div className="-mx-1 overflow-x-auto">
        <table className="w-full min-w-[980px] text-sm">
          <thead>
            <tr className="text-left text-[0.7rem] uppercase tracking-wide text-muted">
              <th className="px-1 py-1.5 font-medium">Supplier</th>
              <th className="px-1 py-1.5 font-medium">Score</th>
              <th className="px-1 py-1.5 font-medium">Delivered vs contract</th>
              <th className="px-1 py-1.5 font-medium">Late</th>
              <th className="px-1 py-1.5 text-right font-medium">€/kg</th>
              <th className="px-1 py-1.5 text-right font-medium">vs market</th>
              <th className="px-1 py-1.5 text-right font-medium">vs best origin</th>
              <th className="px-1 py-1.5 text-right font-medium">Spend 12 mo</th>
              <th className="px-1 py-1.5 font-medium">Why</th>
              <th className="px-1 py-1.5 text-right font-medium">Recoverable</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((s) => (
              <tr key={s.supplier_id} onClick={() => onDrill({ type: "supplier", id: s.supplier_id })} className="cursor-pointer border-t border-line align-top hover:bg-bg">
                <td className="px-1 py-2">
                  <span className="flex items-center gap-2">
                    <Grade grade={s.grade} size="sm" />
                    <span>
                      <span className="font-medium">{s.company}</span>
                      <span className="block text-xs text-muted">{s.origin}</span>
                    </span>
                  </span>
                </td>
                <td className="px-1 py-2">
                  <span className="tabular font-medium">{s.reliability}</span>
                  <span className="block">
                    <Trend trend={s.trend} />
                  </span>
                </td>
                <td className="px-1 py-2">
                  <span className="flex items-center gap-2">
                    <VsBar value={s.fill_12m} target={s.fill_contract} width={80} />
                    <span className="tabular text-xs">{Math.round(s.fill_12m * 100)}%</span>
                    <Spark values={s.fill_history} min={0.4} max={1} width={56} height={18} refLine={0.95} stroke={s.grade === "D" || s.grade === "E" ? "#ac2224" : "var(--series-1)"} />
                  </span>
                </td>
                <td className="tabular px-1 py-2 text-xs">
                  <span className={s.delay_12m_days > 6 ? "font-medium text-crit-ink" : ""}>{s.delay_12m_days.toFixed(1)} d</span>
                </td>
                <td className="tabular px-1 py-2 text-right">{fmtEur2(s.price_eur_kg)}</td>
                <td className="px-1 py-2 text-right">
                  <Premium pct={s.price_vs_market_pct} />
                </td>
                <td className="px-1 py-2 text-right">
                  <Premium pct={s.price_vs_best_pct} />
                </td>
                <td className="tabular px-1 py-2 text-right">{fmtEurCompact(s.spend_12m_eur)}</td>
                <td className="max-w-[240px] px-1 py-2">
                  <span className="flex flex-wrap gap-1">
                    {s.reasons.length ? s.reasons.map((r) => <Chip key={r.label} tone={r.severity === "high" ? "crit" : r.severity === "medium" ? "warn" : "neutral"}>{r.label}</Chip>) : <span className="text-xs text-muted">—</span>}
                  </span>
                </td>
                <td className="tabular px-1 py-2 text-right font-medium text-good-ink">{s.renego_potential_eur >= 1000 ? fmtEurCompact(s.renego_potential_eur) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

/** The "why unreliable" view: only suppliers with issues, facts first. */
export function UnreliableSpotlight({ onDrill, limit = 3 }: { onDrill: (t: DrillTarget) => void; limit?: number }) {
  const rows = [...SCORES].filter((s) => s.reasons.some((r) => r.severity !== "low")).sort((a, b) => a.reliability - b.reliability).slice(0, limit);
  return (
    <div className="grid gap-3 md:grid-cols-3">
      {rows.map((s) => (
        <button key={s.supplier_id} type="button" onClick={() => onDrill({ type: "supplier", id: s.supplier_id })} className="flex flex-col rounded-xl border border-line bg-surface p-4 text-left shadow-sm hover:border-navy-100">
          <span className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-2">
              <Grade grade={s.grade} />
              <span>
                <span className="block font-semibold text-navy-900">{s.company}</span>
                <span className="block text-xs text-muted">{s.origin} · {s.reliability}/100</span>
              </span>
            </span>
            {s.renego_potential_eur > 0 && <span className="text-right text-sm font-semibold text-good-ink">{fmtEurCompact(s.renego_potential_eur)}</span>}
          </span>
          <span className="mt-3 block">
            <ScoreReasons score={s} />
          </span>
          <span className="mt-3 block text-xs font-medium text-navy-600">Open the renegotiation brief →</span>
        </button>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- indicators
const STATUS_ORDER: IndicatorStatus[] = ["kept", "testing", "to_evaluate", "dropped"];

export function IndicatorLab({ initial }: { initial?: string }) {
  const [target, setTarget] = useState<Target | "all">("all");
  const rows = INDICATORS.filter((i) => target === "all" || i.target === target);
  const [sel, setSel] = useState<string>(initial ?? INDICATORS[0].name);
  const current = INDICATORS.find((i) => i.name === sel) ?? rows[0];
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <Panel
        title="Indicators the agents found"
        subtitle="Each candidate is tested on 3 validation folds before it enters the model. Dropped ones are shown too: the agents do not keep what does not help."
      >
        <div className="mb-3 flex flex-wrap gap-1">
          <FilterBtn active={target === "all"} onClick={() => setTarget("all")}>
            All targets
          </FilterBtn>
          {(Object.keys(TARGET_LABEL) as Target[]).map((t) => (
            <FilterBtn key={t} active={target === t} onClick={() => setTarget(t)}>
              {TARGET_LABEL[t]}
            </FilterBtn>
          ))}
        </div>
        <div className="space-y-4">
          {STATUS_ORDER.map((st) => {
            const group = rows.filter((i) => i.status === st);
            if (!group.length) return null;
            return (
              <div key={st}>
                <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">
                  {INDICATOR_STATUS_LABEL[st]} · {group.length}
                </p>
                <div className="space-y-1">
                  {group.map((i) => (
                    <IndicatorRow key={i.name} indicator={i} active={i.name === current?.name} onClick={() => setSel(i.name)} />
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </Panel>
      <Panel>{current && <IndicatorProof indicator={current} />}</Panel>
    </div>
  );
}

export function IndicatorRow({ indicator, active, onClick }: { indicator: Indicator; active?: boolean; onClick?: () => void }) {
  const pts = indicator.delta_wape == null ? 0 : -indicator.delta_wape * 100;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cx("flex w-full items-center gap-3 rounded-lg border px-3 py-2 text-left", active ? "border-navy-600 bg-navy-50" : "border-transparent hover:border-line hover:bg-bg")}
    >
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-medium text-ink">{indicator.label}</span>
        <span className="block text-xs text-muted">
          {indicator.predicts} · {indicator.found_by}
        </span>
      </span>
      <span className="hidden w-24 sm:block" aria-hidden>
        <span className="block h-1.5 rounded-full bg-bg">
          <span className={cx("block h-1.5 rounded-full", pts > 0 ? "bg-good-ink" : "bg-crit-ink")} style={{ width: `${Math.min(100, Math.abs(pts) * 28)}%` }} />
        </span>
      </span>
      <LiftBadge delta={indicator.delta_wape} />
    </button>
  );
}

// ---------------------------------------------------------------- model benchmark (from GET /api/backtest)
const METHOD_ORDER: BacktestMethod[] = ["seasonal_naive", "timestral_history_only", "timestral_vibe", "timestral_enriched"];
const METHOD_COLOR: Record<BacktestMethod, string> = {
  seasonal_naive: "#9aa3b2",
  timestral_history_only: "var(--series-2)",
  timestral_vibe: "var(--series-3)",
  timestral_enriched: "var(--series-1)",
};

export function ModelBenchmark({ compact }: { compact?: boolean }) {
  const { data } = useBacktest();
  if (!data) return <p className="text-sm text-muted">Loading the backtest…</p>;
  return (
    <div className={cx("grid gap-4", compact ? "sm:grid-cols-2" : "md:grid-cols-2 xl:grid-cols-4")}>
      {data.targets.map((t) => {
        const max = Math.max(...t.methods.map((m) => m.wape));
        const naive = t.methods.find((m) => m.method === "seasonal_naive")?.wape ?? max;
        const best = t.methods.find((m) => m.method === "timestral_enriched")?.wape ?? naive;
        return (
          <div key={t.target} className="rounded-lg border border-line p-3">
            <p className="flex items-baseline justify-between gap-2 text-sm font-semibold text-navy-900">
              {TARGET_LABEL[t.target as Target] ?? t.target}
              <span className="text-xs font-medium text-good-ink">−{Math.round((1 - best / naive) * 100)}% error</span>
            </p>
            <div className="mt-2 space-y-1.5">
              {METHOD_ORDER.map((mk) => {
                const m = t.methods.find((x) => x.method === mk);
                if (!m) return null;
                return (
                  <div key={mk} className="text-xs">
                    <div className="flex justify-between gap-2">
                      <span className="truncate text-muted">{METHOD_LABEL[mk]}</span>
                      <span className="tabular font-medium">{(m.wape * 100).toFixed(1)}%</span>
                    </div>
                    <div className="mt-0.5 h-1.5 rounded-full bg-bg">
                      <div className="h-1.5 rounded-full" style={{ width: `${(m.wape / max) * 100}%`, background: METHOD_COLOR[mk] }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}
      <p className={cx("text-[0.7rem] text-muted", compact ? "sm:col-span-2" : "md:col-span-2 xl:col-span-4")}>
        WAPE on the frozen 6-month holdout (Sep 2025 → Feb 2026), never seen while the agents chose variables. Lower is better.
      </p>
    </div>
  );
}
