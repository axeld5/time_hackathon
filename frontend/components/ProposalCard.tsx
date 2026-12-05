"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { api, executedOrders } from "@/lib/api";
import { fmtEur, fmtEur2, fmtPeriod, fmtQty, unitLabel } from "@/lib/format";
import { useRefreshAll } from "@/lib/hooks";
import type { Proposal } from "@/lib/types";
import { EventAdjustedBadge, ProposalEvents } from "./events";
import { Button, ReasonBadge, StatusBadge, TraceLink } from "./ui";

type Mode = "idle" | "modify" | "reject";

export function ProposalCard({ proposal, decidedBy, showMaterial = true }: { proposal: Proposal; decidedBy: string; showMaterial?: boolean }) {
  const p = proposal;
  const refreshAll = useRefreshAll();
  const [mode, setMode] = useState<Mode>("idle");
  const [qty, setQty] = useState<string>(String(p.qty_override ?? p.qty));
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [poId, setPoId] = useState<string | null>(() => executedOrders.get(p.proposal_id) ?? null);
  const ids = useId();

  const effectiveQty = p.status === "modified" && p.qty_override != null ? p.qty_override : p.qty;
  const effectiveCost = p.status === "modified" && p.qty_override != null ? p.qty_override * p.expected_unit_price : p.expected_cost;
  const canExecute = p.status === "approved" || p.status === "modified";
  const who = decidedBy.trim() || "Purchasing manager";

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      setMode("idle");
      setComment("");
      await refreshAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const approve = () => run(() => api.approveProposal(p.proposal_id, { decided_by: who, comment }));
  const reject = () => run(() => api.rejectProposal(p.proposal_id, { decided_by: who, comment }));
  const modify = () => {
    const n = Number(qty.replace(",", "."));
    if (!Number.isFinite(n) || n <= 0) {
      setError("Enter a positive quantity.");
      return;
    }
    return run(() => api.modifyProposal(p.proposal_id, { decided_by: who, qty: n, comment }));
  };
  const execute = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.executeProposal(p.proposal_id);
      executedOrders.set(p.proposal_id, res.po_id);
      setPoId(res.po_id);
      setConfirmOpen(false);
      await refreshAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setConfirmOpen(false);
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className="flex min-w-0 flex-col rounded-xl border border-line bg-surface p-4 shadow-sm" aria-labelledby={`${ids}-t`}>
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 id={`${ids}-t`} className="font-semibold text-ink">
            {showMaterial ? (
              <Link href={`/procurement/${p.material_id}`} className="hover:underline">
                {p.material_name}
              </Link>
            ) : (
              p.material_name
            )}{" "}
            <span className="font-normal text-muted">· {p.supplier_name}</span>
          </h3>
          <div className="mt-1 flex flex-wrap gap-1.5">
            <ReasonBadge code={p.reason_code} />
            <StatusBadge status={p.status} />
            {p.event_adjusted && <EventAdjustedBadge />}
          </div>
        </div>
        <div className="text-right">
          <p className="tabular text-lg font-semibold text-navy-900">{fmtQty(effectiveQty, p.unit)}</p>
          {p.status === "modified" && p.qty_override != null && (
            <p className="tabular text-xs text-muted line-through">{fmtQty(p.qty, p.unit)}</p>
          )}
        </div>
      </header>

      <dl className="tabular mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-xs text-muted">Order month</dt>
          <dd>{fmtPeriod(p.order_period)}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Delivery month</dt>
          <dd>{fmtPeriod(p.delivery_period)}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Expected price</dt>
          <dd>
            {fmtEur2(p.expected_unit_price)}/{unitLabel(p.unit)}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Expected cost</dt>
          <dd className="font-medium">{fmtEur(effectiveCost)}</dd>
        </div>
      </dl>

      <div className="mt-3 rounded-lg bg-caramel-50 p-3 text-sm">
        <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-caramel-700">Explanation (Mistral Large 4)</p>
        <p className="text-ink">{p.explanation}</p>
        {p.event_adjusted && <ProposalEvents events={p.events ?? []} />}
        <div className="mt-2">
          <TraceLink href={p.langfuse_url} />
        </div>
      </div>

      {error && (
        <p role="alert" className="mt-3 rounded-md bg-crit-bg px-3 py-2 text-sm text-crit-ink">
          {error}
        </p>
      )}

      {mode === "modify" && (
        <div className="mt-3 space-y-2 rounded-lg border border-line p-3">
          <label className="block text-sm">
            <span className="text-muted">New quantity ({unitLabel(p.unit)})</span>
            <input
              type="number"
              inputMode="decimal"
              min={0}
              step="any"
              value={qty}
              onChange={(e) => setQty(e.target.value)}
              className="tabular mt-1 w-full rounded-md border border-line px-2 py-1.5"
            />
          </label>
          <label className="block text-sm">
            <span className="text-muted">Comment (optional)</span>
            <input value={comment} onChange={(e) => setComment(e.target.value)} className="mt-1 w-full rounded-md border border-line px-2 py-1.5" />
          </label>
          <div className="flex flex-wrap gap-2">
            <Button onClick={modify} disabled={busy}>
              Confirm change
            </Button>
            <Button variant="ghost" onClick={() => setMode("idle")} disabled={busy}>
              Cancel
            </Button>
          </div>
        </div>
      )}

      {mode === "reject" && (
        <div className="mt-3 space-y-2 rounded-lg border border-crit-ink/25 p-3">
          <label className="block text-sm">
            <span className="text-muted">Reason for rejection</span>
            <textarea
              rows={2}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="E.g. stock already sufficient, origin to avoid…"
              className="mt-1 w-full rounded-md border border-line px-2 py-1.5"
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <Button variant="danger" onClick={reject} disabled={busy}>
              Confirm rejection
            </Button>
            <Button variant="ghost" onClick={() => setMode("idle")} disabled={busy}>
              Cancel
            </Button>
          </div>
        </div>
      )}

      <footer className="mt-auto flex flex-wrap items-center gap-2 pt-3">
        {p.status === "pending" && mode === "idle" && (
          <>
            <Button onClick={approve} disabled={busy}>
              Approve
            </Button>
            <Button variant="ghost" onClick={() => setMode("modify")} disabled={busy}>
              Modify
            </Button>
            <Button variant="danger" onClick={() => setMode("reject")} disabled={busy}>
              Reject
            </Button>
          </>
        )}
        {canExecute && !poId && (
          <Button variant="accent" onClick={() => setConfirmOpen(true)} disabled={busy}>
            Execute
          </Button>
        )}
        {poId && (
          <p className="text-sm text-good-ink">
            <span aria-hidden>✓</span> Written to the outbox — <span className="tabular font-medium">{poId}</span>
          </p>
        )}
        {p.status === "pending" && <p className="ml-auto text-xs text-muted">Can be executed once approved.</p>}
      </footer>

      {confirmOpen && (
        <ConfirmDialog
          title="Execute this order?"
          confirmLabel="Write to outbox"
          busy={busy}
          onCancel={() => setConfirmOpen(false)}
          onConfirm={execute}
        >
          <p>
            {fmtQty(effectiveQty, p.unit)} of {p.material_name.toLowerCase()} from {p.supplier_name}, delivery expected in {fmtPeriod(p.delivery_period)} (
            {fmtEur(effectiveCost)}).
          </p>
          <p className="mt-2 font-medium text-navy-900">No order is sent: this writes to the outbox.</p>
        </ConfirmDialog>
      )}
    </article>
  );
}

export function ConfirmDialog({
  title,
  children,
  confirmLabel,
  onConfirm,
  onCancel,
  busy,
}: {
  title: string;
  children: React.ReactNode;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  busy?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
    return () => d?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onCancel={(e) => {
        e.preventDefault();
        onCancel();
      }}
      className="m-auto w-[min(28rem,calc(100vw-2rem))] rounded-xl border border-line bg-surface p-5 text-sm text-ink shadow-xl backdrop:bg-navy-900/50"
    >
      <h2 id={id} className="mb-2 text-base font-semibold">
        {title}
      </h2>
      <div className="text-muted">{children}</div>
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        <Button variant="ghost" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
        <Button variant="accent" onClick={onConfirm} disabled={busy} autoFocus>
          {busy ? "Writing…" : confirmLabel}
        </Button>
      </div>
    </dialog>
  );
}
