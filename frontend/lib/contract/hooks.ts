"use client";

import useSWR, { useSWRConfig } from "swr";
import { getOptions } from "../hooks";
import { contract } from "./client";
import type { CatalogProduct, CompanySupplier, InventoryProjection, Plan, PlanRisk, ProposalResource } from "./types";

const opts = getOptions; // retries with backoff, as every GET

export interface PlanData {
  companyId: string;
  plan: Plan;
  materials: CatalogProduct[];
  suppliers: CompanySupplier[];
  projections: InventoryProjection[];
  risks: PlanRisk[];
  proposals: ProposalResource[];
}

/**
 * The selected company's latest published plan and everything read alongside it. The company is the first
 * one the API lists (one seeded company today); the plan is the newest published one.
 */
export function usePlanData(): { data: PlanData | null; error: unknown; noPlan: boolean } {
  const companies = useSWR("contract:companies", () => contract.companies(), opts);
  const companyId = companies.data?.[0]?.company_id ?? null;
  const plans = useSWR(companyId ? ["contract:plans", companyId] : null, () => contract.plans(companyId!), opts);
  const plan = plans.data?.[0] ?? null;
  const c = companyId;
  const p = plan?.plan_id ?? null;
  const materials = useSWR(c ? ["contract:materials", c] : null, () => contract.materials(c!), opts);
  const suppliers = useSWR(c ? ["contract:suppliers", c] : null, () => contract.suppliers(c!), opts);
  const projections = useSWR(c && p ? ["contract:projections", c, p] : null, () => contract.projections(c!, p!), opts);
  const risks = useSWR(c && p ? ["contract:risks", c, p] : null, () => contract.risks(c!, p!), opts);
  const proposals = useSWR(c && p ? ["contract:proposals", c, p] : null, () => contract.proposals(c!, p!), opts);

  const error = companies.error ?? plans.error ?? materials.error ?? suppliers.error ?? projections.error ?? risks.error ?? proposals.error;
  const noPlan = !!plans.data && plans.data.length === 0;
  const ready = c && plan && materials.data && suppliers.data && projections.data && risks.data && proposals.data;
  return {
    data: ready
      ? {
          companyId: c,
          plan,
          materials: materials.data!,
          suppliers: suppliers.data!,
          projections: projections.data!,
          risks: risks.data!,
          proposals: proposals.data!,
        }
      : null,
    error,
    noPlan,
  };
}

/** Re-read the plan's proposals after a decision or an order. */
export function useRefreshProposals() {
  const { mutate } = useSWRConfig();
  return () => mutate((key) => Array.isArray(key) && key[0] === "contract:proposals");
}
