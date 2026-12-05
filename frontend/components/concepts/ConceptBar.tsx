"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cx } from "@/components/ui";
import { CONCEPTS } from "./registry";

/** Top bar of /concepts: switch between the five proposals. */
export function ConceptBar() {
  const pathname = usePathname();
  return (
    <header className="sticky top-0 z-30 border-b border-navy-900/40 bg-navy-900 text-white">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5 sm:px-6">
        <Link href="/concepts" className="flex items-center gap-2 font-semibold tracking-tight">
          <span aria-hidden className="inline-block h-6 w-6 rounded-full bg-caramel-300 ring-2 ring-caramel-500" />
          <span>
            Biscuit<span className="text-caramel-300">Pilot</span>
          </span>
          <span className="rounded bg-white/10 px-1.5 py-0.5 text-[0.65rem] font-medium uppercase tracking-wide text-caramel-300">UI concepts</span>
        </Link>
        <nav aria-label="Concepts" className="order-3 -mx-1 w-full overflow-x-auto lg:order-2 lg:w-auto">
          <ul className="flex gap-1 px-1">
            {CONCEPTS.map((c) => {
              const active = pathname.startsWith(`/concepts/${c.slug}`);
              return (
                <li key={c.slug}>
                  <Link
                    href={`/concepts/${c.slug}`}
                    aria-current={active ? "page" : undefined}
                    className={cx(
                      "flex items-center gap-1.5 whitespace-nowrap rounded-md px-2.5 py-1.5 text-sm transition-colors",
                      active ? "bg-white text-navy-900" : "text-navy-100 hover:bg-white/10 hover:text-white",
                    )}
                  >
                    <span className={cx("inline-flex h-5 w-5 items-center justify-center rounded text-xs font-bold", active ? "bg-navy-900 text-white" : "bg-white/15")}>{c.n}</span>
                    {c.name}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
        <div className="order-2 ml-auto flex items-center gap-3 text-xs lg:order-3">
          <span className="hidden text-navy-100 sm:inline">Mockup · demo data · decisions are not saved</span>
          <Link href="/" className="rounded-md px-2 py-1 text-navy-100 hover:bg-white/10 hover:text-white">
            Current app →
          </Link>
        </div>
      </div>
    </header>
  );
}
