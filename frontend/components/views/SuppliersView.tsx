"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { RISK_COLOR } from "@/components/riskColors";
import { useState } from "react";
import type { MapView } from "@/components/SupplierMap";
import { Card, ErrorState, Loading, PageHeader, RiskBadge, Tabs } from "@/components/ui";
import { fmtDays, fmtPct } from "@/lib/format";
import { useMaterialNames, useSuppliers } from "@/lib/hooks";
import { RISK_LABEL, countryName } from "@/lib/reference";
import type { RiskLevel } from "@/lib/types";

const SupplierMap = dynamic(() => import("@/components/SupplierMap"), {
  ssr: false,
  loading: () => <Loading height={440} label="Loading map…" />,
});

const ORDER: Record<RiskLevel, number> = { high: 0, medium: 1, low: 2 };

export function SuppliersView() {
  const { data, error, mutate } = useSuppliers();
  const [view, setView] = useState<MapView>("europe");
  const materialName = useMaterialNames();
  const rows = data ? [...data.suppliers].sort((a, b) => ORDER[a.risk] - ORDER[b.risk] || a.material_id.localeCompare(b.material_id)) : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Suppliers"
        subtitle={`${data ? `${data.suppliers.length} import flows` : "Import flows"} by origin country, and the production site. Dot colour and size = forecast risk level.`}
      />
      {error ? (
        <ErrorState error={error} onRetry={() => mutate()} />
      ) : (
        <>
          <Card
            title="Import origins"
            subtitle="Each origin country groups the ingredient flows shipped from it; hover a dot for details."
            actions={
              <Tabs
                label="Map framing"
                value={view}
                onChange={setView}
                options={[
                  { value: "europe", label: "Europe" },
                  { value: "world", label: "World" },
                ]}
              />
            }
          >
            {data ? <SupplierMap site={data.site} suppliers={data.suppliers} view={view} materialName={materialName} /> : <Loading height={440} />}
            <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted" aria-label="Map legend">
              <li className="flex items-center gap-1.5">
                <span aria-hidden className="inline-block h-3 w-3 rounded-full border-2 border-white bg-navy-900 shadow" />
                Production site ({data?.site.city ?? "Quimper"})
              </li>
              {(["high", "medium", "low"] as RiskLevel[]).map((r) => (
                <li key={r} className="flex items-center gap-1.5">
                  <span
                    aria-hidden
                    className="inline-block rounded-full border-2 border-white shadow"
                    style={{ background: RISK_COLOR[r], width: r === "high" ? 16 : r === "medium" ? 13 : 10, height: r === "high" ? 16 : r === "medium" ? 13 : 10 }}
                  />
                  {RISK_LABEL[r]} risk
                </li>
              ))}
            </ul>
          </Card>

          <Card title="Forecast indicators over the horizon" subtitle="Price trend = change in P50 price between the first and the last month; delay and fill rate = medians of the monthly P50s.">
            {!data ? (
              <Loading height={320} />
            ) : (
              <div className="-mx-4 overflow-x-auto sm:mx-0">
                <table className="tabular w-full min-w-[820px] text-left text-sm">
                  <thead>
                    <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
                      <th scope="col" className="px-4 py-2 font-medium sm:pl-0">Supplier</th>
                      <th scope="col" className="px-3 py-2 font-medium">Material</th>
                      <th scope="col" className="px-3 py-2 font-medium">Origin</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">Nominal lead time</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">Price trend</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">Delay P50</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">Fill rate P50</th>
                      <th scope="col" className="px-3 py-2 font-medium">Risk</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((s) => (
                      <tr key={s.supplier_id} className="border-b border-line last:border-0">
                        <th scope="row" className="px-4 py-2.5 font-medium sm:pl-0">{s.name}</th>
                        <td className="px-3 py-2.5">
                          <Link href={`/procurement/${s.material_id}`} className="text-navy-800 hover:underline">
                            {materialName(s.material_id)}
                          </Link>
                        </td>
                        <td className="px-3 py-2.5 text-muted">{s.country ? `${countryName(s.country)} (${s.country})` : s.city}</td>
                        <td className="px-3 py-2.5 text-right">{s.nominal_lead_days} days</td>
                        <td className={`px-3 py-2.5 text-right ${s.price_trend_pct >= 20 ? "font-semibold text-crit-ink" : ""}`}>
                          <span aria-hidden>{s.price_trend_pct > 0.5 ? "↗ " : s.price_trend_pct < -0.5 ? "↘ " : "→ "}</span>
                          {fmtPct(s.price_trend_pct, true)}
                        </td>
                        <td className="px-3 py-2.5 text-right">{fmtDays(s.delay_days_p50)}</td>
                        <td className={`px-3 py-2.5 text-right ${s.fill_rate_p50 < 0.8 ? "font-semibold text-crit-ink" : ""}`}>{fmtPct(s.fill_rate_p50 * 100)}</td>
                        <td className="px-3 py-2.5">
                          <RiskBadge level={s.risk} prefix="" />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
