"use client";

import { useState } from "react";
import { fmtEur, fmtInt } from "@/lib/format";
import type { Proposal } from "@/lib/types";
import { ProposalCard } from "./ProposalCard";
import { Tabs } from "./ui";

type Filter = "todo" | "pending" | "approved" | "rejected" | "all";

const FILTERS: { value: Filter; label: string; test: (p: Proposal) => boolean }[] = [
  { value: "todo", label: "To review", test: (p) => p.status !== "rejected" },
  { value: "pending", label: "Pending", test: (p) => p.status === "pending" },
  { value: "approved", label: "Approved / modified", test: (p) => p.status === "approved" || p.status === "modified" },
  { value: "rejected", label: "Rejected", test: (p) => p.status === "rejected" },
  { value: "all", label: "All", test: () => true },
];

export function DeciderInput({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="whitespace-nowrap text-muted">Decided by</span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-44 rounded-md border border-line bg-surface px-2 py-1.5"
        aria-describedby="decider-help"
      />
      <span id="decider-help" className="sr-only">
        Name recorded with each decision (decided_by)
      </span>
    </label>
  );
}

export function ProposalList({ proposals, showMaterial = true }: { proposals: Proposal[]; showMaterial?: boolean }) {
  const [filter, setFilter] = useState<Filter>("todo");
  const [decidedBy, setDecidedBy] = useState("Purchasing manager");
  const f = FILTERS.find((x) => x.value === filter)!;
  const shown = proposals.filter(f.test);
  const pending = proposals.filter((p) => p.status === "pending");
  const pendingCost = pending.reduce((s, p) => s + p.expected_cost, 0);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs label="Filter proposals" value={filter} onChange={setFilter} options={FILTERS.map(({ value, label }) => ({ value, label }))} />
        <DeciderInput value={decidedBy} onChange={setDecidedBy} />
      </div>
      <p className="text-sm text-muted">
        {fmtInt(pending.length)} pending proposal{pending.length === 1 ? "" : "s"} · {fmtEur(pendingCost)} committed if all are approved. Nothing
        is ordered without human approval.
      </p>
      {shown.length === 0 ? (
        <p className="rounded-lg border border-dashed border-line p-6 text-center text-sm text-muted">No proposals in this view.</p>
      ) : (
        <div className="grid gap-4 xl:grid-cols-2">
          {shown.map((p) => (
            <ProposalCard key={p.proposal_id} proposal={p} decidedBy={decidedBy} showMaterial={showMaterial} />
          ))}
        </div>
      )}
    </div>
  );
}
