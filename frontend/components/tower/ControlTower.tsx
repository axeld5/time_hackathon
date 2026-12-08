"use client";

// Control Tower: every ingredient × every risk dimension in one heat grid; the material file gathers
// stock vs need, risks, supplier benchmark, market watch and agent indicators for one ingredient; the
// decisions list is the director's queue. Compact layout, BiscuitPilot design system: tinted cells carry
// the risk level (Act / Watch), healthy cells stay neutral, columns are grouped by question.
//
// Data: the latest published plan of the company API (docs/API_CONTRACT.md): inventory projections,
// risks and proposals computed and stored by the backend. Levels come from the backend's risks, never
// from thresholds in the browser. Columns the backend does not produce yet (paid vs market, indicators,
// supplier grades, renegotiation decisions) keep the concept data of lib/intel and are marked "illustrative"
// (an open diamond and an italic value), in mock mode and in production alike.

import { useMemo, useState, type ReactNode } from "react";
import { MaterialFlowChart } from "@/components/charts/SupplyCharts";
import { LiveSignalList } from "@/components/events";
import { CountUp } from "@/components/motion/CountUp";
import { SkeletonGrid, SkeletonRows } from "@/components/motion/Skeleton";
import { cx, ErrorState } from "@/components/ui";
import { usePlanData, type PlanData } from "@/lib/contract/hooks";
import { useLiveSignals } from "@/lib/hooks";
import type { InventoryProjection, PlanRisk, ProposalResource, RiskKind } from "@/lib/contract/types";
import { fmtEurCompact, fmtMonths, fmtPct, fmtPeriod, fmtQty } from "@/lib/format";
import { DECISIONS, VALUE, indicatorsFor, scoresFor, signalsFor, type Decision } from "@/lib/intel/intel";
import { companyOf } from "@/lib/intel/companies";
import { materialName } from "@/lib/reference";
import {
  DecisionActions,
  DecisionDetail,
  DecisionMeta,
  DecisionProvider,
  DrillDrawer,
  IndicatorRow,
  Label,
  Section,
  Sev,
  SignalRow,
  Square,
  SupplierBench,
  useDecisions,
  type DrillTarget,
  type Level,
} from "./parts";
import { PlanProposal } from "./PlanProposal";

// ---------------------------------------------------------------- rows
interface Row {
  id: string;
  name: string;
  unit: string;
  needP50: number;
  projection: InventoryProjection[];
  risks: PlanRisk[];
  proposals: ProposalResource[];
  cover: { lvl: Level; months: number | null };
  price: { lvl: Level; risk: PlanRisk | null };
  supply: { lvl: Level; risk: PlanRisk | null };
  premium: { lvl: Level; pct: number | null }; // demo
  market: { lvl: Level; n: number };
  model: { lvl: Level; n: number }; // demo
  decisions: { lvl: Level; n: number; eur: number };
  score: number;
  overall: Level;
}

const W: Record<Level, number> = { na: 0, ok: 1, watch: 2, act: 3 };
const RISK_LEVEL: Record<PlanRisk["level"], Level> = { high: "act", medium: "watch", low: "ok" };

/** Worst backend risk among `kinds`: its level and the risk itself ("ok" when there is none). */
function worstOf(risks: PlanRisk[], kinds: RiskKind[]): { lvl: Level; risk: PlanRisk | null } {
  const hits = risks.filter((r) => kinds.includes(r.kind)).sort((a, b) => W[RISK_LEVEL[b.level]] - W[RISK_LEVEL[a.level]]);
  return hits.length ? { lvl: RISK_LEVEL[hits[0].level], risk: hits[0] } : { lvl: "ok", risk: null };
}

const effCost = (p: ProposalResource) => (p.status === "modified" && p.qty_override != null ? p.qty_override : p.qty) * p.expected_unit_price;
const isOpen = (p: ProposalResource) => p.status === "pending";
/** The plan's projection row for the month a proposal is delivered: same product id, same `YYYY-MM-DD` period. */
const needOf = (projections: InventoryProjection[], p: ProposalResource) => projections.find((x) => x.product_id === p.material_id && x.period === p.delivery_period);

function buildRows(d: PlanData): Row[] {
  return d.materials.map((m) => {
    const projection = d.projections.filter((x) => x.product_id === m.product_id).sort((a, b) => a.period.localeCompare(b.period));
    const risks = d.risks.filter((r) => r.product_id === m.product_id);
    const proposals = d.proposals.filter((p) => p.material_id === m.product_id);
    const open = proposals.filter(isOpen);
    const highRisk = risks.some((r) => r.level === "high");
    // demo columns (lib/intel concept data)
    const sc = scoresFor(m.product_id);
    const spend = sc.reduce((a, s) => a + s.spend_12m_eur, 0);
    const prem = spend ? sc.reduce((a, s) => a + s.price_vs_market_pct * s.spend_12m_eur, 0) / spend : null;
    const inds = indicatorsFor(m.product_id).filter((i) => i.status === "kept");
    const events = risks.filter((r) => r.kind === "event");
    const r: Row = {
      id: m.product_id,
      name: m.name,
      unit: m.unit,
      needP50: projection.reduce((a, x) => a + x.need_p50, 0),
      projection,
      risks,
      proposals,
      cover: { lvl: worstOf(risks, ["shortage", "unmet_need"]).lvl, months: projection[0]?.cover_months ?? null },
      price: worstOf(risks, ["price_increase"]),
      supply: worstOf(risks, ["no_reliable_supplier", "supplier_availability", "late_delivery"]),
      premium: { lvl: prem == null ? "na" : prem > 4 ? "act" : prem > 1.5 ? "watch" : "ok", pct: prem },
      market: { lvl: worstOf(risks, ["event"]).lvl, n: events.length },
      model: { lvl: inds.length ? "ok" : "na", n: inds.length },
      decisions: { lvl: !open.length ? "ok" : highRisk ? "act" : "watch", n: open.length, eur: open.reduce((a, p) => a + effCost(p), 0) },
      score: 0,
      overall: "ok",
    };
    // overall and ranking use the backend's dimensions only, never the demo columns
    const real = [r.cover.lvl, r.price.lvl, r.supply.lvl, r.market.lvl, r.decisions.lvl];
    r.score = W[r.cover.lvl] * 3 + W[r.price.lvl] * 2 + W[r.supply.lvl] * 3 + W[r.market.lvl] * 2 + W[r.decisions.lvl] * 3;
    r.overall = real.includes("act") ? "act" : real.includes("watch") ? "watch" : "ok";
    return r;
  });
}

/** "Karadeniz Fındık İhracat A.Ş. — Turkey (fictional company)" -> "Karadeniz Fındık İhracat A.Ş." */
const shortName = (name: string) => name.split(" — ")[0];

/** The seven dimensions, grouped by the question they answer. Shared by the grid and the material file. */
const GROUPS: { label: string; cols: { name: string; demo?: boolean }[] }[] = [
  { label: "Stock & price", cols: [{ name: "Cover" }, { name: "Price outlook" }] },
  { label: "Suppliers", cols: [{ name: "Weakest supplier" }, { name: "Paid vs market", demo: true }] },
  { label: "Agents", cols: [{ name: "Market signals" }, { name: "Indicators", demo: true }] },
  { label: "Action", cols: [{ name: "Decisions" }] },
];
const COLS = GROUPS.flatMap((g) => g.cols);

function cells(r: Row, supplierName: (id: string) => string): { lvl: Level; content: ReactNode }[] {
  const sup = (risk: PlanRisk | null) => (risk?.supplier_id ? shortName(supplierName(risk.supplier_id)) : null);
  return [
    { lvl: r.cover.lvl, content: r.cover.months == null ? "—" : fmtMonths(r.cover.months) },
    { lvl: r.price.lvl, content: r.price.risk ? `↑ ${sup(r.price.risk) ?? "rising"}` : "stable" },
    {
      lvl: r.supply.lvl,
      content: r.supply.risk ? <span className="truncate font-sans">{sup(r.supply.risk) ?? r.supply.risk.kind.replaceAll("_", " ")}</span> : "all reliable",
    },
    { lvl: r.premium.lvl, content: r.premium.pct == null ? "—" : fmtPct(r.premium.pct, true) },
    { lvl: r.market.lvl, content: r.market.n ? `${r.market.n} ${r.market.n === 1 ? "event" : "events"}` : "quiet" },
    { lvl: r.model.lvl, content: r.model.n ? `${r.model.n} in model` : "history only" },
    { lvl: r.decisions.lvl, content: r.decisions.n ? `${r.decisions.n} · ${fmtEurCompact(r.decisions.eur)}` : "—" },
  ];
}

/** Heat cell: the fill carries the level. Act = Act tint + Act text; Watch = Watch tint; OK = neutral. */
const CELL: Record<Level, string> = {
  act: "bg-act-tint text-act font-medium",
  watch: "bg-watch-tint text-ink",
  ok: "bg-paper-2 text-ink-2",
  na: "bg-transparent text-muted-2 outline outline-1 -outline-offset-1 outline-line",
};

/** Marks a concept value from lib/intel: illustrative, not computed by the backend. */
function Demo() {
  return (
    <span title="Illustrative: concept data, not computed by the backend yet" className="ml-1 font-mono text-[10px] text-muted-2">
      <span aria-hidden>◇</span>
      <span className="sr-only">(illustrative)</span>
    </span>
  );
}

export function ControlTower() {
  return (
    <DecisionProvider>
      <Tower />
    </DecisionProvider>
  );
}

type Screen = "grid" | "material" | "decisions";

function Tower() {
  const { data, error, noPlan } = usePlanData();
  const [screen, setScreen] = useState<Screen>("grid");
  const [mat, setMat] = useState<string | null>(null);
  const [drill, setDrill] = useState<DrillTarget>(null);
  const [who, setWho] = useState("Purchasing manager");
  const rows = useMemo(() => (data ? buildRows(data).sort((a, b) => b.score - a.score) : []), [data]);
  const supplierName = useMemo(() => {
    const names = new Map((data?.suppliers ?? []).map((s) => [s.supplier_id, s.name]));
    return (id: string) => names.get(id) ?? id;
  }, [data]);
  const open = (data?.proposals ?? []).filter(isOpen).length;
  const openMaterial = (id: string) => {
    setMat(id);
    setScreen("material");
    window.scrollTo({ top: 0 });
  };
  const current = rows.find((r) => r.id === mat) ?? rows[0];
  return (
    <div className="-mt-4">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-line">
        <nav aria-label="Control Tower" className="flex gap-6">
          <Tab active={screen === "grid"} onClick={() => setScreen("grid")}>
            Grid
          </Tab>
          <Tab active={screen === "material"} onClick={() => setScreen("material")}>
            {current?.name ?? "Material"} file
          </Tab>
          <Tab active={screen === "decisions"} onClick={() => setScreen("decisions")}>
            Decisions <span className={cx("ml-1 font-mono text-[11px]", open ? "text-act" : "text-muted")}>{open}</span>
          </Tab>
        </nav>
        <div className="flex flex-wrap items-center gap-5 pb-1">
          <label className="flex items-center gap-2">
            <Label>Signed as</Label>
            <input value={who} onChange={(e) => setWho(e.target.value)} className="h-7 w-44 border-b border-line bg-transparent font-mono text-[12px] text-ink focus:border-ink focus:outline-none" />
          </label>
          <Legend />
        </div>
      </div>
      {error ? (
        <ErrorState error={error} />
      ) : noPlan ? (
        <p className="font-mono text-[12px] text-muted">No published plan yet: run `bp propose` on the backend.</p>
      ) : !data || !rows.length ? (
        <SkeletonGrid />
      ) : screen === "grid" ? (
        <Grid data={data} rows={rows} supplierName={supplierName} onOpen={openMaterial} onDecisions={() => setScreen("decisions")} />
      ) : screen === "material" && current ? (
        <MaterialFile data={data} row={current} rows={rows} who={who} supplierName={supplierName} onPick={setMat} onDrill={setDrill} />
      ) : (
        <DecisionsScreen data={data} who={who} onDrill={setDrill} onMaterial={openMaterial} />
      )}
      <DrillDrawer target={drill} onChange={setDrill} />
    </div>
  );
}

function Tab({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={cx("-mb-px border-b py-2.5 text-[13px] transition-colors", active ? "border-ink font-medium text-ink" : "border-transparent text-muted hover:text-ink")}
    >
      {children}
    </button>
  );
}

function Legend() {
  return (
    <div className="flex flex-wrap items-center gap-3">
      {(
        [
          ["act", "Act"],
          ["watch", "Watch"],
          ["ok", "OK"],
          ["na", "n/a"],
        ] as [Level, string][]
      ).map(([l, t]) => (
        <span key={t} className="inline-flex items-center gap-1.5">
          <span aria-hidden className={cx("inline-block h-3 w-5", CELL[l])} />
          <Label>{t}</Label>
        </span>
      ))}
    </div>
  );
}

/** One-line page header: title on the left, key figures on the right. */
function Headline({ label, title, figures }: { label: string; title: ReactNode; figures: { value: ReactNode; label: ReactNode; act?: boolean; onClick?: () => void }[] }) {
  return (
    <header className="mb-4 flex flex-wrap items-end justify-between gap-x-10 gap-y-3">
      <div>
        <Label>{label}</Label>
        <h1 className="mt-1 text-[28px] font-medium leading-tight tracking-[-0.03em] text-ink">{title}</h1>
      </div>
      <div className="flex flex-wrap gap-x-8 gap-y-2">
        {figures.map((f, i) => {
          const body = (
            <>
              <span className="figure flex items-center gap-1.5 text-[22px] text-ink">
                {f.act && <Square level="act" />}
                {typeof f.value === "string" || typeof f.value === "number" ? <CountUp value={f.value} delay={i * 90} /> : f.value}
              </span>
              <span className={cx("block text-[11.5px] text-muted", f.onClick && "underline underline-offset-2")}>{f.label}</span>
            </>
          );
          return f.onClick ? (
            <button key={i} type="button" onClick={f.onClick} className="text-left">
              {body}
            </button>
          ) : (
            <div key={i}>{body}</div>
          );
        })}
      </div>
    </header>
  );
}

// ---------------------------------------------------------------- grid
function Grid({
  data,
  rows,
  supplierName,
  onOpen,
  onDecisions,
}: {
  data: PlanData;
  rows: Row[];
  supplierName: (id: string) => string;
  onOpen: (id: string) => void;
  onDecisions: () => void;
}) {
  const act = rows.filter((r) => r.overall === "act");
  const open = data.proposals.filter(isOpen);
  const high = data.risks.filter((r) => r.level === "high").length;
  const live = useLiveSignals();
  return (
    <div>
      <Headline
        label={`Control Tower · ${fmtPeriod(data.plan.decision_period)} · ${data.plan.horizon_months}-month horizon`}
        title={`${act.length} of ${rows.length} ingredients need a decision`}
        figures={[
          { value: high, label: "high risks in the plan", act: high > 0 },
          { value: fmtEurCompact(open.reduce((a, p) => a + effCost(p), 0)), label: "purchases awaiting approval" },
          { value: open.length, label: "decisions waiting →", onClick: onDecisions },
          { value: <span className="italic text-ink-2">{fmtEurCompact(VALUE.renego_potential_eur)}</span>, label: <>recoverable by renegotiation, illustrative<Demo /></> },
        ]}
      />
      <div className="-mx-1 overflow-x-auto px-1">
        <table className="w-full min-w-[1040px] border-separate border-spacing-[3px] text-[12px]">
          <thead>
            <tr>
              <th className="border-b border-ink" />
              {GROUPS.map((g) => (
                <th key={g.label} colSpan={g.cols.length} className="label border-b border-ink px-2 pb-1 text-left !text-[10.5px] !text-ink">
                  {g.label}
                </th>
              ))}
            </tr>
            <tr>
              <th className="label px-2 py-1 text-left !text-[10.5px] font-normal">Ingredient · worst first</th>
              {COLS.map((c) => (
                <th key={c.name} className="label px-2 py-1 text-left !text-[10.5px] font-normal">
                  {c.name}
                  {c.demo && <Demo />}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, ri) => (
              <tr key={r.id} onClick={() => onOpen(r.id)} className="group cursor-pointer">
                <td className="cell-reveal border-b border-line px-2 py-1.5 group-hover:bg-paper-2" style={{ animationDelay: `${ri * 35}ms` }}>
                  <span className="flex items-center gap-2">
                    <Square level={r.overall} />
                    <span className="text-[13px] font-medium text-ink group-hover:underline">{r.name}</span>
                  </span>
                </td>
                {cells(r, supplierName).map((c, i) => (
                  <td
                    key={i}
                    className={cx("cell-reveal max-w-[180px] truncate whitespace-nowrap px-2 py-1.5 font-mono tabular group-hover:brightness-[0.97]", CELL[c.lvl], COLS[i].demo && "italic")}
                    style={{ animationDelay: `${(ri + i) * 35 + 120}ms` }}
                  >
                    {c.content}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 max-w-5xl font-mono text-[10.5px] leading-relaxed text-muted">
        Plan {data.plan.plan_id}, published {fmtPeriod(data.plan.decision_period)}. Levels are the plan&apos;s risks computed by the backend: cover = projected stock after the first month (shortage, unmet need); price outlook = supplier price
        forecast rising &gt; 15 %; weakest supplier = lowest forecast availability; market signals = verified events applied to the plan. Columns marked ◇ (paid vs market, indicators) and the renegotiation figure are illustrative concept data, not computed by the backend yet.
      </p>
      <Section
        className="mt-6 max-w-3xl"
        label={`Live signals${live.data ? ` · ${live.data.length}` : ""}`}
        aside={<span className="font-mono text-[10.5px]">H agent · applied to the live plan as a scenario</span>}
      >
        {live.error ? (
          <p className="font-mono text-[12px] text-muted">Could not load the external events.</p>
        ) : live.data ? (
          <LiveSignalList signals={live.data} />
        ) : (
          <SkeletonRows rows={3} label="Loading live signals" />
        )}
      </Section>
    </div>
  );
}

// ---------------------------------------------------------------- material file
function MaterialFile({
  data,
  row,
  rows,
  who,
  supplierName,
  onPick,
  onDrill,
}: {
  data: PlanData;
  row: Row;
  rows: Row[];
  who: string;
  supplierName: (id: string) => string;
  onPick: (id: string) => void;
  onDrill: (t: DrillTarget) => void;
}) {
  const id = row.id;
  const sigs = signalsFor(id);
  const inds = indicatorsFor(id);
  const strip = cells(row, supplierName);
  const sups = data.suppliers.filter((s) => s.product_id === id);
  const props = [...row.proposals].sort((a, b) => Number(isOpen(b)) - Number(isOpen(a)) || a.order_period.localeCompare(b.order_period));
  const flows = row.projection.map((x) => ({
    period: x.period,
    need_p50: x.need_p50,
    need_p90: x.need_p90,
    projected_stock: x.projected_qty - x.shortfall_qty,
    incoming: x.incoming_qty + x.planned_qty,
  }));
  return (
    <div className="grid gap-6 lg:grid-cols-[180px_minmax(0,1fr)]">
      <aside className="min-w-0 lg:sticky lg:top-20 lg:self-start">
        {/* Below lg the picker is one scrolling row, so the file starts on the first screen. */}
        <ul className="flex overflow-x-auto border-t border-ink lg:block">
          {rows.map((r) => (
            <li key={r.id} className="shrink-0">
              <button
                type="button"
                onClick={() => onPick(r.id)}
                aria-current={r.id === id ? "true" : undefined}
                className={cx(
                  "flex w-full items-center gap-2 whitespace-nowrap border-b border-line px-2 py-2.5 text-left text-[12.5px] transition-colors lg:py-1.5",
                  r.id === id ? "bg-ink font-medium text-paper" : "text-ink-2 hover:bg-paper-2",
                )}
              >
                <Square level={r.overall} />
                <span className="truncate">{r.name}</span>
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <div className="min-w-0 space-y-6">
        <header>
          <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
            <h1 className="flex items-center gap-2.5 text-[28px] font-medium leading-tight tracking-[-0.03em] text-ink">
              <Square level={row.overall} size={10} />
              {row.name}
            </h1>
            <p className="font-mono text-[11.5px] text-muted">
              need {fmtQty(row.needP50, row.unit)} over {data.plan.horizon_months} months · {sups.length} suppliers: {sups.map((s) => shortName(s.name)).join(", ") || "none"}
            </p>
          </div>
          {/* Same cells as the grid row, labelled: the eye maps file ↔ grid at once. */}
          <div className="mt-3 grid grid-cols-2 gap-[3px] sm:grid-cols-4 xl:grid-cols-7">
            {COLS.map((c, i) => (
              <div key={c.name} className={cx("min-w-0 px-2 py-1.5", CELL[strip[i].lvl])}>
                <p className="label !text-[10px] !text-current opacity-75">
                  {c.name}
                  {c.demo && <Demo />}
                </p>
                <p className={cx("truncate font-mono text-[12px] tabular", c.demo && "italic")}>{strip[i].content}</p>
              </div>
            ))}
          </div>
        </header>

        {props.length > 0 && (
          <Section label={`Decide · ${props.filter(isOpen).length} open`}>
            {props.map((p) => (
              <PlanProposal key={p.proposal_id} proposal={p} need={needOf(row.projection, p)} companyId={data.companyId} decidedBy={who} />
            ))}
          </Section>
        )}

        <div className="grid gap-6 xl:grid-cols-[5fr_7fr]">
          <Section label="Stock vs need · with open orders and planned receipts">
            <MaterialFlowChart periods={flows} unit={row.unit} height={210} />
          </Section>
          <Section label={`Risks · ${row.risks.length}`}>
            {row.risks.length ? (
              <ul className="-mt-1">
                {row.risks.map((r) => (
                  <li key={r.risk_id} className="flex items-baseline gap-3 border-b border-line py-1.5 last:border-b-0">
                    <Sev level={r.level} />
                    <span className="min-w-0 text-[12.5px] leading-snug text-ink-2">
                      {r.supplier_id ? (
                        <button type="button" onClick={() => onDrill({ type: "supplier", id: r.supplier_id! })} className="text-left hover:underline">
                          {r.message}
                        </button>
                      ) : (
                        r.message
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-[12.5px] text-muted">No risk on this ingredient in the plan.</p>
            )}
          </Section>
          <Section label={<>Supplier benchmark<Demo /></>} aside={<span className="font-mono text-[10.5px]">fictional companies · concept scores</span>} className="xl:col-span-2">
            <SupplierBench materialId={id} onSelect={(x) => onDrill({ type: "supplier", id: x })} />
          </Section>
          <Section label={<>Market watch · {sigs.length}<Demo /></>}>
            {sigs.length ? (
              <div className="-mt-1">
                {sigs.map((s) => (
                  <SignalRow key={s.id} signal={s} onClick={() => onDrill({ type: "signal", id: s.id })} />
                ))}
              </div>
            ) : (
              <p className="text-[12.5px] text-muted">No signal on this ingredient this month.</p>
            )}
          </Section>
          <Section label={<>Indicators in its forecast · {inds.length}<Demo /></>}>
            {inds.length ? (
              <div className="-mt-1">
                {inds.map((i) => (
                  <IndicatorRow key={i.name} indicator={i} onClick={() => onDrill({ type: "indicator", id: i.name })} />
                ))}
              </div>
            ) : (
              <p className="text-[12.5px] text-muted">Forecast from history only: no external indicator has helped so far.</p>
            )}
          </Section>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- decisions
/** Concept decision (renegotiate, comply, batch): local to the browser, demo data. */
function ConceptDecisionRow({ decision: d, onDrill, onMaterial }: { decision: Decision; onDrill: (t: DrillTarget) => void; onMaterial?: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const decided = !!useDecisions().verdicts[d.id];
  return (
    <article className="border-b border-line py-3 last:border-b-0">
      <div className="grid items-center gap-x-6 gap-y-2 md:grid-cols-[minmax(0,1fr)_auto_auto]">
        <div className={cx("min-w-0 transition-opacity", decided && "opacity-45")}>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <DecisionMeta decision={d} />
            <h3 className="text-[14px] font-medium text-ink">{d.title}</h3>
          </div>
          <p className="mt-0.5 text-[12.5px] leading-snug text-ink-2">{d.recommendation}</p>
          <div className="mt-1 flex flex-wrap items-center gap-x-4">
            <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className="font-mono text-[11px] text-muted underline underline-offset-2 hover:text-ink">
              {open ? "Hide diagnosis" : "Diagnosis"}
            </button>
            {onMaterial && d.material_id && (
              <button type="button" onClick={() => onMaterial(d.material_id!)} className="font-mono text-[11px] text-muted underline underline-offset-2 hover:text-ink">
                {materialName(d.material_id)} file →
              </button>
            )}
            {d.suppliers.slice(0, 3).map((s) => (
              <button key={s} type="button" onClick={() => onDrill({ type: "supplier", id: s })} className="font-mono text-[11px] text-muted underline underline-offset-2 hover:text-ink">
                {companyOf(s).short}
              </button>
            ))}
          </div>
        </div>
        <div className="md:text-right">
          <p className="figure text-[18px] text-ink">{d.at_stake_eur > 0 ? fmtEurCompact(d.at_stake_eur) : "—"}</p>
          <p className="text-[11px] text-muted">{d.kind === "renegotiate" ? "recoverable / 12 mo" : "at stake"}</p>
        </div>
        <DecisionActions decision={d} />
      </div>
      {open && (
        <div className="mt-4 border-l border-ink pl-5">
          <DecisionDetail decision={d} onDrill={onDrill} />
        </div>
      )}
    </article>
  );
}

function DecisionsScreen({ data, who, onDrill, onMaterial }: { data: PlanData; who: string; onDrill: (t: DrillTarget) => void; onMaterial: (id: string) => void }) {
  const props = [...data.proposals].sort((a, b) => Number(isOpen(b)) - Number(isOpen(a)) || effCost(b) - effCost(a));
  const pending = props.filter(isOpen);
  const ordered = props.filter((p) => p.purchase_order_id).length;
  const concept = DECISIONS.filter((d) => d.kind === "renegotiate" || d.kind === "comply"); // purchases (buy, batch) come from the plan above
  return (
    <div>
      <Headline
        label="Decisions · nothing is ordered without your approval"
        title={`${pending.length} ${pending.length === 1 ? "decision" : "decisions"} waiting for you`}
        figures={[
          { value: fmtEurCompact(pending.reduce((a, p) => a + effCost(p), 0)), label: "purchases awaiting approval", act: pending.length > 0 },
          { value: `${props.length - pending.length}/${props.length}`, label: "decided" },
          { value: ordered, label: "orders in the outbox" },
        ]}
      />
      <Section label={`Plan ${data.plan.plan_id} · purchase proposals`}>
        {props.map((p) => (
          <PlanProposal key={p.proposal_id} proposal={p} need={needOf(data.projections, p)} companyId={data.companyId} decidedBy={who} onMaterial={onMaterial} />
        ))}
      </Section>
      {concept.length > 0 && (
        <Section label={<>Supplier actions · illustrative concept<Demo /></>} aside="kept in this browser, nothing is sent" className="mt-8">
          {concept.map((d) => (
            <ConceptDecisionRow key={d.id} decision={d} onDrill={onDrill} onMaterial={onMaterial} />
          ))}
        </Section>
      )}
    </div>
  );
}
