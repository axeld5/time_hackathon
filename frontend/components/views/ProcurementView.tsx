"use client";

import Link from "next/link";
import { ProposalList } from "@/components/ProposalList";
import { Card, ErrorState, Loading, PageHeader, RiskBadge } from "@/components/ui";
import { fmtMonths, fmtQty } from "@/lib/format";
import { useMaterials, useProposals } from "@/lib/hooks";

export function ProcurementView() {
  const materials = useMaterials();
  const proposals = useProposals("all");

  return (
    <div className="space-y-6">
      <PageHeader
        title="Procurement"
        subtitle="Material needs derived from the demand forecast through the bill of materials, stocks, open orders and purchase proposals to review."
      />

      <Card title="Recipe ingredients" subtitle="Need over the forecast horizon; cover = months of P50 need covered by the current stock.">
        {materials.error ? (
          <ErrorState error={materials.error} onRetry={() => materials.mutate()} />
        ) : !materials.data ? (
          <Loading height={320} />
        ) : (
          <div className="-mx-4 overflow-x-auto sm:mx-0">
            <table className="tabular w-full min-w-[760px] text-left text-sm">
              <thead>
                <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
                  <th scope="col" className="px-4 py-2 font-medium sm:pl-0">Material</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Need P50</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Need P90</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Stock</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">On order</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Cover</th>
                  <th scope="col" className="px-3 py-2 font-medium">Risk</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Proposals</th>
                </tr>
              </thead>
              <tbody>
                {materials.data.map((m) => (
                  <tr key={m.material_id} className="border-b border-line last:border-0 hover:bg-bg/60">
                    <th scope="row" className="px-4 py-2.5 font-medium sm:pl-0">
                      <Link href={`/procurement/${m.material_id}`} className="text-ink hover:underline">
                        {m.name}
                      </Link>
                    </th>
                    <td className="px-3 py-2.5 text-right">{fmtQty(m.need_horizon_p50, m.unit)}</td>
                    <td className="px-3 py-2.5 text-right text-muted">{fmtQty(m.need_horizon_p90, m.unit)}</td>
                    <td className="px-3 py-2.5 text-right">{fmtQty(m.stock, m.unit)}</td>
                    <td className="px-3 py-2.5 text-right">{fmtQty(m.on_order, m.unit)}</td>
                    <td className={`px-3 py-2.5 text-right ${m.cover_months != null && m.cover_months < 1 ? "font-semibold text-act" : ""}`}>
                      {fmtMonths(m.cover_months)}
                    </td>
                    <td className="px-3 py-2.5">
                      <RiskBadge level={m.risk} prefix="" />
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      {m.pending_proposals > 0 ? (
                        <Link href={`/procurement/${m.material_id}#proposals`} className="font-medium text-ink-2 hover:underline">
                          {m.pending_proposals} pending
                        </Link>
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card id="proposals" title="Purchase proposals" subtitle="Each proposal is explained by Mistral Large 4 and traced in Langfuse. Approving orders nothing: execution writes to the outbox.">
        {proposals.error ? (
          <ErrorState error={proposals.error} onRetry={() => proposals.mutate()} />
        ) : !proposals.data ? (
          <Loading height={240} />
        ) : (
          <ProposalList proposals={proposals.data} />
        )}
      </Card>
    </div>
  );
}
