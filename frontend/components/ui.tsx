import Link from "next/link";
import type { ReactNode } from "react";
import { REASON_LABEL, RISK_LABEL, STATUS_LABEL } from "@/lib/reference";
import type { ReasonCode, RiskLevel } from "@/lib/types";

// BiscuitPilot primitives: rules instead of cards, square corners, mono labels, colour only for risk.

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(" ");
}

export function PageHeader({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children?: ReactNode }) {
  return (
    <div className="mb-10 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <h1 className="display text-ink">{title}</h1>
        {subtitle && <p className="mt-3 max-w-3xl text-[15px] text-muted">{subtitle}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}

/** Section: 1px ink rule on top + mono uppercase label. The only "container". */
export function Card({
  title,
  subtitle,
  actions,
  children,
  className,
  id,
}: {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  id?: string;
}) {
  return (
    <section id={id} className={cx("min-w-0 border-t border-ink pt-3", className)}>
      {(title || actions) && (
        <header className="mb-4 flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            {title && <h2 className="label">{title}</h2>}
            {subtitle && <p className="mt-1 text-[13px] text-muted">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export const RISK_SQUARE: Record<RiskLevel, string> = { high: "bg-act", medium: "bg-watch", low: "bg-ok" };

/** Risk = filled square of the level's colour + mono label (never a round pill). */
export function RiskBadge({ level, prefix = "Risk" }: { level: RiskLevel; prefix?: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap font-mono text-[11px] uppercase tracking-[0.05em] text-ink">
      <span aria-hidden className={cx("inline-block h-2 w-2", RISK_SQUARE[level] ?? RISK_SQUARE.low)} />
      {prefix ? `${RISK_LABEL[level]} ${prefix.toLowerCase()}` : RISK_LABEL[level]}
    </span>
  );
}

const STATUS_SQUARE: Record<string, string> = {
  pending: "bg-watch",
  approved: "bg-ink",
  modified: "bg-ink-2",
  rejected: "bg-act",
};

export function StatusBadge({ status }: { status: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap font-mono text-[11px] uppercase tracking-[0.05em] text-ink">
      <span aria-hidden className={cx("inline-block h-2 w-2", STATUS_SQUARE[status] ?? "bg-ok")} />
      {STATUS_LABEL[status] ?? status}
    </span>
  );
}

export function ReasonBadge({ code }: { code: ReasonCode | string }) {
  return <span className="whitespace-nowrap font-mono text-[11px] uppercase tracking-[0.05em] text-muted">{REASON_LABEL[code as ReasonCode] ?? code}</span>;
}

export function TraceLink({ href, label = "View Langfuse trace" }: { href?: string | null; label?: string }) {
  if (!href) return null;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-mono text-[12px] text-muted underline underline-offset-2 hover:text-ink">
      {label}
      <span aria-hidden>↗</span>
      <span className="sr-only">(new tab)</span>
    </a>
  );
}

export function Loading({ label = "Loading…", height = 160 }: { label?: string; height?: number }) {
  return (
    <div role="status" className="flex animate-pulse items-center justify-center border-t border-line font-mono text-[12px] text-muted" style={{ minHeight: height }}>
      {label}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div role="alert" className="border-t border-act pt-3 text-sm text-ink">
      <p className="flex items-center gap-2 font-medium">
        <span aria-hidden className="inline-block h-2.5 w-2.5 bg-act" />
        Could not load the data.
      </p>
      <p className="mt-1 break-words font-mono text-[12px] text-muted">{msg}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="mt-2 font-mono text-[12px] underline underline-offset-2">
          Retry
        </button>
      )}
    </div>
  );
}

const BTN: Record<string, string> = {
  primary: "bg-ink text-paper hover:bg-act",
  accent: "bg-act text-paper hover:bg-ink",
  ghost: "border border-ink bg-transparent text-ink hover:bg-paper-2",
  danger: "border border-ink bg-transparent text-ink hover:border-act hover:text-act",
};

export function Button({
  variant = "primary",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof BTN }) {
  return (
    <button
      type="button"
      {...props}
      className={cx(
        "inline-flex h-9 items-center justify-center gap-1.5 px-4 text-[13px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40",
        BTN[variant],
        className,
      )}
    />
  );
}

export function LinkButton({ href, children, variant = "ghost" }: { href: string; children: ReactNode; variant?: keyof typeof BTN }) {
  return (
    <Link href={href} className={cx("inline-flex h-9 items-center justify-center gap-1.5 px-4 text-[13px] font-medium transition-colors", BTN[variant])}>
      {children}
    </Link>
  );
}

/** Tabs: text items on a rule; the active one is ink with an ink underline. */
export function Tabs<T extends string>({
  value,
  onChange,
  options,
  label,
}: {
  value: T;
  onChange: (v: T) => void;
  options: { value: T; label: string }[];
  label: string;
}) {
  return (
    <div role="tablist" aria-label={label} className="inline-flex max-w-full gap-5 overflow-x-auto border-b border-line">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="tab"
          aria-selected={value === o.value}
          onClick={() => onChange(o.value)}
          className={cx(
            "-mb-px whitespace-nowrap border-b pb-2 text-[13px] transition-colors",
            value === o.value ? "border-ink font-medium text-ink" : "border-transparent text-muted hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Note({ children, tone = "info" }: { children: ReactNode; tone?: "info" | "warn" }) {
  return (
    <div className="flex gap-2.5 border-l border-ink bg-paper-2 px-3 py-2 text-[13px] text-ink-2">
      {tone === "warn" && <span aria-hidden className="mt-1.5 inline-block h-2 w-2 shrink-0 bg-watch" />}
      <div>{children}</div>
    </div>
  );
}
