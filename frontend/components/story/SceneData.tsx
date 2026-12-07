import { cx } from "@/components/ui";
import { SOURCES, TUNING } from "@/lib/story/data";
import { appear, drawn, linePath, phase, rng, Tag, type SceneProps } from "./kit";

// Scene 1 — Data in: four kinds of series draw themselves (shapes illustrative), then the catalogue counts up.

const W = 520;
const H = 64;
const MONTHS = 132; // 2015-01 -> 2025-12

function series(seed: number, kind: string): [number, number][] {
  const r = rng(seed);
  let level = 0.5;
  return Array.from({ length: MONTHS }, (_, i) => {
    level += (r() - 0.5) * 0.06;
    level = Math.min(0.85, Math.max(0.15, level));
    const season = Math.sin((i / 12) * Math.PI * 2 + seed) * (kind === "company" ? 0.22 : 0.1);
    const shock = kind === "uv" && i > 108 ? (i - 108) * 0.012 : 0;
    const v = Math.min(0.98, Math.max(0.02, level + season + shock + (r() - 0.5) * 0.08));
    return [(i / (MONTHS - 1)) * W, H - v * H];
  });
}

const SHAPES = SOURCES.map((s) => series(s.seed, s.id));

export function SceneData({ t }: SceneProps) {
  const total = TUNING.catalogueParts.reduce((a, p) => a + p.n, 0);
  const count = Math.round(total * phase(t, 8200, 2600));
  return (
    <div className="grid h-full grid-cols-[minmax(0,1fr)_340px] gap-8">
      <div className="flex min-h-0 flex-col justify-center gap-5">
        {SOURCES.map((s, i) => {
          const start = 600 + i * 1700;
          const synthetic = s.id === "company";
          return (
            <div key={s.id} className="grid grid-cols-[200px_minmax(0,1fr)] items-center gap-6" style={appear(t, start - 300, 500)}>
              <div>
                <p className="text-[17px] font-medium tracking-[-0.02em] text-ink">{s.name}</p>
                <p className="font-mono text-[11px] text-muted">{s.unit}</p>
                <p className="mt-1 text-[12px] leading-snug text-ink-2">{s.detail}</p>
              </div>
              <svg
                viewBox={`0 0 ${W} ${H}`}
                className={cx("h-[76px] w-full overflow-visible border-b", synthetic ? "border-dashed border-muted-2" : "border-line")}
                preserveAspectRatio="none"
                aria-hidden
              >
                <path
                  d={linePath(SHAPES[i])}
                  pathLength={1}
                  fill="none"
                  stroke={synthetic ? "var(--muted)" : "var(--ink)"}
                  strokeWidth={1.5}
                  vectorEffect="non-scaling-stroke"
                  style={drawn(t, start, 1900)}
                />
              </svg>
            </div>
          );
        })}
        <p className="font-mono text-[11px] text-muted" style={appear(t, 7600)}>
          monthly · 2015-01 → today · shapes illustrative · dashed = synthetic company data
        </p>
      </div>

      <div className="flex flex-col justify-center" style={appear(t, 7800, 600)}>
        <Tag level="ink">ClickHouse · single source of truth</Tag>
        <p className="figure mt-4 text-[88px] leading-none text-ink tabular">{count}</p>
        <p className="mt-2 text-[15px] text-ink-2">public series in the catalogue the agents can search</p>
        <ul className="mt-6 border-t border-line">
          {TUNING.catalogueParts.map((p, i) => (
            <li key={p.key} className="flex items-baseline justify-between gap-3 border-b border-line py-2" style={appear(t, 8600 + i * 280, 400)}>
              <span className="font-mono text-[12px] text-ink">{p.key}</span>
              <span className="flex-1 text-[12.5px] text-muted">{p.label}</span>
              <span className="font-mono text-[13px] tabular text-ink">{Math.round(p.n * phase(t, 8600 + i * 280, 1400))}</span>
            </li>
          ))}
        </ul>
        <p className="mt-3 font-mono text-[11px] text-muted" style={appear(t, 10800)}>
          + {TUNING.importFlows} import flows to forecast: ingredient × origin
        </p>
      </div>
    </div>
  );
}
