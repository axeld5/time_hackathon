"use client";

import Link from "next/link";
import { ChannelStackChart, DemandTotalChart } from "@/components/charts/DemandCharts";
import { Linkified, LiveSignalList } from "@/components/events";
import { KpiTile } from "@/components/KpiTile";
import { Card, ErrorState, Loading, PageHeader, RiskBadge } from "@/components/ui";
import { fmtDate, fmtEurCompact, fmtInt, fmtPct, fmtPeriod, fmtPeriodRange } from "@/lib/format";
import { useDemand, useLiveSignals, useMaterialNames, useOverview } from "@/lib/hooks";

const LINKS = [
  { href: "/procurement", title: "Review purchases", text: "Approve, modify or reject proposals before they are written to the outbox." },
  { href: "/suppliers", title: "Suppliers", text: "Import origins on a map, price trends, delays and fill rates." },
  { href: "/backtest", title: "Backtest", text: "Frozen 6-month holdout (Christmas 2025): seasonal naive vs Timestral." },
  { href: "/experiments", title: "Vibe experiments", text: "Variables kept, dropped, or discovered by the H agent." },
];

export function OverviewView() {
  const { data, error, mutate } = useOverview();
  const demand = useDemand();
  const materialName = useMaterialNames();
  const live = useLiveSignals();

  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;

  const k = data?.kpis;
  const first = data?.demand_total[0]?.period;
  const last = data?.demand_total.at(-1)?.period;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Overview"
        subtitle={
          data ? (
            <>
              {data.product.name} · decision month {fmtPeriod(data.decision_period)} · {data.horizon_months}-month horizon
              {first && last ? ` (${fmtPeriodRange(first, last)})` : ""} · data as of {fmtDate(data.as_of)}
            </>
          ) : (
            "Forecast demand, then prescribe raw-material purchases."
          )
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        {k ? (
          <>
            <KpiTile
              label="Forecast demand (horizon)"
              value={`${fmtInt(k.demand_next_horizon_t)} t`}
              detail={`P50, next ${data?.horizon_months ?? "—"} months`}
            />
            <KpiTile
              label="Vs last year"
              value={fmtPct(k.demand_vs_last_year_pct, true)}
              detail="same months, last year"
            />
            <KpiTile label="Purchase budget" value={fmtEurCompact(k.purchase_budget_eur)} detail="materials, whole horizon" />
            <KpiTile
              label="Pending proposals"
              value={fmtInt(k.proposals_pending)}
              detail="to review →"
              href="/procurement#proposals"
              tone={k.proposals_pending > 0 ? "alert" : "default"}
            />
            <KpiTile label="Materials at risk" value={fmtInt(k.materials_at_risk)} detail="medium or high risk" href="/procurement" />
          </>
        ) : (
          Array.from({ length: 5 }, (_, i) => <Loading key={i} height={92} label="" />)
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card
          className="lg:col-span-2"
          title="Total forecast demand (t/month)"
          subtitle="Timestral forecast, sum of all channels, compared with the same months last year."
        >
          {data ? <DemandTotalChart data={data.demand_total} /> : <Loading height={300} />}
        </Card>

        <div className="min-w-0 space-y-6">
          <Card title="Material risks" subtitle="From the supplier forecasts (price, fill rate, delays) and the external events applied to the plan.">
            {!data ? (
              <Loading height={240} />
            ) : data.risks.length === 0 ? (
              <p className="text-sm text-muted">No risk flagged.</p>
            ) : (
              <ul className="space-y-3">
                {data.risks.map((r) => (
                  <li key={r.material_id} className="rounded-lg border border-line p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <Link href={`/procurement/${r.material_id}`} className="font-medium text-navy-800 hover:underline">
                        {materialName(r.material_id)}
                      </Link>
                      <RiskBadge level={r.level} />
                    </div>
                    <p className="mt-1.5 break-words text-sm text-muted">
                      <Linkified text={r.message} />
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card id="live-signals" title="Live signals" subtitle="External events found by the H agent and applied to the current plan, most recent first.">
            {live.error ? (
              <ErrorState error={live.error} onRetry={() => live.mutate()} />
            ) : live.data ? (
              <LiveSignalList signals={live.data} />
            ) : (
              <Loading height={120} />
            )}
          </Card>
        </div>
      </div>

      <Card title="Demand per channel (P50, t/month)" subtitle="Median forecast stacked by sales channel.">
        {demand.error ? (
          <ErrorState error={demand.error} onRetry={() => demand.mutate()} />
        ) : demand.data ? (
          <ChannelStackChart channels={demand.data.channels} />
        ) : (
          <Loading height={280} />
        )}
      </Card>

      <nav aria-label="Quick links" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {LINKS.map((l) => (
          <Link
            key={l.href}
            href={l.href}
            className="group rounded-xl border border-line bg-surface p-4 shadow-sm transition-colors hover:border-caramel-300 hover:bg-caramel-50"
          >
            <p className="font-medium text-navy-900">
              {l.title} <span aria-hidden className="text-caramel-700 transition-transform group-hover:translate-x-0.5">→</span>
            </p>
            <p className="mt-1 text-sm text-muted">{l.text}</p>
          </Link>
        ))}
      </nav>
    </div>
  );
}
