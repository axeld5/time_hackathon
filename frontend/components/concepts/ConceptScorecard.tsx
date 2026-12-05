"use client";

// Concept 3 — Supplier Scorecard: who lets us down, why, and what a renegotiation is worth.

import { useMemo, useState } from "react";
import { cx } from "@/components/ui";
import { RENEGO_TARGETS, SCORES, SCORES_BY_ID, SIGNALS, type SupplierScore } from "@/lib/concepts/intel";
import { fmtEur2, fmtEurCompact } from "@/lib/format";
import { FilterBtn, SupplierLeague, UnreliableSpotlight } from "./screens";
import { Chip, DecisionProvider, DrillDrawer, Grade, Panel, Premium, RenegoBrief, ScoreReasons, SignalRow, SupplierBench, Trend, type DrillTarget } from "./shared";

type Screen = "league" | "bench" | "renego" | "watch";

export function ConceptScorecard() {
  return (
    <DecisionProvider>
      <Scorecard />
    </DecisionProvider>
  );
}

function Scorecard() {
  const [screen, setScreen] = useState<Screen>("league");
  const [drill, setDrill] = useState<DrillTarget>(null);
  const below = SCORES.filter((s) => s.fill_12m < s.fill_contract * 0.9);
  const above = SCORES.filter((s) => s.price_vs_market_pct > 2);
  const recoverable = RENEGO_TARGETS.reduce((a, s) => a + s.renego_potential_eur, 0);
  const spend = SCORES.reduce((a, s) => a + s.spend_12m_eur, 0);
  const tabs: { id: Screen; label: string }[] = [
    { id: "league", label: "League table" },
    { id: "bench", label: "Benchmark" },
    { id: "renego", label: `Renegotiations · ${RENEGO_TARGETS.length}` },
    { id: "watch", label: "Supplier watch" },
  ];
  return (
    <div>
      <div className="mb-4 grid gap-3 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-end">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-caramel-700">Supplier follow-up · last 12 months · {SCORES.length} import flows · {fmtEurCompact(spend)} spend</p>
          <h1 className="text-2xl font-semibold tracking-tight text-navy-900">
            {below.length} suppliers deliver well below contract, {above.length} are paid above market
          </h1>
        </div>
        <div className="rounded-xl bg-good-bg px-4 py-2 text-right ring-1 ring-good-ink/20">
          <p className="text-[0.7rem] font-medium uppercase tracking-wide text-good-ink">Recoverable by renegotiation</p>
          <p className="text-2xl font-semibold text-good-ink">{fmtEurCompact(recoverable)}</p>
        </div>
      </div>
      <nav aria-label="Supplier Scorecard" className="mb-4 flex gap-0 overflow-x-auto border-b border-line">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setScreen(t.id)}
            aria-current={screen === t.id ? "page" : undefined}
            className={cx("-mb-px whitespace-nowrap border-b-2 px-4 py-2 text-sm font-medium", screen === t.id ? "border-navy-800 text-navy-900" : "border-transparent text-muted hover:text-ink")}
          >
            {t.label}
          </button>
        ))}
      </nav>
      {screen === "league" && (
        <div className="space-y-4">
          <div>
            <p className="mb-2 text-sm font-semibold text-navy-900">Least reliable, and why</p>
            <UnreliableSpotlight onDrill={setDrill} />
          </div>
          <SupplierLeague onDrill={setDrill} />
        </div>
      )}
      {screen === "bench" && <BenchScreen onDrill={setDrill} />}
      {screen === "renego" && <RenegoScreen />}
      {screen === "watch" && <WatchScreen onDrill={setDrill} />}
      <DrillDrawer target={drill} onChange={setDrill} />
    </div>
  );
}

// ---------------------------------------------------------------- benchmark: quadrant + per material
function BenchScreen({ onDrill }: { onDrill: (t: DrillTarget) => void }) {
  const multi = useMemo(() => {
    const counts = new Map<string, number>();
    for (const s of SCORES) counts.set(s.material_id, (counts.get(s.material_id) ?? 0) + 1);
    return Array.from(counts.entries())
      .filter(([, n]) => n > 1)
      .map(([id]) => id);
  }, []);
  const [mat, setMat] = useState("hazelnuts");
  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,6fr)_minmax(0,5fr)]">
      <Panel title="Price vs reliability, all suppliers" subtitle="Right = we pay above the Eurostat import price for that origin; down = less reliable. Click a dot for the supplier file.">
        <Quadrant onSelect={(id) => onDrill({ type: "supplier", id })} />
      </Panel>
      <Panel title="Suppliers compared, one material">
        <div className="mb-3 flex flex-wrap gap-1">
          {multi.map((m) => (
            <FilterBtn key={m} active={mat === m} onClick={() => setMat(m)}>
              {SCORES.find((s) => s.material_id === m)?.material}
            </FilterBtn>
          ))}
        </div>
        <SupplierBench materialId={mat} onSelect={(id) => onDrill({ type: "supplier", id })} />
      </Panel>
    </div>
  );
}

function Quadrant({ onSelect }: { onSelect: (id: string) => void }) {
  const W = 560;
  const H = 360;
  const pad = { l: 40, r: 12, t: 12, b: 34 };
  const xMin = -4;
  const xMax = 8;
  const yMin = 50;
  const yMax = 106;
  const x = (v: number) => pad.l + ((Math.max(xMin, Math.min(xMax, v)) - xMin) / (xMax - xMin)) * (W - pad.l - pad.r);
  const y = (v: number) => pad.t + (1 - (Math.max(yMin, Math.min(yMax, v)) - yMin) / (yMax - yMin)) * (H - pad.t - pad.b);
  const maxSpend = Math.max(...SCORES.map((s) => s.spend_12m_eur));
  const [hover, setHover] = useState<SupplierScore | null>(null);
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Suppliers by price premium and reliability">
        <rect x={x(2)} y={y(85)} width={x(xMax) - x(2)} height={y(yMin) - y(85)} fill="#fbe4e3" opacity={0.6} />
        <rect x={x(xMin)} y={y(85)} width={x(2) - x(xMin)} height={y(yMin) - y(85)} fill="#fcf0d4" opacity={0.6} />
        <rect x={x(2)} y={y(yMax)} width={x(xMax) - x(2)} height={y(85) - y(yMax)} fill="#edf2f9" opacity={0.8} />
        <text x={x(xMax) - 6} y={y(85) + 16} textAnchor="end" fontSize={11} fontWeight={600} fill="#ac2224">
          Renegotiate or exit
        </text>
        <text x={x(xMin) + 6} y={y(85) + 16} fontSize={11} fontWeight={600} fill="#7f5200">
          Secure supply
        </text>
        <text x={x(xMax) - 6} y={y(yMax) + 14} textAnchor="end" fontSize={11} fontWeight={600} fill="#1b3f6f">
          Negotiate price
        </text>
        <text x={x(xMin) + 6} y={y(yMax) + 14} fontSize={11} fontWeight={600} fill="#1d6b2a">
          Strategic partners
        </text>
        {[-4, -2, 0, 2, 4, 6, 8].map((v) => (
          <g key={v}>
            <line x1={x(v)} x2={x(v)} y1={pad.t} y2={H - pad.b} stroke="var(--grid)" />
            <text x={x(v)} y={H - pad.b + 14} textAnchor="middle" fontSize={10} fill="var(--muted)">
              {v > 0 ? `+${v}` : v}%
            </text>
          </g>
        ))}
        {[50, 60, 70, 80, 90, 100].map((v) => (
          <g key={v}>
            <line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} stroke="var(--grid)" />
            <text x={pad.l - 6} y={y(v) + 3} textAnchor="end" fontSize={10} fill="var(--muted)">
              {v}
            </text>
          </g>
        ))}
        <text x={(W + pad.l) / 2} y={H - 4} textAnchor="middle" fontSize={10} fill="var(--muted)">
          Price vs market (Eurostat import unit value)
        </text>
        <text x={10} y={H / 2} fontSize={10} fill="var(--muted)" transform={`rotate(-90 10 ${H / 2})`} textAnchor="middle">
          Reliability score
        </text>
        {SCORES.map((s) => {
          const r = 4 + Math.sqrt(s.spend_12m_eur / maxSpend) * 14;
          const bad = s.grade === "D" || s.grade === "E";
          return (
            <circle
              key={s.supplier_id}
              cx={x(s.price_vs_market_pct)}
              cy={y(s.reliability)}
              r={r}
              fill={bad ? "#ac2224" : s.grade === "C" ? "#c98a00" : "#24508a"}
              fillOpacity={0.7}
              stroke="#fff"
              strokeWidth={1.5}
              className="cursor-pointer"
              onMouseEnter={() => setHover(s)}
              onMouseLeave={() => setHover(null)}
              onClick={() => onSelect(s.supplier_id)}
            >
              <title>{s.short}</title>
            </circle>
          );
        })}
        {SCORES.filter((s) => s.grade !== "A" || s.price_vs_market_pct > 4).map((s) => (
          <text key={s.supplier_id} x={x(s.price_vs_market_pct) + 9} y={y(s.reliability) + 3} fontSize={10} fill="var(--ink)">
            {s.company_short}
          </text>
        ))}
      </svg>
      {hover && (
        <div className="pointer-events-none absolute left-12 top-2 rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow">
          <p className="font-semibold text-navy-900">{hover.company}</p>
          <p className="text-muted">{hover.origin}</p>
          <p className="text-muted">
            Score {hover.reliability} · {Math.round(hover.fill_12m * 100)}% delivered · {fmtEur2(hover.price_eur_kg)}/kg ({hover.price_vs_market_pct > 0 ? "+" : ""}
            {hover.price_vs_market_pct}% vs market) · {fmtEurCompact(hover.spend_12m_eur)} spend
          </p>
        </div>
      )}
      <p className="text-[0.7rem] text-muted">Dot size = 12-month spend.</p>
    </div>
  );
}

// ---------------------------------------------------------------- renegotiation pipeline
type Stage = "to_open" | "in_progress" | "closed";
const STAGE_LABEL: Record<Stage, string> = { to_open: "To open", in_progress: "In progress", closed: "Closed" };

function RenegoScreen() {
  const [stages, setStages] = useState<Record<string, Stage>>({});
  const [sel, setSel] = useState(RENEGO_TARGETS[0]?.supplier_id ?? "");
  const stageOf = (id: string): Stage => stages[id] ?? "to_open";
  const current = SCORES_BY_ID[sel];
  const next: Record<Stage, Stage | null> = { to_open: "in_progress", in_progress: "closed", closed: null };
  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <div className="grid gap-3 sm:grid-cols-3 xl:grid-cols-1">
        {(Object.keys(STAGE_LABEL) as Stage[]).map((st) => {
          const items = RENEGO_TARGETS.filter((s) => stageOf(s.supplier_id) === st);
          return (
            <Panel key={st} title={`${STAGE_LABEL[st]} · ${items.length}`} subtitle={st === "to_open" ? `${fmtEurCompact(items.reduce((a, s) => a + s.renego_potential_eur, 0))} on the table` : undefined}>
              <div className="space-y-1.5">
                {items.map((s) => (
                  <button
                    key={s.supplier_id}
                    type="button"
                    onClick={() => setSel(s.supplier_id)}
                    className={cx("flex w-full items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-left text-sm", s.supplier_id === sel ? "border-navy-600 bg-navy-50" : "border-line hover:bg-bg")}
                  >
                    <span className="flex items-center gap-2">
                      <Grade grade={s.grade} size="sm" />
                      <span>
                        <span className="block leading-tight">{s.company}</span>
                        <span className="block text-[0.7rem] text-muted">{s.origin}</span>
                      </span>
                    </span>
                    <span className="font-semibold text-good-ink">{fmtEurCompact(s.renego_potential_eur)}</span>
                  </button>
                ))}
                {!items.length && <p className="text-xs text-muted">Empty.</p>}
              </div>
            </Panel>
          );
        })}
      </div>
      <Panel>
        {current && (
          <>
            <RenegoBrief score={current} />
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3">
              <Chip>Stage: {STAGE_LABEL[stageOf(current.supplier_id)]}</Chip>
              {next[stageOf(current.supplier_id)] && (
                <button
                  type="button"
                  onClick={() => setStages((s) => ({ ...s, [current.supplier_id]: next[stageOf(current.supplier_id)]! }))}
                  className="rounded-lg bg-caramel-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-[#74420f]"
                >
                  {stageOf(current.supplier_id) === "to_open" ? "Open the renegotiation" : "Mark as closed"}
                </button>
              )}
            </div>
          </>
        )}
      </Panel>
    </div>
  );
}

// ---------------------------------------------------------------- supplier watch (signals by supplier)
function WatchScreen({ onDrill }: { onDrill: (t: DrillTarget) => void }) {
  const rows = SCORES.map((s) => ({
    s,
    sigs: SIGNALS.filter((x) => x.materials.includes(s.material_id) && (x.countries.includes(s.country) || x.kind === "price")),
  }))
    .filter((r) => r.sigs.length)
    .sort((a, b) => a.s.reliability - b.s.reliability);
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">Market signals the agents tied to a specific supplier: what may change their performance next.</p>
      {rows.map(({ s, sigs }) => (
        <Panel key={s.supplier_id}>
          <div className="grid gap-4 lg:grid-cols-[280px_minmax(0,1fr)]">
            <button type="button" onClick={() => onDrill({ type: "supplier", id: s.supplier_id })} className="text-left">
              <span className="flex items-center gap-2">
                <Grade grade={s.grade} />
                <span>
                  <span className="block font-semibold text-navy-900">{s.company}</span>
                  <span className="block text-xs text-muted">
                    {s.origin} · {s.reliability}/100 · <Trend trend={s.trend} />
                  </span>
                </span>
              </span>
              <span className="mt-2 block text-xs text-muted">
                {Math.round(s.fill_12m * 100)}% delivered · <Premium pct={s.price_vs_market_pct} /> vs market
              </span>
              <span className="mt-2 block">
                <ScoreReasons score={s} />
              </span>
            </button>
            <div className="space-y-1">
              {sigs.map((x) => (
                <SignalRow key={x.id} signal={x} onClick={() => onDrill({ type: "signal", id: x.id })} />
              ))}
            </div>
          </div>
        </Panel>
      ))}
    </div>
  );
}
