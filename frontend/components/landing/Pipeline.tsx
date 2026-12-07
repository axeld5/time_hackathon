"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { cx } from "@/components/ui";
import { useReducedMotion } from "@/lib/motion";
import { PIPELINE } from "@/lib/story/data";

const STEP_MS = 1200; // 8 stages = one lap of the packet (.packet, 9.6 s)

/** The 8-stage pipeline: a packet runs along the rule and lights each stage in turn. Each stage opens its scene. */
export function Pipeline() {
  const reduced = useReducedMotion();
  const [active, setActive] = useState(0);
  const [hover, setHover] = useState<number | null>(null);
  useEffect(() => {
    if (reduced) return;
    const id = setInterval(() => setActive((a) => (a + 1) % PIPELINE.length), STEP_MS);
    return () => clearInterval(id);
  }, [reduced]);
  const lit = hover ?? (reduced ? -1 : active);
  return (
    <div>
      <div className="relative h-px bg-rule">{!reduced && <span aria-hidden className="packet absolute -top-[3.5px] block h-2 w-2 bg-ink" />}</div>
      <ol className="grid grid-cols-2 sm:grid-cols-4 xl:grid-cols-8">
        {PIPELINE.map((s, i) => (
          <li key={s.n} className="min-w-0 border-l border-line first:border-l-0">
            <Link
              href={`/how-it-works?scene=${s.n}`}
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
              onFocus={() => setHover(i)}
              onBlur={() => setHover(null)}
              className={cx(
                "group block h-full px-4 pb-5 pt-4 transition-colors duration-300",
                lit === i ? "bg-ink text-paper" : "text-ink hover:bg-paper-2",
              )}
            >
              <span className={cx("font-mono text-[11px] tabular", lit === i ? "text-paper" : "text-muted")}>{String(s.n).padStart(2, "0")}</span>
              <span className="mt-6 block text-[17px] font-medium leading-tight tracking-[-0.02em]">{s.title}</span>
              <span className={cx("mt-1 block font-mono text-[11px] leading-snug", lit === i ? "text-paper opacity-80" : "text-muted")}>{s.actor}</span>
              <span className={cx("mt-3 block text-[12.5px] leading-snug", lit === i ? "text-paper opacity-90" : "text-ink-2")}>{s.line}</span>
            </Link>
          </li>
        ))}
      </ol>
    </div>
  );
}
