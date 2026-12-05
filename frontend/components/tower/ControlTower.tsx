"use client";

// Control Tower: every ingredient × every risk dimension in one heat grid; the material file gathers
// stock vs need, supplier benchmark, market watch and agent indicators for one ingredient; the
// decisions list is the director's queue. Compact layout, Riskstral design system: tinted cells carry
// the risk level (Act / Watch), healthy cells stay neutral, columns are grouped by question.

import { useMemo, useState, type ReactNode } from "react";
import { MaterialFlowChart } from "@/components/charts/SupplyCharts";
import { LiveSignalList } from "@/components/events";
import { cx } from "@/components/ui";
import { companyOf } from "@/lib/intel/companies";
import { DECISIONS, VALUE, decisionsFor, indicatorsFor, scoresFor, signalsFor, type Decision, type SupplierScore } from "@/lib/intel/intel";
import { fmtEurCompact, fmtMonths, fmtPct, fmtQty } from "@/lib/format";
import { useLiveSignals, useMaterial, useMaterials, useSuppliers } from "@/lib/hooks";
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
  SupplierBench,
  useDecisions,
  type DrillTarget,
  type Level,
} from "./parts";

interface Row {
  m: MaterialSummary;
  cover: Level;
  price: { lvl: Level; pct: number | null };
  supply: { lvl: Level; worst: SupplierScore | null };
  premium: { lvl: Level; pct: number | null };
  market: { lvl: Level; n: number; eur: number };
  model: { lvl: Level; n: number };
  decisions: { lvl: Level; n: number; eur: number };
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
      cover: m.cover_months < 1 ? "act" : m.cover_months < 1.3 ? "watch" : "ok",
      price: { lvl: trend == null ? "na" : trend > 10 ? "act" : trend > 4 ? "watch" : "ok", pct: trend },
      supply: { lvl: !worst ? "na" : worst.grade === "D" || worst.grade === "E" ? "act" : worst.grade === "C" ? "watch" : "ok", worst },
      premium: { lvl: prem == null ? "na" : prem > 4 ? "act" : prem > 1.5 ? "watch" : "ok", pct: prem },
      market: { lvl: !sigs.length ? "ok" : sigs.some((s) => s.severity === "high") ? "act" : "watch", n: sigs.length, eur: sigs.reduce((a, s) => a + s.impact_eur, 0) },
      model: { lvl: inds.length ? "ok" : "na", n: inds.length },
      decisions: { lvl: !decs.length ? "ok" : decs.some((d) => d.severity === "high") ? "act" : "watch", n: decs.length, eur: decs.reduce((a, d) => a + d.at_stake_eur, 0) },
      score: 0,
      overall: "ok",
    };
    r.score = W[r.cover] * 3 + W[r.price.lvl] * 2 + W[r.supply.lvl] * 3 + W[r.premium.lvl] + W[r.market.lvl] * 2 + W[r.decisions.lvl] * 3;
    r.overall = r.score >= 25 ? "act" : r.score >= 18 ? "watch" : "ok";
    return r;
  });
}

/** The seven dimensions, grouped by the question they answer. Shared by the grid and the material file. */
const GROUPS = [
  { label: "Stock & price", cols: ["Cover", "Price outlook"] },
  { label: "Suppliers", cols: ["Weakest supplier", "Paid vs market"] },
  { label: "Agents", cols: ["Market signals", "Indicators"] },
  { label: "Action", cols: ["Decisions"] },
] as const;

function cells(r: Row): { lvl: Level; content: ReactNode }[] {
  return [
    { lvl: r.cover, content: fmtMonths(r.m.cover_months) },
    { lvl: r.price.lvl, content: r.price.pct == null ? "—" : fmtPct(r.price.pct, true) },
    {
      lvl: r.supply.lvl,
      content: r.supply.worst ? (
        <span className="inline-flex min-w-0 items-center gap-1.5">
          <Grade grade={r.supply.worst.grade} size="sm" />
          <span className="truncate font-sans">{r.supply.worst.company_short}</span>
        </span>
      ) : (
        "no import flow"
      ),
    },
    { lvl: r.premium.lvl, content: r.premium.pct == null ? "—" : fmtPct(r.premium.pct, true) },
    { lvl: r.market.lvl, content: r.market.n ? `${r.market.n} · ${fmtEurCompact(r.market.eur)}` : "quiet" },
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
    <div className="-mt-4">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-line">
        <nav aria-label="Control Tower" className="flex gap-6">
          <Tab active={screen === "grid"} onClick={() => setScreen("grid")}>
            Grid
          </Tab>
          <Tab active={screen === "material"} onClick={() => setScreen("material")}>
            {current?.m.name ?? "Material"} file
          </Tab>
          <Tab active={screen === "decisions"} onClick={() => setScreen("decisions")}>
            Decisions <span className={cx("ml-1 font-mono text-[11px]", open ? "text-act" : "text-muted")}>{open}</span>
          </Tab>
        </nav>
        <Legend />
      </div>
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
      className={cx("-mb-px border-b py-2.5 text-[13px] transition-colors", active ? "border-ink font-medium text-ink" : "border-transparent text-muted hover:text-ink")}
    >
      {children}
    </button>
  );
}

function Legend() {
  return (
    <div className="flex flex-wrap items-center gap-3 pb-1">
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
                {f.value}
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
function Grid({ rows, onOpen, onDecisions }: { rows: Row[]; onOpen: (id: string) => void; onDecisions: () => void }) {
  const act = rows.filter((r) => r.overall === "act");
  const live = useLiveSignals();
  return (
    <div>
      <Headline
        label="Control Tower · December 2026 · 6-month horizon"
        title={`${act.length} of ${rows.length} ingredients need a decision`}
        figures={[
          { value: fmtEurCompact(VALUE.exposure_eur), label: "cost of inaction", act: true },
          { value: fmtEurCompact(VALUE.renego_potential_eur), label: "recoverable by renegotiation" },
          { value: DECISIONS.length, label: "decisions waiting →", onClick: onDecisions },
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
              {GROUPS.flatMap((g) => g.cols).map((c) => (
                <th key={c} className="label px-2 py-1 text-left !text-[10.5px] font-normal">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.m.material_id} onClick={() => onOpen(r.m.material_id)} className="group cursor-pointer">
                <td className="border-b border-line px-2 py-1.5 group-hover:bg-paper-2">
                  <span className="flex items-center gap-2">
                    <Square level={r.overall} />
                    <span className="text-[13px] font-medium text-ink group-hover:underline">{r.m.name}</span>
                  </span>
                </td>
                {cells(r).map((c, i) => (
                  <td key={i} className={cx("max-w-[180px] truncate whitespace-nowrap px-2 py-1.5 font-mono tabular group-hover:brightness-[0.97]", CELL[c.lvl])}>
                    {c.content}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 max-w-5xl font-mono text-[10.5px] leading-relaxed text-muted">
        Cover from stock (act &lt; 1 month). Price outlook = highest P50 change over 6 months across suppliers. Weakest supplier = lowest reliability grade (fictional companies, behaviour from the Eurostat import flow of their country). Paid vs market =
        spend-weighted premium vs Eurostat unit value. Indicators = agent-found variables kept in the forecast.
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
          <p className="font-mono text-[12px] text-muted">Loading…</p>
        )}
      </Section>
    </div>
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
  const strip = cells(row);
  return (
    <div className="grid gap-6 lg:grid-cols-[180px_minmax(0,1fr)]">
      <aside className="min-w-0 lg:sticky lg:top-20 lg:self-start">
        {/* Below lg the picker is one scrolling row, so the file starts on the first screen. */}
        <ul className="flex overflow-x-auto border-t border-ink lg:block">
          {rows.map((r) => (
            <li key={r.m.material_id} className="shrink-0">
              <button
                type="button"
                onClick={() => onPick(r.m.material_id)}
                aria-current={r.m.material_id === id ? "true" : undefined}
                className={cx(
                  "flex w-full items-center gap-2 whitespace-nowrap border-b border-line px-2 py-2.5 text-left text-[12.5px] transition-colors lg:py-1.5",
                  r.m.material_id === id ? "bg-ink font-medium text-paper" : "text-ink-2 hover:bg-paper-2",
                )}
              >
                <Square level={r.overall} />
                <span className="truncate">{r.m.name}</span>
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
              {row.m.name}
            </h1>
            <p className="font-mono text-[11.5px] text-muted">
              need {fmtQty(row.m.need_horizon_p50, row.m.unit)} over 6 months · {sc.length} suppliers: {sc.map((s) => s.company_short).join(", ") || "none"}
            </p>
          </div>
          {/* Same cells as the grid row, labelled: the eye maps file ↔ grid at once. */}
          <div className="mt-3 grid grid-cols-2 gap-[3px] sm:grid-cols-4 xl:grid-cols-7">
            {GROUPS.flatMap((g) => g.cols).map((c, i) => (
              <div key={c} className={cx("min-w-0 px-2 py-1.5", CELL[strip[i].lvl])}>
                <p className="label !text-[10px] !text-current opacity-75">{c}</p>
                <p className="truncate font-mono text-[12px] tabular">{strip[i].content}</p>
              </div>
            ))}
          </div>
        </header>

        {decs.length > 0 && (
          <Section label={`Decide · ${decs.length}`}>
            {decs.map((d) => (
              <ProposalRow key={d.id} decision={d} onDrill={onDrill} />
            ))}
          </Section>
        )}

        <div className="grid gap-6 xl:grid-cols-[5fr_7fr]">
          <Section label="Stock vs need · with open orders">
            {data ? <MaterialFlowChart periods={data.weekly ?? data.monthly ?? []} unit={data.material.unit} height={210} /> : <p className="font-mono text-[12px] text-muted">Loading…</p>}
          </Section>
          <Section label="Supplier benchmark" aside={<span className="font-mono text-[10.5px]">fictional companies · Eurostat behaviour</span>}>
            <SupplierBench materialId={id} onSelect={(x) => onDrill({ type: "supplier", id: x })} />
          </Section>
          <Section label={`Market watch · ${sigs.length}`}>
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
          <Section label={`Indicators in its forecast · ${inds.length}`}>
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
/** Compact proposal row: meta + title + recommendation | amount | actions; diagnosis unfolds below. */
function ProposalRow({ decision: d, onDrill, onMaterial }: { decision: Decision; onDrill: (t: DrillTarget) => void; onMaterial?: (id: string) => void }) {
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
          <p className="text-[11px] text-muted">{d.kind === "renegotiate" ? "recoverable / 12 mo" : "cost of inaction"}</p>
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

function DecisionsScreen({ onDrill, onMaterial }: { onDrill: (t: DrillTarget) => void; onMaterial: (id: string) => void }) {
  const { verdicts } = useDecisions();
  const pending = DECISIONS.filter((d) => !verdicts[d.id]);
  const atStake = pending.filter((d) => d.kind !== "renegotiate").reduce((s, d) => s + d.at_stake_eur, 0);
  return (
    <div>
      <Headline
        label="Decisions · worst first · nothing is ordered without your approval"
        title={`${pending.length} ${pending.length === 1 ? "decision" : "decisions"} waiting for you`}
        figures={[
          { value: fmtEurCompact(atStake), label: "cost of inaction still open", act: atStake > 0 },
          { value: `${DECISIONS.length - pending.length}/${DECISIONS.length}`, label: "decided in this session" },
        ]}
      />
      <Section label="Queue">
        {DECISIONS.map((d) => (
          <ProposalRow key={d.id} decision={d} onDrill={onDrill} onMaterial={onMaterial} />
        ))}
      </Section>
    </div>
  );
}
