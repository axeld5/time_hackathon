import Link from "next/link";
import type { ReactNode } from "react";
import { REASON_LABEL, RISK_LABEL, STATUS_LABEL } from "@/lib/reference";
import type { ReasonCode, RiskLevel } from "@/lib/types";

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(" ");
}

export function PageHeader({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight text-navy-900 sm:text-3xl">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-sm text-muted">{subtitle}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}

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
    <section id={id} className={cx("min-w-0 rounded-xl border border-line bg-surface p-4 shadow-sm sm:p-5", className)}>
      {(title || actions) && (
        <header className="mb-3 flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            {title && <h2 className="text-base font-semibold text-ink">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-sm text-muted">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

const RISK_STYLE: Record<RiskLevel, { cls: string; icon: string }> = {
  high: { cls: "bg-crit-bg text-crit-ink ring-crit-ink/20", icon: "▲" },
  medium: { cls: "bg-warn-bg text-warn-ink ring-warn-ink/20", icon: "◆" },
  low: { cls: "bg-good-bg text-good-ink ring-good-ink/20", icon: "●" },
};

/** Risk = status color + icon + label (never color alone). */
export function RiskBadge({ level, prefix = "Risque" }: { level: RiskLevel; prefix?: string }) {
  const s = RISK_STYLE[level] ?? RISK_STYLE.low;
  return (
    <span className={cx("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset", s.cls)}>
      <span aria-hidden className="text-[0.65rem]">
        {s.icon}
      </span>
      {prefix ? `${prefix} ${RISK_LABEL[level].toLowerCase()}` : RISK_LABEL[level]}
    </span>
  );
}

const STATUS_STYLE: Record<string, string> = {
  pending: "bg-caramel-100 text-caramel-700 ring-caramel-700/20",
  approved: "bg-good-bg text-good-ink ring-good-ink/20",
  modified: "bg-navy-50 text-navy-700 ring-navy-700/20",
  rejected: "bg-crit-bg text-crit-ink ring-crit-ink/20",
};

export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={cx("inline-flex whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset", STATUS_STYLE[status] ?? "bg-bg text-muted ring-line")}>
      {STATUS_LABEL[status] ?? status}
    </span>
  );
}

export function ReasonBadge({ code }: { code: ReasonCode | string }) {
  return (
    <span className="inline-flex whitespace-nowrap rounded-md bg-navy-50 px-2 py-0.5 text-xs font-medium text-navy-700">
      {REASON_LABEL[code as ReasonCode] ?? code}
    </span>
  );
}

export function TraceLink({ href, label = "Voir la trace Langfuse" }: { href?: string | null; label?: string }) {
  if (!href) return null;
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-xs font-medium text-navy-600 underline decoration-navy-100 underline-offset-2 hover:decoration-navy-600"
    >
      {label}
      <span aria-hidden>↗</span>
      <span className="sr-only">(nouvel onglet)</span>
    </a>
  );
}

export function Loading({ label = "Chargement…", height = 160 }: { label?: string; height?: number }) {
  return (
    <div role="status" className="flex animate-pulse items-center justify-center rounded-lg bg-bg text-sm text-muted" style={{ minHeight: height }}>
      {label}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div role="alert" className="rounded-lg border border-crit-ink/30 bg-crit-bg p-4 text-sm text-crit-ink">
      <p className="font-medium">Impossible de charger les données.</p>
      <p className="mt-1 break-words opacity-90">{msg}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="mt-2 font-medium underline underline-offset-2">
          Réessayer
        </button>
      )}
    </div>
  );
}

const BTN: Record<string, string> = {
  primary: "bg-navy-800 text-white hover:bg-navy-700 focus-visible:outline-navy-600",
  accent: "bg-caramel-700 text-white hover:bg-[#74420f] focus-visible:outline-caramel-700",
  ghost: "border border-line bg-surface text-ink hover:bg-bg focus-visible:outline-navy-600",
  danger: "border border-crit-ink/30 bg-surface text-crit-ink hover:bg-crit-bg focus-visible:outline-crit-ink",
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
        "inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-50",
        BTN[variant],
        className,
      )}
    />
  );
}

export function LinkButton({ href, children, variant = "ghost" }: { href: string; children: ReactNode; variant?: keyof typeof BTN }) {
  return (
    <Link
      href={href}
      className={cx(
        "inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2",
        BTN[variant],
      )}
    >
      {children}
    </Link>
  );
}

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
    <div role="tablist" aria-label={label} className="inline-flex max-w-full overflow-x-auto rounded-lg border border-line bg-surface p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="tab"
          aria-selected={value === o.value}
          onClick={() => onChange(o.value)}
          className={cx(
            "whitespace-nowrap rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
            value === o.value ? "bg-navy-800 text-white" : "text-muted hover:bg-bg hover:text-ink",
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
    <div
      className={cx(
        "rounded-lg border px-3 py-2 text-sm",
        tone === "warn" ? "border-warn-ink/25 bg-warn-bg text-warn-ink" : "border-navy-100 bg-navy-50 text-navy-800",
      )}
    >
      {children}
    </div>
  );
}
