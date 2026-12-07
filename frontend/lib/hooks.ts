"use client";

import { useEffect, useState } from "react";
import useSWR, { type SWRConfiguration, useSWRConfig } from "swr";
import { api, isRetryable } from "./api";
import type { Job, ProposalStatusFilter } from "./types";

const MAX_RETRIES = 4;

/**
 * SWR options of every GET: no refetch on focus; a failed read is retried with exponential backoff
 * (~0.5, 1, 2, 4 s, jittered) unless the error cannot heal by itself (4xx other than 408/429).
 */
export const getOptions: SWRConfiguration = {
  revalidateOnFocus: false,
  shouldRetryOnError: true,
  onErrorRetry: (err, _key, _config, revalidate, revalidateOpts) => {
    const { retryCount } = revalidateOpts;
    if (!isRetryable(err) || retryCount > MAX_RETRIES) return;
    const delay = 500 * 2 ** (retryCount - 1) * (0.75 + Math.random() / 2);
    // pass SWR's options through as they are (retryCount and dedupe: a retry joins a request in flight)
    setTimeout(() => revalidate(revalidateOpts), delay);
  },
};
const opts = getOptions;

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
 * Applied external events across materials, most recently announced first: one GET /api/live-signals
 * (the backend joins every material's events; an applied event raises the material's risk to medium or more).
 */
export const useLiveSignals = () => useSWR("live-signals", () => api.getLiveSignals(), opts);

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
