"use client";

import { useState } from "react";
import { HoldoutChart, WapeBars } from "@/components/charts/EvalCharts";
import { METHOD_COLOR } from "@/components/charts/common";
import { Card, ErrorState, Loading, Note, PageHeader, Tabs } from "@/components/ui";
import { USE_MOCKS } from "@/lib/api";
import { asRatio, fmtDec1, fmtDec2, fmtEur2, fmtInt, fmtPct, fmtPeriod, fmtPeriodRange, fmtRatioPct } from "@/lib/format";
import { useBacktest } from "@/lib/hooks";
import { METHOD_LABEL, TARGET_DESCRIPTION, TARGET_LABEL } from "@/lib/reference";
import type { BacktestMethod, Target } from "@/lib/types";

const VALUE_FMT: Record<string, (v: number | null) => string> = {
  demand: (v) => (v == null ? "—" : `${fmtInt(v)} t`),
  price: (v) => fmtEur2(v),
  delay: (v) => (v == null ? "—" : `${fmtDec1(v)} days`),
  volume: (v) => (v == null ? "—" : fmtPct(v * 100)),
};

const SERIES_NOTE: Record<string, string> = {
  demand: "Total monthly demand (t, all channels).",
  price: "Aggregated price of the supplier series.",
  delay: "Aggregated average supplier delay (days).",
  volume: "Aggregated supplier fill rate.",
};

/** Highlights the Christmas season (November to December) found in the series, derived from the dates only. */
function christmasRange(periods: string[]): { x1: string; x2: string; label: string } | undefined {
  const i = periods.findIndex((p) => p.slice(5, 7) === "12");
  if (i < 0) return undefined;
  const x1 = periods[i - 1]?.slice(5, 7) === "11" ? periods[i - 1] : periods[i];
  const x2 = x1 === periods[i] && periods[i + 1] ? periods[i + 1] : periods[i];
  return { x1, x2, label: `Christmas ${periods[i].slice(0, 4)}` };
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
  const firstPeriod = t?.series[0]?.period ?? t?.decision_period;
  const lastPeriod = t?.series.at(-1)?.period;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Backtest"
        subtitle="Frozen evaluation on a holdout the tuner never saw: evidence that the variables chosen by Mistral Vibe improve the out-of-sample forecast."
      >
        {USE_MOCKS && (
          <span className="rounded-full bg-caramel-100 px-2 py-0.5 text-xs font-medium text-caramel-700 ring-1 ring-inset ring-caramel-700/25">
            Illustrative scores (mock)
          </span>
        )}
      </PageHeader>

      <Note>
        <strong>Protocol.</strong> Decision in {fmtPeriod(t?.decision_period)}, horizon of {t?.series.length || "—"} months
        {firstPeriod && lastPeriod ? ` (${fmtPeriodRange(firstPeriod, lastPeriod)})` : ""}. Mistral Vibe tuned the variables on earlier
        validation folds only; any attempt to use the holdout during tuning raises an error
        (<code className="text-xs">HoldoutAccessError</code>). The holdout is scored once, after the configuration is frozen.
      </Note>

      {error ? (
        <ErrorState error={error} onRetry={() => mutate()} />
      ) : !data || !t ? (
        <Loading height={420} />
      ) : (
        <>
          <Tabs
            label="Forecast target"
            value={t.target}
            onChange={setTarget}
            options={data.targets.map((x) => ({ value: x.target, label: TARGET_LABEL[x.target as Target] ?? x.target }))}
          />

          <div className="grid gap-6 lg:grid-cols-5">
            <Card
              className="lg:col-span-2"
              title="WAPE on the holdout"
              subtitle={`${TARGET_DESCRIPTION[t.target as Target] ?? t.target}. Lower is better.`}
            >
              <WapeBars methods={methods} />
              {gain != null && (
                <p className="mt-3 text-sm text-ink">
                  Timestral + Vibe: <strong>{fmtDec1(gain)} pp</strong> lower WAPE than the seasonal naive
                  {enriched ? (
                    <>
                      ; with the H agent&apos;s signals: <strong>{fmtRatioPct(enriched.wape)}</strong>.
                    </>
                  ) : (
                    "."
                  )}
                </p>
              )}
            </Card>

            <Card className="lg:col-span-3" title="Scores by method">
              <div className="-mx-4 overflow-x-auto sm:mx-0">
                <table className="tabular w-full min-w-[640px] text-left text-sm">
                  <thead>
                    <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
                      <th scope="col" className="px-4 py-2 font-medium sm:pl-0">Method</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">WAPE</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">WQL</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">MASE</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">Bias</th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">P10–P90 coverage</th>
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
                          {m.mase == null ? "—" : fmtDec2(m.mase)}
                        </td>
                        <td className="px-3 py-2.5 text-right">{fmtRatioPct(m.bias, true)}</td>
                        <td className="px-3 py-2.5 text-right">{m.method === "seasonal_naive" && !m.coverage ? "—" : fmtRatioPct(m.coverage)}</td>
                        <td className="px-3 py-2.5 text-xs text-muted">{m.vars.length ? m.vars.join(", ") : "history only"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-2 text-xs text-muted">
                WAPE = Σ|actual − forecast| / Σ actual (median forecast). WQL: quantile (pinball) loss over P10/P50/P90 divided by Σ actual;
                it scores the whole distribution, which matters because purchases are planned on P90. MASE: error divided by the seasonal
                naive&apos;s error, series by series (&lt; 1 = better than naive). Bias &gt; 0: over-forecast. Coverage: share of months where the
                actual falls inside the P10–P90 range (target 80%).
              </p>
            </Card>
          </div>

          <Card
            title="Holdout: actuals vs forecasts"
            subtitle={`${SERIES_NOTE[t.target] ?? ""} Click a method in the legend to show or hide it.`}
          >
            {t.series.length ? (
              <HoldoutChart
                series={t.series}
                valueFmt={VALUE_FMT[t.target] ?? ((v) => fmtDec1(v))}
                highlight={christmasRange(t.series.map((p) => p.period))}
              />
            ) : (
              <p className="text-sm text-muted">No detailed series for this target.</p>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
