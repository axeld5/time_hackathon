"use client";

import Link from "next/link";
import { BandMiniChart } from "@/components/charts/SupplyCharts";
import { MaterialFlowChart } from "@/components/charts/SupplyCharts";
import { SERIES } from "@/components/charts/common";
import { MaterialEvents } from "@/components/events";
import { KpiTile } from "@/components/KpiTile";
import { ProposalList } from "@/components/ProposalList";
import { Card, ErrorState, Loading, PageHeader, RiskBadge } from "@/components/ui";
import { fmtEur2, fmtMonths, fmtPct, fmtQty, unitLabel } from "@/lib/format";
import { useMaterial } from "@/lib/hooks";
import type { SupplierForecast } from "@/lib/types";

function SupplierPanel({ s, unit }: { s: SupplierForecast; unit: string }) {
  const p0 = s.price[0]?.p50;
  const pN = s.price.at(-1)?.p50;
  const trend = p0 && pN ? (pN / p0 - 1) * 100 : null;
  const fill = s.fill_rate[0]?.p50;
  return (
    <div className="border border-line p-3">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="font-medium text-ink">
          {s.name}
        </h3>
        <p className="text-xs text-muted">
          Nominal lead time {s.nominal_lead_days} days · price {fmtEur2(p0)} → {fmtEur2(pN)}/{unitLabel(unit)} ({fmtPct(trend, true)}) · current fill rate{" "}
          {fill != null ? fmtPct(fill * 100) : "—"}
        </p>
      </div>
      <div className="grid gap-3 md:grid-cols-3">
        <div>
          <p className="text-xs font-medium text-muted">Price (€/{unitLabel(unit)}), P10–P90</p>
          <BandMiniChart data={s.price} kind="price" color={SERIES[0]} />
        </div>
        <div>
          <p className="text-xs font-medium text-muted">Delivery delay (days), P10–P90</p>
          <BandMiniChart data={s.delay_days} kind="delay" color={SERIES[1]} />
        </div>
        <div>
          <p className="text-xs font-medium text-muted">Fill rate (share delivered), P10–P90</p>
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
      <nav aria-label="Breadcrumb" className="text-sm text-muted">
        <Link href="/procurement" className="hover:text-ink hover:underline">
          Procurement
        </Link>{" "}
        / <span className="text-ink">{data?.material.name ?? materialId}</span>
      </nav>
      <PageHeader
        title={data?.material.name ?? materialId}
        subtitle="Forecast need, projected stock and expected deliveries per month; Timestral forecasts of each import origin's behaviour."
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
            <KpiTile label="Current stock" value={fmtQty(data.material.stock, data.material.unit)} />
            <KpiTile label="On order" value={fmtQty(data.material.on_order, data.material.unit)} />
            <KpiTile
              label="Cover"
              value={fmtMonths(data.material.cover_months)}
              detail="of P50 need covered by stock"
              // cover_months can be null (no need over the horizon): no alert then.
              tone={data.material.cover_months != null && data.material.cover_months < 1 ? "alert" : "default"}
            />
            <KpiTile
              label="Need over the horizon"
              value={fmtQty(data.material.need_horizon_p50, data.material.unit)}
              detail={`P90: ${fmtQty(data.material.need_horizon_p90, data.material.unit)}`}
            />
          </div>

          <Card
            title={`Need vs projected stock vs deliveries (${unitLabel(data.material.unit)}/month)`}
            subtitle="Projected stock = current stock + expected deliveries (open orders and approved proposals, discounted by the forecast fill rate) − P50 need. Approving a proposal updates this chart."
          >
            <MaterialFlowChart periods={data.weekly ?? data.monthly ?? []} unit={data.material.unit} />
          </Card>

          <Card title="Supplier forecasts" subtitle="Price, delay and fill rate forecast by Timestral for each import origin (P10–P90 bands).">
            {data.suppliers.length ? (
              <div className="space-y-4">
                {data.suppliers.map((s) => (
                  <SupplierPanel key={s.supplier_id} s={s} unit={data.material.unit} />
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted">No supplier forecast for this material.</p>
            )}
          </Card>

          <Card
            id="events"
            title="External events"
            subtitle="Found on the web by the H agent. An applied event adjusts the inputs of the live plan as a scenario (availability or price of the suppliers it hits); the Timestral forecasts above are unchanged."
          >
            <MaterialEvents
              events={data.events ?? []}
              supplierName={(id) => data.suppliers.find((s) => s.supplier_id === id)?.name ?? id}
            />
          </Card>

          <Card id="proposals" title="Purchase proposals">
            <ProposalList proposals={data.proposals} showMaterial={false} />
          </Card>
        </>
      )}
    </div>
  );
}
