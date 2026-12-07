import { cx } from "@/components/ui";
import { H_RUN } from "@/lib/story/data";
import { appear, Panel, phase, slideIn, Tag, typed, type SceneProps } from "./kit";

// Scene 3 — the H agent browses: a browser frame types its searches and reads a page; each find lands on a
// timeline as a dated event (announced → effect window). The rule: only verified events, announced before the
// decision, become covariates. Last, the live event that changes the current plan.

const STEP = 1900;
const T0 = 500;
const LIVE_AT = T0 + H_RUN.browse.length * STEP + 600;

// timeline from 2024-06 to 2026-12, in months
const M0 = 2024 * 12 + 5;
const SPAN = 23; // 2024-06 → 2026-05
const mIndex = (ym: string) => {
  const [y, m] = ym.split("-").map(Number);
  return y * 12 + (m - 1) - M0;
};
const X = (i: number) => `${(i / SPAN) * 100}%`;

export function SceneH({ t }: SceneProps) {
  const step = Math.min(H_RUN.browse.length - 1, Math.max(0, Math.floor((t - T0) / STEP)));
  const b = H_RUN.browse[step];
  const local = t - T0 - step * STEP;
  const query = typed(b.url, local, 0, 45);
  const reading = local > 900;

  return (
    <div className="grid h-full grid-cols-[440px_minmax(0,1fr)] gap-8">
      <Panel title="H agent · browser" aside={`discover --history · ${step + 1}/${H_RUN.browse.length}`} style={appear(t, 0)}>
        <div className="flex h-full flex-col">
          <div className="flex items-center gap-2 border-b border-line bg-paper-2 px-3 py-2 font-mono text-[12px]">
            <span aria-hidden className="text-muted">
              ⌕
            </span>
            <span className={cx("min-w-0 flex-1 truncate text-ink", !query.done && "caret")}>{query.shown}</span>
          </div>
          <div className="flex-1 space-y-2.5 px-4 py-4">
            {[86, 64, 92, 40, 78, 70, 55].map((w, i) => (
              <span key={`${step}-${i}`} aria-hidden className="block h-2 bg-canvas" style={{ width: `${w}%`, ...appear(local, 300 + i * 60, 300, 4) }} />
            ))}
            {reading && (
              <p className="border-l-2 border-ink bg-paper-2 px-3 py-2 text-[13px] leading-snug text-ink" style={appear(local, 900, 350, 6)}>
                {b.read}
              </p>
            )}
            {[72, 88, 60].map((w, i) => (
              <span key={`${step}-b${i}`} aria-hidden className="block h-2 bg-canvas" style={{ width: `${w}%`, ...appear(local, 700 + i * 60, 300, 4) }} />
            ))}
          </div>
          <div className="border-t border-line px-3 py-2 font-mono text-[11px] text-muted">
            computer use · reads pages · returns a dated signal with its source
          </div>
        </div>
      </Panel>

      <div className="flex min-h-0 flex-col">
        <div className="flex items-baseline justify-between" style={appear(t, 300)}>
          <p className="label">Dated events · ▪ announced, ▬ effect window</p>
          <p className="font-mono text-[11px] text-muted">┊ validation folds</p>
        </div>
        <div className="relative mt-3 flex-1">
          {/* year grid */}
          {["2025-01", "2026-01"].map((ym) => (
            <div key={ym} className="absolute bottom-0 top-0 border-l border-line" style={{ left: X(mIndex(ym)) }}>
              <span className="absolute -bottom-5 -translate-x-1/2 font-mono text-[10px] text-muted">{ym.slice(0, 4)}</span>
            </div>
          ))}
          {["2024-09", "2025-03", "2025-09"].map((ym) => (
            <div key={ym} className="absolute bottom-0 top-0 border-l border-dashed border-muted-2" style={{ left: X(mIndex(ym)), ...appear(t, 600) }} />
          ))}
          <ul className="relative space-y-3 pt-1">
            {H_RUN.events.map((e, i) => {
              const at = T0 + i * STEP + 1300;
              if (t < at - 200) return <li key={e.id} className="h-[46px]" />;
              const [from, to] = e.effect.split(" → ");
              const a = mIndex(e.announced.slice(0, 7));
              const s = mIndex(from);
              const en = mIndex(to);
              const grow = phase(t, at + 200, 700);
              return (
                <li key={e.id} className="relative h-[46px]" style={slideIn(t, at, 450)}>
                  <span className="absolute top-[22px] block h-2.5 w-2.5 -translate-x-1/2 bg-ink" style={{ left: X(a) }} />
                  <span className="absolute top-[25px] h-1 origin-left bg-ok" style={{ left: X(s), width: X((en - s) * grow) }} />
                  <span className="absolute left-0 top-0 whitespace-nowrap bg-paper pr-2 font-mono text-[11px] text-ink">
                    {e.id}
                    <span className="ml-2 text-muted">
                      {e.material} · announced {e.announced}
                    </span>
                    <span className="ml-2 uppercase tracking-[0.06em] text-ink">✓ verified</span>
                  </span>
                </li>
              );
            })}
          </ul>
          <p className="relative mt-4 inline-block bg-paper pr-2 font-mono text-[11px] text-muted" style={appear(t, T0 + 5 * STEP)}>
            {H_RUN.rejected} more rejected: the source page was dated more than 45 days after the announcement.
          </p>
        </div>

        <div className="mt-8 border-t border-ink pt-4" style={appear(t, LIVE_AT, 600)}>
          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <Tag level="watch">Watch · live plan</Tag>
            <h3 className="text-[22px] font-medium tracking-[-0.02em] text-ink">{H_RUN.live.title}</h3>
            <span className="font-mono text-[12px] text-muted">announced {H_RUN.live.announced}</span>
          </div>
          <p className="mt-2 text-[14px] text-ink-2">
            Verified and announced before the decision: the Georgian hazelnut flow is planned at <span className="font-mono text-ink">{H_RUN.live.factor}</span>{" "}
            availability. The planner will act on it in scene 6.
          </p>
        </div>
      </div>
    </div>
  );
}
