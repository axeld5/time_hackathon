"use client";

// Concept 4 — Control Tower: every material × every risk dimension in one grid; the material file
// gathers all four value propositions for one ingredient.

import { useMemo, useState } from "react";
import { MaterialFlowChart } from "@/components/charts/SupplyCharts";
import { cx } from "@/components/ui";
import { DECISIONS, decisionsFor, indicatorsFor, scoresFor, signalsFor, type SupplierScore } from "@/lib/concepts/intel";
import { fmtEurCompact, fmtMonths, fmtPct, fmtQty } from "@/lib/format";
import { useMaterial, useMaterials, useSuppliers } from "@/lib/hooks";
import type { MaterialSummary, SupplierSummary } from "@/lib/types";
import { companyOf } from "@/lib/concepts/companies";
import { IndicatorRow } from "./screens";
import {
  Chip,
  DecisionActions,
  DecisionDetail,
  DecisionKind,
  DecisionProvider,
  DrillDrawer,
  Grade,
  Panel,
  Sev,
  SignalRow,
  SupplierBench,
  type DrillTarget,
} from "./shared";

type Level = 0 | 1 | 2 | 3; // n/a, ok, watch, act
const CELL: Record<Level, string> = {
  0: "bg-bg text-muted",
  1: "bg-good-bg text-good-ink",
  2: "bg-warn-bg text-warn-ink",
  3: "bg-crit-bg text-crit-ink font-semibold",
};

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
}

function buildRows(materials: MaterialSummary[], suppliers: SupplierSummary[]): Row[] {
  return materials.map((m) => {
    const sc = scoresFor(m.material_id);
    const sup = suppliers.filter((s) => s.material_id === m.material_id);
    const trend = sup.length ? Math.max(...sup.map((s) => s.price_trend_pct)) : null;
    const worst = sc.length ? sc[sc.length - 1] : null;
    const spend = sc.reduce((a, s) => a + s.spend_12m_eur, 0);
    const prem = spend ? sc.reduce((a, s) => a + s.price_vs_market_pct * s.spend_12m_eur, 0) / spend : null;
    const sigs = signalsFor(m.material_id).filter((s) => s.effect === "threat" && s.status !== "dismissed");
    const sigEur = sigs.reduce((a, s) => a + s.impact_eur, 0);
    const inds = indicatorsFor(m.material_id).filter((i) => i.status === "kept");
    const decs = decisionsFor(m.material_id);
    const decEur = decs.reduce((a, d) => a + d.at_stake_eur, 0);
    const row: Row = {
      m,
      cover: m.cover_months < 1 ? 3 : m.cover_months < 1.3 ? 2 : 1,
      price: { lvl: trend == null ? 0 : trend > 10 ? 3 : trend > 4 ? 2 : 1, pct: trend },
      supply: { lvl: !worst ? 0 : worst.grade === "D" || worst.grade === "E" ? 3 : worst.grade === "C" ? 2 : 1, worst },
      premium: { lvl: prem == null ? 0 : prem > 4 ? 3 : prem > 1.5 ? 2 : 1, pct: prem },
      market: { lvl: !sigs.length ? 1 : sigs.some((s) => s.severity === "high") ? 3 : 2, n: sigs.length, eur: sigEur },
      model: { lvl: inds.length ? 1 : 0, n: inds.length },
      decisions: { lvl: !decs.length ? 1 : decs.some((d) => d.severity === "high") ? 3 : 2, n: decs.length, eur: decEur },
      score: 0,
    };
    row.score = row.cover * 3 + row.price.lvl * 2 + row.supply.lvl * 3 + row.premium.lvl + row.market.lvl * 2 + row.decisions.lvl * 3;
    return row;
  });
}

export function ConceptTower() {
  return (
    <DecisionProvider>
      <Tower />
    </DecisionProvider>
  );
}

function Tower() {
  const { data: materials } = useMaterials();
  const { data: sup } = useSuppliers();
  const [screen, setScreen] = useState<"grid" | "material" | "decisions">("grid");
  const [mat, setMat] = useState("hazelnuts");
  const [drill, setDrill] = useState<DrillTarget>(null);
  const rows = useMemo(() => (materials && sup ? buildRows(materials, sup.suppliers).sort((a, b) => b.score - a.score) : []), [materials, sup]);
  const openMaterial = (id: string) => {
    setMat(id);
    setScreen("material");
  };
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <nav aria-label="Control Tower" className="flex items-center gap-1 text-sm">
          <Crumb active={screen === "grid"} onClick={() => setScreen("grid")}>
            ▦ Grid
          </Crumb>
          <span className="text-muted">/</span>
          <Crumb active={screen === "material"} onClick={() => setScreen("material")}>
            {rows.find((r) => r.m.material_id === mat)?.m.name ?? "Material"} file
          </Crumb>
          <span className="mx-2 h-4 w-px bg-line" />
          <Crumb active={screen === "decisions"} onClick={() => setScreen("decisions")}>
            Decisions · {DECISIONS.length}
          </Crumb>
        </nav>
        <Legend />
      </div>
      {!rows.length ? (
        <p className="text-sm text-muted">Loading…</p>
      ) : screen === "grid" ? (
        <Grid rows={rows} onOpen={openMaterial} />
      ) : screen === "material" ? (
        <MaterialFile id={mat} row={rows.find((r) => r.m.material_id === mat)!} rows={rows} onPick={setMat} onDrill={setDrill} />
      ) : (
        <DecisionsScreen onDrill={setDrill} onMaterial={openMaterial} />
      )}
      <DrillDrawer target={drill} onChange={setDrill} />
    </div>
  );
}

function Crumb({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" onClick={onClick} aria-current={active ? "page" : undefined} className={cx("rounded-md px-2 py-1 font-medium", active ? "bg-navy-800 text-white" : "text-navy-700 hover:bg-surface")}>
      {children}
    </button>
  );
}

function Legend() {
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
      {(
        [
          [1, "OK"],
          [2, "Watch"],
          [3, "Act"],
          [0, "n/a"],
        ] as [Level, string][]
      ).map(([l, t]) => (
        <span key={t} className="inline-flex items-center gap-1">
          <span className={cx("inline-block h-3 w-5 rounded", CELL[l])} />
          {t}
        </span>
      ))}
    </div>
  );
}

const COLS = ["Cover", "Price outlook", "Supplier reliability", "Paid vs market", "Market signals", "Agent indicators", "Decisions"] as const;

function Grid({ rows, onOpen }: { rows: Row[]; onOpen: (id: string) => void }) {
  const act = rows.filter((r) => r.score >= 25);
  return (
    <div className="space-y-3">
      <h1 className="text-2xl font-semibold tracking-tight text-navy-900">
        {act.length} of {rows.length} ingredients need attention
        <span className="ml-2 align-middle text-sm font-normal text-muted">sorted worst first · click a row for the material file</span>
      </h1>
      <div className="-mx-1 overflow-x-auto">
        <table className="w-full min-w-[980px] border-separate border-spacing-1 text-sm">
          <thead>
            <tr className="text-left text-[0.7rem] uppercase tracking-wide text-muted">
              <th className="px-2 font-medium">Ingredient</th>
              {COLS.map((c) => (
                <th key={c} className="px-2 text-center font-medium">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.m.material_id} onClick={() => onOpen(r.m.material_id)} className="group cursor-pointer">
                <td className="rounded-md bg-surface px-2 py-1.5 font-medium text-navy-900 ring-1 ring-line group-hover:ring-navy-600">{r.m.name}</td>
                <Cell lvl={r.cover}>{fmtMonths(r.m.cover_months)}</Cell>
                <Cell lvl={r.price.lvl}>{r.price.pct == null ? "—" : fmtPct(r.price.pct, true)}</Cell>
                <Cell lvl={r.supply.lvl}>
                  {r.supply.worst ? (
                    <span className="inline-flex items-center gap-1">
                      <Grade grade={r.supply.worst.grade} size="sm" /> {r.supply.worst.company_short}
                    </span>
                  ) : (
                    "no import flow"
                  )}
                </Cell>
                <Cell lvl={r.premium.lvl}>{r.premium.pct == null ? "—" : fmtPct(r.premium.pct, true)}</Cell>
                <Cell lvl={r.market.lvl}>{r.market.n ? `${r.market.n} · ${fmtEurCompact(r.market.eur)}` : "quiet"}</Cell>
                <Cell lvl={r.model.lvl}>{r.model.n ? `${r.model.n} in model` : "history only"}</Cell>
                <Cell lvl={r.decisions.lvl}>{r.decisions.n ? `${r.decisions.n} · ${fmtEurCompact(r.decisions.eur)}` : "—"}</Cell>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted">
        Cover from stock (act &lt; 1 month). Price outlook = highest P50 change over 6 months across suppliers. Reliability = worst supplier grade (fictional companies, behaviour from the Eurostat import flow of their country). Paid vs market = spend-weighted premium vs Eurostat unit value.
      </p>
    </div>
  );
}

function Cell({ lvl, children }: { lvl: Level; children: React.ReactNode }) {
  return <td className={cx("tabular whitespace-nowrap rounded-md px-2 py-1.5 text-center text-xs", CELL[lvl])}>{children}</td>;
}

function MaterialFile({ id, row, rows, onPick, onDrill }: { id: string; row: Row; rows: Row[]; onPick: (id: string) => void; onDrill: (t: DrillTarget) => void }) {
  const { data } = useMaterial(id);
  const sigs = signalsFor(id);
  const inds = indicatorsFor(id);
  const decs = decisionsFor(id);
  const [decOpen, setDecOpen] = useState<string | null>(null);
  return (
    <div className="grid gap-4 lg:grid-cols-[200px_minmax(0,1fr)]">
      <aside className="max-h-[70vh] overflow-y-auto rounded-xl border border-line bg-surface p-1 lg:sticky lg:top-16 lg:self-start">
        {rows.map((r) => (
          <button
            key={r.m.material_id}
            type="button"
            onClick={() => onPick(r.m.material_id)}
            className={cx("flex w-full items-center justify-between gap-2 rounded-md px-2 py-1.5 text-left text-sm", r.m.material_id === id ? "bg-navy-800 text-white" : "hover:bg-bg")}
          >
            <span className="truncate">{r.m.name}</span>
            <span aria-hidden className={cx("h-2 w-2 shrink-0 rounded-full", r.score >= 25 ? "bg-crit-ink" : r.score >= 18 ? "bg-[#c98a00]" : "bg-good-ink")} />
          </button>
        ))}
      </aside>
      <div className="min-w-0 space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-navy-900">{row.m.name}</h1>
            <p className="text-sm text-muted">
              Cover {fmtMonths(row.m.cover_months)} · need {fmtQty(row.m.need_horizon_p50, row.m.unit)} over 6 months · {scoresFor(id).length} suppliers: {scoresFor(id).map((s) => s.company_short).join(", ")}
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {COLS.map((c, i) => {
              const lvl = [row.cover, row.price.lvl, row.supply.lvl, row.premium.lvl, row.market.lvl, row.model.lvl, row.decisions.lvl][i];
              return (
                <span key={c} className={cx("rounded-md px-2 py-1 text-[0.7rem]", CELL[lvl])}>
                  {c}
                </span>
              );
            })}
          </div>
        </div>

        {decs.length > 0 && (
          <Panel title="Decide" subtitle="Recommended actions on this material">
            <div className="space-y-2">
              {decs.map((d) => (
                <div key={d.id} className="rounded-lg border border-line p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="flex flex-wrap items-center gap-2">
                      <Sev level={d.severity} />
                      <DecisionKind decision={d} />
                      <span className="font-medium text-navy-900">{d.title}</span>
                    </span>
                    <span className="flex items-center gap-2">
                      {d.at_stake_eur > 0 && <span className={cx("font-semibold", d.kind === "renegotiate" ? "text-good-ink" : "text-crit-ink")}>{fmtEurCompact(d.at_stake_eur)}</span>}
                      <button type="button" onClick={() => setDecOpen(decOpen === d.id ? null : d.id)} className="text-xs font-medium text-navy-600 underline underline-offset-2">
                        {decOpen === d.id ? "Hide diagnosis" : "Diagnosis"}
                      </button>
                    </span>
                  </div>
                  {decOpen === d.id ? (
                    <div className="mt-3 border-t border-line pt-3">
                      <DecisionDetail decision={d} onSignal={(x) => onDrill({ type: "signal", id: x })} onIndicator={(x) => onDrill({ type: "indicator", id: x })} onSupplier={(x) => onDrill({ type: "supplier", id: x })} />
                    </div>
                  ) : (
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm text-muted">{d.recommendation}</p>
                      <DecisionActions decision={d} compact />
                    </div>
                  )}
                </div>
              ))}
            </div>
          </Panel>
        )}

        <div className="grid gap-4 xl:grid-cols-2">
          <Panel title="Stock vs need" subtitle="Projected stock with open orders and approved proposals">
            {data ? <MaterialFlowChart periods={data.weekly ?? data.monthly ?? []} unit={data.material.unit} height={240} /> : <p className="text-sm text-muted">Loading…</p>}
          </Panel>
          <Panel title="Suppliers benchmark" subtitle="Fictional companies; their behaviour follows the real Eurostat import flow of their country.">
            <SupplierBench materialId={id} onSelect={(x) => onDrill({ type: "supplier", id: x })} />
          </Panel>
          <Panel title={`Market watch · ${sigs.length}`}>
            {sigs.length ? (
              <div className="space-y-1">
                {sigs.map((s) => (
                  <SignalRow key={s.id} signal={s} onClick={() => onDrill({ type: "signal", id: s.id })} />
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted">No signal on this ingredient this month.</p>
            )}
          </Panel>
          <Panel title={`Indicators in its forecast · ${inds.length}`}>
            {inds.length ? (
              <div className="space-y-1">
                {inds.map((i) => (
                  <IndicatorRow key={i.name} indicator={i} onClick={() => onDrill({ type: "indicator", id: i.name })} />
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted">Forecast from history only: no external indicator has helped so far.</p>
            )}
          </Panel>
        </div>
      </div>
    </div>
  );
}

function DecisionsScreen({ onDrill, onMaterial }: { onDrill: (t: DrillTarget) => void; onMaterial: (id: string) => void }) {
  return (
    <div className="space-y-2">
      {DECISIONS.map((d) => (
        <Panel key={d.id}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5">
                <Sev level={d.severity} />
                <DecisionKind decision={d} />
                {d.material_id && (
                  <button type="button" onClick={() => onMaterial(d.material_id!)}>
                    <Chip tone="navy">{scoresFor(d.material_id)[0]?.material ?? d.material_id} file →</Chip>
                  </button>
                )}
              </div>
              <p className="mt-1 font-semibold text-navy-900">{d.title}</p>
              <p className="text-sm text-muted">{d.recommendation}</p>
              <div className="mt-1 flex flex-wrap gap-1">
                {d.suppliers.slice(0, 3).map((s) => (
                  <button key={s} type="button" onClick={() => onDrill({ type: "supplier", id: s })} className="text-xs text-navy-600 underline underline-offset-2">
                    {companyOf(s).short}
                  </button>
                ))}
              </div>
            </div>
            <div className="flex items-center gap-3">
              {d.at_stake_eur > 0 && <span className={cx("text-lg font-semibold", d.kind === "renegotiate" ? "text-good-ink" : "text-crit-ink")}>{fmtEurCompact(d.at_stake_eur)}</span>}
              <DecisionActions decision={d} />
            </div>
          </div>
        </Panel>
      ))}
    </div>
  );
}
