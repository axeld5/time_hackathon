import Link from "next/link";
import type { ReactNode } from "react";
import { CountUp } from "./motion/CountUp";

/** Statistic: big value above a small muted label; no box. */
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
      <p className="figure flex items-center gap-2 text-[32px] text-ink">
        {tone === "alert" && <span aria-hidden className="inline-block h-2.5 w-2.5 bg-act" />}
        {typeof value === "string" || typeof value === "number" ? <CountUp value={value} /> : value}
      </p>
      <p className="mt-1.5 text-[12px] text-muted">{label}</p>
      {detail && <p className="font-mono text-[11px] text-muted-2">{detail}</p>}
    </>
  );
  const cls = "block min-w-0 border-t border-line pt-3";
  return href ? (
    <Link href={href} className={`${cls} transition-colors hover:border-ink`}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  );
}
