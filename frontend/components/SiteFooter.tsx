import { DISCLAIMER } from "@/lib/reference";

export function SiteFooter() {
  return (
    <footer className="mt-12 border-t border-line bg-surface">
      <div className="mx-auto flex max-w-7xl flex-col gap-1 px-4 py-5 text-sm text-muted sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <p className="font-medium text-ink">{DISCLAIMER}</p>
        <p>
          BiscuitPilot — prévoir, puis prescrire · Timestral · Mistral Vibe · agent H · aucune commande sans approbation humaine.
        </p>
      </div>
    </footer>
  );
}
