"use client";

// Concept 5 — Morning Brief: a short written briefing; every line unfolds in place for the detail.

import { useState, type ReactNode } from "react";
import { cx } from "@/components/ui";
import { DECISIONS, INDICATORS, RENEGO_TARGETS, SCORES, SIGNALS, VALUE, daysUntil } from "@/lib/concepts/intel";
import { fmtEurCompact } from "@/lib/format";
import { FilterBtn, IndicatorLab, ModelBenchmark, SignalExplorer, SupplierLeague } from "./screens";
import {
  DecisionActions,
  DecisionDetail,
  DecisionProvider,
  DrillDrawer,
  Grade,
  IndicatorProof,
  Panel,
  ProofStrip,
  RenegoBrief,
  ScoreReasons,
  SignalDetail,
  useDecisions,
  type DrillTarget,
} from "./shared";

type Screen = "today" | "past" | "deep";

export function ConceptBrief() {
  return (
    <DecisionProvider>
      <Brief />
    </DecisionProvider>
  );
}

function Brief() {
  const [screen, setScreen] = useState<Screen>("today");
  const [drill, setDrill] = useState<DrillTarget>(null);
  return (
    <div>
      <nav aria-label="Morning Brief" className="mx-auto mb-6 flex max-w-3xl items-center justify-between gap-3 border-b border-line pb-2">
        <div className="flex gap-4 text-sm">
          {(
            [
              ["today", "Today's brief"],
              ["past", "Past briefs"],
              ["deep", "Deep dives"],
            ] as [Screen, string][]
          ).map(([id, l]) => (
            <button key={id} type="button" onClick={() => setScreen(id)} aria-current={screen === id ? "page" : undefined} className={cx("pb-1 font-medium", screen === id ? "border-b-2 border-caramel-700 text-navy-900" : "text-muted hover:text-ink")}>
              {l}
            </button>
          ))}
        </div>
        <button type="button" onClick={() => window.print()} className="text-xs font-medium text-navy-600 underline underline-offset-2">
          Print / PDF
        </button>
      </nav>
      {screen === "today" && <Today onDrill={setDrill} />}
      {screen === "past" && <Past />}
      {screen === "deep" && <Deep onDrill={setDrill} />}
      <DrillDrawer target={drill} onChange={setDrill} />
    </div>
  );
}

function Today({ onDrill }: { onDrill: (t: DrillTarget) => void }) {
  const { verdicts } = useDecisions();
  const open = DECISIONS.filter((d) => !verdicts[d.id]);
  const top = [...SIGNALS].filter((s) => s.status !== "dismissed").sort((a, b) => b.impact_eur - a.impact_eur).slice(0, 4);
  const watch = [...SCORES].filter((s) => s.reasons.some((r) => r.severity !== "low")).sort((a, b) => a.reliability - b.reliability).slice(0, 3);
  const atStake = open.filter((d) => d.kind !== "renegotiate").reduce((a, d) => a + d.at_stake_eur, 0);
  const keptByAgents = INDICATORS.filter((i) => i.status === "kept" && i.found_by !== "Analyst");

  return (
    <article className="mx-auto max-w-3xl">
      <header className="mb-6">
        <p className="text-xs font-medium uppercase tracking-[0.15em] text-caramel-700">Purchasing brief · Tuesday 1 December 2026</p>
        <p className="text-xs text-muted">Prepared by the BiscuitPilot agents at 06:00 from 38 sources, the overnight forecasts and the last 12 months of deliveries.</p>
        <h1 className="mt-4 font-serif text-3xl font-semibold leading-tight text-navy-900 sm:text-4xl">
          Hazelnuts are the one thing that matters this week: move January cover to Italy before 8 December.
        </h1>
        <div className="mt-5 grid gap-3 border-y border-line py-4 sm:grid-cols-3">
          <Fact n={fmtEurCompact(atStake)} t={`at stake across ${open.filter((d) => d.kind !== "renegotiate").length} decisions, ${open.filter((d) => daysUntil(d.deadline) <= 7).length} due this week`} tone="crit" />
          <Fact n={fmtEurCompact(VALUE.renego_potential_eur)} t={`recoverable from ${RENEGO_TARGETS.length} suppliers paid above market or short on delivery`} tone="good" />
          <Fact n={`−${Math.round((1 - VALUE.demand_wape_agents / VALUE.demand_wape_naive) * 100)}%`} t="forecast error vs last-year-same-month, on a holdout the agents never saw" />
        </div>
      </header>

      <Section n={1} title={`Decide (${open.length})`} lead="Ranked by cost of inaction. Unfold a line for the diagnosis and the evidence.">
        {DECISIONS.map((d) => (
          <Line
            key={d.id}
            lead={
              <span className={cx("tabular font-semibold", d.kind === "renegotiate" ? "text-good-ink" : d.at_stake_eur ? "text-crit-ink" : "text-muted")}>
                {d.at_stake_eur ? fmtEurCompact(d.at_stake_eur) : "routine"}
              </span>
            }
            title={d.title}
            meta={verdicts[d.id] ? `✓ ${verdicts[d.id]}` : `due in ${daysUntil(d.deadline)} days`}
            done={!!verdicts[d.id]}
            right={<DecisionActions decision={d} compact />}
          >
            <DecisionDetail decision={d} onSignal={(x) => onDrill({ type: "signal", id: x })} onIndicator={(x) => onDrill({ type: "indicator", id: x })} onSupplier={(x) => onDrill({ type: "supplier", id: x })} />
          </Line>
        ))}
      </Section>

      <Section n={2} title="What moved in the market" lead={`${VALUE.signals_7d} new signals this week; the four that weigh most on our costs.`}>
        {top.map((s) => (
          <Line
            key={s.id}
            lead={<span className={cx("tabular font-semibold", s.effect === "opportunity" ? "text-good-ink" : "text-crit-ink")}>{fmtEurCompact(s.impact_eur)}</span>}
            title={s.title}
            meta={`${s.found_by} · ${s.source}`}
          >
            <SignalDetail signal={s} onIndicator={(id) => onDrill({ type: "indicator", id })} />
          </Line>
        ))}
      </Section>

      <Section n={3} title="Suppliers to watch" lead="Who is letting us down and the facts to quote in the next call.">
        {watch.map((s) => (
          <Line key={s.supplier_id} lead={<Grade grade={s.grade} size="sm" />} title={`${s.company} — ${s.origin}`} meta={s.reasons.map((r) => r.label).join(" · ")}>
            <div className="space-y-3">
              <ScoreReasons score={s} />
              <div className="rounded-lg border border-caramel-300 bg-caramel-50 p-3">
                <RenegoBrief score={s} />
              </div>
            </div>
          </Line>
        ))}
      </Section>

      <Section n={4} title="Is the AI earning its keep?" lead="What the agents found, and whether it improved the forecasts that drive our purchases.">
        <div className="space-y-4 py-2">
          <ProofStrip />
          <p className="text-[0.95rem] leading-relaxed text-ink">
            The agents proposed {INDICATORS.length} indicators. {keptByAgents.length} passed the test on all validation folds and are in the model; {INDICATORS.filter((i) => i.status === "dropped").length} were dropped because they made the forecast worse out of
            sample. The strongest, <b>Turkish crop estimates</b> and <b>London cocoa futures</b>, cut the price forecast error by 3.1 and 2.4 points.
          </p>
          <Line lead="▤" title="Forecast error by target, with and without the agents">
            <ModelBenchmark compact />
          </Line>
          <Line lead="◆" title="Proof for the strongest indicator">
            <IndicatorProof indicator={INDICATORS[0]} />
          </Line>
        </div>
      </Section>

      <footer className="mt-10 border-t border-line pt-4 text-xs text-muted">
        Next brief tomorrow 06:00. Decisions taken here are logged with the brief they came from. Demo data.
      </footer>
    </article>
  );
}

function Fact({ n, t, tone }: { n: string; t: string; tone?: "crit" | "good" }) {
  return (
    <div>
      <p className={cx("font-serif text-3xl font-semibold", tone === "crit" ? "text-crit-ink" : tone === "good" ? "text-good-ink" : "text-navy-900")}>{n}</p>
      <p className="text-sm text-muted">{t}</p>
    </div>
  );
}

function Section({ n, title, lead, children }: { n: number; title: string; lead: string; children: ReactNode }) {
  return (
    <section className="mt-8">
      <h2 className="flex items-baseline gap-3 font-serif text-2xl font-semibold text-navy-900">
        <span className="text-caramel-500">{n}.</span>
        {title}
      </h2>
      <p className="mb-2 mt-0.5 text-sm text-muted">{lead}</p>
      <div className="divide-y divide-line border-y border-line">{children}</div>
    </section>
  );
}

function Line({ lead, title, meta, right, done, children }: { lead: ReactNode; title: string; meta?: string; right?: ReactNode; done?: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className={cx("py-3", done && "opacity-60")}>
      <div className="flex items-start gap-3">
        <span className="w-14 shrink-0 pt-0.5 text-right text-sm">{lead}</span>
        <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className="min-w-0 flex-1 text-left">
          <span className={cx("block text-[1.02rem] font-medium leading-snug text-ink", done && "line-through")}>{title}</span>
          {meta && <span className="block text-xs text-muted">{meta}</span>}
        </button>
        {right && <span className="hidden shrink-0 sm:block">{right}</span>}
        <button type="button" onClick={() => setOpen((v) => !v)} aria-label={open ? "Fold" : "Unfold"} className="shrink-0 rounded px-1.5 text-muted hover:bg-bg">
          {open ? "−" : "+"}
        </button>
      </div>
      {open && <div className="mt-3 rounded-xl bg-surface p-4 shadow-sm ring-1 ring-line sm:ml-[4.25rem]">{children}</div>}
    </div>
  );
}

// ---------------------------------------------------------------- past briefs: the agents' track record
const PAST: { date: string; headline: string; call: string; outcome: string; right: boolean }[] = [
  {
    date: "Tue 24 Nov",
    headline: "Belgian cocoa will short-deliver again in January.",
    call: "Flagged the 8th shortfall month and proposed a German safety stock.",
    outcome: "Confirmed on 21 Nov: the processor announced a 12–30 Jan maintenance stop.",
    right: true,
  },
  {
    date: "Tue 17 Nov",
    headline: "Cocoa futures turning: prepare a forward buy.",
    call: "Futures indicator crossed its 3-month high; price forecast +14–16%.",
    outcome: "Futures +11% in the following four weeks.",
    right: true,
  },
  {
    date: "Tue 10 Nov",
    headline: "Sugar: no action despite the beet yield news.",
    call: "Tested EU beet yield as a predictor: no gain, contract price is fixed.",
    outcome: "Sugar price unchanged, as expected.",
    right: true,
  },
  {
    date: "Tue 3 Nov",
    headline: "Own-shop demand will dip in November.",
    call: "Forecast −6% vs last year for own shops.",
    outcome: "Actual −2%: forecast too pessimistic, error within the P10–P90 band.",
    right: false,
  },
];

function Past() {
  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="font-serif text-3xl font-semibold text-navy-900">Past briefs and what happened next</h1>
      <p className="mt-1 text-sm text-muted">Each brief is checked against reality afterwards: the agents&apos; track record, in plain words.</p>
      <ol className="mt-6 space-y-3">
        {PAST.map((p) => (
          <li key={p.date} className="rounded-xl border border-line bg-surface p-4 shadow-sm">
            <p className="text-xs font-medium uppercase tracking-wide text-caramel-700">{p.date}</p>
            <p className="mt-1 font-serif text-lg font-semibold text-navy-900">{p.headline}</p>
            <p className="mt-1 text-sm text-ink">{p.call}</p>
            <p className={cx("mt-2 rounded-lg px-3 py-2 text-sm", p.right ? "bg-good-bg text-good-ink" : "bg-warn-bg text-warn-ink")}>
              {p.right ? "✓ " : "≈ "}
              {p.outcome}
            </p>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Deep({ onDrill }: { onDrill: (t: DrillTarget) => void }) {
  const [tab, setTab] = useState<"market" | "suppliers" | "indicators">("market");
  return (
    <div className="space-y-4">
      <div className="flex gap-1">
        <FilterBtn active={tab === "market"} onClick={() => setTab("market")}>
          Market watch
        </FilterBtn>
        <FilterBtn active={tab === "suppliers"} onClick={() => setTab("suppliers")}>
          Suppliers
        </FilterBtn>
        <FilterBtn active={tab === "indicators"} onClick={() => setTab("indicators")}>
          Indicators & proof
        </FilterBtn>
      </div>
      {tab === "market" && <SignalExplorer onDrill={onDrill} />}
      {tab === "suppliers" && <SupplierLeague onDrill={onDrill} defaultSort="potential" />}
      {tab === "indicators" && (
        <>
          <IndicatorLab />
          <Panel title="Forecast vs simple rules">
            <ModelBenchmark />
          </Panel>
        </>
      )}
    </div>
  );
}
