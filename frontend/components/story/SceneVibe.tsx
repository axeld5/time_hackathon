import { cx } from "@/components/ui";
import { TUNING, VIBE_RUN } from "@/lib/story/data";
import { appear, linePath, Panel, Tag, typed, type SceneProps } from "./kit";

// Scene 2 — Vibe tunes: a terminal replays real `./bp experiment` calls of run 8 (demand) with the scores they
// printed; the strip on the right plots each experiment's mean validation WAPE and the best so far.

const STEP = 1250; // one command + its output
const T0 = 900;
const FREEZE_AT = T0 + VIBE_RUN.lines.length * STEP + 300;

const f4 = (v: number) => v.toFixed(4);
const signed = (v: number) => (v === 0 ? "±0.0000" : `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(4)}`);

function cmd(vars: string, note: string) {
  return `./bp experiment --target demand --vars "${vars}" --note "${note}"`;
}

export function SceneVibe({ t }: SceneProps) {
  const visible = VIBE_RUN.lines.filter((_, i) => t >= T0 + i * STEP);
  const shownExp = visible.length ? visible[visible.length - 1].exp : 0;
  const freezeCmd = `./bp freeze --target demand --vars "${VIBE_RUN.freeze}" --why "${VIBE_RUN.why}"`;
  const freezeTyped = typed(freezeCmd, t, FREEZE_AT, 120);
  const frozen = freezeTyped.done && t > FREEZE_AT + 1500;

  // score strip: experiments revealed up to the one the terminal has reached
  const all = VIBE_RUN.all;
  const upto = frozen ? all.length : shownExp;
  const lo = 0.057;
  const hi = 0.068;
  const X = (i: number) => 24 + (i / (all.length - 1)) * 372;
  const Y = (v: number) => 20 + ((hi - v) / (hi - lo)) * 220;
  let best = Infinity;
  const bestPts: [number, number][] = [];
  all.slice(0, upto).forEach((v, i) => {
    best = Math.min(best, v);
    bestPts.push([X(i), Y(best)], [X(i + 1 < all.length ? i + 1 : i), Y(best)]);
  });

  return (
    <div className="grid h-full grid-cols-[minmax(0,1fr)_440px] gap-6">
      <Panel title="vibe · mistral-large-4 · bash only" aside={`run 8 · demand · ${VIBE_RUN.candidates} candidates seen`} className="min-h-0">
        <div className="flex h-full min-h-0 flex-col justify-end overflow-hidden bg-paper-2 px-4 py-3 font-mono text-[12.5px] leading-[1.55]">
          {VIBE_RUN.lines.map((l, i) => {
            const start = T0 + i * STEP;
            if (t < start) return null;
            const c = typed(cmd(l.vars, l.note), t, start, 160);
            const out = t >= start + 750;
            const isBest = l.wape === VIBE_RUN.frozen;
            return (
              <div key={l.exp} className="pb-1.5">
                <p className={cx("break-all text-ink-2", !c.done && "caret")}>
                  <span className="text-muted">$ </span>
                  {c.shown}
                </p>
                {out && (
                  <p className="text-ink" style={appear(t, start + 750, 250, 4)}>
                    <span className="text-muted">exp {String(l.exp).padStart(2, "0")} </span>
                    wape <span className={cx(isBest && "bg-ink px-1 text-paper")}>{f4(l.wape)}</span>
                    <span className="text-muted"> Δ </span>
                    <span>{signed(l.delta)}</span>
                    <span className="text-muted"> folds {l.folds}</span>
                  </p>
                )}
              </div>
            );
          })}
          {t >= FREEZE_AT && (
            <div className="pt-1">
              <p className={cx("break-all text-ink-2", !freezeTyped.done && "caret")}>
                <span className="text-muted">$ </span>
                {freezeTyped.shown}
              </p>
              {frozen && (
                <p className="text-ink" style={appear(t, FREEZE_AT + 1500, 300, 4)}>
                  frozen · demand = working_days_fr + de_biscuit_index · wape {f4(VIBE_RUN.frozen)} vs {f4(VIBE_RUN.baseline)} · tool audit: clean
                </p>
              )}
            </div>
          )}
        </div>
      </Panel>

      <div className="flex min-h-0 flex-col gap-5">
        <div style={appear(t, 400)}>
          <p className="label">Mean validation WAPE · folds {TUNING.folds.join(" · ")}</p>
          <svg viewBox="0 0 420 270" className="mt-2 w-full" aria-hidden>
            {[0.058, 0.06, 0.062, 0.064, 0.066].map((v) => (
              <g key={v}>
                <line x1={24} x2={400} y1={Y(v)} y2={Y(v)} stroke="var(--rule)" opacity={0.6} />
                <text x={0} y={Y(v) + 3} className="fill-[var(--muted)] font-mono text-[9px]">
                  {v.toFixed(3)}
                </text>
              </g>
            ))}
            <line x1={24} x2={400} y1={Y(VIBE_RUN.baseline)} y2={Y(VIBE_RUN.baseline)} stroke="var(--muted)" strokeDasharray="4 4" />
            <text x={400} y={Y(VIBE_RUN.baseline) - 5} textAnchor="end" className="fill-[var(--muted)] font-mono text-[9.5px]">
              history only {f4(VIBE_RUN.baseline)}
            </text>
            {bestPts.length > 1 && <path d={linePath(bestPts)} fill="none" stroke="var(--ink)" strokeWidth={2} />}
            {all.slice(0, upto).map((v, i) => (
              <rect
                key={i}
                x={X(i) - 3}
                y={Y(v) - 3}
                width={6}
                height={6}
                fill={v === VIBE_RUN.frozen ? "var(--ink)" : "var(--paper)"}
                stroke="var(--ink)"
                strokeWidth={1}
              />
            ))}
            <text x={24} y={262} className="fill-[var(--muted)] font-mono text-[9.5px]">
              experiment 1
            </text>
            <text x={400} y={262} textAnchor="end" className="fill-[var(--muted)] font-mono text-[9.5px]">
              25
            </text>
          </svg>
        </div>
        <div className="grid grid-cols-2 gap-4 border-t border-line pt-4" style={appear(t, FREEZE_AT + 1600)}>
          <div>
            <p className="figure text-[40px] text-ink">−11 %</p>
            <p className="text-[12.5px] text-ink-2">validation error vs history only, this run</p>
          </div>
          <div>
            <p className="figure text-[40px] text-ink">{TUNING.experiments}</p>
            <p className="text-[12.5px] text-ink-2">experiments over {TUNING.runs} runs, all traced</p>
          </div>
        </div>
        <div className="mt-auto flex flex-wrap gap-x-5 gap-y-2" style={appear(t, 1600)}>
          <Tag level="ink">holdout blocked in code</Tag>
          <Tag>no raw data, no database</Tag>
          <Tag>
            experiment {Math.max(1, upto)} / {VIBE_RUN.experiments}
          </Tag>
        </div>
      </div>
    </div>
  );
}
