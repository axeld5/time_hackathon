import { DISCLAIMER } from "@/lib/reference";

export function SiteFooter() {
  return (
    <footer className="mt-16 border-t border-line">
      <div className="mx-auto flex max-w-[1440px] flex-col gap-1 px-8 py-6 font-mono text-[11px] text-muted sm:flex-row sm:items-center sm:justify-between sm:px-10">
        <p>{DISCLAIMER}</p>
        <p>BiscuitPilot · Timestral · Mistral Vibe · H agent · no order without human approval</p>
      </div>
    </footer>
  );
}
