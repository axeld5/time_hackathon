import Link from "next/link";
import type { ReactNode } from "react";
import { CountUp } from "@/components/motion/CountUp";
import { cx } from "@/components/ui";
import { DISCLAIMER } from "@/lib/reference";
import { CAST, RESULTS, STACK, TUNING, type CastMember } from "@/lib/story/data";
import { HeroFan } from "./HeroFan";
import { LandingHeader } from "./LandingHeader";
import { Pipeline } from "./Pipeline";
import { Results } from "./Results";

const price = RESULTS.find((r) => r.target === "price")!;
const priceCut = Math.round((1 - price.agents / price.naive) * 100); // reports/backtests.csv: 32.4 % -> 21.6 %

const FIGURES: { value: string; label: string; detail: string }[] = [
  { value: String(TUNING.experiments), label: "experiments run by Vibe", detail: `${TUNING.runs} tuning runs, clean tool audit on each` },
  { value: String(TUNING.catalogue), label: "public series in the catalogue", detail: "Eurostat, Comext, FRED, H agent" },
  { value: `−${priceCut} %`, label: "price forecast error vs naive", detail: "holdout 2026-03 → 08, WAPE" },
  { value: "0", label: "orders without a human", detail: "approve, modify or reject" },
];

export function Landing() {
  return (
    <div className="flex min-h-full flex-col">
      <LandingHeader />
      <main id="content" className="flex-1">
        <Hero />
        <Band id="pipeline" label="The pipeline" title="Eight steps from a public statistic to a signed purchase order.">
          <Pipeline />
        </Band>
        <Band id="cast" label="The cast" title="Three models, one web agent, plain code, and a human who signs.">
          <Cast />
        </Band>
        <Band id="results" label="Honest results" title="Better than last year's value on supply. Not on demand.">
          <Results />
        </Band>
        <StackStrip />
        <Closing />
      </main>
      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-[1440px] flex-col gap-1 px-8 py-6 font-mono text-[11px] text-muted sm:flex-row sm:justify-between sm:px-10">
          <p>{DISCLAIMER}</p>
          <p>BiscuitPilot · Mistral AI hackathon, December 2026</p>
        </div>
      </footer>
    </div>
  );
}

function Hero() {
  return (
    <section className="relative overflow-hidden border-b border-line">
      <div className="mx-auto grid max-w-[1440px] items-center gap-10 px-8 pb-14 pt-14 sm:px-10 lg:grid-cols-[minmax(0,6fr)_minmax(0,5fr)] lg:pt-20">
        <div className="min-w-0">
          <p className="rise label" style={{ animationDelay: "60ms" }}>
            Procurement risk · biscuit maker · six months ahead
          </p>
          <h1 className="mt-6 text-[64px] font-medium leading-[0.92] tracking-[-0.055em] text-ink sm:text-[96px] xl:text-[112px]">
            <span className="rise block" style={{ animationDelay: "140ms" }}>
              Forecast,
            </span>
            <span className="rise block text-muted" style={{ animationDelay: "260ms" }}>
              then prescribe.
            </span>
          </h1>
          <p className="rise mt-8 max-w-xl text-[17px] leading-relaxed text-ink-2" style={{ animationDelay: "420ms" }}>
            BiscuitPilot reads public supply data, lets Mistral agents choose what Timestral should look at, turns the forecast into purchase proposals through the
            recipe, and waits for a buyer to sign.
          </p>
          <div className="rise mt-9 flex flex-wrap items-center gap-3" style={{ animationDelay: "560ms" }}>
            <Link
              href="/control-tower"
              className="inline-flex h-12 items-center gap-2 bg-ink px-6 text-[15px] font-medium text-paper transition-colors hover:bg-act"
            >
              Open the Control Tower <span aria-hidden>→</span>
            </Link>
            <Link
              href="/how-it-works"
              className="inline-flex h-12 items-center gap-2 border border-ink px-6 text-[15px] font-medium text-ink transition-colors hover:bg-paper-2"
            >
              See how it works <span aria-hidden>▸</span>
            </Link>
          </div>
        </div>
        <div className="fade-in min-w-0" style={{ animationDelay: "100ms" }}>
          <HeroFan />
        </div>
      </div>
      <dl className="mx-auto grid max-w-[1440px] grid-cols-2 border-t border-line px-8 sm:px-10 lg:grid-cols-4">
        {FIGURES.map((f, i) => (
          <div key={f.label} className={cx("rise py-6 pr-6", i > 0 && "lg:border-l lg:border-line lg:pl-6")} style={{ animationDelay: `${700 + i * 90}ms` }}>
            <dt className="sr-only">{f.label}</dt>
            <dd>
              <span className="figure block text-[44px] text-ink">
                <CountUp value={f.value} delay={900 + i * 120} duration={1400} />
              </span>
              <span className="mt-1 block text-[13px] text-ink-2">{f.label}</span>
              <span className="block font-mono text-[11px] text-muted">{f.detail}</span>
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function Band({ id, label, title, children }: { id: string; label: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="border-b border-line">
      <div className="mx-auto max-w-[1440px] px-8 py-16 sm:px-10">
        <p className="label">{label}</p>
        <h2 className="mt-3 max-w-4xl text-[36px] font-medium leading-[1.05] tracking-[-0.035em] text-ink sm:text-[44px]">{title}</h2>
        <div className="mt-10">{children}</div>
      </div>
    </section>
  );
}

const KIND_MARK: Record<CastMember["kind"], ReactNode> = {
  model: <span className="block h-3 w-3 bg-ink" />,
  agent: <span className="block h-3 w-3 border border-ink" />,
  code: <span className="block h-3 w-3 border border-dashed border-ink" />,
  human: <span className="block h-3 w-6 bg-ink" />,
  trace: <span className="block h-px w-6 bg-ink" />,
};

function Cast() {
  return (
    <div className="grid gap-px bg-line sm:grid-cols-2 xl:grid-cols-3">
      {CAST.map((c) => (
        <article key={c.name} className="group bg-paper p-6 transition-colors hover:bg-paper-2">
          <div className="flex items-center justify-between">
            <span aria-hidden>{KIND_MARK[c.kind]}</span>
            <span className="font-mono text-[11px] text-muted">{c.by}</span>
          </div>
          <h3 className="mt-8 text-[26px] font-medium tracking-[-0.03em] text-ink">{c.name}</h3>
          <p className="mt-2 text-[14px] leading-snug text-ink-2">{c.role}</p>
          <dl className="mt-5 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 border-t border-line pt-3 text-[12.5px]">
            <dt className="label !text-[10px]">Can</dt>
            <dd className="text-ink-2">{c.can}</dd>
            <dt className="label !text-[10px]">Cannot</dt>
            <dd className="text-ink">{c.cannot}</dd>
          </dl>
        </article>
      ))}
      <article className="bg-paper p-6 sm:col-span-2 xl:col-span-3">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <p className="text-[15px] text-ink">
            <span className="font-medium">Langfuse</span> traces every agent run, every experiment, every explanation, and the decision taken on it.
          </p>
          <Link href="/experiments" className="font-mono text-[12px] text-muted underline underline-offset-2 hover:text-ink">
            The 246 experiments →
          </Link>
        </div>
      </article>
    </div>
  );
}

function StackStrip() {
  const items = [...STACK, ...STACK];
  return (
    <section aria-label="Built with" className="overflow-hidden border-b border-line py-6">
      <div className="marquee flex w-max gap-0">
        {items.map((s, i) => (
          <span
            key={i}
            aria-hidden={i >= STACK.length}
            className="flex items-center whitespace-nowrap px-8 font-mono text-[15px] uppercase tracking-[0.12em] text-ink-2"
          >
            <span aria-hidden className="mr-8 inline-block h-1.5 w-1.5 bg-muted-2" />
            {s}
          </span>
        ))}
      </div>
    </section>
  );
}

function Closing() {
  return (
    <section className="border-b border-line">
      <div className="mx-auto grid max-w-[1440px] gap-10 px-8 py-20 sm:px-10 lg:grid-cols-2 lg:items-end">
        <h2 className="text-[48px] font-medium leading-[0.95] tracking-[-0.045em] text-ink sm:text-[72px]">
          Nothing is ordered
          <br />
          <span className="text-muted">until someone signs.</span>
        </h2>
        <div className="flex flex-col gap-3 sm:flex-row lg:justify-end">
          <Link
            href="/control-tower"
            className="inline-flex h-14 items-center justify-center gap-2 bg-ink px-7 text-[16px] font-medium text-paper transition-colors hover:bg-act"
          >
            Open the Control Tower <span aria-hidden>→</span>
          </Link>
          <Link
            href="/how-it-works?autoplay=1"
            className="inline-flex h-14 items-center justify-center gap-2 border border-ink px-7 text-[16px] font-medium text-ink transition-colors hover:bg-paper-2"
          >
            Play the 2-minute walkthrough <span aria-hidden>▸</span>
          </Link>
        </div>
      </div>
    </section>
  );
}
