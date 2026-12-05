import type { Metadata } from "next";
import Link from "next/link";
import { CONCEPTS } from "@/components/concepts/registry";

export const metadata: Metadata = { title: "Five proposals" };

const VALUE_PROPS = [
  ["Automated market watch", "Signals the H agent catches overnight (harvests, strikes, regulation, futures), dated and tied to our materials and €."],
  ["Indicators that prove their worth", "Each signal becomes a candidate variable, kept only if it cuts forecast error on the validation folds."],
  ["Supplier follow-up", "Fill rate vs contract, delays, months below forecast range: graded A–E with the reasons."],
  ["Benchmark", "Origins compared side by side and against the Eurostat import price; renegotiation briefs with a fallback."],
];

const API_NEEDS = [
  "GET /api/signals — market signals (source, date, materials, countries, lead time, € impact, linked indicator)",
  "GET /api/indicators — candidate variables with lag, correlation, WAPE delta per fold, status",
  "GET /api/suppliers/scorecards — 12-month fill rate vs contract, delays, misses, price vs Eurostat unit value, spend",
  "GET /api/decisions — decision queue grouping proposals, with cost of inaction and deadline",
];

export default function Page() {
  return (
    <div className="space-y-8">
      <header className="max-w-3xl">
        <p className="text-xs font-medium uppercase tracking-wide text-caramel-700">Executive UI · first iteration</p>
        <h1 className="mt-1 text-3xl font-semibold tracking-tight text-navy-900">Five ways to get from signal to decision faster</h1>
        <p className="mt-2 text-muted">
          Same data, same building blocks, five information architectures. Each one is a complete, clickable mockup for the purchasing director: where it starts, how fast
          it gets to the diagnosis, and how it shows what the agents bring.
        </p>
      </header>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {CONCEPTS.map((c) => (
          <Link key={c.slug} href={`/concepts/${c.slug}`} className="group flex flex-col rounded-2xl border border-line bg-surface p-5 shadow-sm transition-colors hover:border-navy-600">
            <div className="flex items-center gap-3">
              <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg bg-navy-800 text-lg font-bold text-white">{c.n}</span>
              <div>
                <h2 className="text-lg font-semibold text-navy-900">{c.name}</h2>
                <p className="text-xs text-muted">Starts from: {c.entry}</p>
              </div>
            </div>
            <p className="mt-3 text-sm text-ink">{c.thesis}</p>
            <div className="mt-3 flex flex-wrap gap-1">
              {c.arbo.map((a, i) => (
                <span key={a} className="rounded-md bg-navy-50 px-1.5 py-0.5 text-[0.7rem] font-medium text-navy-700">
                  {i + 1}. {a}
                </span>
              ))}
            </div>
            <dl className="mt-3 space-y-1 text-xs">
              <div>
                <dt className="inline font-medium text-good-ink">Best for </dt>
                <dd className="inline text-muted">{c.bestFor}</dd>
              </div>
              <div>
                <dt className="inline font-medium text-warn-ink">Trade-off </dt>
                <dd className="inline text-muted">{c.tradeoff}</dd>
              </div>
            </dl>
            <span className="mt-auto pt-4 text-sm font-medium text-navy-600 group-hover:underline">Open the mockup →</span>
          </Link>
        ))}
      </div>

      <section className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-line bg-surface p-5">
          <h2 className="font-semibold text-navy-900">Shared by all five</h2>
          <ul className="mt-2 space-y-2 text-sm">
            {VALUE_PROPS.map(([t, d]) => (
              <li key={t}>
                <span className="font-medium text-ink">{t}.</span> <span className="text-muted">{d}</span>
              </li>
            ))}
            <li>
              <span className="font-medium text-ink">Three clicks to evidence.</span>{" "}
              <span className="text-muted">Any signal, indicator or supplier opens the same drill-down panel, with cross-links between them.</span>
            </li>
          </ul>
        </div>
        <div className="rounded-2xl border border-line bg-surface p-5">
          <h2 className="font-semibold text-navy-900">What the API would need</h2>
          <p className="mt-1 text-sm text-muted">
            Demand, materials, suppliers, proposals and backtest come from the current API (mocks here). The rest is mocked in <code className="text-xs">lib/concepts/intel.ts</code>{" "}
            and would need:
          </p>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-ink">
            {API_NEEDS.map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </div>
      </section>
    </div>
  );
}
