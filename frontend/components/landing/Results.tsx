import { cx } from "@/components/ui";
import { RESULTS, RESULTS_TRACE, TUNING, type ResultRow } from "@/lib/story/data";
import { Reveal } from "./Reveal";

const METHODS: { key: keyof Pick<ResultRow, "naive" | "history" | "agents" | "events">; label: string }[] = [
  { key: "naive", label: "Seasonal naive" },
  { key: "history", label: "Timestral, history only" },
  { key: "agents", label: "+ Vibe's variables" },
  { key: "events", label: "+ verified events" },
];

const pct = (v: number) => `${(v * 100).toFixed(1)} %`;

/** Holdout scores from reports/backtests.csv, bars on one scale per target, the best method marked in words. */
export function Results() {
  return (
    <div className="grid gap-x-10 gap-y-12 lg:grid-cols-3">
      {RESULTS.map((r, k) => {
        const values = METHODS.map((m) => r[m.key]);
        const best = Math.min(...values.filter((v): v is number => v != null));
        const max = Math.max(...values.filter((v): v is number => v != null));
        return (
          <Reveal key={r.target} className="min-w-0 border-t border-ink pt-4">
            <div className="flex items-baseline justify-between gap-3">
              <h3 className="text-[20px] font-medium tracking-[-0.02em] text-ink">{r.label}</h3>
              <span className="font-mono text-[11px] text-muted">WAPE · lower is better</span>
            </div>
            <p className="mt-1 text-[13px] text-muted">{r.what}</p>
            <ul className="mt-5 space-y-3">
              {METHODS.map((m, i) => {
                const v = r[m.key];
                const isBest = v === best;
                return (
                  <li key={m.key}>
                    <div className="flex items-baseline justify-between gap-2 text-[12.5px]">
                      <span className={cx(isBest ? "font-medium text-ink" : "text-ink-2")}>{m.label}</span>
                      <span className="font-mono tabular text-ink">
                        {v == null ? <span className="text-muted">n/a</span> : pct(v)}
                        {isBest && <span className="ml-2 font-mono text-[10px] uppercase tracking-[0.08em] text-muted">best</span>}
                      </span>
                    </div>
                    <div className="mt-1 h-2 bg-canvas">
                      {v != null && (
                        <div
                          className={cx("grow-x h-full", isBest ? "bg-ink" : m.key === "naive" ? "bg-muted-2" : "bg-ok")}
                          style={{ width: `${(v / max) * 100}%`, transitionDelay: `${k * 120 + i * 90}ms` }}
                        />
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
            <p className={cx("mt-5 text-[13.5px] leading-snug", r.naiveWins ? "text-ink" : "text-ink-2")}>
              {r.naiveWins && (
                <span className="mr-2 font-mono text-[10.5px] uppercase tracking-[0.08em] text-ink underline underline-offset-4">Naive wins</span>
              )}
              {r.verdict}
            </p>
          </Reveal>
        );
      })}
      <p className="font-mono text-[11px] leading-relaxed text-muted lg:col-span-3">
        Holdout {TUNING.holdout}, never scored while tuning · Timestral-209M, history from 2015 · source reports/backtests.csv ·{" "}
        <a href={RESULTS_TRACE} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 hover:text-ink">
          Langfuse trace ↗
        </a>
      </p>
    </div>
  );
}
