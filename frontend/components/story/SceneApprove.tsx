import Link from "next/link";
import { cx } from "@/components/ui";
import { appear, phase, slideIn, Tag, type SceneProps } from "./kit";
import { ProposalHead } from "./SceneExplain";

// Scene 8 — the human gate: the buyer approves, the order lands in the purchase_orders outbox (nothing is sent),
// and the decision is attached to the explanation's trace. Ends on the call to action.

const PRESS = 2600;
const ORDER = 4600;
const END = 9800;

export function SceneApprove({ t }: SceneProps) {
  const approved = t >= PRESS + 250;
  const pressing = t >= PRESS - 400 && t < PRESS + 250;
  const ordered = t >= ORDER;
  const end = phase(t, END, 900);
  return (
    <div className="relative grid h-full grid-cols-[minmax(0,1fr)_380px] gap-10">
      <div className="flex min-h-0 flex-col justify-center gap-8" style={{ opacity: 1 - end }}>
        <div className="border border-line bg-paper px-6 py-5" style={appear(t, 0)}>
          <ProposalHead status={approved ? "approved" : "pending"} />
          <div className="mt-5 flex flex-wrap items-center justify-between gap-4 border-t border-line pt-4">
            <p className="text-[14px] text-ink-2">{approved ? "Approved by Purchasing manager · Nov 2026" : "Waiting for a decision"}</p>
            <div className="flex items-center gap-2">
              <span
                className={cx(
                  "inline-flex h-10 items-center px-5 text-[14px] font-medium transition-colors duration-200",
                  approved ? "border border-ink text-ink" : pressing ? "bg-act text-paper" : "bg-ink text-paper",
                )}
                style={pressing ? { transform: "scale(0.96)" } : undefined}
              >
                {approved ? "✓ Approved" : "Approve"}
              </span>
              <span className={cx("inline-flex h-10 items-center border border-ink px-5 text-[14px] font-medium text-ink", approved && "opacity-30")}>
                Modify
              </span>
              <span className={cx("px-2 font-mono text-[12px] text-muted underline underline-offset-2", approved && "opacity-30")}>Reject</span>
            </div>
          </div>
        </div>

        <div style={appear(t, ORDER - 600)}>
          <div className="flex items-baseline justify-between">
            <p className="label">purchase_orders · outbox · nothing is sent</p>
            <span className="font-mono text-[11px] text-muted">approved proposals only</span>
          </div>
          <table className="mt-2 w-full font-mono text-[12.5px]">
            <thead>
              <tr className="border-b border-ink text-left text-muted">
                {["order", "material", "qty", "origin", "delivery", "status"].map((h) => (
                  <th key={h} className="py-1.5 pr-4 font-normal">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr className="border-b border-line text-muted-2">
                <td className="py-2 pr-4">po-2026m11-010</td>
                <td className="pr-4">cane sugar</td>
                <td className="pr-4">—</td>
                <td className="pr-4">Germany</td>
                <td className="pr-4">Dec 2026</td>
                <td>outbox</td>
              </tr>
              {ordered && (
                <tr className="border-b border-line bg-paper-2 text-ink" style={slideIn(t, ORDER, 500, -30)}>
                  <td className="py-2 pr-4">po-2026m11-hzl</td>
                  <td className="pr-4">hazelnuts</td>
                  <td className="pr-4">18,170 kg</td>
                  <td className="pr-4">Georgia</td>
                  <td className="pr-4">Dec 2026</td>
                  <td>outbox</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="flex flex-col justify-center gap-4" style={{ opacity: 1 - end }}>
        <p className="label" style={appear(t, 6000)}>
          One trace, end to end
        </p>
        {[
          ["h-agent-discover", "Georgian crop damage, verified"],
          ["forecast:volume", "Timestral, Georgia flow ×0.70"],
          ["explain-hazelnuts", "Mistral Large 4"],
          ["decision: approved", "Purchasing manager"],
        ].map(([name, detail], i) => (
          <div key={name} className="flex items-baseline gap-3" style={slideIn(t, 6300 + i * 450, 400)}>
            <span className="font-mono text-[11px] text-muted" style={{ paddingLeft: i * 14 }}>
              └
            </span>
            <span className="font-mono text-[13px] text-ink">{name}</span>
            <span className="text-[12.5px] text-muted">{detail}</span>
          </div>
        ))}
      </div>

      {t >= END && (
        <div className="absolute inset-0 flex flex-col items-start justify-center" style={appear(t, END, 900, 24)}>
          <Tag level="ink">BiscuitPilot</Tag>
          <p className="mt-5 text-[104px] font-medium leading-[0.9] tracking-[-0.055em] text-ink">
            Forecast,
            <br />
            <span className="text-muted">then prescribe.</span>
          </p>
          <div className="mt-10 flex gap-3" style={appear(t, END + 700)}>
            <Link
              href="/control-tower"
              className="inline-flex h-12 items-center gap-2 bg-ink px-6 text-[15px] font-medium text-paper transition-colors hover:bg-act"
            >
              Open the Control Tower <span aria-hidden>→</span>
            </Link>
            <Link
              href="/"
              className="inline-flex h-12 items-center gap-2 border border-ink px-6 text-[15px] font-medium text-ink transition-colors hover:bg-paper-2"
            >
              Back to the start
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
