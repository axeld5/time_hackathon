"use client";

import Link from "next/link";
import { BandMiniChart } from "@/components/charts/SupplyCharts";
import { MaterialFlowChart } from "@/components/charts/SupplyCharts";
import { SERIES } from "@/components/charts/common";
import { KpiTile } from "@/components/KpiTile";
import { ProposalList } from "@/components/ProposalList";
import { Card, ErrorState, Loading, PageHeader, RiskBadge } from "@/components/ui";
import { fmtDec1, fmtEur2, fmtPct, fmtQty } from "@/lib/format";
import { useMaterial } from "@/lib/hooks";
import { unitLabel } from "@/lib/reference";
import type { SupplierForecast } from "@/lib/types";

function SupplierPanel({ s, unit }: { s: SupplierForecast; unit: string }) {
  const p0 = s.price[0]?.p50;
  const pN = s.price.at(-1)?.p50;
  const trend = p0 && pN ? (pN / p0 - 1) * 100 : null;
  const fill = s.fill_rate[0]?.p50;
  return (
    <div className="rounded-lg border border-line p-3">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="font-medium text-ink">
          {s.name}
        </h3>
        <p className="text-xs text-muted">
          Délai nominal {s.nominal_lead_weeks} sem. · prix {fmtEur2(p0)} → {fmtEur2(pN)}/{unitLabel(unit)} ({fmtPct(trend, true)}) · taux de service actuel{" "}
          {fill != null ? fmtPct(fill * 100) : "—"}
        </p>
      </div>
      <div className="grid gap-3 md:grid-cols-3">
        <div>
          <p className="text-xs font-medium text-muted">Prix (€/{unitLabel(unit)}), P10–P90</p>
          <BandMiniChart data={s.price} kind="price" color={SERIES[0]} />
        </div>
        <div>
          <p className="text-xs font-medium text-muted">Retard de livraison (jours), P10–P90</p>
          <BandMiniChart data={s.delay_days} kind="delay" color={SERIES[1]} />
        </div>
        <div>
          <p className="text-xs font-medium text-muted">Taux de service (part livrée), P10–P90</p>
          <BandMiniChart data={s.fill_rate} kind="fill" color={SERIES[2]} />
        </div>
      </div>
    </div>
  );
}

export function MaterialView({ materialId }: { materialId: string }) {
  const { data, error, mutate } = useMaterial(materialId);

  return (
    <div className="space-y-6">
      <nav aria-label="Fil d'Ariane" className="text-sm text-muted">
        <Link href="/approvisionnement" className="hover:text-ink hover:underline">
          Approvisionnement
        </Link>{" "}
        / <span className="text-ink">{data?.material.name ?? materialId}</span>
      </nav>
      <PageHeader
        title={data?.material.name ?? materialId}
        subtitle="Besoin prévu, stock projeté et livraisons attendues ; prévisions Timestral du comportement de chaque fournisseur."
      >
        {data && <RiskBadge level={data.material.risk} />}
      </PageHeader>

      {error ? (
        <ErrorState error={error} onRetry={() => mutate()} />
      ) : !data ? (
        <Loading height={360} />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <KpiTile label="Stock actuel" value={fmtQty(data.material.stock, data.material.unit)} />
            <KpiTile label="En commande" value={fmtQty(data.material.on_order, data.material.unit)} />
            <KpiTile
              label="Couverture"
              value={`${fmtDec1(data.material.cover_weeks)} sem.`}
              detail="de besoin P50 couvertes par le stock"
              tone={data.material.cover_weeks < 2 ? "alert" : "default"}
            />
            <KpiTile
              label="Besoin sur l'horizon"
              value={fmtQty(data.material.need_horizon_p50, data.material.unit)}
              detail={`P90 : ${fmtQty(data.material.need_horizon_p90, data.material.unit)}`}
            />
          </div>

          <Card
            title={`Besoin vs stock projeté vs livraisons (${unitLabel(data.material.unit)}/semaine)`}
            subtitle="Stock projeté = stock actuel + livraisons attendues (commandes en cours et propositions approuvées) − besoin P50. Approuver une proposition met ce graphique à jour."
          >
            <MaterialFlowChart weekly={data.weekly} unit={data.material.unit} />
          </Card>

          <Card title="Prévisions fournisseurs" subtitle="Prix, retard et taux de service prévus par Timestral (bandes P10–P90).">
            <div className="space-y-4">
              {data.suppliers.map((s) => (
                <SupplierPanel key={s.supplier_id} s={s} unit={data.material.unit} />
              ))}
            </div>
          </Card>

          <Card id="propositions" title="Propositions d'achat">
            <ProposalList proposals={data.proposals} showMaterial={false} />
          </Card>
        </>
      )}
    </div>
  );
}
