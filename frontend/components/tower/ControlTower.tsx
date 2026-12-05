"use client";

// Control Tower: every ingredient × every risk dimension in one grid; the material file gathers
// stock vs need, supplier benchmark, market watch and agent indicators for one ingredient; the
// decisions list is the director's queue. Riskstral design system.

import { useMemo, useState, type ReactNode } from "react";
import { MaterialFlowChart } from "@/components/charts/SupplyCharts";
import { cx } from "@/components/ui";
import { companyOf } from "@/lib/intel/companies";
import { DECISIONS, VALUE, decisionsFor, indicatorsFor, scoresFor, signalsFor, type Decision, type SupplierScore } from "@/lib/intel/intel";
import { fmtEurCompact, fmtMonths, fmtPct, fmtQty } from "@/lib/format";
import { useMaterial, useMaterials, useSuppliers } from "@/lib/hooks";
import { materialName } from "@/lib/reference";
import type { MaterialSummary, SupplierSummary } from "@/lib/types";
import {
  DecisionActions,
  DecisionDetail,
  DecisionMeta,
  DecisionProvider,
  DrillDrawer,
  Grade,
  IndicatorRow,
  Label,
  Section,
  SignalRow,
  Square,
  Stat,
  SupplierBench,
  useDecisions,
  type DrillTarget,
  type Level,
} from "./parts";

interface Cell {
  lvl: Level;
}
interface Row {
  m: MaterialSummary;
  cover: Cell;
  price: Cell & { pct: number | null };
  supply: Cell & { worst: SupplierScore | null };
  premium: Cell & { pct: number | null };
  market: Cell & { n: number; eur: number };
  model: Cell & { n: number };
  decisions: Cell & { n: number; eur: number };
  score: number;
  overall: Level;
}

const W: Record<Level, number> = { na: 0, ok: 1, watch: 2, act: 3 };

function buildRows(materials: MaterialSummary[], suppliers: SupplierSummary[]): Row[] {
  return materials.map((m) => {
    const sc = scoresFor(m.material_id);
    const sup = suppliers.filter((s) => s.material_id === m.material_id);
    const trend = sup.length ? Math.max(...sup.map((s) => s.price_trend_pct)) : null;
    const worst = sc.length ? sc[sc.length - 1] : null;
    const spend = sc.reduce((a, s) => a + s.spend_12m_eur, 0);
    const prem = spend ? sc.reduce((a, s) => a + s.price_vs_market_pct * s.spend_12m_eur, 0) / spend : null;
    const sigs = signalsFor(m.material_id).filter((s) => s.effect === "threat" && s.status !== "dismissed");
    const inds = indicatorsFor(m.material_id).filter((i) => i.status === "kept");
    const decs = decisionsFor(m.material_id);
    const r: Row = {
      m,
      cover: { lvl: m.cover_months < 1 ? "act" : m.cover_months < 1.3 ? "watch" : "ok" },
      price: { lvl: trend == null ? "na" : trend > 10 ? "act" : trend > 4 ? "watch" : "ok", pct: trend },
      supply: { lvl: !worst ? "na" : worst.grade === "D" || worst.grade === "E" ? "act" : worst.grade === "C" ? "watch" : "ok", worst },
      premium: { lvl: prem == null ? "na" : prem > 4 ? "act" : prem > 1.5 ? "watch" : "ok", pct: prem },
      market: { lvl: !sigs.length ? "ok" : sigs.some((s) => s.severity === "high") ? "act" : "watch", n: sigs.length, eur: sigs.reduce((a, s) => a + s.impact_eur, 0) },
      model: { lvl: inds.length ? "ok" : "na", n: inds.length },
      decisions: { lvl: !decs.length ? "ok" : decs.some((d) => d.severity === "high") ? "act" : "watch", n: decs.length, eur: decs.reduce((a, d) => a + d.at_stake_eur, 0) },
      score: 0,
      overall: "ok",
    };
    r.score = W[r.cover.lvl] * 3 + W[r.price.lvl] * 2 + W[r.supply.lvl] * 3 + W[r.premium.lvl] + W[r.market.lvl] * 2 + W[r.decisions.lvl] * 3;
    r.overall = r.score >= 25 ? "act" : r.score >= 18 ? "watch" : "ok";
    return r;
  });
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
  const { data: materials } = useMaterials();
  const { data: sup } = useSuppliers();
  const { verdicts } = useDecisions();
  const [screen, setScreen] = useState<Screen>("grid");
  const [mat, setMat] = useState("hazelnuts");
  const [drill, setDrill] = useState<DrillTarget>(null);
  const rows = useMemo(() => (materials && sup ? buildRows(materials, sup.suppliers).sort((a, b) => b.score - a.score) : []), [materials, sup]);
  const open = DECISIONS.filter((d) => !verdicts[d.id]).length;
  const openMaterial = (id: string) => {
    setMat(id);
    setScreen("material");
    window.scrollTo({ top: 0 });
  };
  const current = rows.find((r) => r.m.material_id === mat);
  return (
    <div>
      <nav aria-label="Control Tower" className="mb-10 flex gap-6 border-b border-line">
        <Tab active={screen === "grid"} onClick={() => setScreen("grid")}>
          Grid
        </Tab>
        <Tab active={screen === "material"} onClick={() => setScreen("material")}>
          {current?.m.name ?? "Material"} file
        </Tab>
        <Tab active={screen === "decisions"} onClick={() => setScreen("decisions")}>
          Decisions <span className="ml-1 font-mono text-[11px] text-muted">{open}</span>
        </Tab>
      </nav>
      {!rows.length ? (
        <p className="font-mono text-[12px] text-muted">Loading…</p>
      ) : screen === "grid" ? (
        <Grid rows={rows} onOpen={openMaterial} onDecisions={() => setScreen("decisions")} />
      ) : screen === "material" && current ? (
        <MaterialFile row={current} rows={rows} onPick={setMat} onDrill={setDrill} />
      ) : (
        <DecisionsScreen onDrill={setDrill} onMaterial={openMaterial} />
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
      className={cx("-mb-px border-b pb-3 text-[14px] transition-colors", active ? "border-ink font-medium text-ink" : "border-transparent text-muted hover:text-ink")}
    >
      {children}
    </button>
  );
}

function Legend() {
  return (
    <div className="flex flex-wrap items-center gap-5">
      {(
        [
          ["act", "Act"],
          ["watch", "Watch"],
          ["ok", "OK"],
          ["na", "n/a"],
        ] as [Level, string][]
      ).map(([l, t]) => (
        <span key={t} className="inline-flex items-center gap-1.5">
          <Square level={l} />
          <Label>{t}</Label>
        </span>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- grid
const COLS = ["Cover", "Price outlook", "Weakest supplier", "Paid vs market", "Market signals", "Agent indicators", "Decisions"] as const;
const GRID_COLS = "grid-cols-[minmax(170px,1.3fr)_repeat(2,minmax(96px,0.8fr))_minmax(170px,1.3fr)_minmax(96px,0.8fr)_repeat(3,minmax(110px,0.9fr))]";

function Grid({ rows, onOpen, onDecisions }: { rows: Row[]; onOpen: (id: string) => void; onDecisions: () => void }) {
  const act = rows.filter((r) => r.overall === "act");
  return (
    <div className="space-y-12">
      <header className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-end">
        <div>
          <Label>Control Tower · December 2026 · 6-month horizon</Label>
          <h1 className="display mt-4 text-ink">
            {act.length} of {rows.length} ingredients
            <br />
            need a decision.
          </h1>
        </div>
        <div className="grid grid-cols-3 gap-10">
          <Stat size={32} value={fmtEurCompact(VALUE.exposure_eur)} label="cost of inaction" level="act" />
          <Stat size={32} value={fmtEurCompact(VALUE.renego_potential_eur)} label="recoverable by renegotiation" />
          <button type="button" onClick={onDecisions} className="text-left">
            <Stat size={32} value={DECISIONS.length} label={<span className="underline underline-offset-2">decisions waiting →</span>} />
          </button>
        </div>
      </header>

      <section className="border-t border-ink pt-3">
        <header className="mb-2 flex flex-wrap items-baseline justify-between gap-3">
          <h2 className="label">Ingredients × risk · worst first · click a row for its file</h2>
          <Legend />
        </header>
        <div className="-mx-1 overflow-x-auto px-1">
          <div className="min-w-[1080px]">
            <div className={cx("grid gap-4 border-b border-line py-2", GRID_COLS)}>
              <span className="label !text-[10.5px]">Ingredient</span>
              {COLS.map((c) => (
                <span key={c} className="label !text-[10.5px]">
                  {c}
                </span>
              ))}
            </div>
            {rows.map((r) => (
              <button
                key={r.m.material_id}
                type="button"
                onClick={() => onOpen(r.m.material_id)}
                className={cx("grid w-full items-center gap-4 border-b border-line py-3.5 text-left transition-colors hover:bg-paper-2", GRID_COLS)}
              >
                <span className="flex min-w-0 items-center gap-3">
                  <Square level={r.overall} size={10} />
                  <span className="truncate text-[15px] font-medium text-ink">{r.m.name}</span>
                </span>
                <GCell lvl={r.cover.lvl}>{fmtMonths(r.m.cover_months)}</GCell>
                <GCell lvl={r.price.lvl}>{r.price.pct == null ? "—" : fmtPct(r.price.pct, true)}</GCell>
                <GCell lvl={r.supply.lvl}>
                  {r.supply.worst ? (
                    <span className="flex min-w-0 items-center gap-2">
                      <Grade grade={r.supply.worst.grade} size="sm" />
                      <span className="truncate font-sans text-[13px]">{r.supply.worst.company_short}</span>
                    </span>
                  ) : (
                    "no import flow"
                  )}
                </GCell>
                <GCell lvl={r.premium.lvl}>{r.premium.pct == null ? "—" : fmtPct(r.premium.pct, true)}</GCell>
                <GCell lvl={r.market.lvl}>{r.market.n ? `${r.market.n} · ${fmtEurCompact(r.market.eur)}` : "quiet"}</GCell>
                <GCell lvl={r.model.lvl}>{r.model.n ? `${r.model.n} in model` : "history only"}</GCell>
                <GCell lvl={r.decisions.lvl}>{r.decisions.n ? `${r.decisions.n} · ${fmtEurCompact(r.decisions.eur)}` : "—"}</GCell>
              </button>
            ))}
          </div>
        </div>
        <p className="mt-4 max-w-4xl font-mono text-[11px] leading-relaxed text-muted">
          Cover from stock (act &lt; 1 month). Price outlook = highest P50 change over 6 months across suppliers. Weakest supplier = lowest reliability grade (fictional companies, behaviour from the Eurostat import flow of their country). Paid vs market =
          spend-weighted premium vs Eurostat unit value.
        </p>
      </section>
    </div>
  );
}

/** A grid cell: risk square + mono value; Act values are written in Act. Healthy cells stay quiet. */
function GCell({ lvl, children }: { lvl: Level; children: ReactNode }) {
  return (
    <span className={cx("flex min-w-0 items-center gap-2 font-mono text-[12px] tabular", lvl === "act" ? "text-act" : lvl === "na" ? "text-muted-2" : "text-ink")}>
      {lvl === "act" || lvl === "watch" ? <Square level={lvl} /> : <span aria-hidden className="inline-block w-2 shrink-0" />}
      <span className="min-w-0 truncate">{children}</span>
    </span>
  );
}

// ---------------------------------------------------------------- material file
function MaterialFile({ row, rows, onPick, onDrill }: { row: Row; rows: Row[]; onPick: (id: string) => void; onDrill: (t: DrillTarget) => void }) {
  const id = row.m.material_id;
  const { data } = useMaterial(id);
  const sigs = signalsFor(id);
  const inds = indicatorsFor(id);
  const decs = decisionsFor(id);
  const sc = scoresFor(id);
  const dims: [string, Level][] = [
    ["Cover", row.cover.lvl],
    ["Price", row.price.lvl],
    ["Suppliers", row.supply.lvl],
    ["Paid vs market", row.premium.lvl],
    ["Market", row.market.lvl],
    ["Indicators", row.model.lvl],
  ];
  return (
    <div className="grid gap-12 lg:grid-cols-[200px_minmax(0,1fr)]">
      <aside className="lg:sticky lg:top-24 lg:self-start">
        <Label className="mb-2 block">Ingredients</Label>
        <ul className="border-t border-line">
          {rows.map((r) => (
            <li key={r.m.material_id}>
              <button
                type="button"
                onClick={() => onPick(r.m.material_id)}
                aria-current={r.m.material_id === id ? "true" : undefined}
                className={cx(
                  "flex w-full items-center gap-2.5 border-b border-line py-2 pl-2 text-left text-[13px] transition-colors",
                  r.m.material_id === id ? "border-l-2 border-l-ink bg-paper-2 font-medium text-ink" : "text-ink-2 hover:bg-paper-2",
                )}
              >
                <Square level={r.overall} />
                <span className="truncate">{r.m.name}</span>
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <div className="min-w-0 space-y-14">
        <header>
          <span className="flex items-center gap-2">
            <Square level={row.overall} size={10} />
            <Label tone={row.overall === "act" ? "act" : undefined}>{row.overall === "act" ? "Act" : row.overall === "watch" ? "Watch" : "OK"} · material file</Label>
          </span>
          <h1 className="display mt-4 text-ink">{row.m.name}</h1>
          <p className="mt-3 font-mono text-[12px] text-muted">
            {sc.length} suppliers · {sc.map((s) => s.company_short).join(" · ") || "no import flow"}
          </p>
          <div className="mt-8 grid grid-cols-2 gap-8 border-t border-line pt-4 sm:grid-cols-4">
            <Stat size={32} value={fmtMonths(row.m.cover_months)} label="cover from stock" level={row.cover.lvl} />
            <Stat size={32} value={fmtQty(row.m.need_horizon_p50, row.m.unit)} label="need over 6 months (P50)" />
            <Stat size={32} value={row.decisions.eur ? fmtEurCompact(row.decisions.eur) : "—"} label="at stake in open decisions" level={row.decisions.lvl} />
            <Stat size={32} value={row.price.pct == null ? "—" : fmtPct(row.price.pct, true)} label="price outlook, 6 months" level={row.price.lvl} />
          </div>
          <div className="mt-6 flex flex-wrap gap-x-6 gap-y-2">
            {dims.map(([t, l]) => (
              <span key={t} className="inline-flex items-center gap-1.5">
                <Square level={l} />
                <Label tone={l === "act" ? "act" : undefined}>{t}</Label>
              </span>
            ))}
          </div>
        </header>

        {decs.length > 0 && (
          <Section label={`Decide · ${decs.length}`}>
            <div className="-mt-1">
              {decs.map((d) => (
                <ProposalRow key={d.id} decision={d} onDrill={onDrill} />
              ))}
            </div>
          </Section>
        )}

        <Section label="Stock vs need · projected with open orders">
          {data ? <MaterialFlowChart periods={data.weekly ?? data.monthly ?? []} unit={data.material.unit} height={280} /> : <p className="font-mono text-[12px] text-muted">Loading…</p>}
        </Section>

        <Section label="Supplier benchmark" aside="Fictional companies; behaviour from the real Eurostat import flow of their country">
          <SupplierBench materialId={id} onSelect={(x) => onDrill({ type: "supplier", id: x })} />
        </Section>

        <div className="grid gap-12 xl:grid-cols-2">
          <Section label={`Market watch · ${sigs.length}`}>
            {sigs.length ? (
              <div className="-mt-3">
                {sigs.map((s) => (
                  <SignalRow key={s.id} signal={s} onClick={() => onDrill({ type: "signal", id: s.id })} />
                ))}
              </div>
            ) : (
              <p className="text-[13px] text-muted">No signal on this ingredient this month.</p>
            )}
          </Section>
          <Section label={`Indicators in its forecast · ${inds.length}`}>
            {inds.length ? (
              <div className="-mt-3">
                {inds.map((i) => (
                  <IndicatorRow key={i.name} indicator={i} onClick={() => onDrill({ type: "indicator", id: i.name })} />
                ))}
              </div>
            ) : (
              <p className="text-[13px] text-muted">Forecast from history only: no external indicator has helped so far.</p>
            )}
          </Section>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- decisions
/** Proposal row: meta + title + recommendation | amount | actions; diagnosis unfolds below. */
function ProposalRow({ decision: d, onDrill, onMaterial }: { decision: Decision; onDrill: (t: DrillTarget) => void; onMaterial?: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const decided = !!useDecisions().verdicts[d.id];
  return (
    <article className="border-b border-line py-6">
      <div className="grid items-start gap-x-10 gap-y-4 md:grid-cols-[minmax(0,1fr)_auto_auto]">
        <div className={cx("min-w-0 transition-opacity", decided && "opacity-45")}>
          <DecisionMeta decision={d} />
          <h3 className="mt-2 text-[17px] font-medium leading-snug text-ink">{d.title}</h3>
          <p className="mt-1 max-w-3xl text-[14px] leading-relaxed text-ink-2">{d.recommendation}</p>
          <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1">
            <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className="font-mono text-[12px] text-muted underline underline-offset-2 hover:text-ink">
              {open ? "Hide diagnosis" : "Diagnosis"}
            </button>
            {onMaterial && d.material_id && (
              <button type="button" onClick={() => onMaterial(d.material_id!)} className="font-mono text-[12px] text-muted underline underline-offset-2 hover:text-ink">
                {materialName(d.material_id)} file →
              </button>
            )}
            {d.suppliers.slice(0, 3).map((s) => (
              <button key={s} type="button" onClick={() => onDrill({ type: "supplier", id: s })} className="font-mono text-[12px] text-muted underline underline-offset-2 hover:text-ink">
                {companyOf(s).short}
              </button>
            ))}
          </div>
        </div>
        <div className="md:text-right">
          <p className="figure text-[24px] text-ink">{d.at_stake_eur > 0 ? fmtEurCompact(d.at_stake_eur) : "—"}</p>
          <p className="mt-1 text-[12px] text-muted">{d.kind === "renegotiate" ? "recoverable / 12 mo" : "cost of inaction"}</p>
        </div>
        <div className="md:pt-1">
          <DecisionActions decision={d} />
        </div>
      </div>
      {open && (
        <div className="mt-8 border-l border-ink pl-6">
          <DecisionDetail decision={d} onDrill={onDrill} />
        </div>
      )}
    </article>
  );
}

function DecisionsScreen({ onDrill, onMaterial }: { onDrill: (t: DrillTarget) => void; onMaterial: (id: string) => void }) {
  const { verdicts } = useDecisions();
  const pending = DECISIONS.filter((d) => !verdicts[d.id]);
  const atStake = pending.filter((d) => d.kind !== "renegotiate").reduce((s, d) => s + d.at_stake_eur, 0);
  return (
    <div className="space-y-12">
      <header className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-end">
        <div>
          <Label>Decisions · worst first · nothing is ordered without your approval</Label>
          <h1 className="display mt-4 text-ink">
            {pending.length} {pending.length === 1 ? "decision" : "decisions"}
            <br />
            waiting for you.
          </h1>
        </div>
        <div className="grid grid-cols-2 gap-10">
          <Stat size={32} value={fmtEurCompact(atStake)} label="cost of inaction still open" level={atStake ? "act" : undefined} />
          <Stat size={32} value={`${DECISIONS.length - pending.length}/${DECISIONS.length}`} label="decided in this session" />
        </div>
      </header>
      <Section label="Queue">
        <div className="-mt-2">
          {DECISIONS.map((d) => (
            <ProposalRow key={d.id} decision={d} onDrill={onDrill} onMaterial={onMaterial} />
          ))}
        </div>
      </Section>
    </div>
  );
}
