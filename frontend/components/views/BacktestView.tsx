"use client";

import { useState } from "react";
import { HoldoutChart, WapeBars } from "@/components/charts/EvalCharts";
import { METHOD_COLOR } from "@/components/charts/common";
import { Card, ErrorState, Loading, Note, PageHeader, Tabs } from "@/components/ui";
import { USE_MOCKS } from "@/lib/api";
import { asRatio, fmtDate, fmtDec1, fmtEur2, fmtInt, fmtPct, fmtRatioPct } from "@/lib/format";
import { useBacktest } from "@/lib/hooks";
import { METHOD_LABEL, TARGET_DESCRIPTION, TARGET_LABEL } from "@/lib/reference";
import type { BacktestMethod, Target } from "@/lib/types";

const VALUE_FMT: Record<string, (v: number | null) => string> = {
  demand: (v) => (v == null ? "—" : `${fmtInt(v)} kg`),
  price: (v) => fmtEur2(v),
  delay: (v) => (v == null ? "—" : `${fmtDec1(v)} j`),
  volume: (v) => (v == null ? "—" : fmtPct(v * 100)),
};

const SERIES_NOTE: Record<string, string> = {
  demand: "Demande totale hebdomadaire (kg, 5 canaux).",
  price: "Prix agrégé des séries fournisseurs.",
  delay: "Retard moyen agrégé des fournisseurs (jours).",
  volume: "Taux de service agrégé des fournisseurs.",
};

/** Highlights the December weeks found in the series (Christmas peak), derived from the dates only. */
function christmasRange(weeks: string[]): { x1: string; x2: string; label: string } | undefined {
  const dec = weeks.filter((w) => w.slice(5, 7) === "12" && Number(w.slice(8, 10)) <= 24);
  if (!dec.length) return undefined;
  return { x1: dec[0], x2: dec[dec.length - 1], label: `Noël ${dec[0].slice(0, 4)}` };
}

export function BacktestView() {
  const { data, error, mutate } = useBacktest();
  const [target, setTarget] = useState<string>("demand");

  const t = data?.targets.find((x) => x.target === target) ?? data?.targets[0];
  const methods = t?.methods ?? [];
  const naive = methods.find((m) => m.method === "seasonal_naive");
  const vibe = methods.find((m) => m.method === "timestral_vibe");
  const enriched = methods.find((m) => m.method === "timestral_enriched");
  const gain = naive && vibe ? ((asRatio(naive.wape) ?? 0) - (asRatio(vibe.wape) ?? 0)) * 100 : null;
  const firstWeek = t?.series[0]?.week ?? t?.decision_week;
  const lastWeek = t?.series.at(-1)?.week;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Backtest"
        subtitle="Évaluation figée sur un holdout jamais vu par le tuner : la preuve que le choix des variables par Mistral Vibe améliore la prévision hors échantillon."
      >
        {USE_MOCKS && (
          <span className="rounded-full bg-caramel-100 px-2 py-0.5 text-xs font-medium text-caramel-700 ring-1 ring-inset ring-caramel-700/25">
            Scores illustratifs (mock)
          </span>
        )}
      </PageHeader>

      <Note>
        <strong>Protocole.</strong> Décision au {fmtDate(t?.decision_week)}, horizon de {t?.series.length || "—"} semaines
        {firstWeek && lastWeek ? ` (${fmtDate(firstWeek)} → ${fmtDate(lastWeek)})` : ""}. Mistral Vibe n&apos;a ajusté les variables
        que sur des plis de validation antérieurs ; toute tentative d&apos;utiliser le holdout pendant le tuning lève une erreur
        (<code className="text-xs">HoldoutAccessError</code>). Le holdout n&apos;est calculé qu&apos;une fois, après gel de la configuration.
      </Note>

      {error ? (
        <ErrorState error={error} onRetry={() => mutate()} />
      ) : !data || !t ? (
        <Loading height={420} />
      ) : (
        <>
          <Tabs
            label="Cible de prévision"
            value={t.target}
            onChange={setTarget}
            options={data.targets.map((x) => ({ value: x.target, label: TARGET_LABEL[x.target as Target] ?? x.target }))}
          />

          <div className="grid gap-6 lg:grid-cols-5">
            <Card
              className="lg:col-span-2"
              title="WAPE sur le holdout"
              subtitle={`${TARGET_DESCRIPTION[t.target as Target] ?? t.target} — plus bas = meilleur.`}
            >
              <WapeBars methods={methods} />
              {gain != null && (
                <p className="mt-3 text-sm text-ink">
                  Timestral + Vibe : <strong>{fmtDec1(gain)} pt</strong> de WAPE en moins que le naïf saisonnier
                  {enriched ? (
                    <>
                      {" "}
                      ; avec les signaux de l&apos;agent H : <strong>{fmtRatioPct(enriched.wape)}</strong>.
                    </>
                  ) : (
                    "."
                  )}
                </p>
              )}
            </Card>

            <Card className="lg:col-span-3" title="Détail par méthode">
              <div className="-mx-4 overflow-x-auto sm:mx-0">
                <table className="tabular w-full min-w-[640px] text-left text-sm">
                  <thead>
                    <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
                      <th scope="col" className="px-4 py-2 font-medium sm:pl-0">Méthode</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">WAPE</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">WQL</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">MASE</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">Biais</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">Couverture P10–P90</th>
                      <th scope="col" className="px-3 py-2 font-medium">Variables</th>
                    </tr>
                  </thead>
                  <tbody>
                    {methods.map((m) => (
                      <tr key={m.method} className="border-b border-line align-top last:border-0">
                        <th scope="row" className="px-4 py-2.5 font-medium sm:pl-0">
                          <span className="flex items-center gap-2">
                            <span aria-hidden className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: METHOD_COLOR[m.method] }} />
                            {METHOD_LABEL[m.method as BacktestMethod] ?? m.method}
                          </span>
                        </th>
                        <td className="px-3 py-2.5 text-right font-semibold">{fmtRatioPct(m.wape)}</td>
                        <td className="px-3 py-2.5 text-right">{m.wql == null ? "—" : fmtRatioPct(m.wql)}</td>
                        <td className="px-3 py-2.5 text-right">
                          {m.mase == null ? "—" : m.mase.toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                        </td>
                        <td className="px-3 py-2.5 text-right">{fmtRatioPct(m.bias, true)}</td>
                        <td className="px-3 py-2.5 text-right">{m.method === "seasonal_naive" && !m.coverage ? "—" : fmtRatioPct(m.coverage)}</td>
                        <td className="px-3 py-2.5 text-xs text-muted">{m.vars.length ? m.vars.join(", ") : "historique seul"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-2 text-xs text-muted">
                WAPE = Σ|réel − prévu| / Σ réel (médiane). WQL : perte par quantiles sur P10/P50/P90 rapportée à Σ réel — note
                toute la distribution, base du plan d&apos;achat sur P90. MASE : erreur rapportée à celle du naïf saisonnier, série par
                série (&lt; 1 = mieux que le naïf). Biais &gt; 0 : surprévision. Couverture : part des semaines où le réel tombe dans l&apos;intervalle
                P10–P90 (cible 80 %).
              </p>
            </Card>
          </div>

          <Card
            title="Holdout : réel vs prévisions"
            subtitle={`${SERIES_NOTE[t.target] ?? ""} Cliquez sur une méthode de la légende pour l'afficher ou la masquer.`}
          >
            {t.series.length ? (
              <HoldoutChart
                series={t.series}
                valueFmt={VALUE_FMT[t.target] ?? ((v) => fmtDec1(v))}
                highlight={christmasRange(t.series.map((p) => p.week))}
              />
            ) : (
              <p className="text-sm text-muted">Pas de série détaillée pour cette cible.</p>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
