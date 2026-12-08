import Link from "next/link";
import { Fragment } from "react";
import { eventEffectText, eventStatusHelp, eventStatusLabel, humaniseEventName, sortEvents, type LiveSignal } from "@/lib/events";
import { fmtDate, fmtPeriodRange } from "@/lib/format";
import type { MaterialEvent, ProposalEvent } from "@/lib/types";
import { cx } from "./ui";

// External events found by the H agent (backend prescribe/events.py), BiscuitPilot style: square + mono label,
// colour never alone (every badge carries its text).

const BADGE = "inline-flex items-center gap-1.5 whitespace-nowrap font-mono text-[11px] uppercase tracking-[0.05em] text-ink";

/** "Event-adjusted": the proposal's inputs were scaled by an external event (scenario). */
export function EventAdjustedBadge() {
  return (
    <span className={BADGE} title="A supplier of this material had its inputs adjusted by an external event (scenario, model forecast unchanged).">
      <span aria-hidden className="inline-block h-2 w-2 bg-watch" />
      Event-adjusted
    </span>
  );
}

const STATUS_SQUARE: Record<string, string> = {
  applied: "bg-watch",
  not_verified: "border border-ink bg-transparent",
};

export function EventStatusBadge({ status }: { status: string }) {
  return (
    <span className={BADGE}>
      <span aria-hidden className={cx("inline-block h-2 w-2", STATUS_SQUARE[status] ?? "bg-ok")} />
      {eventStatusLabel(status)}
    </span>
  );
}

/** "Source ↗" opening the article in a new tab; the event name is read out for screen readers. */
export function SourceLink({ href, name, label = "Source" }: { href: string; name: string; label?: string }) {
  if (!href) return null;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-mono text-[12px] text-muted underline underline-offset-2 hover:text-ink">
      {label}
      <span aria-hidden>↗</span>
      <span className="sr-only">: {humaniseEventName(name)} (new tab)</span>
    </a>
  );
}

/** Compact list of the events applied to a proposal's material. */
export function ProposalEvents({ events }: { events: ProposalEvent[] }) {
  if (!events.length) return null;
  return (
    <div className="mt-3 border-t border-line pt-2">
      <p className="label">External events applied (scenario)</p>
      <ul className="mt-1 space-y-1">
        {sortEvents(events).map((e) => (
          <li key={`${e.name}-${e.announced_on}`} className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-[13px]">
            <span className="font-medium text-ink">{humaniseEventName(e.name)}</span>
            <span className="font-mono text-[12px] tabular text-ink-2">{eventEffectText(e)}</span>
            <span className="text-[12px] text-muted">announced {fmtDate(e.announced_on)}</span>
            <SourceLink href={e.source_url} name={e.name} />
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Every event of a material with its status (applied or why not). */
export function MaterialEvents({ events, supplierName }: { events: MaterialEvent[]; supplierName?: (id: string) => string }) {
  if (!events.length) return <p className="text-sm text-muted">No external event for this material.</p>;
  return (
    <ul>
      {sortEvents(events).map((e) => (
        <li key={e.signal_id} className="grid gap-x-6 gap-y-1 border-b border-line py-3 first:pt-0 last:border-b-0 md:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <EventStatusBadge status={e.status} />
              <h3 className="text-[14px] font-medium text-ink">{humaniseEventName(e.name)}</h3>
            </div>
            <p className="mt-1 text-[12.5px] text-muted">{eventStatusHelp(e.status)}</p>
          </div>
          <div className="min-w-0 text-[13px]">
            {e.description && <p className="text-ink-2">{e.description}</p>}
            <p className="mt-1 flex flex-wrap items-baseline gap-x-3 gap-y-0.5 text-[12px] text-muted">
              <span className="font-mono tabular text-ink">{eventEffectText(e)}</span>
              <span>announced {fmtDate(e.announced_on)}</span>
              <span>period {fmtPeriodRange(e.start_period, e.end_period)}</span>
              {e.supplier_ids.length > 0 && <span>{e.supplier_ids.map((s) => supplierName?.(s) ?? s).join(", ")}</span>}
              <SourceLink href={e.source_url} name={e.name} />
            </p>
          </div>
        </li>
      ))}
    </ul>
  );
}

const URL_RE = /(https?:\/\/[^\s),;]+)/g;

function hostOf(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

/** Plain text with its URLs turned into "domain ↗" links (risk messages cite event sources). */
export function Linkified({ text }: { text: string }) {
  const parts = text.split(URL_RE);
  return (
    <>
      {parts.map((p, i) =>
        i % 2 === 1 ? (
          <a key={i} href={p} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 hover:text-ink">
            {hostOf(p)}
            <span aria-hidden> ↗</span>
            <span className="sr-only"> (source, new tab)</span>
          </a>
        ) : (
          <Fragment key={i}>{p}</Fragment>
        ),
      )}
    </>
  );
}

/** Applied events across materials, most recent first, each linking to its material page. */
export function LiveSignalList({ signals, limit = 6 }: { signals: LiveSignal[]; limit?: number }) {
  if (!signals.length) return <p className="text-[12.5px] text-muted">No external event applied to the current plan.</p>;
  return (
    <ul>
      {signals.slice(0, limit).map((s) => (
        <li key={`${s.material_id}-${s.signal_id}`} className="border-b border-line py-2 last:border-b-0">
          <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
            <span aria-hidden className="inline-block h-2 w-2 bg-watch" />
            <span className="label !text-ink">
              Applied · {fmtDate(s.announced_on)}
            </span>
          </p>
          <p className="mt-0.5 text-[13px] leading-snug text-ink">
            {humaniseEventName(s.name)} <span className="font-mono text-[12px] text-ink-2">{eventEffectText(s)}</span>
          </p>
          <p className="mt-0.5 flex flex-wrap gap-x-3 text-[12px]">
            <Link href={`/procurement/${s.material_id}#events`} className="text-muted underline underline-offset-2 hover:text-ink">
              {s.material_name} →
            </Link>
            <SourceLink href={s.source_url} name={s.name} />
          </p>
        </li>
      ))}
    </ul>
  );
}
