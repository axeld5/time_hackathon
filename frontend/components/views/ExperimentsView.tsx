"use client";

import Link from "next/link";
import { useState } from "react";
import { ExperimentTimeline } from "@/components/charts/EvalCharts";
import { Button, Card, ErrorState, Loading, Note, PageHeader, Tabs, TraceLink, cx } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtDateTime, fmtPoints, fmtRatioPct } from "@/lib/format";
import { useExperiments, useJob, useRefreshAll } from "@/lib/hooks";
import { TARGET_DESCRIPTION, TARGET_LABEL, VARIABLE_STATUS_LABEL } from "@/lib/reference";
import type { ExperimentTarget, Job, Target, VariableInfo, VariableStatus } from "@/lib/types";

const DEFAULT_QUERY =
  "Signaux externes pouvant affecter la demande de biscuits ou l'approvisionnement en noisettes, cacao et beurre (récoltes, grèves, événements en Bretagne).";

interface TrackedJob {
  id: string;
  label: string;
}

const STATUS_ORDER: VariableStatus[] = ["kept", "discovered", "dropped", "never_tried"];

const CHIP: Record<VariableStatus, string> = {
  kept: "border-navy-600/30 bg-navy-50 text-navy-800",
  dropped: "border-line bg-bg text-muted",
  never_tried: "border-dashed border-line bg-surface text-muted",
  discovered: "border-caramel-500/50 bg-caramel-50 text-caramel-700",
};
const CHIP_ICON: Record<VariableStatus, string> = { kept: "✓", dropped: "✕", never_tried: "○", discovered: "✦" };

function JobPanel({ job: tracked, onDismiss }: { job: TrackedJob; onDismiss: () => void }) {
  const refreshAll = useRefreshAll();
  const { job, error } = useJob(tracked.id, () => {
    void refreshAll();
  });
  const status = job?.status ?? "queued";
  const statusLabel: Record<Job["status"], string> = { queued: "En file", running: "En cours", done: "Terminé", failed: "Échec" };
  const langfuse = job?.result && typeof job.result.langfuse_url === "string" ? job.result.langfuse_url : null;
  return (
    <div className="rounded-lg border border-line bg-surface p-3 text-sm" aria-live="polite">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-medium text-ink">
          {tracked.label} <span className="tabular text-xs font-normal text-muted">· {tracked.id}</span>
        </p>
        <div className="flex items-center gap-2">
          <span
            className={cx(
              "rounded-full px-2 py-0.5 text-xs font-medium",
              status === "done" ? "bg-good-bg text-good-ink" : status === "failed" ? "bg-crit-bg text-crit-ink" : "bg-caramel-100 text-caramel-700",
            )}
          >
            {status === "running" || status === "queued" ? <span className="mr-1 inline-block animate-pulse">●</span> : null}
            {statusLabel[status]}
          </span>
          {(status === "done" || status === "failed" || error) && (
            <button type="button" onClick={onDismiss} className="text-xs text-muted underline underline-offset-2 hover:text-ink">
              Fermer
            </button>
          )}
        </div>
      </div>
      {error && <p className="mt-2 text-crit-ink">{error}</p>}
      {job && job.log.length > 0 && (
        <ol className="mt-2 max-h-48 space-y-0.5 overflow-auto rounded-md bg-bg p-2 font-mono text-xs text-ink">
          {job.log.map((l, i) => (
            <li key={i}>
              <span className="text-muted">{String(i + 1).padStart(2, "0")} </span>
              {l}
            </li>
          ))}
        </ol>
      )}
      {langfuse && (
        <div className="mt-2">
          <TraceLink href={langfuse} />
        </div>
      )}
    </div>
  );
}

function VariableChip({ v, onRetune, busy }: { v: VariableInfo; onRetune: (v: VariableInfo) => void; busy: boolean }) {
  const action = v.status === "dropped" ? "Réintégrer" : v.status === "never_tried" ? "Tester" : v.status === "discovered" && v.delta_wape == null ? "Évaluer" : null;
  const improves = v.delta_wape != null && v.delta_wape < 0;
  return (
    <li className={cx("flex min-w-0 flex-col gap-1 rounded-lg border px-3 py-2", CHIP[v.status])}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span aria-hidden className="text-xs">
          {CHIP_ICON[v.status]}
        </span>
        <code className={cx("break-all text-sm font-medium", v.status === "dropped" && "line-through decoration-muted/60")}>{v.name}</code>
        <span className="sr-only">({VARIABLE_STATUS_LABEL[v.status]})</span>
        <span
          className={cx("tabular ml-auto rounded px-1.5 text-xs font-semibold", improves ? "bg-good-bg text-good-ink" : v.delta_wape != null ? "bg-crit-bg text-crit-ink" : "text-muted")}
          title="Variation de WAPE quand la variable est ajoutée (négatif = amélioration)"
        >
          ΔWAPE {fmtPoints(v.delta_wape)}
        </span>
      </div>
      <p className="text-xs text-muted">{v.description}</p>
      {v.note && <p className="text-xs italic text-muted">{v.note}</p>}
      {action && (
        <div>
          <Button variant="ghost" className="mt-1 px-2 py-1 text-xs" onClick={() => onRetune(v)} disabled={busy}>
            {action}
          </Button>
        </div>
      )}
    </li>
  );
}

function TargetPanel({ t, onJob }: { t: ExperimentTarget; onJob: (j: TrackedJob) => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const label = TARGET_LABEL[t.target as Target] ?? t.target;
  const best = t.experiments.reduce<number | null>((b, e) => (b == null || e.wape < b ? e.wape : b), null);

  async function retune(v: VariableInfo) {
    setBusy(v.name);
    setError(null);
    try {
      const { job_id } = await api.addVariable({ target: t.target, name: v.name });
      onJob({ id: job_id, label: `Re-tuning ${label.toLowerCase()} avec « ${v.name} »` });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-6">
      <p className="text-sm text-muted">{TARGET_DESCRIPTION[t.target as Target] ?? t.target}</p>
      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-2" title="Configuration gelée" actions={t.frozen ? <TraceLink href={t.frozen.langfuse_url} /> : null}>
          {t.frozen ? (
            <div className="space-y-3 text-sm">
              <ul className="flex flex-wrap gap-1.5">
                {t.frozen.vars.length ? (
                  t.frozen.vars.map((v) => (
                    <li key={v} className="rounded-md bg-navy-50 px-2 py-0.5 font-mono text-xs text-navy-800">
                      {v}
                    </li>
                  ))
                ) : (
                  <li className="text-muted">historique seul</li>
                )}
              </ul>
              <p className="text-ink">{t.frozen.rationale}</p>
              <p className="text-xs text-muted">Gelée le {fmtDateTime(t.frozen.frozen_at)} par Mistral Vibe (Mistral Large 4).</p>
            </div>
          ) : (
            <p className="text-sm text-muted">Pas encore de configuration gelée pour cette cible.</p>
          )}
        </Card>
        <Card
          className="lg:col-span-3"
          title="WAPE de validation par essai"
          subtitle={`${t.experiments.length} essais${best != null ? ` · meilleur : ${fmtRatioPct(best)}` : ""} · point caramel = configuration gelée`}
        >
          <ExperimentTimeline experiments={t.experiments} frozenVars={t.frozen?.vars} />
        </Card>
      </div>

      <Card
        title="Variables"
        subtitle="ΔWAPE = effet de l'ajout de la variable sur la WAPE de validation (négatif = amélioration). Réintégrer relance un tuning Vibe sur les plis de validation."
      >
        {error && (
          <p role="alert" className="mb-3 rounded-md bg-crit-bg px-3 py-2 text-sm text-crit-ink">
            {error}
          </p>
        )}
        <div className="space-y-4">
          {STATUS_ORDER.map((st) => {
            const vars = t.variables.filter((v) => v.status === st);
            if (!vars.length) return null;
            return (
              <section key={st}>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">
                  {VARIABLE_STATUS_LABEL[st]} ({vars.length})
                </h3>
                <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
                  {vars.map((v) => (
                    <VariableChip key={v.name} v={v} onRetune={retune} busy={busy === v.name} />
                  ))}
                </ul>
              </section>
            );
          })}
        </div>
      </Card>

      <Card title="Journal des essais">
        <ol className="divide-y divide-line">
          {[...t.experiments].reverse().map((e) => {
            const idx = t.experiments.indexOf(e) + 1;
            return (
              <li key={e.run_id} className="grid gap-1 py-2.5 text-sm sm:grid-cols-[3rem_9rem_5rem_1fr_auto] sm:items-baseline sm:gap-3">
                <span className="tabular font-medium text-muted">#{idx}</span>
                <span className="tabular text-xs text-muted">{fmtDateTime(e.ts)}</span>
                <span className="tabular font-semibold text-ink">{fmtRatioPct(e.wape)}</span>
                <span className="min-w-0">
                  <span className="text-ink">{e.note}</span>
                  <span className="mt-0.5 block break-words font-mono text-xs text-muted">{e.vars.length ? e.vars.join(" + ") : "historique seul"}</span>
                </span>
                <TraceLink href={e.langfuse_url} label="Trace" />
              </li>
            );
          })}
        </ol>
      </Card>
    </div>
  );
}

export function ExperimentsView() {
  const { data, error, mutate } = useExperiments();
  const [target, setTarget] = useState<string>("demand");
  const [jobs, setJobs] = useState<TrackedJob[]>([]);
  const [query, setQuery] = useState(DEFAULT_QUERY);
  const [discovering, setDiscovering] = useState(false);
  const [discoverError, setDiscoverError] = useState<string | null>(null);

  const addJob = (j: TrackedJob) => setJobs((js) => [j, ...js]);
  const t = data?.targets.find((x) => x.target === target) ?? data?.targets[0];

  async function discover() {
    setDiscovering(true);
    setDiscoverError(null);
    try {
      const { job_id } = await api.discover({ query: query.trim() || DEFAULT_QUERY });
      addJob({ id: job_id, label: "Découverte de signaux (agent H)" });
    } catch (e) {
      setDiscoverError(e instanceof Error ? e.message : String(e));
    } finally {
      setDiscovering(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Expériences"
        subtitle="Mistral Vibe choisit les variables de chaque prévision Timestral sur des plis de validation ; l'agent H (computer use) découvre de nouveaux signaux externes."
      />

      <Card title="Découvrir des signaux externes" subtitle="L'agent H navigue sur le web, extrait des signaux datés (récoltes, grèves, événements) et les enregistre comme variables candidates.">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
          <label className="min-w-0 flex-1 text-sm">
            <span className="sr-only">Consigne pour l&apos;agent H</span>
            <textarea rows={2} value={query} onChange={(e) => setQuery(e.target.value)} className="w-full rounded-md border border-line px-2 py-1.5" />
          </label>
          <Button variant="accent" onClick={discover} disabled={discovering}>
            {discovering ? "Lancement…" : "Lancer une découverte (agent H)"}
          </Button>
        </div>
        {discoverError && (
          <p role="alert" className="mt-2 text-sm text-crit-ink">
            {discoverError}
          </p>
        )}
      </Card>

      {jobs.length > 0 && (
        <section aria-label="Tâches en cours" className="space-y-2">
          {jobs.map((j) => (
            <JobPanel key={j.id} job={j} onDismiss={() => setJobs((js) => js.filter((x) => x.id !== j.id))} />
          ))}
        </section>
      )}

      {error ? (
        <ErrorState error={error} onRetry={() => mutate()} />
      ) : !data || !t ? (
        <Loading height={420} />
      ) : (
        <>
          <Tabs
            label="Cible de prévision"
            value={t.target}
            onChange={setTarget}
            options={data.targets.map((x) => ({ value: x.target, label: TARGET_LABEL[x.target as Target] ?? x.target }))}
          />
          <TargetPanel key={t.target} t={t} onJob={addJob} />
        </>
      )}

      <Note>
        Toutes les exécutions (Vibe, agent H, explications Mistral Large 4) sont tracées dans Langfuse. Le tuning ne voit jamais le holdout du{" "}
        <Link href="/backtest" className="font-medium underline underline-offset-2">
          backtest
        </Link>
        .
      </Note>
    </div>
  );
}
