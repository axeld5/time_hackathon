"use client";

// Concept 1 — Decision Inbox: open on the decisions to take, ranked by money at stake.

import { useMemo, useState } from "react";
import { cx } from "@/components/ui";
import { DECISIONS, RENEGO_TARGETS, SIGNALS, VALUE, daysUntil, type Decision } from "@/lib/concepts/intel";
import { fmtEurCompact } from "@/lib/format";
import { ModelBenchmark, IndicatorLab, SignalExplorer, SupplierLeague, UnreliableSpotlight } from "./screens";
import { DecisionDetail, DecisionKind, DecisionProvider, DrillDrawer, Panel, ProofStrip, useDecisions, type DrillTarget } from "./shared";

type Screen = "decide" | "watch" | "suppliers" | "proof";

export function ConceptInbox() {
  return (
    <DecisionProvider>
      <Inbox />
    </DecisionProvider>
  );
}

function Inbox() {
  const [screen, setScreen] = useState<Screen>("decide");
  const [drill, setDrill] = useState<DrillTarget>(null);
  const { verdicts } = useDecisions();
  const open = DECISIONS.filter((d) => !verdicts[d.id]);
  const nav: { id: Screen; label: string; icon: string; badge?: string }[] = [
    { id: "decide", label: "Decide", icon: "◉", badge: String(open.length) },
    { id: "watch", label: "Market watch", icon: "◎", badge: String(VALUE.signals_7d) },
    { id: "suppliers", label: "Suppliers", icon: "◧", badge: String(RENEGO_TARGETS.length) },
    { id: "proof", label: "Proof", icon: "✓" },
  ];
  return (
    <div className="grid gap-5 lg:grid-cols-[200px_minmax(0,1fr)]">
      <aside className="lg:sticky lg:top-16 lg:self-start">
        <nav aria-label="Decision Inbox" className="flex gap-1 overflow-x-auto lg:flex-col">
          {nav.map((n) => (
            <button
              key={n.id}
              type="button"
              onClick={() => setScreen(n.id)}
              aria-current={screen === n.id ? "page" : undefined}
              className={cx(
                "flex items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors",
                screen === n.id ? "bg-navy-800 text-white" : "text-ink hover:bg-surface",
              )}
            >
              <span aria-hidden className="w-4 text-center">
                {n.icon}
              </span>
              <span className="flex-1">{n.label}</span>
              {n.badge && <span className={cx("rounded-full px-1.5 text-xs", screen === n.id ? "bg-white/20" : "bg-navy-50 text-navy-700")}>{n.badge}</span>}
            </button>
          ))}
        </nav>
        <div className="mt-4 hidden rounded-lg border border-line bg-surface p-3 text-xs text-muted lg:block">
          <p className="font-medium text-ink">How to read</p>
          <p className="mt-1">Each decision answers: what happened, why it matters, how sure we are, what are the options. Click any signal, indicator or supplier to see the evidence.</p>
        </div>
      </aside>

      <div className="min-w-0">
        {screen === "decide" && <DecideScreen onDrill={setDrill} />}
        {screen === "watch" && (
          <>
            <ScreenTitle title="Market watch" sub="Everything the agents caught this month. Signals that need an action appear in Decide." />
            <SignalExplorer onDrill={setDrill} />
          </>
        )}
        {screen === "suppliers" && (
          <>
            <ScreenTitle title="Suppliers" sub="Who is unreliable, why, and what a renegotiation would recover." />
            <div className="space-y-4">
              <UnreliableSpotlight onDrill={setDrill} />
              <SupplierLeague onDrill={setDrill} />
            </div>
          </>
        )}
        {screen === "proof" && (
          <>
            <ScreenTitle title="Proof" sub="Does the forecast beat a simple rule, and do the agents' indicators actually help?" />
            <div className="space-y-4">
              <ProofStrip />
              <Panel title="Forecast vs simple rules, per target">
                <ModelBenchmark />
              </Panel>
              <IndicatorLab />
            </div>
          </>
        )}
      </div>
      <DrillDrawer target={drill} onChange={setDrill} />
    </div>
  );
}

function ScreenTitle({ title, sub }: { title: string; sub: string }) {
  return (
    <div className="mb-4">
      <h1 className="text-2xl font-semibold tracking-tight text-navy-900">{title}</h1>
      <p className="text-sm text-muted">{sub}</p>
    </div>
  );
}

function DecideScreen({ onDrill }: { onDrill: (t: DrillTarget) => void }) {
  const { verdicts } = useDecisions();
  const [filter, setFilter] = useState<"open" | "done">("open");
  const ranked = useMemo(() => [...DECISIONS].sort((a, b) => sevRank(a) - sevRank(b) || b.at_stake_eur - a.at_stake_eur), []);
  const list = ranked.filter((d) => (filter === "open" ? !verdicts[d.id] : !!verdicts[d.id]));
  const [sel, setSel] = useState(ranked[0].id);
  const current = DECISIONS.find((d) => d.id === sel) ?? ranked[0];
  const open = ranked.filter((d) => !verdicts[d.id]);
  const atStake = open.filter((d) => d.kind !== "renegotiate").reduce((s, d) => s + d.at_stake_eur, 0);
  const recoverable = open.filter((d) => d.kind === "renegotiate").reduce((s, d) => s + d.at_stake_eur, 0);
  const dueWeek = open.filter((d) => daysUntil(d.deadline) <= 7).length;
  const newSignals = SIGNALS.filter((s) => s.detected_at >= "2026-11-27").length;

  return (
    <>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-sm text-muted">Monday 1 December 2026 · decision month Dec 2026</p>
          <h1 className="text-2xl font-semibold tracking-tight text-navy-900">
            {open.length} decisions, {fmtEurCompact(atStake)} at stake
          </h1>
        </div>
        <div className="flex flex-wrap gap-2 text-sm">
          <Kpi label="Due this week" value={String(dueWeek)} tone={dueWeek ? "crit" : undefined} />
          <Kpi label="Recoverable (renegotiation)" value={fmtEurCompact(recoverable)} tone="good" />
          <Kpi label="New signals since Friday" value={String(newSignals)} />
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-[360px_minmax(0,1fr)]">
        <div className="min-w-0">
          <div className="mb-2 flex gap-1">
            {(["open", "done"] as const).map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFilter(f)}
                className={cx("rounded-md px-2.5 py-1 text-xs font-medium", filter === f ? "bg-navy-800 text-white" : "bg-surface text-muted ring-1 ring-line")}
              >
                {f === "open" ? `To decide · ${open.length}` : `Decided · ${DECISIONS.length - open.length}`}
              </button>
            ))}
          </div>
          <ul className="space-y-2">
            {list.map((d) => (
              <li key={d.id}>
                <DecisionCard decision={d} active={d.id === current.id} onClick={() => setSel(d.id)} />
              </li>
            ))}
            {!list.length && <li className="rounded-xl border border-dashed border-line p-6 text-center text-sm text-muted">{filter === "open" ? "Inbox zero. Nothing left to decide today." : "Nothing decided yet."}</li>}
          </ul>
        </div>
        <Panel className="xl:sticky xl:top-16 xl:self-start">
          <DecisionDetail
            decision={current}
            onSignal={(id) => onDrill({ type: "signal", id })}
            onIndicator={(id) => onDrill({ type: "indicator", id })}
            onSupplier={(id) => onDrill({ type: "supplier", id })}
          />
        </Panel>
      </div>
    </>
  );
}

const sevRank = (d: Decision) => ({ high: 0, medium: 1, low: 2 })[d.severity];

function DecisionCard({ decision, active, onClick }: { decision: Decision; active: boolean; onClick: () => void }) {
  const { verdicts } = useDecisions();
  const days = daysUntil(decision.deadline);
  const v = verdicts[decision.id];
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cx(
        "relative w-full overflow-hidden rounded-xl border bg-surface py-3 pl-4 pr-3 text-left shadow-sm transition-colors",
        active ? "border-navy-600 ring-1 ring-navy-600" : "border-line hover:border-navy-100",
      )}
    >
      <span aria-hidden className={cx("absolute inset-y-0 left-0 w-1", decision.severity === "high" ? "bg-crit-ink" : decision.severity === "medium" ? "bg-[#c98a00]" : "bg-good-ink")} />
      <span className="flex items-start justify-between gap-2">
        <span className="min-w-0">
          <span className="flex flex-wrap items-center gap-1.5">
            <DecisionKind decision={decision} />
            {v ? <span className="text-xs font-medium text-good-ink">✓ {v}</span> : <span className={cx("text-xs", days <= 7 ? "font-medium text-crit-ink" : "text-muted")}>{days <= 0 ? "due today" : `due in ${days} days`}</span>}
          </span>
          <span className="mt-1 block font-medium leading-snug text-navy-900">{decision.title}</span>
        </span>
        {decision.at_stake_eur > 0 && (
          <span className={cx("shrink-0 text-right text-sm font-semibold", decision.kind === "renegotiate" ? "text-good-ink" : "text-crit-ink")}>{fmtEurCompact(decision.at_stake_eur)}</span>
        )}
      </span>
      <span className="mt-1 line-clamp-2 block text-xs text-muted">{decision.what_happened}</span>
    </button>
  );
}

function Kpi({ label, value, tone }: { label: string; value: string; tone?: "crit" | "good" }) {
  return (
    <div className="rounded-lg border border-line bg-surface px-3 py-1.5">
      <p className="text-[0.65rem] uppercase tracking-wide text-muted">{label}</p>
      <p className={cx("text-lg font-semibold", tone === "crit" ? "text-crit-ink" : tone === "good" ? "text-good-ink" : "text-navy-900")}>{value}</p>
    </div>
  );
}

