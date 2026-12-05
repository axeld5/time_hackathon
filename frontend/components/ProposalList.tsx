"use client";

import { useState } from "react";
import { fmtEur, fmtInt } from "@/lib/format";
import type { Proposal } from "@/lib/types";
import { ProposalCard } from "./ProposalCard";
import { Tabs } from "./ui";

type Filter = "todo" | "pending" | "approved" | "rejected" | "all";

const FILTERS: { value: Filter; label: string; test: (p: Proposal) => boolean }[] = [
  { value: "todo", label: "À traiter", test: (p) => p.status !== "rejected" },
  { value: "pending", label: "En attente", test: (p) => p.status === "pending" },
  { value: "approved", label: "Approuvées / modifiées", test: (p) => p.status === "approved" || p.status === "modified" },
  { value: "rejected", label: "Refusées", test: (p) => p.status === "rejected" },
  { value: "all", label: "Toutes", test: () => true },
];

export function DeciderInput({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="whitespace-nowrap text-muted">Décideur</span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-44 rounded-md border border-line bg-surface px-2 py-1.5"
        aria-describedby="decider-help"
      />
      <span id="decider-help" className="sr-only">
        Nom enregistré avec chaque décision (decided_by)
      </span>
    </label>
  );
}

export function ProposalList({ proposals, showMaterial = true }: { proposals: Proposal[]; showMaterial?: boolean }) {
  const [filter, setFilter] = useState<Filter>("todo");
  const [decidedBy, setDecidedBy] = useState("Responsable achats");
  const f = FILTERS.find((x) => x.value === filter)!;
  const shown = proposals.filter(f.test);
  const pending = proposals.filter((p) => p.status === "pending");
  const pendingCost = pending.reduce((s, p) => s + p.expected_cost, 0);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs label="Filtrer les propositions" value={filter} onChange={setFilter} options={FILTERS.map(({ value, label }) => ({ value, label }))} />
        <DeciderInput value={decidedBy} onChange={setDecidedBy} />
      </div>
      <p className="text-sm text-muted">
        {fmtInt(pending.length)} proposition{pending.length > 1 ? "s" : ""} en attente · {fmtEur(pendingCost)} engagés si tout est approuvé. Rien
        n&apos;est commandé sans approbation humaine.
      </p>
      {shown.length === 0 ? (
        <p className="rounded-lg border border-dashed border-line p-6 text-center text-sm text-muted">Aucune proposition dans cette vue.</p>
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
