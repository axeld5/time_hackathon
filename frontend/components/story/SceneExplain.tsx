import { cx } from "@/components/ui";
import { EXPLANATION, H_RUN } from "@/lib/story/data";
import { appear, Tag, typed, type SceneProps } from "./kit";

// Scene 7 — Mistral Large 4 writes the explanation of the proposal, typed out, then the facts it cites light up.

const START = 1600;
const CPS = 38;

export function ProposalHead({ status = "pending" }: { status?: "pending" | "approved" }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <Tag level={status === "pending" ? "watch" : "ink"}>{status === "pending" ? "pending" : "approved"}</Tag>
        <Tag className="text-muted">event-adjusted</Tag>
        <h3 className="text-[22px] font-medium tracking-[-0.02em] text-ink">18,170 kg Hazelnuts</h3>
      </div>
      <div className="text-right">
        <p className="font-mono text-[12px] text-ink-2">Georgia flow · order Nov 2026 → delivery Dec 2026</p>
        <p className="font-mono text-[11px] text-muted">was 25,960 kg before the event</p>
      </div>
    </div>
  );
}

export function SceneExplain({ t }: SceneProps) {
  const text = typed(EXPLANATION, t, START, CPS);
  const doneAt = START + (EXPLANATION.length / CPS) * 1000;
  const cites = [
    { label: `H agent · verified event · ${H_RUN.live.announced}`, at: START + 900 },
    { label: `availability ${H_RUN.live.factor} → cap ${H_RUN.live.after}`, at: START + 4200 },
    { label: "lead time 6 days · Netherlands", at: START + 7600 },
    { label: "Timestral P90 need · safety stock", at: doneAt - 400 },
  ];
  return (
    <div className="grid h-full grid-cols-[minmax(0,1fr)_320px] gap-10">
      <div className="flex min-h-0 flex-col justify-center">
        <div className="border border-line bg-paper px-6 py-5" style={appear(t, 0)}>
          <ProposalHead />
          <div className="mt-5 border-l-2 border-ink pl-5">
            <p className="label" style={appear(t, 900)}>
              Why · written by Mistral Large 4
            </p>
            <p className={cx("mt-3 min-h-[8.5em] text-[20px] leading-[1.55] tracking-[-0.01em] text-ink", !text.done && t >= START && "caret")}>{text.shown}</p>
          </div>
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3" style={appear(t, doneAt + 200)}>
            <span className="font-mono text-[11.5px] text-muted">trace explain-hazelnuts · the buyer&apos;s decision will be attached to it</span>
            <span className="font-mono text-[11.5px] text-ink underline underline-offset-2">View Langfuse trace ↗</span>
          </div>
        </div>
      </div>
      <div className="flex flex-col justify-center gap-3">
        <p className="label" style={appear(t, 600)}>
          What it cites
        </p>
        {cites.map((c) => (
          <p
            key={c.label}
            className={cx(
              "border-l px-3 py-1.5 font-mono text-[12.5px] transition-colors",
              t >= c.at ? "border-ink bg-paper-2 text-ink" : "border-line text-muted-2",
            )}
            style={appear(t, 700, 400, 6)}
          >
            {c.label}
          </p>
        ))}
        <p className="mt-4 text-[13.5px] leading-snug text-ink-2" style={appear(t, doneAt + 600)}>
          The model explains; it does not choose the quantity. Every figure in the text comes from the plan.
        </p>
      </div>
    </div>
  );
}
