import Link from "next/link";
import { Logo } from "@/components/Logo";
import { MockBadge } from "@/components/SiteHeader";
import { ThemeToggle } from "@/components/ThemeToggle";

/** Slim bar for the landing page and the walkthrough: logo, two links, theme toggle. */
export function LandingHeader({ children }: { children?: React.ReactNode }) {
  return (
    <header data-topbar className="relative z-20 border-b border-line bg-paper">
      <div className="mx-auto flex h-14 max-w-[1440px] items-center gap-8 px-8 sm:px-10">
        <Logo />
        <div className="min-w-0 flex-1">{children}</div>
        <nav aria-label="Main navigation" className="flex items-center gap-6 text-[13px]">
          <Link href="/how-it-works" className="hidden text-muted transition-colors hover:text-ink sm:inline">
            How it works
          </Link>
          <Link href="/control-tower" className="text-muted transition-colors hover:text-ink">
            Control Tower
          </Link>
        </nav>
        <div className="flex items-center gap-4">
          <ThemeToggle />
          <MockBadge />
        </div>
      </div>
    </header>
  );
}
