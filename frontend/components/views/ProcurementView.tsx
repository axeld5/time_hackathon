"use client";

import Link from "next/link";
import { ProposalList } from "@/components/ProposalList";
import { Card, ErrorState, Loading, PageHeader, RiskBadge } from "@/components/ui";
import { fmtDec1, fmtQty } from "@/lib/format";
import { useMaterials, useProposals } from "@/lib/hooks";

export function ProcurementView() {
  const materials = useMaterials();
  const proposals = useProposals("all");

  return (
    <div className="space-y-6">
      <PageHeader
        title="Approvisionnement"
        subtitle="Besoins en matières dérivés de la prévision de demande (nomenclature), stocks, commandes en cours et propositions d'achat à valider."
      />

      <Card title="Matières premières et emballages" subtitle="Besoin sur l'horizon de prévision ; couverture = semaines de besoin P50 couvertes par le stock actuel.">
        {materials.error ? (
          <ErrorState error={materials.error} onRetry={() => materials.mutate()} />
        ) : !materials.data ? (
          <Loading height={320} />
        ) : (
          <div className="-mx-4 overflow-x-auto sm:mx-0">
            <table className="tabular w-full min-w-[760px] text-left text-sm">
              <thead>
                <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
                  <th scope="col" className="px-4 py-2 font-medium sm:pl-0">Matière</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Besoin P50</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Besoin P90</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Stock</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">En commande</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Couverture</th>
                  <th scope="col" className="px-3 py-2 font-medium">Risque</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Propositions</th>
                </tr>
              </thead>
              <tbody>
                {materials.data.map((m) => (
                  <tr key={m.material_id} className="border-b border-line last:border-0 hover:bg-bg/60">
                    <th scope="row" className="px-4 py-2.5 font-medium sm:pl-0">
                      <Link href={`/approvisionnement/${m.material_id}`} className="text-navy-800 hover:underline">
                        {m.name}
                      </Link>
                    </th>
                    <td className="px-3 py-2.5 text-right">{fmtQty(m.need_horizon_p50, m.unit)}</td>
                    <td className="px-3 py-2.5 text-right text-muted">{fmtQty(m.need_horizon_p90, m.unit)}</td>
                    <td className="px-3 py-2.5 text-right">{fmtQty(m.stock, m.unit)}</td>
                    <td className="px-3 py-2.5 text-right">{fmtQty(m.on_order, m.unit)}</td>
                    <td className={`px-3 py-2.5 text-right ${m.cover_weeks < 2 ? "font-semibold text-crit-ink" : ""}`}>
                      {fmtDec1(m.cover_weeks)} sem.
                    </td>
                    <td className="px-3 py-2.5">
                      <RiskBadge level={m.risk} prefix="" />
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      {m.pending_proposals > 0 ? (
                        <Link href={`/approvisionnement/${m.material_id}#propositions`} className="font-medium text-caramel-700 hover:underline">
                          {m.pending_proposals} en attente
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

      <Card id="propositions" title="Propositions d'achat" subtitle="Chaque proposition est expliquée par Mistral Large 4 et tracée dans Langfuse. Approuver ne commande rien : l'exécution écrit dans l'outbox.">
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
