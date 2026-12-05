"use client";

import Link from "next/link";
import { ChannelStackChart, DemandTotalChart } from "@/components/charts/DemandCharts";
import { KpiTile } from "@/components/KpiTile";
import { Card, ErrorState, Loading, PageHeader, RiskBadge } from "@/components/ui";
import { fmtDate, fmtEurCompact, fmtInt, fmtPct, fmtWeek } from "@/lib/format";
import { useDemand, useMaterialNames, useOverview } from "@/lib/hooks";

const LINKS = [
  { href: "/approvisionnement", title: "Valider les achats", text: "Approuver, modifier ou refuser les propositions avant envoi dans l'outbox." },
  { href: "/fournisseurs", title: "Fournisseurs", text: "Carte France/Europe, tendances de prix, retards et taux de service." },
  { href: "/backtest", title: "Backtest", text: "Holdout figé (Noël 2025) : naïf saisonnier vs Timestral." },
  { href: "/experiences", title: "Expériences Vibe", text: "Variables retenues, écartées, découvertes par l'agent H." },
];

export function OverviewView() {
  const { data, error, mutate } = useOverview();
  const demand = useDemand();
  const materialName = useMaterialNames();

  if (error) return <ErrorState error={error} onRetry={() => mutate()} />;

  const k = data?.kpis;
  const first = data?.demand_total[0]?.week;
  const last = data?.demand_total.at(-1)?.week;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Vue d'ensemble"
        subtitle={
          data ? (
            <>
              {data.product.name} · décision {fmtWeek(data.decision_week)} · horizon {data.horizon_weeks} semaines
              {first && last ? ` (${fmtDate(first)} → ${fmtDate(last)})` : ""} · données au {fmtDate(data.as_of)}
            </>
          ) : (
            "Prévoir la demande, puis prescrire les achats de matières premières."
          )
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        {k ? (
          <>
            <KpiTile label="Demande prévue (horizon)" value={`${fmtInt(k.demand_next_horizon_kg / 1000)} t`} detail={`${fmtInt(k.demand_next_horizon_kg)} kg, P50`} />
            <KpiTile
              label="Vs année N-1"
              value={fmtPct(k.demand_vs_last_year_pct, true)}
              detail="mêmes semaines, l'an dernier"
            />
            <KpiTile label="Budget achats" value={fmtEurCompact(k.purchase_budget_eur)} detail="matières, horizon complet" />
            <KpiTile
              label="Propositions en attente"
              value={fmtInt(k.proposals_pending)}
              detail="à valider →"
              href="/approvisionnement#propositions"
              tone={k.proposals_pending > 0 ? "alert" : "default"}
            />
            <KpiTile label="Matières à risque" value={fmtInt(k.materials_at_risk)} detail="risque moyen ou élevé" href="/approvisionnement" />
          </>
        ) : (
          Array.from({ length: 5 }, (_, i) => <Loading key={i} height={92} label="" />)
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card
          className="lg:col-span-2"
          title="Demande totale prévue (kg/semaine)"
          subtitle="Prévision Timestral, somme de tous les canaux, comparée aux mêmes semaines de l'année précédente."
        >
          {data ? <DemandTotalChart data={data.demand_total} /> : <Loading height={300} />}
        </Card>

        <Card title="Risques matières" subtitle="Issus des prévisions fournisseurs (prix, taux de service, retards).">
          {!data ? (
            <Loading height={240} />
          ) : data.risks.length === 0 ? (
            <p className="text-sm text-muted">Aucun risque signalé.</p>
          ) : (
            <ul className="space-y-3">
              {data.risks.map((r) => (
                <li key={r.material_id} className="rounded-lg border border-line p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <Link href={`/approvisionnement/${r.material_id}`} className="font-medium text-navy-800 hover:underline">
                      {materialName(r.material_id)}
                    </Link>
                    <RiskBadge level={r.level} />
                  </div>
                  <p className="mt-1.5 text-sm text-muted">{r.message}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card title="Demande par canal (P50, kg/semaine)" subtitle="Prévision médiane empilée par canal de vente.">
        {demand.error ? (
          <ErrorState error={demand.error} onRetry={() => demand.mutate()} />
        ) : demand.data ? (
          <ChannelStackChart channels={demand.data.channels} />
        ) : (
          <Loading height={280} />
        )}
      </Card>

      <nav aria-label="Accès rapides" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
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
