import { cx } from "@/components/ui";
import { HAZELNUT } from "@/lib/story/data";
import { appear, linePath, phase, slideIn, Tag, type SceneProps } from "./kit";

// Scene 6 — the planner: projected hazelnut stock without action falls through the P90 safety stock (Act),
// lead times decide who can deliver in time, the Georgian flow is cut to ×0.70 by the event, and three
// proposals bring the stock back above the line. Stock levels illustrative; the 25,960 → 18,170 kg cap is the
// backend's (reports/vibe_tuning_log.md, "Live plan").

const W = 560;
const H = 300;
const LO = -50;
const HI = 45;
const X = (i: number) => 50 + (i / (HAZELNUT.months.length - 1)) * (W - 80);
const Y = (v: number) => 16 + ((HI - v) / (HI - LO)) * (H - 50);

export function ScenePlan({ t }: SceneProps) {
  const noAction = HAZELNUT.stockNoAction;
  const planned = HAZELNUT.stockPlanned;
  const drawA = phase(t, 600, 2200, (x) => x);
  const drawB = phase(t, 9800, 1800, (x) => x);
  const cut = (vals: number[], p: number) => {
    const n = (vals.length - 1) * p;
    const pts: [number, number][] = [];
    for (let i = 0; i <= Math.floor(n); i++) pts.push([X(i), Y(vals[i])]);
    const f = n - Math.floor(n);
    if (f > 0 && Math.floor(n) + 1 < vals.length) {
      const i = Math.floor(n);
      pts.push([X(i + f), Y(vals[i] + (vals[i + 1] - vals[i]) * f)]);
    }
    return pts;
  };
  const breach = noAction.findIndex((v) => v < HAZELNUT.safety);

  return (
    <div className="grid h-full grid-cols-[minmax(0,1fr)_400px] gap-8">
      <div className="flex min-h-0 flex-col gap-6">
        <div style={appear(t, 0)}>
          <div className="flex items-baseline justify-between">
            <p className="label">Hazelnuts · projected stock (t) · Dec → May</p>
            <span className="font-mono text-[11px] text-muted">levels illustrative</span>
          </div>
          <svg viewBox={`0 0 ${W} ${H}`} className="mt-2 w-full" aria-hidden>
            <rect
              x={50}
              y={Y(HAZELNUT.safety)}
              width={W - 80}
              height={Y(LO) - Y(HAZELNUT.safety)}
              fill="var(--act-tint)"
              opacity={0.55 * phase(t, 2600, 600)}
            />
            <line x1={50} x2={W - 30} y1={Y(HAZELNUT.safety)} y2={Y(HAZELNUT.safety)} stroke="var(--ink)" strokeDasharray="4 4" />
            <text x={W - 30} y={Y(HAZELNUT.safety) - 6} textAnchor="end" className="fill-[var(--ink)] font-mono text-[10.5px]">
              P90 safety stock
            </text>
            <line x1={50} x2={W - 30} y1={Y(0)} y2={Y(0)} stroke="var(--rule)" />
            {HAZELNUT.months.map((m, i) => (
              <text key={m} x={X(i)} y={H - 8} textAnchor="middle" className="fill-[var(--muted)] font-mono text-[11px]">
                {m}
              </text>
            ))}
            <path d={linePath(cut(noAction, drawA))} fill="none" stroke="var(--muted)" strokeWidth={2} strokeDasharray="6 4" />
            {drawA >= 1 && (
              <text x={X(4)} y={Y(noAction[4]) + 18} className="fill-[var(--muted)] font-mono text-[10.5px]">
                no action
              </text>
            )}
            {breach > 0 && t > 2800 && (
              <g style={appear(t, 2800, 400, 0)}>
                <rect
                  x={X(breach) - 5}
                  y={Y(noAction[breach]) - 5}
                  width={10}
                  height={10}
                  fill="var(--act)"
                  className="beat"
                  style={{ transformBox: "fill-box", transformOrigin: "center" }}
                />
                <text
                  x={X(breach) + 10}
                  y={Y(noAction[breach]) + 4}
                  className="fill-[var(--act)] font-mono text-[11px] font-medium uppercase tracking-[0.05em]"
                >
                  Act · below safety stock in {HAZELNUT.months[breach]}
                </text>
              </g>
            )}
            {drawB > 0 && <path d={linePath(cut(planned, drawB))} fill="none" stroke="var(--ink)" strokeWidth={2.5} />}
            {drawB >= 1 && (
              <text x={X(5) - 4} y={Y(planned[5]) - 10} textAnchor="end" className="fill-[var(--ink)] font-mono text-[10.5px]">
                with the proposals
              </text>
            )}
          </svg>
        </div>

        <div style={appear(t, 3600)}>
          <p className="label">Who can deliver in time · lead time to Quimper</p>
          <ul className="mt-3 space-y-2.5">
            {HAZELNUT.suppliers.map((s, i) => (
              <li key={s.origin} className="grid grid-cols-[110px_minmax(0,1fr)_290px] items-center gap-3" style={appear(t, 3800 + i * 400, 400, 6)}>
                <span className="text-[13.5px] text-ink">{s.origin}</span>
                <span className="h-3 bg-canvas">
                  <span
                    className={cx("block h-full", s.level === "watch" ? "bg-watch" : "bg-ink")}
                    style={{ width: `${(s.lead / 45) * 100 * phase(t, 4000 + i * 400, 800)}%` }}
                  />
                </span>
                <span className="flex items-center gap-2 whitespace-nowrap font-mono text-[11.5px] text-ink-2">
                  {s.lead} days
                  {s.level === "watch" ? <Tag level="watch">{s.note}</Tag> : <span className="text-muted">· {s.note}</span>}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      <div className="flex flex-col justify-center gap-3">
        <p className="label" style={appear(t, 6000)}>
          Proposals · plan 2026-12 · nothing ordered yet
        </p>
        {HAZELNUT.proposals.map((p, i) => (
          <article key={i} className="border border-line bg-paper px-4 py-3" style={slideIn(t, 6400 + i * 900, 500, 30)}>
            <div className="flex items-center justify-between gap-3">
              <Tag level={i === 0 ? "watch" : "ink"}>{p.kind}</Tag>
              <span className="font-mono text-[11px] text-muted">{p.when}</span>
            </div>
            <p className="mt-1.5 text-[17px] font-medium tracking-[-0.01em] text-ink">
              {p.qty} · {p.from}
            </p>
            <p className="text-[12.5px] text-ink-2">{p.note}</p>
          </article>
        ))}
        <p className="mt-2 font-mono text-[11px] text-muted" style={appear(t, 9400)}>
          code, not a model: lead times · P90 · supplier reliability · event scenario
        </p>
      </div>
    </div>
  );
}
