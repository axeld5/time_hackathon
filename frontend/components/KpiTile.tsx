import Link from "next/link";
import type { ReactNode } from "react";

export function KpiTile({
  label,
  value,
  detail,
  href,
  tone = "default",
}: {
  label: string;
  value: ReactNode;
  detail?: ReactNode;
  href?: string;
  tone?: "default" | "alert";
}) {
  const body = (
    <>
      <p className="text-xs font-medium uppercase tracking-wide text-muted">{label}</p>
      <p className={`mt-1 text-2xl font-semibold ${tone === "alert" ? "text-crit-ink" : "text-navy-900"}`}>{value}</p>
      {detail && <p className="mt-0.5 text-xs text-muted">{detail}</p>}
    </>
  );
  const cls = "block min-w-0 rounded-xl border border-line bg-surface p-4 shadow-sm";
  return href ? (
    <Link href={href} className={`${cls} transition-colors hover:border-navy-100 hover:bg-navy-50/40`}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  );
}
