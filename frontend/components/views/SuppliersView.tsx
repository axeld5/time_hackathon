"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { RISK_COLOR } from "@/components/riskColors";
import { useState } from "react";
import type { MapView } from "@/components/SupplierMap";
import { Card, ErrorState, Loading, PageHeader, RiskBadge, Tabs } from "@/components/ui";
import { fmtDec1, fmtPct } from "@/lib/format";
import { useMaterialNames, useSuppliers } from "@/lib/hooks";
import { RISK_LABEL } from "@/lib/reference";
import type { RiskLevel } from "@/lib/types";

const SupplierMap = dynamic(() => import("@/components/SupplierMap"), {
  ssr: false,
  loading: () => <Loading height={440} label="Chargement de la carte…" />,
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
        title="Fournisseurs"
        subtitle={`${data ? `${data.suppliers.length} fournisseurs` : "Fournisseurs"} et site de production. Couleur et taille des points = niveau de risque prévu.`}
      />
      {error ? (
        <ErrorState error={error} onRetry={() => mutate()} />
      ) : (
        <>
          <Card
            title="Carte France / Europe"
            subtitle="Site de Quimper et fournisseurs ; survolez un point pour le détail."
            actions={
              <Tabs
                label="Cadrage de la carte"
                value={view}
                onChange={setView}
                options={[
                  { value: "europe", label: "Europe" },
                  { value: "france", label: "France" },
                ]}
              />
            }
          >
            {data ? <SupplierMap site={data.site} suppliers={data.suppliers} view={view} materialName={materialName} /> : <Loading height={440} />}
            <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted" aria-label="Légende de la carte">
              <li className="flex items-center gap-1.5">
                <span aria-hidden className="inline-block h-3 w-3 rounded-full border-2 border-white bg-navy-900 shadow" />
                Site de production (Quimper)
              </li>
              {(["high", "medium", "low"] as RiskLevel[]).map((r) => (
                <li key={r} className="flex items-center gap-1.5">
                  <span
                    aria-hidden
                    className="inline-block rounded-full border-2 border-white shadow"
                    style={{ background: RISK_COLOR[r], width: r === "high" ? 16 : r === "medium" ? 13 : 10, height: r === "high" ? 16 : r === "medium" ? 13 : 10 }}
                  />
                  Risque {RISK_LABEL[r].toLowerCase()}
                </li>
              ))}
            </ul>
          </Card>

          <Card title="Indicateurs prévus sur l'horizon" subtitle="Tendance de prix = variation du prix P50 entre la première et la dernière semaine ; retard et taux de service = médianes des P50 hebdomadaires.">
            {!data ? (
              <Loading height={320} />
            ) : (
              <div className="-mx-4 overflow-x-auto sm:mx-0">
                <table className="tabular w-full min-w-[820px] text-left text-sm">
                  <thead>
                    <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
                      <th scope="col" className="px-4 py-2 font-medium sm:pl-0">Fournisseur</th>
                      <th scope="col" className="px-3 py-2 font-medium">Matière</th>
                      <th scope="col" className="px-3 py-2 font-medium">Ville</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">Délai nominal</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">Tendance prix</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">Retard P50</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">Taux de service P50</th>
                      <th scope="col" className="px-3 py-2 font-medium">Risque</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((s) => (
                      <tr key={s.supplier_id} className="border-b border-line last:border-0">
                        <th scope="row" className="px-4 py-2.5 font-medium sm:pl-0">{s.name}</th>
                        <td className="px-3 py-2.5">
                          <Link href={`/approvisionnement/${s.material_id}`} className="text-navy-800 hover:underline">
                            {materialName(s.material_id)}
                          </Link>
                        </td>
                        <td className="px-3 py-2.5 text-muted">{s.city}</td>
                        <td className="px-3 py-2.5 text-right">{s.nominal_lead_weeks} sem.</td>
                        <td className={`px-3 py-2.5 text-right ${s.price_trend_pct >= 20 ? "font-semibold text-crit-ink" : ""}`}>
                          <span aria-hidden>{s.price_trend_pct > 0.5 ? "↗ " : s.price_trend_pct < -0.5 ? "↘ " : "→ "}</span>
                          {fmtPct(s.price_trend_pct, true)}
                        </td>
                        <td className="px-3 py-2.5 text-right">{fmtDec1(s.delay_days_p50)} j</td>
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
