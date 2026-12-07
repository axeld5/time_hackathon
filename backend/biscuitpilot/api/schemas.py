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
from enum import StrEnum
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..prescribe.publish import RiskKind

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


# --------------------------------------------------------------------------- GET /api/live-signals
class LiveSignal(MaterialEvent):
    """An applied event with the material it applies to (one row per material and event)."""

    material_id: str
    material_name: str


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
    status: Literal["ok", "unavailable"] = Field(description="'unavailable' (HTTP 503) when the database cannot answer")
    database: str
    storage: Literal["local", "cloud"]
    db_released: bool = Field(description="the DB is temporarily released for a job (read routes answer 503)")
    schema_version: int | None = Field(description="highest applied migration; null if unknown right now")


# =========================================================================== company-scoped resources
# docs/API_CONTRACT.md: every route below lives under /api/companies/{company_id}. Collections are
# paginated: `items` in a stable order, `next_cursor` (opaque, tied to the filters) or null on the last page.


class ProductKind(StrEnum):
    FINISHED = "finished"
    INTERMEDIATE = "intermediate"
    MATERIAL = "material"


class ForecastTarget(StrEnum):
    DEMAND = "demand"
    PRICE = "price"
    VOLUME = "volume"


class ForecastKind(StrEnum):
    LIVE = "live"
    BACKTEST = "backtest"


class MeasuredQuantity(StrEnum):
    SALES_DEMAND = "sales_demand"
    PURCHASE_PRICE = "purchase_price"
    IMPORT_VOLUME = "import_volume"


class DecisionKind(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"
    MODIFIED = "modified"


class PurchaseOrderStatus(StrEnum):
    OUTBOX = "outbox"


class Company(Response):
    company_id: str
    name: str
    country: str = Field(description="ISO2")
    sector: str = Field(description="NACE Rev. 2 code, '' if unknown")
    description: str


class CompanyCollection(Response):
    items: list[Company]
    next_cursor: str | None


class CompanySite(Response):
    site_id: str
    company_id: str
    name: str
    city: str
    region: str
    country: str
    lat: float
    lon: float


class SiteCollection(Response):
    items: list[CompanySite]
    next_cursor: str | None


class CatalogProduct(Response):
    product_id: str
    name: str
    kind: ProductKind
    unit: str = Field(description="base unit: 't' for manufactured items, the purchase unit for materials")
    has_recipe: bool = Field(description="a recipe is stored for this product (GET .../recipe answers 200)")


class ProductCollection(Response):
    items: list[CatalogProduct]
    next_cursor: str | None


class RecipeInput(Response):
    product_id: str
    name: str
    kind: ProductKind
    quantity: float = Field(description="input quantity per `output_quantity` of the output, in `unit`")
    unit: str
    has_recipe: bool = Field(description="an intermediate input links to its own recipe")


class Recipe(Response):
    product_id: str
    name: str
    output_quantity: float
    output_unit: str
    inputs: list[RecipeInput]


class CompanySupplier(Response):
    supplier_id: str = Field(description="'<material_id>__<ISO2>', e.g. 'hazelnuts__TR'")
    company_id: str
    name: str
    product_id: str = Field(description="the purchased material it supplies")
    country: str = Field(description="ISO2")
    city: str
    lat: float
    lon: float
    nominal_lead_days: int
    min_order: float = Field(description="in the material's unit")
    unit: str
    source: str = Field(description="'comext' (real import flow) or 'synthetic'")


class SupplierCollection(Response):
    items: list[CompanySupplier]
    next_cursor: str | None


class InventoryLine(Response):
    product_id: str
    name: str
    quantity: float
    unit: str


class InventoryCollection(Response):
    site_id: str
    as_of: date | None = Field(description="snapshot date; null when the site has no snapshot")
    items: list[InventoryLine]
    next_cursor: str | None


class ForecastSeries(Response):
    target: ForecastTarget
    series_id: str
    product_id: str
    site_id: str | None
    channel_id: str | None
    supplier_id: str | None
    quantity: MeasuredQuantity
    unit: str
    decision_periods: list[date]
    methods: list[str]


class ForecastRunTarget(Response):
    target: ForecastTarget
    models: list[str]
    methods: list[str]
    config_vars: list[str] = Field(description="covariates used by the run for this target")
    cutoffs: list[date] = Field(description="decision periods: the first forecast period of each window")
    horizon_months: int


class ForecastRunSummary(Response):
    run_id: str
    kind: ForecastKind
    created_at: str = Field(description="ISO timestamp (UTC)")
    targets: list[ForecastTarget]
    series_count: int


class ForecastRun(ForecastRunSummary):
    target_configs: list[ForecastRunTarget]
    trace_url: str | None = Field(description="null: forecast runs store no trace reference yet")
    series: list[ForecastSeries]


class ForecastRunCollection(Response):
    items: list[ForecastRunSummary]
    next_cursor: str | None


class ForecastPoint(Response):
    decision_period: date
    method: str
    period: date
    p10: float | None
    p50: float | None
    p90: float | None


class ForecastPointCollection(Response):
    run_id: str
    target: ForecastTarget
    series_id: str
    unit: str
    items: list[ForecastPoint]
    next_cursor: str | None


class BacktestSummary(Response):
    backtest_id: str = Field(description="'<run_id>.<target>.<decision_period>'")
    run_id: str
    target: ForecastTarget
    decision_period: date
    created_at: str = Field(description="ISO timestamp (UTC)")
    methods: list[str]


class BacktestCollection(Response):
    items: list[BacktestSummary]
    next_cursor: str | None


class BacktestDetail(BacktestSummary):
    test_from: date | None = Field(description="first evaluated period")
    test_to: date | None = Field(description="last evaluated period (inclusive)")
    baseline_method: str
    scores: list[BacktestMethodScore]
    series_ids: list[str]
    trace_url: str | None


class EvaluationPoint(Response):
    method: str
    period: date
    p10: float | None
    p50: float | None
    p90: float | None
    actual: float | None


class EvaluationPointCollection(Response):
    backtest_id: str
    series_id: str
    unit: str
    items: list[EvaluationPoint]
    next_cursor: str | None


class ExperimentFold(Response):
    fold: date
    wape: float | None
    bias: float | None
    coverage: float | None
    wql: float | None
    mase: float | None


class ExperimentSummary(Response):
    experiment_id: str
    target: ForecastTarget
    created_at: str = Field(description="ISO timestamp (UTC) of the first fold")
    agent: str
    vars: list[str]
    note: str
    mean_wape: float | None


class ExperimentCollection(Response):
    items: list[ExperimentSummary]
    next_cursor: str | None


class ExperimentDetail(ExperimentSummary):
    folds: list[ExperimentFold]
    trace_url: str | None


class Plan(Response):
    plan_id: str = Field(description="the `bp propose` run that published the plan")
    company_id: str
    site_id: str
    product_id: str = Field(description="finished product planned")
    created_at: str = Field(description="ISO timestamp (UTC)")
    decision_period: date
    horizon_months: int
    forecast_run_ids: list[str] = Field(description="forecast runs the plan used (GET .../forecast-runs/{run_id})")
    inventory_as_of: date = Field(description="inventory snapshot the plan started from")
    proposal_count: int
    expected_cost_eur: float


class PlanCollection(Response):
    items: list[Plan]
    next_cursor: str | None


class PlanRequirement(Response):
    output_product_id: str = Field(description="finished good or intermediate causing the requirement")
    product_id: str = Field(description="required input")
    period: date
    qty_p50: float
    qty_p90: float
    unit: str


class PlanRequirementCollection(Response):
    plan_id: str
    items: list[PlanRequirement]
    next_cursor: str | None


class InventoryProjection(Response):
    product_id: str
    period: date
    need_p50: float
    need_p90: float
    incoming_qty: float = Field(description="open orders and executed purchase orders arriving in the period")
    planned_qty: float = Field(description="receipts the plan schedules (proposed now or re-planned later)")
    safety_stock: float
    projected_qty: float = Field(description="end-of-period stock, floored at 0")
    shortfall_qty: float = Field(description="need the stock cannot cover in the period")
    cover_months: float | None = Field(description="projected stock / mean need of the next months; null without need")
    unit: str


class InventoryProjectionCollection(Response):
    plan_id: str
    items: list[InventoryProjection]
    next_cursor: str | None


class PlanRisk(Response):
    risk_id: str
    product_id: str
    supplier_id: str | None = Field(description="null for a material-wide risk")
    kind: RiskKind
    level: RiskLevel
    period: date | None
    message: str


class PlanRiskCollection(Response):
    plan_id: str
    items: list[PlanRisk]
    next_cursor: str | None


class Decision(Response):
    decision_id: str
    proposal_id: str
    decision: DecisionKind
    quantity: float | None = Field(description="approved quantity of a modification, null otherwise")
    decided_by: str
    comment: str
    decided_at: str = Field(description="ISO timestamp (UTC)")


class DecisionCollection(Response):
    items: list[Decision]
    next_cursor: str | None


class DecisionCreate(BaseModel):
    decision: DecisionKind
    decided_by: str = Field(min_length=1)
    comment: str = ""
    quantity: float | None = Field(default=None, gt=0, description="required for a modification")

    @model_validator(mode="after")
    def _quantity_iff_modified(self) -> Self:
        if (self.decision == DecisionKind.MODIFIED) != (self.quantity is not None):
            raise ValueError("quantity is required for a modification and only for a modification")
        return self


class ProposalResource(Proposal):
    plan_id: str
    current_decision: Decision | None
    purchase_order_id: str | None


class ProposalCollection(Response):
    items: list[ProposalResource]
    next_cursor: str | None


class PurchaseOrder(Response):
    purchase_order_id: str
    proposal_id: str
    supplier_id: str
    product_id: str
    quantity: float
    unit: str
    order_period: date
    status: PurchaseOrderStatus
    created_at: str = Field(description="ISO timestamp (UTC)")


class PurchaseOrderCollection(Response):
    items: list[PurchaseOrder]
    next_cursor: str | None


class PurchaseOrderCreate(BaseModel):
    proposal_id: str = Field(min_length=1)
