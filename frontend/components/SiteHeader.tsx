"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { USE_MOCKS } from "@/lib/api";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";
import { cx } from "./ui";

const NAV = [
  { href: "/control-tower", label: "Control Tower" },
  { href: "/", label: "Overview" },
  { href: "/procurement", label: "Procurement" },
  { href: "/suppliers", label: "Suppliers" },
  { href: "/backtest", label: "Backtest" },
  { href: "/experiments", label: "Experiments" },
  
];

export function MockBadge() {
  if (!USE_MOCKS) return null;
  return (
    <span title="NEXT_PUBLIC_API_URL is not set (or NEXT_PUBLIC_USE_MOCKS=1): the figures shown are illustrative." className="inline-flex items-center gap-1.5 whitespace-nowrap font-mono text-[12px] text-muted">
      <span aria-hidden className="inline-block h-2 w-2 bg-watch" />
      demo data
    </span>
  );
}

/** Company / site selector and plan id, right side of the top bar. */
export function PlanContext() {
  return (
    <div className="flex items-center gap-2 font-mono text-[12px] text-muted sm:gap-4">
      <label className="hidden items-center gap-1 lg:flex">
        <span className="sr-only">Company and site</span>
        <select defaultValue="quimper" className="cursor-pointer appearance-none bg-transparent pr-3 text-ink hover:underline">
          <option value="quimper">Biscuiterie de Quimper · Quimper</option>
        </select>
        <span aria-hidden>▾</span>
      </label>
      <span className="hidden sm:inline">plan_2026m12</span>
      <ThemeToggle />
      <MockBadge />
    </div>
  );
}

export function SiteHeader() {
  const pathname = usePathname();
  const isActive = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));
  return (
    <header data-topbar className="sticky top-0 z-20 border-b border-line bg-paper">
      {/* Below 1400px the links take their own row under the logo, so none is hidden. One row needs
          about 1300px with the theme toggle in the bar. */}
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-x-8 px-8 sm:px-10 min-[1400px]:h-14 min-[1400px]:flex-nowrap">
        <Logo />
        <nav aria-label="Main navigation" className="-mx-1 order-last w-full min-w-0 overflow-x-auto min-[1400px]:order-none min-[1400px]:w-auto min-[1400px]:flex-1">
          <ul className="flex flex-wrap gap-x-6 px-1 min-[1400px]:flex-nowrap">
            {NAV.map((n) => (
              <li key={n.href}>
                <Link
                  href={n.href}
                  aria-current={isActive(n.href) ? "page" : undefined}
                  className={cx("block whitespace-nowrap py-2.5 text-[13px] transition-colors min-[1400px]:py-1", isActive(n.href) ? "font-medium text-ink" : "text-muted hover:text-ink")}
                >
                  {n.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="ml-auto flex h-12 items-center min-[1400px]:h-14">
          <PlanContext />
        </div>
      </div>
    </header>
  );
}
