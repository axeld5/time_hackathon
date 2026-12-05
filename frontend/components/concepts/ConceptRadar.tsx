"use client";

// Concept 2 — Market Radar: lead with automated market watch; each signal is traced to our costs.

import { useMemo, useState } from "react";
import { cx } from "@/components/ui";
import { DECISIONS, INDICATORS, INDICATORS_BY_NAME, SIGNALS, VALUE, type MarketSignal } from "@/lib/concepts/intel";
import { fmtEurCompact, fmtPeriod } from "@/lib/format";
import { addMonths } from "@/lib/mocks/util";
import { materialName } from "@/lib/reference";
import { FilterBtn, IndicatorLab, IndicatorRow, ModelBenchmark, SignalExplorer } from "./screens";
import {
  Chip,
  DecisionActions,
  DecisionProvider,
  DrillDrawer,
  IndicatorProof,
  KindIcon,
  Money,
  Panel,
  Sev,
  SignalDetail,
  SupplierBench,
  type DrillTarget,
} from "./shared";

type Screen = "radar" | "signals" | "lab" | "impact";

const ROWS: { key: string; label: string; match: (s: MarketSignal) => boolean }[] = [
  { key: "hazelnuts", label: "Hazelnuts", match: (s) => s.materials.includes("hazelnuts") },
  { key: "fat_reduced_cocoa", label: "Fat-reduced cocoa", match: (s) => s.materials.includes("fat_reduced_cocoa") },
  { key: "palm_oil", label: "Palm oils", match: (s) => s.materials.includes("palm_oil") },
  { key: "sugar", label: "Sugars", match: (s) => s.materials.includes("sugar") },
  { key: "honey", label: "Honey", match: (s) => s.materials.includes("honey") },
  { key: "skimmed_milk_powder", label: "Milk powders", match: (s) => s.materials.includes("skimmed_milk_powder") },
  { key: "demand", label: "Biscuit demand", match: (s) => s.materials.includes("demand") },
];
const MONTHS = Array.from({ length: 8 }, (_, i) => addMonths("2026-12-01", i));
const effectMonth = (s: MarketSignal) => {
  const m = addMonths(`${s.detected_at.slice(0, 7)}-01`, s.lead_months);
  return m < MONTHS[0] ? MONTHS[0] : m > MONTHS[MONTHS.length - 1] ? MONTHS[MONTHS.length - 1] : m;
};

export function ConceptRadar() {
  return (
    <DecisionProvider>
      <Radar />
    </DecisionProvider>
  );
}

function Radar() {
  const [screen, setScreen] = useState<Screen>("radar");
  const [drill, setDrill] = useState<DrillTarget>(null);
  const tabs: { id: Screen; label: string }[] = [
    { id: "radar", label: "Radar" },
    { id: "signals", label: `Signals · ${SIGNALS.length}` },
    { id: "lab", label: "Indicator lab" },
    { id: "impact", label: "Impact & actions" },
  ];
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3 border-b border-line pb-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-caramel-700">Automated market watch · last scan last night at 02:10</p>
          <h1 className="text-2xl font-semibold tracking-tight text-navy-900">Market radar</h1>
        </div>
        <nav aria-label="Market Radar" className="flex gap-1 overflow-x-auto">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setScreen(t.id)}
              aria-current={screen === t.id ? "page" : undefined}
              className={cx("whitespace-nowrap rounded-full px-3.5 py-1.5 text-sm font-medium", screen === t.id ? "bg-navy-800 text-white" : "bg-surface text-muted ring-1 ring-line hover:text-ink")}
            >
              {t.label}
            </button>
          ))}
        </nav>
      </div>
      {screen === "radar" && <RadarHome onDrill={setDrill} goLab={() => setScreen("lab")} />}
      {screen === "signals" && <SignalExplorer onDrill={setDrill} />}
      {screen === "lab" && (
        <div className="space-y-4">
          <IndicatorLab />
          <Panel title="Does it pay off? Forecast error with and without the agents' indicators">
            <ModelBenchmark />
          </Panel>
        </div>
      )}
      {screen === "impact" && <ImpactScreen onDrill={setDrill} />}
      <DrillDrawer target={drill} onChange={setDrill} />
    </div>
  );
}

function RadarHome({ onDrill, goLab }: { onDrill: (t: DrillTarget) => void; goLab: () => void }) {
  const threats = SIGNALS.filter((s) => s.effect === "threat" && s.status !== "dismissed");
  const opps = SIGNALS.filter((s) => s.effect === "opportunity");
  const [sel, setSel] = useState<string>("sig-tr-crop");
  const current = SIGNALS.find((s) => s.id === sel)!;
  const maxImpact = Math.max(...SIGNALS.map((s) => s.impact_eur));

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Headline label="Threats on our costs" value={fmtEurCompact(threats.reduce((s, x) => s + x.impact_eur, 0))} detail={`${threats.length} active signals`} tone="crit" />
        <Headline label="Opportunities" value={fmtEurCompact(opps.reduce((s, x) => s + x.impact_eur, 0))} detail={`${opps.length} signals`} tone="good" />
        <Headline label="Turned into indicators" value={`${INDICATORS.filter((i) => i.status === "kept").length} kept`} detail={`${INDICATORS.filter((i) => i.status === "testing" || i.status === "to_evaluate").length} under test, ${INDICATORS.filter((i) => i.status === "dropped").length} dropped`} />
        <Headline label="Agent coverage" value="38 sources" detail="1,240 pages read last night · 3 new candidates" />
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <Panel title="When each signal hits our costs" subtitle="Each bubble is a signal, placed on the month its effect is expected (detection + lead time). Size = € at stake; colour = severity, green = opportunity.">
          <div className="-mx-1 overflow-x-auto">
            <div className="min-w-[640px] px-1">
              <div className="grid grid-cols-[130px_repeat(8,minmax(0,1fr))] text-[0.7rem] text-muted">
                <span />
                {MONTHS.map((m) => (
                  <span key={m} className="border-l border-line px-1 pb-1 text-center">
                    {fmtPeriod(m)}
                  </span>
                ))}
              </div>
              {ROWS.map((row) => {
                const sigs = SIGNALS.filter((s) => row.match(s) && s.status !== "dismissed");
                return (
                  <div key={row.key} className="grid min-h-[52px] grid-cols-[130px_repeat(8,minmax(0,1fr))] border-t border-line">
                    <span className="flex items-center pr-2 text-sm font-medium text-ink">{row.label}</span>
                    {MONTHS.map((m) => (
                      <span key={m} className="flex flex-wrap items-center justify-center gap-1 border-l border-line p-1">
                        {sigs
                          .filter((s) => effectMonth(s) === m)
                          .map((s) => {
                            const size = 14 + Math.sqrt(s.impact_eur / maxImpact) * 26;
                            return (
                              <button
                                key={s.id}
                                type="button"
                                title={s.title}
                                aria-label={s.title}
                                onClick={() => setSel(s.id)}
                                className={cx(
                                  "rounded-full ring-2 transition-transform hover:scale-110",
                                  s.id === sel ? "ring-navy-900" : "ring-white",
                                  s.effect === "opportunity" ? "bg-good-ink/80" : s.severity === "high" ? "bg-crit-ink/85" : s.severity === "medium" ? "bg-[#c98a00]/85" : "bg-navy-600/50",
                                )}
                                style={{ width: size, height: size }}
                              />
                            );
                          })}
                      </span>
                    ))}
                  </div>
                );
              })}
            </div>
          </div>
        </Panel>

        <Panel title="Selected signal → our costs" className="xl:row-span-2">
          <SignalDetail signal={current} onIndicator={(id) => onDrill({ type: "indicator", id })} />
          <TraceToDecision signal={current} onDrill={onDrill} />
        </Panel>

        <Panel
          title="Indicators that earned their place"
          subtitle="Kept only if they cut the forecast error on all validation folds."
          actions={
            <button type="button" onClick={goLab} className="text-xs font-medium text-navy-600 underline underline-offset-2">
              Open the lab →
            </button>
          }
        >
          <div className="space-y-1">
            {INDICATORS.filter((i) => i.status === "kept" && i.found_by !== "Analyst")
              .sort((a, b) => (a.delta_wape ?? 0) - (b.delta_wape ?? 0))
              .slice(0, 5)
              .map((i) => (
                <IndicatorRow key={i.name} indicator={i} onClick={() => onDrill({ type: "indicator", id: i.name })} />
              ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}

function TraceToDecision({ signal, onDrill }: { signal: MarketSignal; onDrill: (t: DrillTarget) => void }) {
  const decisions = DECISIONS.filter((d) => d.signals.includes(signal.id));
  return (
    <div className="mt-4 border-t border-line pt-3">
      <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">What we do about it</p>
      {decisions.length ? (
        <div className="space-y-2">
          {decisions.map((d) => (
            <div key={d.id} className="rounded-lg bg-bg p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-medium text-navy-900">{d.title}</p>
                {d.at_stake_eur > 0 && <Money v={d.at_stake_eur} tone={d.kind === "renegotiate" ? "good" : "crit"} />}
              </div>
              <p className="mt-0.5 text-sm text-muted">{d.recommendation}</p>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <DecisionActions decision={d} compact />
                {d.suppliers[0] && (
                  <button type="button" onClick={() => onDrill({ type: "supplier", id: d.suppliers[0] })} className="text-xs font-medium text-navy-600 underline underline-offset-2">
                    Supplier file
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-sm text-muted">No action required: kept on watch.</p>
      )}
    </div>
  );
}

function ImpactScreen({ onDrill }: { onDrill: (t: DrillTarget) => void }) {
  const mats = useMemo(() => {
    const ids = Array.from(new Set(SIGNALS.flatMap((s) => s.materials))).filter((m) => m !== "demand");
    return ids
      .map((id) => {
        const sigs = SIGNALS.filter((s) => s.materials.includes(id) && s.status !== "dismissed");
        return {
          id,
          sigs,
          threat: sigs.filter((s) => s.effect === "threat").reduce((a, s) => a + s.impact_eur, 0),
          opp: sigs.filter((s) => s.effect === "opportunity").reduce((a, s) => a + s.impact_eur, 0),
          decisions: DECISIONS.filter((d) => d.material_id === id),
        };
      })
      .filter((m) => m.sigs.length)
      .sort((a, b) => b.threat - a.threat);
  }, []);
  const [open, setOpen] = useState<string | null>(mats[0]?.id ?? null);
  const [view, setView] = useState<"materials" | "proof">("materials");
  return (
    <div className="space-y-3">
      <div className="flex gap-1">
        <FilterBtn active={view === "materials"} onClick={() => setView("materials")}>
          By material
        </FilterBtn>
        <FilterBtn active={view === "proof"} onClick={() => setView("proof")}>
          Hazelnut case, step by step
        </FilterBtn>
      </div>
      {view === "proof" ? (
        <CaseStudy />
      ) : (
        mats.map((m) => (
          <Panel key={m.id}>
            <button type="button" onClick={() => setOpen(open === m.id ? null : m.id)} className="flex w-full flex-wrap items-center justify-between gap-3 text-left" aria-expanded={open === m.id}>
              <span className="flex items-center gap-3">
                <span className="text-lg font-semibold text-navy-900">{materialName(m.id)}</span>
                <span className="flex gap-1">
                  {m.sigs.map((s) => (
                    <KindIcon key={s.id} kind={s.kind} />
                  ))}
                </span>
              </span>
              <span className="flex items-center gap-4 text-sm">
                {m.threat > 0 && (
                  <span>
                    <Money v={m.threat} tone="crit" /> <span className="text-muted">at risk</span>
                  </span>
                )}
                {m.opp > 0 && (
                  <span>
                    <Money v={m.opp} tone="good" /> <span className="text-muted">to gain</span>
                  </span>
                )}
                <span className="text-muted">{open === m.id ? "▴" : "▾"}</span>
              </span>
            </button>
            {open === m.id && (
              <div className="mt-4 grid gap-4 lg:grid-cols-2">
                <div className="space-y-2">
                  <p className="text-xs font-medium uppercase tracking-wide text-muted">Signals</p>
                  {m.sigs.map((s) => (
                    <button key={s.id} type="button" onClick={() => onDrill({ type: "signal", id: s.id })} className="flex w-full items-center justify-between gap-2 rounded-lg bg-bg px-3 py-2 text-left text-sm hover:bg-navy-50">
                      <span className="flex items-center gap-2">
                        <Sev level={s.severity} label={s.effect === "opportunity" ? "Opp." : undefined} />
                        {s.title}
                      </span>
                      {s.indicator && <Chip tone="good">indicator</Chip>}
                    </button>
                  ))}
                  {m.decisions.map((d) => (
                    <div key={d.id} className="rounded-lg border border-line p-3">
                      <p className="font-medium text-navy-900">{d.title}</p>
                      <p className="text-sm text-muted">{d.recommendation}</p>
                      <div className="mt-2">
                        <DecisionActions decision={d} />
                      </div>
                    </div>
                  ))}
                </div>
                <div>
                  <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">Origins compared</p>
                  <SupplierBench materialId={m.id} onSelect={(id) => onDrill({ type: "supplier", id })} />
                </div>
              </div>
            )}
          </Panel>
        ))
      )}
    </div>
  );
}

/** The full chain on the flagship case: signal → indicator → forecast → decision → € */
function CaseStudy() {
  const crop = INDICATORS_BY_NAME["tr_hazelnut_crop_estimate"];
  const steps = [
    { t: "28 Nov · Signal", h: "Turkish crop cut 22%", d: "H agent reads the TMO estimate and dates it." },
    { t: "Indicator", h: "Crop estimate, 2-month lead", d: "Already in the model: r = −0.71, −3.1 pts of forecast error on 3/3 folds." },
    { t: "Forecast", h: "Turkish price +35%, fill rate 60%", d: "Timestral supplier forecasts updated overnight." },
    { t: "Exposure", h: "Stock-out late January", d: "Cover 1.1 months; Jan–Feb sales at risk ≈ €640k." },
    { t: "Decision", h: "Switch 1.5 months to Italy", d: "3 proposals ready; Turkish contract flagged for renegotiation." },
  ];
  return (
    <div className="space-y-4">
      <Panel title="From a news item to a purchase order: the hazelnut case">
        <ol className="grid gap-2 md:grid-cols-5">
          {steps.map((s, i) => (
            <li key={s.t} className="relative rounded-lg bg-bg p-3">
              <p className="text-[0.7rem] font-medium uppercase tracking-wide text-caramel-700">
                {i + 1}. {s.t}
              </p>
              <p className="mt-1 font-semibold text-navy-900">{s.h}</p>
              <p className="mt-1 text-xs text-muted">{s.d}</p>
              {i < steps.length - 1 && (
                <span aria-hidden className="absolute -right-2 top-1/2 z-10 hidden -translate-y-1/2 text-navy-600 md:block">
                  ▶
                </span>
              )}
            </li>
          ))}
        </ol>
      </Panel>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel>{crop && <IndicatorProof indicator={crop} />}</Panel>
        <Panel title="Hazelnut origins compared">
          <SupplierBench materialId="hazelnuts" highlight="hazelnuts__IT" />
          <p className="mt-3 text-sm text-ink">
            Value of the watch on this case alone: <span className="font-semibold text-good-ink">{fmtEurCompact(VALUE.stockouts_avoided_eur)}</span> of stock-outs avoided on the
            backtest window, before any renegotiation.
          </p>
        </Panel>
      </div>
    </div>
  );
}

function Headline({ label, value, detail, tone }: { label: string; value: string; detail: string; tone?: "crit" | "good" }) {
  return (
    <div className="rounded-xl border border-line bg-surface p-3 shadow-sm">
      <p className="text-[0.7rem] font-medium uppercase tracking-wide text-muted">{label}</p>
      <p className={cx("text-2xl font-semibold", tone === "crit" ? "text-crit-ink" : tone === "good" ? "text-good-ink" : "text-navy-900")}>{value}</p>
      <p className="text-xs text-muted">{detail}</p>
    </div>
  );
}
