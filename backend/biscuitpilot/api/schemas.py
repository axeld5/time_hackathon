"""
The HTTP contract as code: request bodies and response models of every `/api` route.

`schemas/openapi.json` is generated from these models (`bp openapi`, `make schema`) together with the
TypeScript types `schemas/api.gen.ts`. CI fails when either is stale. To change the contract, change a
model here, run `make schema` and commit the regenerated files.

Responses forbid undeclared fields (`extra="forbid"`): a view that starts emitting a field the contract
does not declare fails in the tests instead of being dropped silently.

Units: dates are ISO `YYYY-MM-DD` (periods: the first day of the month), amounts in EUR, material
quantities in the material's unit (kg), demand in tonnes. Text is in English.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

RiskLevel = Literal["low", "medium", "high"]
ProposalStatus = Literal["pending", "approved", "rejected", "modified"]
ReasonCode = Literal["replenish", "forward_buy", "supplier_switch", "safety_stock"]
Target = Literal["demand", "price", "volume"]
BacktestMethod = Literal["seasonal_naive", "timestral_history_only", "timestral_vibe", "timestral_enriched"]
VariableStatus = Literal["kept", "dropped", "never_tried", "discovered"]
JobStatus = Literal["queued", "running", "done", "failed"]
EventEffect = Literal["supply", "price", "none"]
VerificationStatus = Literal["verified", "unverified"]
EventStatus = Literal[
    "applied", "not_verified", "announced_after_decision", "outside_horizon", "no_effect", "no_supplier"
]


class Response(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- shared
class Site(Response):
    site_id: str
    name: str
    city: str
    country: str
    lat: float
    lon: float


class Product(Response):
    product_id: str
    name: str


class QuantilePoint(Response):
    """One forecast period. `actual` is null until the period is observed."""

    period: date
    p10: float
    p50: float
    p90: float
    actual: float | None


# --------------------------------------------------------------------------- GET /api/overview
class OverviewKpis(Response):
    demand_next_horizon_t: float = Field(description="sum of the P50 demand over the horizon, tonnes")
    demand_vs_last_year_pct: float | None = Field(description="null without last year's sales")
    purchase_budget_eur: float = Field(description="cost of the proposals not rejected")
    proposals_pending: int
    materials_at_risk: int = Field(description="materials whose risk is high or medium")


class Risk(Response):
    material_id: str
    level: RiskLevel
    message: str


class DemandTotalPoint(QuantilePoint):
    last_year: float | None


class Overview(Response):
    as_of: date = Field(description="last period of company history")
    decision_period: date
    horizon_months: int
    site: Site
    product: Product
    kpis: OverviewKpis
    risks: list[Risk]
    demand_total: list[DemandTotalPoint] = Field(description="one point per forecast month, tonnes")
    disclaimer: str


# --------------------------------------------------------------------------- GET /api/demand
class ChannelDemand(Response):
    channel_id: str
    name: str
    series: list[QuantilePoint] = Field(description="tonnes")


class Demand(Response):
    channels: list[ChannelDemand]


# --------------------------------------------------------------------------- materials and proposals
class MaterialSummary(Response):
    material_id: str
    name: str
    unit: str
    need_horizon_p50: float
    need_horizon_p90: float = Field(description="sum of the monthly P90 needs (conservative)")
    stock: float
    on_order: float
    cover_months: float | None = Field(description="stock on hand / mean monthly need; null without need")
    risk: RiskLevel
    pending_proposals: int


class MaterialMonth(Response):
    period: date
    need_p50: float
    need_p90: float
    projected_stock: float = Field(description="cumulated, not floored: negative = shortfall")
    incoming: float


class SupplierForecast(Response):
    supplier_id: str = Field(description="'<material_id>__<ISO2>', e.g. 'hazelnuts__TR'")
    name: str
    country: str
    nominal_lead_days: int
    price: list[QuantilePoint] = Field(description="import unit value, EUR/kg")
    delay_days: list[QuantilePoint] = Field(description="always empty: delays have no public data")
    fill_rate: list[QuantilePoint] = Field(description="availability = forecast imports / normal level, 0..1")
    import_volume_t: list[QuantilePoint] = Field(description="forecast imports from that country, tonnes")


class ProposalEvent(Response):
    """An external event applied to the inputs of a proposal's material (prescribe/events.py)."""

    name: str
    source_url: str
    announced_on: date
    effect: EventEffect
    magnitude: float = Field(description="m: availability x (1 - m) or price x (1 + m)")
    supplier_ids: list[str]


class Proposal(Response):
    proposal_id: str
    material_id: str
    material_name: str
    unit: str
    supplier_id: str
    supplier_name: str
    order_period: date
    delivery_period: date
    qty: float
    expected_unit_price: float
    expected_cost: float
    reason_code: ReasonCode
    explanation: str
    status: ProposalStatus
    qty_override: float | None
    langfuse_url: str | None
    po_id: str | None = Field(description="purchase order id once executed")
    event_adjusted: bool = Field(description="a supplier of the material had its inputs adjusted by an event")
    events: list[ProposalEvent]


class MaterialEvent(Response):
    """Every external signal scoped to the material, its suppliers or 'all', with why it applies or not."""

    signal_id: str
    name: str
    source_url: str
    announced_on: date
    effect: EventEffect
    magnitude: float
    start_period: date
    end_period: date
    description: str
    verification_status: VerificationStatus
    status: EventStatus
    supplier_ids: list[str]
    months: list[date] = Field(description="horizon months covered by the event")
    factor: float = Field(description="multiplier applied to availability (supply) or price")


class MaterialDetail(Response):
    material: MaterialSummary
    monthly: list[MaterialMonth]
    suppliers: list[SupplierForecast] = Field(description="may be empty (no public import flow)")
    proposals: list[Proposal]
    events: list[MaterialEvent]


# --------------------------------------------------------------------------- GET /api/suppliers
class SupplierSummary(Response):
    supplier_id: str
    name: str
    material_id: str
    country: str
    city: str = Field(description="the country name: an import flow has no city")
    lat: float = Field(description="country centroid")
    lon: float
    nominal_lead_days: int
    price_trend_pct: float
    delay_days_p50: float | None = Field(description="always null: delays have no public data")
    fill_rate_p50: float
    risk: RiskLevel


class Suppliers(Response):
    site: Site
    suppliers: list[SupplierSummary]


# --------------------------------------------------------------------------- human decisions
class DecisionBody(BaseModel):
    decided_by: str = Field(min_length=1)
    comment: str = ""


class ModifyBody(DecisionBody):
    qty: float = Field(gt=0)


class ExecuteResult(Response):
    po_id: str
    status: Literal["outbox"]


# --------------------------------------------------------------------------- GET /api/backtest
class BacktestMethodScore(Response):
    method: BacktestMethod
    wape: float | None
    bias: float | None
    coverage: float | None = Field(description="share of actuals inside P10-P90")
    wql: float | None = Field(description="weighted quantile loss over P10/P50/P90")
    mase: float | None = Field(description="< 1 beats the seasonal naive")
    vars: list[str]


class BacktestPoint(Response):
    """demand: total; volume: sum over the suppliers (t); price: mean over the suppliers (EUR/kg)."""

    period: date
    actual: float | None
    seasonal_naive: float | None
    timestral_history_only: float | None
    timestral_vibe: float | None
    timestral_enriched: float | None
    p10: float | None
    p90: float | None


class BacktestTarget(Response):
    target: Target
    decision_period: date
    methods: list[BacktestMethodScore]
    series: list[BacktestPoint]


class Backtest(Response):
    decision_period: date
    available_decisions: list[date] = Field(description="every backtested window")
    targets: list[BacktestTarget]


# --------------------------------------------------------------------------- GET /api/experiments
class FrozenConfig(Response):
    vars: list[str]
    rationale: str
    frozen_at: str = Field(description="ISO timestamp (UTC)")
    langfuse_url: str | None


class Experiment(Response):
    run_id: str
    ts: str = Field(description="ISO timestamp (UTC)")
    fold: date
    vars: list[str]
    wape: float | None
    wql: float | None
    mase: float | None
    note: str
    langfuse_url: str | None


class VariableInfo(Response):
    name: str
    description: str
    status: VariableStatus
    delta_wape: float | None = Field(description="WAPE change when the variable is added; negative = better")
    note: str


class ExperimentTarget(Response):
    target: Target
    frozen: FrozenConfig | None
    experiments: list[Experiment]
    variables: list[VariableInfo]


class Experiments(Response):
    targets: list[ExperimentTarget]


# --------------------------------------------------------------------------- jobs
class VariableBody(BaseModel):
    target: str
    name: str = Field(min_length=1)


class DiscoverBody(BaseModel):
    query: str = Field(min_length=1)


class JobRef(Response):
    job_id: str


class Job(Response):
    job_id: str
    kind: str
    status: JobStatus
    log: list[str]
    result: dict[str, Any]


# --------------------------------------------------------------------------- health
class Health(Response):
    status: Literal["ok"]
    database: str
    storage: Literal["local", "cloud"]
    db_released: bool = Field(description="the DB is temporarily released for a job (read routes answer 503)")
    schema_version: int | None = Field(description="highest applied migration; null if unknown right now")
