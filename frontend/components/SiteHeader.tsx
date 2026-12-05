"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { USE_MOCKS } from "@/lib/api";
import { cx } from "./ui";

const NAV = [
  { href: "/", label: "Vue d'ensemble" },
  { href: "/approvisionnement", label: "Approvisionnement" },
  { href: "/fournisseurs", label: "Fournisseurs" },
  { href: "/backtest", label: "Backtest" },
  { href: "/experiences", label: "Expériences" },
];

export function MockBadge() {
  if (!USE_MOCKS) return null;
  return (
    <span
      title="NEXT_PUBLIC_API_URL non défini (ou NEXT_PUBLIC_USE_MOCKS=1) : les chiffres affichés sont illustratifs."
      className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-caramel-100 px-2 py-0.5 text-xs font-medium text-caramel-700 ring-1 ring-inset ring-caramel-700/25"
    >
      <span aria-hidden>◌</span> données de démonstration (mock)
    </span>
  );
}

export function SiteHeader() {
  const pathname = usePathname();
  const isActive = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));
  return (
    <header className="sticky top-0 z-20 border-b border-navy-900/40 bg-navy-900 text-white">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 sm:px-6">
        <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
          <Logo />
          <span>
            Biscuit<span className="text-caramel-300">Pilot</span>
          </span>
        </Link>
        <nav aria-label="Navigation principale" className="order-3 -mx-1 w-full overflow-x-auto md:order-2 md:w-auto">
          <ul className="flex gap-1 px-1">
            {NAV.map((n) => (
              <li key={n.href}>
                <Link
                  href={n.href}
                  aria-current={isActive(n.href) ? "page" : undefined}
                  className={cx(
                    "block whitespace-nowrap rounded-md px-3 py-1.5 text-sm transition-colors",
                    isActive(n.href) ? "bg-white/15 font-medium text-white" : "text-navy-100 hover:bg-white/10 hover:text-white",
                  )}
                >
                  {n.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="order-2 ml-auto md:order-3">
          <MockBadge />
        </div>
      </div>
    </header>
  );
}

function Logo() {
  // A round biscuit with a hazelnut-chocolate centre.
  return (
    <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden>
      <circle cx="13" cy="13" r="12" fill="#e2b67c" />
      <circle cx="13" cy="13" r="12" fill="none" stroke="#c98a3e" strokeWidth="1.5" strokeDasharray="2 2.2" />
      <circle cx="13" cy="13" r="5.5" fill="#5a3410" />
      <circle cx="11.5" cy="11.5" r="1.4" fill="#a8743c" />
    </svg>
  );
}
