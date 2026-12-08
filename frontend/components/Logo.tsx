import Link from "next/link";

/** "BiscuitPilot" in Geist 600 16px, preceded by three 8×16 bars: Act · intermediate · Watch. */
export function Logo({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="flex items-center gap-2.5 text-[16px] font-semibold tracking-tight text-ink" aria-label="BiscuitPilot home">
      <span aria-hidden className="flex gap-[3px]">
        <span className="block h-4 w-2 bg-act" />
        <span className="block h-4 w-2 bg-mid" />
        <span className="block h-4 w-2 bg-watch" />
      </span>
      BiscuitPilot
    </Link>
  );
}
