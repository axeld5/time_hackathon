"use client";

import { useEffect, useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import { api } from "./api";
import type { LiveSignal } from "./events";
import type { Job, ProposalStatusFilter } from "./types";

const opts = { revalidateOnFocus: false, shouldRetryOnError: false };

export const useOverview = () => useSWR("overview", () => api.getOverview(), opts);
export const useDemand = () => useSWR("demand", () => api.getDemand(), opts);
export const useMaterials = () => useSWR("materials", () => api.getMaterials(), opts);
export const useMaterial = (id: string) => useSWR(["material", id], () => api.getMaterial(id), opts);
export const useSuppliers = () => useSWR("suppliers", () => api.getSuppliers(), opts);
export const useProposals = (status: ProposalStatusFilter) =>
  useSWR(["proposals", status], () => api.getProposals(status), opts);
export const useBacktest = () => useSWR("backtest", () => api.getBacktest(), opts);
export const useExperiments = () => useSWR("experiments", () => api.getExperiments(), opts);

/**
 * Applied external events across materials, most recently announced first. An applied event raises the
 * material's risk to at least medium (backend api/views.py), so only at-risk materials are fetched.
 */
export function useLiveSignals() {
  const { data: materials, error: mErr } = useMaterials();
  const ids = (materials ?? []).filter((m) => m.risk !== "low").map((m) => m.material_id);
  const names = new Map((materials ?? []).map((m) => [m.material_id, m.name]));
  const res = useSWR(materials ? ["live-signals", ...ids] : null, async () => {
    const details = await Promise.all(ids.map((id) => api.getMaterial(id)));
    const seen = new Set<string>();
    const out: LiveSignal[] = [];
    details.forEach((d, i) => {
      for (const e of d.events ?? []) {
        const key = `${ids[i]}|${e.signal_id}`;
        if (e.status !== "applied" || seen.has(key)) continue;
        seen.add(key);
        out.push({ ...e, material_id: ids[i], material_name: names.get(ids[i]) ?? d.material.name });
      }
    });
    return out.sort((a, b) => b.announced_on.localeCompare(a.announced_on));
  }, opts);
  return { data: res.data, error: mErr ?? res.error, mutate: res.mutate };
}

/** material_id -> display name, from GET /api/materials (falls back to the id). */
export function useMaterialNames(): (id: string) => string {
  const { data } = useMaterials();
  const map = new Map((data ?? []).map((m) => [m.material_id, m.name]));
  return (id: string) => map.get(id) ?? id;
}

/** Revalidate every cached query (after a mutation that affects several views). */
export function useRefreshAll() {
  const { mutate } = useSWRConfig();
  return () => mutate(() => true);
}

/** Poll GET /api/jobs/{id} every `intervalMs` until done/failed. */
export function useJob(jobId: string | null, onFinish?: (job: Job) => void, intervalMs = 900) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!jobId) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const j = await api.getJob(jobId);
        if (!alive) return;
        setJob(j);
        setError(null);
        if (j.status === "done" || j.status === "failed") {
          onFinish?.(j);
          return;
        }
      } catch (e) {
        if (!alive) return;
        setError(e instanceof Error ? e.message : String(e));
      }
      timer = setTimeout(tick, intervalMs);
    };
    timer = setTimeout(tick, 150);
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
    // onFinish is intentionally not a dependency: polling restarts only when the job changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId, intervalMs]);

  return { job: job && job.job_id === jobId ? job : null, error: jobId ? error : null };
}
