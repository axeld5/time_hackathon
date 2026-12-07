"use client";

import Link from "next/link";
import { useState } from "react";
import { ExperimentTimeline } from "@/components/charts/EvalCharts";
import { SkeletonChart } from "@/components/motion/Skeleton";
import { Button, Card, ErrorState, Note, PageHeader, Tabs, TraceLink, cx } from "@/components/ui";
import { api } from "@/lib/api";
import { groupRuns, leadingVariable, parseRationale, splitNote, type RationaleKind } from "@/lib/experiments";
import { fmtDateTime, fmtPoints, fmtRatioPct } from "@/lib/format";
import { useExperiments, useJob, useRefreshAll } from "@/lib/hooks";
import { TARGET_DESCRIPTION, TARGET_LABEL, VARIABLE_STATUS_LABEL } from "@/lib/reference";
import type { ExperimentTarget, Job, Target, VariableInfo, VariableStatus } from "@/lib/types";

const DEFAULT_QUERY =
  "External signals that could affect biscuit demand or the supply of hazelnuts, cocoa, palm oil and sugar (harvests, strikes, events in Brittany).";

interface TrackedJob {
  id: string;
  label: string;
}

const STATUS_ORDER: VariableStatus[] = ["kept", "discovered", "dropped", "never_tried"];

const CHIP: Record<VariableStatus, string> = {
  kept: "border-ink bg-paper-2 text-ink",
  dropped: "border-line text-muted",
  never_tried: "border-dashed border-line text-muted",
  discovered: "border-dashed border-ink text-ink-2",
};
const CHIP_ICON: Record<VariableStatus, string> = { kept: "✓", dropped: "✕", never_tried: "○", discovered: "✦" };

function JobPanel({ job: tracked, onDismiss }: { job: TrackedJob; onDismiss: () => void }) {
  const refreshAll = useRefreshAll();
  const { job, error } = useJob(tracked.id, () => {
    void refreshAll();
  });
  const status = job?.status ?? "queued";
  const statusLabel: Record<Job["status"], string> = { queued: "Queued", running: "Running", done: "Done", failed: "Failed" };
  const langfuse = job?.result && typeof job.result.langfuse_url === "string" ? job.result.langfuse_url : null;
  return (
    <div className="border-t border-ink pt-3 text-sm" aria-live="polite">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-medium text-ink">
          {tracked.label} <span className="tabular text-xs font-normal text-muted">· {tracked.id}</span>
        </p>
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-[0.05em] text-ink">
            <span
              aria-hidden
              className={cx("inline-block h-2 w-2", status === "done" ? "bg-ink" : status === "failed" ? "bg-act" : "beat bg-muted")}
            />
            {statusLabel[status]}
          </span>
          {(status === "done" || status === "failed" || error) && (
            <button type="button" onClick={onDismiss} className="text-xs text-muted underline underline-offset-2 hover:text-ink">
              Close
            </button>
          )}
        </div>
      </div>
      {error && <p className="mt-2 text-act">{error}</p>}
      {job && job.log.length > 0 && (
        <ol className="mt-2 max-h-48 space-y-0.5 overflow-auto bg-paper-2 p-2 font-mono text-xs text-ink">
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
  const action = v.status === "dropped" ? "Add back" : v.status === "never_tried" ? "Test" : v.status === "discovered" && v.delta_wape == null ? "Evaluate" : null;
  const improves = v.delta_wape != null && v.delta_wape < 0;
  return (
    <li className={cx("flex min-w-0 flex-col gap-1 border px-3 py-2", CHIP[v.status])}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span aria-hidden className="text-xs">
          {CHIP_ICON[v.status]}
        </span>
        <code className={cx("break-all text-sm font-medium", v.status === "dropped" && "line-through decoration-muted/60")}>{v.name}</code>
        <span className="sr-only">({VARIABLE_STATUS_LABEL[v.status]})</span>
        <span
          className={cx("tabular ml-auto px-1.5 font-mono text-xs", improves ? "font-medium text-ink" : "text-muted")}
          title="WAPE change when the variable is added (negative = improvement)"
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

const SECTION_LABEL: Record<RationaleKind, string> = { kept: "Kept", dropped: "Dropped", final: "Result", note: "Note" };
const SECTION_STYLE: Record<RationaleKind, string> = {
  kept: "border border-ink text-ink",
  dropped: "border border-line text-muted",
  final: "bg-ink text-paper",
  note: "border border-dashed border-line text-muted",
};

function RationaleItem({ text }: { text: string }) {
  const lead = leadingVariable(text);
  if (!lead) return <>{text}</>;
  return (
    <>
      <code className="font-mono text-xs font-medium text-ink">{lead.name}</code> {lead.rest.replace(/^[:,—–-]\s*/, "")}
    </>
  );
}

/** The tuner's freeze rationale, split into its Kept / Dropped / Result / Note sections. */
function Rationale({ text }: { text: string }) {
  const sections = parseRationale(text);
  return (
    <div className="space-y-3">
      {sections.map((sec, i) => (
        <section key={i} className="space-y-1">
          {sec.kind && (
            <h4 className={cx("inline-block px-1.5 py-0.5 font-mono text-[11px] uppercase tracking-[0.05em]", SECTION_STYLE[sec.kind])}>
              {SECTION_LABEL[sec.kind]}
            </h4>
          )}
          {sec.items.length > 1 ? (
            <ul className="list-disc space-y-1 pl-5 text-ink marker:text-muted">
              {sec.items.map((it, j) => (
                <li key={j}>
                  <RationaleItem text={it} />
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-ink">
              <RationaleItem text={sec.items[0] ?? ""} />
            </p>
          )}
        </section>
      ))}
    </div>
  );
}

function TargetPanel({ t, onJob }: { t: ExperimentTarget; onJob: (j: TrackedJob) => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const label = TARGET_LABEL[t.target as Target] ?? t.target;
  const runs = groupRuns(t.experiments);
  const folds = Math.max(0, ...runs.map((r) => r.folds));
  // A run's WAPE can be null (or NaN once averaged): it is shown as "—" and never counts as the best.
  const best = runs.reduce<number | null>((b, e) => {
    const w: number | null = e.wape;
    return w != null && Number.isFinite(w) && (b == null || w < b) ? w : b;
  }, null);

  async function retune(v: VariableInfo) {
    setBusy(v.name);
    setError(null);
    try {
      const { job_id } = await api.addVariable({ target: t.target, name: v.name });
      onJob({ id: job_id, label: `Re-tuning ${label.toLowerCase()} with “${v.name}”` });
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
        <Card className="lg:col-span-2" title="Frozen configuration" actions={t.frozen ? <TraceLink href={t.frozen.langfuse_url} /> : null}>
          {t.frozen ? (
            <div className="space-y-3 text-sm">
              <ul className="flex flex-wrap gap-1.5">
                {t.frozen.vars.length ? (
                  t.frozen.vars.map((v) => (
                    <li key={v} className="border border-ink px-2 py-0.5 font-mono text-[12px] text-ink">
                      {v}
                    </li>
                  ))
                ) : (
                  <li className="text-muted">history only</li>
                )}
              </ul>
              <Rationale text={t.frozen.rationale} />
              <p className="text-xs text-muted">Frozen on {fmtDateTime(t.frozen.frozen_at)} by Mistral Vibe (Mistral Large 4).</p>
            </div>
          ) : (
            <p className="text-sm text-muted">No frozen configuration for this target yet.</p>
          )}
        </Card>
        <Card
          className="lg:col-span-3"
          title="Validation WAPE per run"
          subtitle={`${runs.length} runs${folds > 1 ? `, mean over ${folds} validation folds` : ""}${best != null ? ` · best: ${fmtRatioPct(best)}` : ""} · large dot = frozen configuration`}
        >
          <ExperimentTimeline experiments={runs} frozenVars={t.frozen?.vars} />
        </Card>
      </div>

      <Card
        title="Variables"
        subtitle="ΔWAPE = effect of adding the variable on the validation WAPE (negative = improvement). Adding a variable back re-runs a Vibe tuning on the validation folds."
      >
        {error && (
          <p role="alert" className="mb-3 bg-crit-bg px-3 py-2 text-sm text-act">
            {error}
          </p>
        )}
        <div className="space-y-4">
          {STATUS_ORDER.map((st) => {
            const vars = t.variables.filter((v) => v.status === st);
            if (!vars.length) return null;
            return (
              <section key={st}>
                <h3 className="label mb-2">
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

      <Card title="Run log">
        <ol className="divide-y divide-line">
          {[...runs].reverse().map((e) => {
            const idx = runs.indexOf(e) + 1;
            const note = splitNote(e.note);
            return (
              <li key={e.run_id} className="grid gap-1 py-2.5 text-sm sm:grid-cols-[3rem_9rem_5rem_1fr_auto] sm:items-baseline sm:gap-3">
                <span className="tabular font-medium text-muted">#{idx}</span>
                <span className="tabular text-xs text-muted">{fmtDateTime(e.ts)}</span>
                <span className="tabular font-semibold text-ink">{fmtRatioPct(e.wape)}</span>
                <span className="min-w-0">
                  {note.label && <span className="mr-1.5 bg-paper-2 px-1 py-px font-mono text-[11px] uppercase tracking-[0.05em] text-muted">{note.label}</span>}
                  <span className="text-ink">{note.text}</span>
                  <span className="mt-0.5 block break-words font-mono text-xs text-muted">{e.vars.length ? e.vars.join(" + ") : "history only"}</span>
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
      addJob({ id: job_id, label: "Signal discovery (H agent)" });
    } catch (e) {
      setDiscoverError(e instanceof Error ? e.message : String(e));
    } finally {
      setDiscovering(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Experiments"
        subtitle="Mistral Vibe chooses the variables of each Timestral forecast on validation folds; the H agent (computer use) discovers new external signals."
      />

      <Card title="Discover external signals" subtitle="The H agent browses the web, extracts dated signals (harvests, strikes, events) and records them as candidate variables.">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
          <label className="min-w-0 flex-1 text-sm">
            <span className="sr-only">Instructions for the H agent</span>
            <textarea rows={2} value={query} onChange={(e) => setQuery(e.target.value)} className="w-full border border-line bg-paper px-2 py-1.5 focus:border-ink focus:outline-none" />
          </label>
          <Button variant="accent" onClick={discover} disabled={discovering}>
            {discovering ? "Starting…" : "Run a discovery (H agent)"}
          </Button>
        </div>
        {discoverError && (
          <p role="alert" className="mt-2 text-sm text-act">
            {discoverError}
          </p>
        )}
      </Card>

      {jobs.length > 0 && (
        <section aria-label="Running jobs" className="space-y-2">
          {jobs.map((j) => (
            <JobPanel key={j.id} job={j} onDismiss={() => setJobs((js) => js.filter((x) => x.id !== j.id))} />
          ))}
        </section>
      )}

      {error ? (
        <ErrorState error={error} onRetry={() => mutate()} />
      ) : !data || !t ? (
        <SkeletonChart height={420} label="Loading the experiments" />
      ) : (
        <>
          <Tabs
            label="Forecast target"
            value={t.target}
            onChange={setTarget}
            options={data.targets.map((x) => ({ value: x.target, label: TARGET_LABEL[x.target as Target] ?? x.target }))}
          />
          <TargetPanel key={t.target} t={t} onJob={addJob} />
        </>
      )}

      <Note>
        Every run (Vibe, H agent, Mistral Large 4 explanations) is traced in Langfuse. Tuning never sees the{" "}
        <Link href="/backtest" className="font-medium underline underline-offset-2">
          backtest
        </Link>{" "}
        holdout.
      </Note>
    </div>
  );
}
