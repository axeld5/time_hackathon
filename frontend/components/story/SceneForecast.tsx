import { RESULTS, TUNING } from "@/lib/story/data";
import { appear, drawn, linePath, phase, rng, Tag, type SceneProps } from "./kit";

// Scene 4 — Timestral forecasts: history draws in, then the P10–P90 fan opens month by month, P50 in ink.
// The shape is illustrative; the scores on the right are the real holdout (reports/backtests.csv).

const W = 760;
const H = 420;
const HIST = 36;
const FUT = 6;
const X = (i: number) => 40 + (i / (HIST + FUT - 1)) * (W - 90);
const r = rng(42);
const hist = Array.from(
  { length: HIST },
  (_, i) => 6.2 + i * 0.045 + Math.sin((i / 12) * Math.PI * 2) * 0.35 + (r() - 0.5) * 0.35 + (i > 26 ? (i - 26) * 0.09 : 0),
);
const last = hist[HIST - 1];
const fut = Array.from({ length: FUT + 1 }, (_, k) => {
  const p50 = last + k * 0.16 + Math.sin(k * 0.8) * 0.05;
  const s = 0.22 * Math.sqrt(k) + k * 0.06;
  return { p50, p10: p50 - s, p90: p50 + s * 1.25 };
});
const LO = 5.2;
const HI = 10.2;
const Y = (v: number) => 20 + ((HI - v) / (HI - LO)) * (H - 70);

export function SceneForecast({ t }: SceneProps) {
  const open = phase(t, 3200, 3600, (x) => x); // fan opens month by month
  const k = open * FUT;
  const visible = fut.filter((_, i) => i <= Math.ceil(k));
  const pt = (i: number, key: "p10" | "p50" | "p90") => {
    const f = fut[i];
    const frac = i <= Math.floor(k) ? 1 : k - Math.floor(k);
    const prev = fut[Math.max(0, i - 1)];
    return [X(HIST - 1 + i - 1 + frac), Y(prev[key] + (f[key] - prev[key]) * frac)] as [number, number];
  };
  const edge = (key: "p10" | "p50" | "p90") => visible.map((_, i) => (i === 0 ? ([X(HIST - 1), Y(fut[0][key])] as [number, number]) : pt(i, key)));
  const band =
    visible.length > 1
      ? `${linePath(edge("p90"))} ${edge("p10")
          .reverse()
          .map(([x, y]) => `L${x.toFixed(1)},${y.toFixed(1)}`)
          .join(" ")} Z`
      : "";
  const price = RESULTS.find((x) => x.target === "price")!;
  const bars = [
    { label: "Seasonal naive", v: price.naive },
    { label: "Timestral, history only", v: price.history },
    { label: "+ Vibe's variables", v: price.agents },
  ];

  return (
    <div className="grid h-full grid-cols-[minmax(0,1fr)_360px] gap-8">
      <div className="flex min-h-0 flex-col" style={appear(t, 0)}>
        <div className="flex items-baseline justify-between">
          <p className="label">Import price of one flow · €/kg · illustrative shape</p>
          <Tag level="ink">Timestral-209M</Tag>
        </div>
        <svg viewBox={`0 0 ${W} ${H}`} className="mt-3 w-full flex-1" aria-hidden>
          {[6, 7, 8, 9, 10].map((v) => (
            <g key={v}>
              <line x1={40} x2={W - 30} y1={Y(v)} y2={Y(v)} stroke="var(--rule)" opacity={0.55} />
              <text x={30} y={Y(v) + 4} textAnchor="end" className="fill-[var(--muted)] font-mono text-[11px]">
                {v}
              </text>
            </g>
          ))}
          <line x1={X(HIST - 1)} x2={X(HIST - 1)} y1={10} y2={H - 40} stroke="var(--ink)" style={appear(t, 2600)} />
          <text x={X(HIST - 1) - 8} y={24} textAnchor="end" className="fill-[var(--muted)] font-mono text-[11px]" style={appear(t, 2600)}>
            decision · Dec 2026
          </text>
          <path d={linePath(hist.map((v, i) => [X(i), Y(v)]))} pathLength={1} fill="none" stroke="var(--ink)" strokeWidth={2} style={drawn(t, 300, 2400)} />
          {band && <path d={band} fill="var(--ink)" opacity={0.12} />}
          {visible.length > 1 && (
            <>
              <path d={linePath(edge("p90"))} fill="none" stroke="var(--muted)" strokeWidth={1.25} strokeDasharray="5 4" />
              <path d={linePath(edge("p10"))} fill="none" stroke="var(--muted)" strokeWidth={1.25} strokeDasharray="5 4" />
              <path d={linePath(edge("p50"))} fill="none" stroke="var(--ink)" strokeWidth={2.5} />
            </>
          )}
          {open >= 1 &&
            (["p90", "p50", "p10"] as const).map((q) => (
              <text
                key={q}
                x={X(HIST + FUT - 1) + 8}
                y={Y(fut[FUT][q]) + 4}
                className="fill-[var(--ink)] font-mono text-[11px] uppercase"
                style={appear(t, 6900)}
              >
                {q}
              </text>
            ))}
          {["2024", "2025", "2026"].map((y, i) => (
            <text key={y} x={X(i * 12 + 6)} y={H - 18} textAnchor="middle" className="fill-[var(--muted)] font-mono text-[11px]">
              {y}
            </text>
          ))}
          <text x={X(HIST + 2)} y={H - 18} textAnchor="middle" className="fill-[var(--ink)] font-mono text-[11px]" style={appear(t, 3400)}>
            next 6 months
          </text>
        </svg>
        <p className="mt-2 text-[14px] text-ink-2" style={appear(t, 7400)}>
          One fan per series: demand, and the volume and price of each of the {TUNING.importFlows} import flows. Purchases are sized on P90, not on the median.
        </p>
      </div>

      <div className="flex flex-col justify-center gap-6">
        <div style={appear(t, 8200)}>
          <p className="label">Holdout {TUNING.holdout} · price · WAPE</p>
          <ul className="mt-4 space-y-4">
            {bars.map((b, i) => (
              <li key={b.label}>
                <div className="flex justify-between text-[13px]">
                  <span className={i === 2 ? "font-medium text-ink" : "text-ink-2"}>{b.label}</span>
                  <span className="font-mono tabular text-ink">{(b.v * 100).toFixed(1)} %</span>
                </div>
                <div className="mt-1.5 h-2.5 bg-canvas">
                  <div
                    className={i === 2 ? "h-full bg-ink" : "h-full bg-muted-2"}
                    style={{ width: `${(b.v / price.naive) * 100 * phase(t, 8600 + i * 250, 900)}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        </div>
        <p className="figure text-[56px] leading-none text-ink" style={appear(t, 10200)}>
          −{Math.round((1 - price.agents / price.naive) * 100)} %
        </p>
        <p className="-mt-3 text-[14px] text-ink-2" style={appear(t, 10300)}>
          error on import prices vs last year&apos;s value. Volumes: −34 %. Demand: the naive wins (it is synthetic and repeats its year).
        </p>
      </div>
    </div>
  );
}
