"""
Single source of truth for Riskstral: the period calendar and key dates, site, product, forecast
targets, the base variable registry and planning constants.

Time is bucketed in periods of `PERIOD_FREQ` (default: months). A period is identified by the date
of its first day (`datetime.date`), e.g. 2026-11-01 for November 2026.

Data provenance
- REAL (public): national production indices (Eurostat `sts_inpr_m`), French imports by product and
  origin country in tonnes and euros (Eurostat Comext `DS-045409`), commodity price indices (FRED), the
  calendar. Loaded by `bp load-eurostat` (biscuitpilot/ingest/eurostat.py).
- SYNTHETIC: the company's sales (anchored on the real French biscuit production index), stocks,
  open orders and supplier commercial terms (lead times, minimum orders). Built by `bp generate`
  (biscuitpilot/simulate/company.py).
- MASTER DATA: purchased materials and the recipe (bill of materials) in biscuitpilot/master/*.csv.
The use case is inspired by the Biscuiterie de Quimper; no figure comes from the company.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

import pandas as pd

# --------------------------------------------------------------------------- env
REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
DATA_DIR = BACKEND_DIR / "data"  # local cache (gitignored)
AGENT_WORKSPACE = BACKEND_DIR / "agent_workspace"


def env_value(raw: str) -> str:
    """Value of a .env line: quotes removed; an unquoted value ends at an inline ` # comment`
    (`KEY=   # note` is empty, `KEY=#abc` is `#abc`)."""
    v = raw.strip()
    if v[:1] in ('"', "'"):
        end = v.find(v[0], 1)
        return v[1:end] if end > 0 else v[1:]
    # split before stripping, so a comment right after `=` and a blank is still a comment
    return re.split(r"\s+#", raw.rstrip(), maxsplit=1)[0].strip()


def load_env() -> None:
    """Load KEY=VALUE pairs from the repo-root .env (or $BP_ENV_FILE) without overriding the env."""
    path = Path(os.environ.get("BP_ENV_FILE", REPO_ROOT / ".env"))
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), env_value(v))


load_env()

DATABASE = os.environ.get("BP_DATABASE", "biscuitpilot")

MISTRAL_MODEL = "mistral-large-4-0"  # Mistral API id (alias mistral-large-4)
VIBE_MODEL_ALIAS = "mistral-large-4"
# USD per million tokens: list prices from https://docs.mistral.ai/models/mistral-large-4-0, read 2026-12-05
MISTRAL_PRICE_INPUT_PER_MTOK = float(os.environ.get("MISTRAL_PRICE_INPUT_PER_MTOK") or 0.7)
MISTRAL_PRICE_CACHED_INPUT_PER_MTOK = float(os.environ.get("MISTRAL_PRICE_CACHED_INPUT_PER_MTOK") or 0.07)
MISTRAL_PRICE_OUTPUT_PER_MTOK = float(os.environ.get("MISTRAL_PRICE_OUTPUT_PER_MTOK") or 2.1)
TIMESTRAL_MODELS = {"28M": "mistralai/Timestral-28M", "209M": "mistralai/Timestral-209M"}
TIMESTRAL_FINAL_MODEL = TIMESTRAL_MODELS["209M"]  # final live + backtest forecasts
# The model the tuning loop scores experiments with: 28M (default, ~4.5x faster) or 209M (BP_TUNING_MODEL=209M,
# the model that is deployed: variable gains found on 28M did not carry over to 209M on the 2026 holdout).
TIMESTRAL_TUNING_MODEL = TIMESTRAL_MODELS.get(
    os.environ.get("BP_TUNING_MODEL", "28M"), os.environ.get("BP_TUNING_MODEL", "28M")
)
SEED = 42

# --------------------------------------------------------------------------- periods
PERIOD_FREQ = "MS"  # pandas offset alias: 'MS' = month start ('W-MON' = weeks)
PERIODS_PER_YEAR = {"MS": 12, "W-MON": 52}[PERIOD_FREQ]
PERIOD_NAME = {"MS": "month", "W-MON": "week"}[PERIOD_FREQ]
DAYS_PER_PERIOD = 365.25 / PERIODS_PER_YEAR
SEASON_LENGTH = PERIODS_PER_YEAR  # MASE seasonal-naive scale and the seasonal naive baseline


def _offset():
    return pd.tseries.frequencies.to_offset(PERIOD_FREQ)


def period_of(d) -> date:
    """The period (its first day) containing date `d`."""
    return _offset().rollback(pd.Timestamp(d).normalize()).date()


def add_periods(d, n: int) -> date:
    """Period `n` periods after (n < 0: before) the period containing `d`."""
    return (pd.Timestamp(period_of(d)) + n * _offset()).date()


def period_index(start, n: int) -> pd.DatetimeIndex:
    return pd.date_range(pd.Timestamp(period_of(start)), periods=max(int(n), 0), freq=PERIOD_FREQ)


def periods(start, n: int) -> list[date]:
    return [d.date() for d in period_index(start, n)]


def periods_between(start, end) -> int:
    """Number of periods from `start` (included) to `end` (excluded)."""
    return len(
        pd.date_range(pd.Timestamp(period_of(start)), pd.Timestamp(period_of(end)), freq=PERIOD_FREQ, inclusive="left")
    )


# Key dates, derived from the last month available in the public data (`bp load-eurostat` checks them):
# - FR/C1072 (the demand anchor) ends 2026-10 -> company history ends 2026-10, the live plan starts 2026-11;
# - Comext imports end 2026-08 (EU partners are published ~2-3 months late) -> the final holdout is the last
#   HORIZON months observed for EVERY target: 2026-03..2026-08, never scored while tuning, backtested once;
# - validation folds: HORIZON-long windows tiling the 18 months right before the holdout.
# The horizon is 6 months by default; BP_HORIZON=3 (or 1, 2) tiles the same 18 validation months and the same
# 6 holdout months with shorter windows (3 months: 6 folds, 2 holdout windows). An experiment protocol: it runs
# on its own database copy (db.py refuses the default one), its scores are not comparable with 6-month ones.
DATA_START = date(2015, 1, 1)  # first month fetched from the public APIs
HISTORY_START = DATA_START  # first period given to the models as context (targets + covariates)
HISTORY_END = date(2026, 10, 1)  # last period of company data (sales, stock snapshot)
DEFAULT_HORIZON = 6
HORIZON = int(os.environ.get("BP_HORIZON") or DEFAULT_HORIZON)  # forecast horizon in periods (months)
LIVE_DECISION = date(2026, 11, 1)  # first period of the live plan
VALIDATION_START = date(2024, 9, 1)  # first month scored by a validation fold
HOLDOUT_START, HOLDOUT_MONTHS = date(2026, 3, 1), 6  # final holdout 2026-03..2026-08, never seen while tuning
if HORIZON not in (1, 2, 3, 6):
    raise ValueError(f"BP_HORIZON={HORIZON}: must divide the 18 validation and 6 holdout months (1, 2, 3 or 6)")
# windows no tuning fold may overlap: the holdout tiled by HORIZON (one window at 6 months)
TEST_DECISIONS = periods(HOLDOUT_START, HOLDOUT_MONTHS)[::HORIZON]
HOLDOUT_DECISION = TEST_DECISIONS[0]
VALIDATION_DECISIONS = periods(VALIDATION_START, periods_between(VALIDATION_START, HOLDOUT_START))[::HORIZON]


# Low-data protocol: BP_CONTEXT=12 gives the model at most the last 12 months before each cut (rolling, per
# forecast) instead of everything since HISTORY_START. The MASE scale still uses the full published history.
CONTEXT_MONTHS: int | None = int(os.environ.get("BP_CONTEXT") or 0) or None
if CONTEXT_MONTHS is not None and CONTEXT_MONTHS < SEASON_LENGTH:
    raise ValueError(f"BP_CONTEXT={CONTEXT_MONTHS}: at least one season ({SEASON_LENGTH}) of context is needed")


def default_protocol() -> bool:
    """True when tuning runs with the default horizon, tuning model and full context (the main database's
    experiments)."""
    return HORIZON == DEFAULT_HORIZON and TIMESTRAL_TUNING_MODEL == TIMESTRAL_MODELS["28M"] and not CONTEXT_MONTHS


def protocol_name() -> str:
    """E.g. 'h6-28M', 'h3-209M', 'h3-209M-c12': the horizon, tuning model (and context cap) the experiments
    are scored with."""
    size = next((k for k, v in TIMESTRAL_MODELS.items() if v == TIMESTRAL_TUNING_MODEL), TIMESTRAL_TUNING_MODEL)
    return f"h{HORIZON}-{size}" + (f"-c{CONTEXT_MONTHS}" if CONTEXT_MONTHS else "")


# Business reference window, independent of the model context: the recent years (up to the holdout,
# excluded) used to pick the suppliers (top origin countries of each material = the forecast series) and
# a flow's "normal" monthly level (availability, prescription). Kept fixed when the context length changes.
REFERENCE_WINDOW_START = date(2023, 1, 1)


def history_periods() -> list[date]:
    return periods(HISTORY_START, periods_between(HISTORY_START, add_periods(HISTORY_END, 1)))


# Publication lag: at a decision taken on the first day of period d, the latest value available from a
# source is the one of period d - 1 - lag. The company knows its own sales up to last month (0);
# Eurostat production indices come ~6 weeks after the month (1); Comext trade flows ~10 weeks (2).
# External series fetched by the tuner (`bp fetch-series`) get the lag their source states, else "external".
PUBLICATION_LAG = {"company": 0, "eurostat": 1, "fred": 1, "comext": 2, "external": 1}


def index_lag(index_id: str) -> int:
    """Publication lag of a `real_indices` series from its id: 'FRED/..', 'COMEXT/..' and 'COMEXT_UV/..'
    (Comext tonnes / unit values), 'EXT/<slug>/lag<n>' (fetched series: n months, else the "external"
    default), 'DERIVED/<name>/lag<n>' (a derived variable: the largest lag of its inputs), else a Eurostat production index '<geo>/<nace>'."""
    if index_id.startswith(("EXT/", "DERIVED/")):  # fetched series, derived variables (forecast/derived.py)
        tail = index_id.rsplit("/", 1)[-1]
        return int(tail[3:]) if tail.startswith("lag") and tail[3:].isdigit() else PUBLICATION_LAG["external"]
    if index_id.startswith("FRED/"):
        return PUBLICATION_LAG["fred"]
    if index_id.startswith("COMEXT"):
        return PUBLICATION_LAG["comext"]
    return PUBLICATION_LAG["eurostat"]


# --------------------------------------------------------------------------- business
MASTER_DIR = Path(__file__).resolve().parent / "master"  # seed data (refdata.MASTER_DIR is the same folder)


@dataclass(frozen=True)
class Site:
    site_id: str
    name: str
    city: str
    lat: float
    lon: float
    region: str = ""
    country: str = "France"
    company_id: str = ""


def _seed_sites() -> list[Site]:
    """Sites of the seed companies (master/sites.csv): the demo factory is data, not code."""
    df = pd.read_csv(MASTER_DIR / "sites.csv", dtype=str, keep_default_na=False)
    return [
        Site(r.site_id, r.name, r.city, float(r.lat), float(r.lon), r.region, r.country, r.company_id)
        for r in df.itertuples()
    ]


SITES = _seed_sites()
MAIN_SITE = SITES[0].site_id

PRODUCT_ID = "choc_hazelnut_biscuit"
PRODUCT_NAME = "Chocolate-hazelnut biscuit"
PRODUCT_UNIT = "t"  # demand is forecast in tonnes of finished product per period
PRODUCT_LIST_PRICE_EUR_PER_KG = 9.0  # synthetic average net selling price (2023)

CHANNELS = {"all_channels": "All channels"}  # one demand series: the company's production need

# Synthetic company layer (simulate/company.py): demand = scale x real FR/C1072 index x noise
DEMAND_INDEX_ID = "FR/C1072"  # Eurostat: manufacture of rusks and biscuits, France
COMPANY_PEAK_MONTH_T = 1000.0  # the company's best month of the last 5 years, in tonnes
COMPANY_NOISE_SD = 0.03  # company-specific monthly noise (AR(1), 3 %)

DISCLAIMER = (
    "Supply and national production data: Eurostat (public). Company sales, stocks and supplier "
    "terms are synthetic. Use case inspired by the Biscuiterie de Quimper."
)

# --------------------------------------------------------------------------- public data
# Eurostat production indices loaded into `real_indices` as '<geo>/<nace_r2>'.
PRODUCTION_SERIES = ["FR/C1072", "FR/C107", "FR/C1082", "FR/C10", "FR/C104", "FR/C105", "FR/C106", "DE/C1072"]
FRED_SERIES = ["PCOCOUSDM", "PSUGAISAUSDM", "PWHEAMTUSDM", "PPOILUSDM"]  # stored as 'FRED/<id>'
# Per-flow sector indices: `bp load-eurostat` also fetches, for France and every supplier country, the
# production index of each material's NACE sector (master/materials.csv `nace`) and of its parent codes
# (fallback when the specific code is not published). Stored as '<ISO2>/<nace>'.
EUROSTAT_GEO = {"GB": "UK", "GR": "EL"}  # ISO2 -> Eurostat geo code where they differ
# Total French imports of each material's HS6 code from all origins (tonnes), stored as 'COMEXT/<hs6>'.

# --------------------------------------------------------------------------- candidate catalogue
# `bp load-eurostat` also loads a CATALOGUE of candidate covariate series (table `catalogue`, values in
# `real_indices`) that the tuner explores (`bp screen-vars`, `bp search-vars`) beyond BASE_VARIABLES:
# - production indices of every Eurostat country (+ the EU aggregate) for CATALOGUE_NACE and the NACE
#   codes of the materials (and their parents)                       '<ISO2>/<nace>'          prod_<iso2>_<nace>
# - French imports of every HS6 code of the materials (+ CATALOGUE_EXTRA_HS6) from EVERY origin country,
#   tonnes                                                           'COMEXT/<hs6>/<ISO2>'    imp_<hs6>_<iso2>
#   and their unit value, EUR/kg                                     'COMEXT_UV/<hs6>/<ISO2>' uv_<hs6>_<iso2>
#   (all origins together: 'COMEXT/<hs6>' imp_<hs6>_all, 'COMEXT_UV/<hs6>' uv_<hs6>_all)
# - FRED commodity / FX series FRED_SERIES + CATALOGUE_FRED_SERIES   'FRED/<id>'              fred_<id>
# A series enters the catalogue when it covers >= CATALOGUE_MIN_COVERAGE of the months from DATA_START to the
# last month of its dataset (non-zero months for import tonnes, valid months for unit values).
CATALOGUE_NACE = [
    "C10",
    "C101",
    "C102",
    "C103",
    "C104",
    "C105",
    "C1051",
    "C106",
    "C1061",
    "C107",
    "C1071",
    "C1072",
    "C1073",
    "C108",
    "C1081",
    "C1082",
    "C1083",
    "C109",
    "C11",
]
EUROSTAT_AGGREGATES = {"EU27_2020": "EU"}  # Eurostat aggregate geo -> code used in the names
CATALOGUE_EXTRA_HS6 = {  # related products (upstream / substitutes) of the materials
    "170114": "Raw cane sugar",
    "151110": "Crude palm oil",
    "151321": "Crude palm kernel oil",
    "170219": "Lactose (< 99 %)",
    "180100": "Cocoa beans",
    "180310": "Cocoa paste (not defatted)",
    "180400": "Cocoa butter",
    "180620": "Chocolate preparations in bulk (> 2 kg)",
    "040510": "Butter",
}
CATALOGUE_FRED_SERIES = [
    "PMAIZMTUSDM",
    "PBARLUSDM",
    "PSOYBUSDM",
    "PSUNOUSDM",
    "PROILUSDM",
    "POILBREUSDM",
    "PNGASEUUSDM",
    "PFOODINDEXM",
    "EXUSEU",
]
FRED_LABELS = {
    "PCOCOUSDM": "Global cocoa price, USD/t",
    "PSUGAISAUSDM": "Global sugar price, USD/lb",
    "PWHEAMTUSDM": "Global wheat price, USD/t",
    "PPOILUSDM": "Global palm oil price, USD/t",
    "PMAIZMTUSDM": "Global maize price, USD/t",
    "PBARLUSDM": "Global barley price, USD/t",
    "PSOYBUSDM": "Global soybean price, USD/t",
    "PSUNOUSDM": "Global sunflower oil price, USD/t",
    "PROILUSDM": "Global rapeseed oil price, USD/t",
    "POILBREUSDM": "Brent crude oil price, USD/barrel",
    "PNGASEUUSDM": "Natural gas price, Europe, USD/MMBtu",
    "PFOODINDEXM": "Global food price index",
    "EXUSEU": "Exchange rate, US dollars per euro",
}
CATALOGUE_MIN_COVERAGE = 0.8

# Pre-screening (`bp screen-vars`, deterministic, no LLM): rank correlation of the year-over-year growth of
# each catalogue series with the target's, at the lags a forecast can use, on data before the earliest
# validation fold only. The top SCREEN_TOP_K per target (scope 'all') and per material (price / volume)
# are what `bp search-vars` shows the tuner first.
SCREEN_TOP_K = 15
SCREEN_MIN_POINTS = 24  # overlapping YoY points needed for a correlation
# Series a target may not use: the synthetic demand is GENERATED from the demand anchor index (scale x
# index x noise), so for demand that index is a noisy copy of the target, not an external signal.
CATALOGUE_EXCLUDE = {"demand": [DEMAND_INDEX_ID]}

# Suppliers = origin countries of the French imports of each material's HS6 code (supplier_id
# '<material_id>__<ISO2>'): per material, the top countries by tonnes over the tuning window.
MAX_SUPPLIERS_PER_MATERIAL = 4
MIN_SUPPLIER_SHARE = 0.02  # of the material's imports over the tuning window
MIN_QTY_FOR_PRICE_T = 1.0  # unit value (EUR/kg) only when the monthly flow is >= 1 t
MAX_SHARE_OF_FLOW = 0.25  # the company can buy at most 25 % of a country's monthly flow

# --------------------------------------------------------------------------- forecasting
# target -> how its series are keyed (series_id convention used in `forecasts`)
TARGETS = {
    "demand": "channel_id",  # tonnes of finished product per month (company, synthetic)
    "price": "supplier_id",  # import unit value EUR/kg per origin country (real, Comext)
    "volume": "supplier_id",  # import tonnes per month per origin country (real, Comext)
}
TARGET_SOURCE = {"demand": "company", "price": "comext", "volume": "comext"}
TARGET_UNITS = {"demand": "t", "price": "EUR/kg", "volume": "t"}


def target_lag(target: str) -> int:
    return PUBLICATION_LAG[TARGET_SOURCE[target]]


@dataclass(frozen=True)
class Variable:
    name: str
    kind: str  # 'past' (known only up to the decision) | 'known' (known over the horizon too)
    targets: tuple  # targets it may help
    source: str  # where it lives: period_features | real_indices
    description: str = ""
    index_id: str = ""  # real_indices.index_id when source == 'real_indices'; a template such as
    # 'FR/{nace}' or '{country}/{nace}' makes the variable PER SERIES: each supplier series gets the index
    # of its own material ({nace}, {hs6}) / origin country ({country}); see features._series_index_ids.
    # For source == 'supply_flows' it is the column read for the series' own flow.

    @property
    def per_series(self) -> bool:
        return "{" in self.index_id or self.source == "supply_flows"


# Base variables visible to the agents from the start. Signals discovered later by the H agent are
# added dynamically from `external_signals`.
BASE_VARIABLES = [
    Variable("weekdays", "known", ("demand", "volume"), "period_features", "Number of weekdays (Mon-Fri) in the month"),
    Variable(
        "working_days_fr",
        "known",
        ("demand", "volume"),
        "period_features",
        "Weekdays minus French public holidays in the month",
    ),
    Variable(
        "fr_bakery_index",
        "past",
        ("demand",),
        "real_indices",
        "Eurostat production index, France, bakery and farinaceous products (C107)",
        "FR/C107",
    ),
    Variable(
        "fr_chocolate_index",
        "past",
        ("demand",),
        "real_indices",
        "Eurostat production index, France, cocoa, chocolate and confectionery (C1082)",
        "FR/C1082",
    ),
    Variable(
        "fr_food_index",
        "past",
        ("demand",),
        "real_indices",
        "Eurostat production index, France, food products (C10)",
        "FR/C10",
    ),
    Variable(
        "de_biscuit_index",
        "past",
        ("demand",),
        "real_indices",
        "Eurostat production index, Germany, rusks and biscuits (C1072)",
        "DE/C1072",
    ),
    Variable(
        "fr_oils_fats_index",
        "past",
        ("price", "volume"),
        "real_indices",
        "Eurostat production index, France, vegetable and animal oils and fats (C104)",
        "FR/C104",
    ),
    Variable(
        "fr_dairy_index",
        "past",
        ("price", "volume"),
        "real_indices",
        "Eurostat production index, France, dairy products (C105)",
        "FR/C105",
    ),
    Variable(
        "fr_grain_mill_index",
        "past",
        ("price", "volume"),
        "real_indices",
        "Eurostat production index, France, grain mill and starch products (C106)",
        "FR/C106",
    ),
    Variable(
        "cocoa_price",
        "past",
        ("price",),
        "real_indices",
        "Global cocoa price, USD/t (FRED PCOCOUSDM)",
        "FRED/PCOCOUSDM",
    ),
    Variable(
        "sugar_price",
        "past",
        ("price",),
        "real_indices",
        "Global sugar price, USD/lb (FRED PSUGAISAUSDM)",
        "FRED/PSUGAISAUSDM",
    ),
    Variable(
        "wheat_price",
        "past",
        ("price",),
        "real_indices",
        "Global wheat price, USD/t (FRED PWHEAMTUSDM)",
        "FRED/PWHEAMTUSDM",
    ),
    Variable(
        "palm_oil_price",
        "past",
        ("price",),
        "real_indices",
        "Global palm oil price, USD/t (FRED PPOILUSDM)",
        "FRED/PPOILUSDM",
    ),
    # Per-series (matched) covariates: each import flow gets the series of ITS material / origin country.
    Variable(
        "matched_sector_fr",
        "past",
        ("price", "volume"),
        "real_indices",
        "Per flow: Eurostat production index in France of the flow's own material sector (NACE code "
        "from the materials master data, e.g. dairy for milk powder, grain milling for flour) - "
        "French demand-side activity for that material",
        "FR/{nace}",
    ),
    Variable(
        "matched_sector_origin",
        "past",
        ("price", "volume"),
        "real_indices",
        "Per flow: Eurostat production index of the flow's material sector in the flow's ORIGIN country "
        "(supply-side activity where the goods come from); missing (masked) when Eurostat does not "
        "cover that country",
        "{country}/{nace}",
    ),
    Variable(
        "hs6_total_imports",
        "past",
        ("price", "volume"),
        "real_indices",
        "Per flow: total French imports of the flow's product (HS6 code) from all origin countries, "
        "tonnes (market size and substitution between origins; Comext)",
        "COMEXT/{hs6}",
    ),
    Variable(
        "own_unit_price",
        "past",
        ("volume",),
        "supply_flows",
        "Per flow: the flow's own import unit value, EUR/kg (price signal for the volume of that same flow; Comext)",
        "unit_price",
    ),
]
BASE_VARIABLES_BY_NAME = {v.name: v for v in BASE_VARIABLES}

# Tuning criterion (`bp experiment` / `bp tune --metric`): the validation metric Vibe minimises.
# - wape: pooled |error| / pooled actuals -> dominated by the largest series. Right for single-series
#   targets (demand) and when the big flows are what matters.
# - mase: each series' error scaled by its own seasonal-naive error, then averaged -> scale-free, every
#   series counts equally. Used for `volume` (71 import flows of very different sizes): a covariate that
#   helps small strategic flows (e.g. a minor ingredient) would barely move the pooled WAPE.
# - wql: weighted quantile loss over P10/P50/P90 (pooled, like WAPE, but scores the whole band).
TUNING_METRICS = ("wape", "wql", "mase")
DEFAULT_TUNING_METRIC = "wape"
TUNING_METRIC_BY_TARGET = {"volume": "mase"}
# Minimum gain on the tuning metric to keep a variable. WAPE/WQL are ratios around 0.05-0.3 here
# (0.003 ~ 1-5 % relative); MASE is ~1 (0.01 ~ 1 % relative).
MIN_GAIN = {"wape": 0.003, "wql": 0.003, "mase": 0.01}


class DropOneRule(StrEnum):
    """What each kept variable of a 2+ variable set must show when it alone is dropped (the set itself must
    always beat history only by the margin on every fold)."""

    POSITIVE = "positive"  # dropping it worsens the mean at all, and it costs no fold the margin or more:
    # related variables that help together stay, a variable that clearly hurts one fold does not
    MARGIN = "margin"  # dropping it costs >= the margin on the mean AND loses on every fold (strict)


# 2026-12-08: POSITIVE (was MARGIN). Under MARGIN, redundant signals that help together all failed drop-one
# (each covers for the others), so price froze history only although such sets beat it on every fold.
DROP_ONE_RULE = DropOneRule.POSITIVE


def tuning_metric(target: str) -> str:
    return TUNING_METRIC_BY_TARGET.get(target, DEFAULT_TUNING_METRIC)


# --------------------------------------------------------------------------- prescription
SERVICE_QUANTILE = 0.9  # plan against P90 demand
BUDGET_EUR_PER_PERIOD_CAP = None  # optional purchasing cap per order period


def langfuse_base_url() -> str:
    return os.environ.get("LANGFUSE_BASE_URL", "https://cloud.langfuse.com").rstrip("/")
