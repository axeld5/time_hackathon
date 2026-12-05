"use client";

// One proposal of the published plan, with the human gate of the API: approve / modify / reject
// (POST .../decisions), then order (POST .../purchase-orders, sandbox outbox). Nothing is ordered without a decision.

import { useId, useState } from "react";
import { EventAdjustedBadge, ProposalEvents } from "@/components/events";
import { cx, ReasonBadge, TraceLink } from "@/components/ui";
import { contract } from "@/lib/contract/client";
import { useRefreshProposals } from "@/lib/contract/hooks";
import type { DecisionCreate, InventoryProjection, ProposalResource } from "@/lib/contract/types";
import { fmtEur2, fmtEurCompact, fmtPeriod, fmtQty } from "@/lib/format";
import { Label, Square, type Level } from "./parts";

const STATUS_LEVEL: Record<ProposalResource["status"], Level> = { pending: "watch", approved: "ok", modified: "ok", rejected: "na" };

export function PlanProposal({
  proposal: p,
  need,
  companyId,
  decidedBy,
  onMaterial,
}: {
  proposal: ProposalResource;
  /** The plan's inventory projection of this material for the delivery month, when the plan has one. */
  need?: InventoryProjection;
  companyId: string;
  decidedBy: string;
  onMaterial?: (id: string) => void;
}) {
  const refresh = useRefreshProposals();
  const [open, setOpen] = useState(false);
  const [modifying, setModifying] = useState(false);
  const [qty, setQty] = useState(String(p.qty_override ?? p.qty));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const qtyId = useId();

  const ordered = !!p.purchase_order_id;
  const effQty = p.status === "modified" && p.qty_override != null ? p.qty_override : p.qty;
  const effCost = effQty * p.expected_unit_price;
  const who = decidedBy.trim() || "Purchasing manager";

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      setModifying(false);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  const decide = (body: Omit<DecisionCreate, "decided_by">) => run(() => contract.decide(companyId, p.proposal_id, { ...body, decided_by: who }));
  const order = () => run(() => contract.order(companyId, p.proposal_id));

  const btn = "h-9 whitespace-nowrap px-4 text-[13px] font-medium transition-colors disabled:opacity-40";
  return (
    <article className="border-b border-line py-3 last:border-b-0">
      <div className="grid items-center gap-x-6 gap-y-2 md:grid-cols-[minmax(0,1fr)_auto_auto]">
        <div className={cx("min-w-0", p.status === "rejected" && "opacity-45")}>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="flex items-center gap-2">
              <Square level={STATUS_LEVEL[p.status]} />
              <Label tone="ink">{ordered ? "ordered" : p.status}</Label>
            </span>
            <ReasonBadge code={p.reason_code} />
            {p.event_adjusted && <EventAdjustedBadge />}
            <h3 className="text-[14px] font-medium text-ink">
              {fmtQty(effQty, p.unit)} {p.material_name}
            </h3>
          </div>
          <p className="mt-0.5 text-[12.5px] leading-snug text-ink-2">
            {p.supplier_name} · order {fmtPeriod(p.order_period)} → delivery {fmtPeriod(p.delivery_period)} · {fmtEur2(p.expected_unit_price)}/{p.unit}
            {p.status === "modified" && <span className="text-muted"> (proposed {fmtQty(p.qty, p.unit)})</span>}
          </p>
          {/* The plan's need in the delivery month: the range the order is read against, not another quantity to order.
              Left out on a forward buy, which is bought ahead for later months. */}
          {need && p.reason_code !== "forward_buy" && (
            <p className="mt-0.5 text-[12.5px] leading-snug text-ink-2">
              Need in {fmtPeriod(need.period)}: <span className="text-ink">{fmtQty(need.need_p50, need.unit)}</span> at the median,{" "}
              <span className="text-ink">{fmtQty(need.need_p90, need.unit)}</span> at P90
              {need.safety_stock > 0 && <> · safety stock {fmtQty(need.safety_stock, need.unit)}</>}
            </p>
          )}
          <div className="mt-1 flex flex-wrap items-center gap-x-4">
            <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className="font-mono text-[11px] text-muted underline underline-offset-2 hover:text-ink">
              {open ? "Hide explanation" : "Explanation"}
            </button>
            {onMaterial && (
              <button type="button" onClick={() => onMaterial(p.material_id)} className="font-mono text-[11px] text-muted underline underline-offset-2 hover:text-ink">
                {p.material_name} file →
              </button>
            )}
            {p.current_decision && (
              <span className="font-mono text-[11px] text-muted">
                {p.current_decision.decision} by {p.current_decision.decided_by}
              </span>
            )}
            {ordered && <span className="font-mono text-[11px] text-ink">{p.purchase_order_id} · outbox</span>}
          </div>
        </div>
        <div className="md:text-right">
          <p className="figure text-[18px] text-ink">{fmtEurCompact(effCost)}</p>
          <p className="text-[11px] text-muted">expected cost</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {ordered ? null : modifying ? (
            <form
              className="flex items-center gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                const n = Number(qty);
                if (n > 0) decide({ decision: "modified", quantity: n, comment: "" });
              }}
            >
              <label htmlFor={qtyId} className="sr-only">
                Quantity ({p.unit})
              </label>
              <input id={qtyId} type="number" min={0} step="any" value={qty} onChange={(e) => setQty(e.target.value)} className="h-9 w-28 border border-ink bg-paper px-2 font-mono text-[12px]" />
              <button type="submit" disabled={busy || !(Number(qty) > 0)} className={cx(btn, "bg-ink text-paper hover:bg-act")}>
                Confirm
              </button>
              <button type="button" onClick={() => setModifying(false)} className="h-9 px-2 font-mono text-[12px] text-muted underline underline-offset-2">
                Cancel
              </button>
            </form>
          ) : p.status === "pending" || p.status === "rejected" ? (
            <>
              <button type="button" disabled={busy} onClick={() => decide({ decision: "approved", comment: "" })} className={cx(btn, "bg-ink text-paper hover:bg-act")}>
                Approve
              </button>
              <button type="button" disabled={busy} onClick={() => setModifying(true)} className={cx(btn, "border border-ink text-ink hover:bg-paper-2")}>
                Modify
              </button>
              {p.status === "pending" && (
                <button type="button" disabled={busy} onClick={() => decide({ decision: "rejected", comment: "" })} className="h-9 px-2 font-mono text-[12px] text-muted underline underline-offset-2 hover:text-act">
                  Reject
                </button>
              )}
            </>
          ) : (
            <>
              <button type="button" disabled={busy} onClick={order} className={cx(btn, "bg-act text-paper hover:bg-ink")}>
                Order
              </button>
              <button type="button" disabled={busy} onClick={() => setModifying(true)} className="h-9 px-2 font-mono text-[12px] text-muted underline underline-offset-2 hover:text-ink">
                Modify
              </button>
              <button type="button" disabled={busy} onClick={() => decide({ decision: "rejected", comment: "" })} className="h-9 px-2 font-mono text-[12px] text-muted underline underline-offset-2 hover:text-act">
                Reject
              </button>
            </>
          )}
        </div>
      </div>
      {error && (
        <p role="alert" className="mt-2 font-mono text-[11.5px] text-act">
          {error}
        </p>
      )}
      {open && (
        <div className="mt-3 max-w-4xl border-l border-ink pl-5 text-[12.5px] leading-relaxed text-ink-2">
          <p>{p.explanation || "No explanation stored for this proposal."}</p>
          {p.event_adjusted && <ProposalEvents events={p.events} />}
          <div className="mt-2">
            <TraceLink href={p.langfuse_url} />
          </div>
        </div>
      )}
    </article>
  );
}
