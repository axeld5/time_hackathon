"""
Single source of truth for BiscuitPilot: dates, site, channels, materials, BOM, suppliers,
forecast targets and the base variable registry.

Everything is weekly; a week is identified by its Monday (datetime.date).
All sales / supplier data are SYNTHETIC; the use case is inspired by the Biscuiterie de Quimper.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

# --------------------------------------------------------------------------- env
REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
DATA_DIR = BACKEND_DIR / "data"          # local cache (gitignored)
AGENT_WORKSPACE = BACKEND_DIR / "agent_workspace"


def load_env() -> None:
    """Load KEY=VALUE pairs from the repo-root .env (or $BP_ENV_FILE) without overriding the env."""
    path = Path(os.environ.get("BP_ENV_FILE", REPO_ROOT / ".env"))
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()

DATABASE = os.environ.get("BP_DATABASE", "biscuitpilot")
TRUTH_DATABASE = f"{DATABASE}_truth"     # ground truth; never read by the API or agents

MISTRAL_MODEL = "mistral-large-4-0"      # Mistral API id (alias mistral-large-4)
VIBE_MODEL_ALIAS = "mistral-large-4"
TIMESTRAL_TUNING_MODEL = "mistralai/Timestral-28M"   # fast, used in tuning loops
TIMESTRAL_FINAL_MODEL = "mistralai/Timestral-209M"   # final live + backtest forecasts
SEED = 42

# --------------------------------------------------------------------------- dates
def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def weeks(start: date, n: int) -> list[date]:
    return [start + timedelta(weeks=i) for i in range(n)]


HISTORY_START = date(2023, 1, 2)          # Monday
HISTORY_END = date(2026, 11, 30)          # last week (Monday) with data
HORIZON_WEEKS = 26

LIVE_DECISION = date(2026, 12, 7)         # first forecast week of the live run
HOLDOUT_DECISION = date(2025, 9, 1)       # frozen backtest: 26 weeks incl. Christmas 2025
VALIDATION_DECISIONS = [date(2024, 3, 4), date(2024, 9, 2), date(2025, 3, 3)]  # tuning folds only


def history_weeks() -> list[date]:
    n = (HISTORY_END - HISTORY_START).days // 7 + 1
    return weeks(HISTORY_START, n)


# --------------------------------------------------------------------------- business
@dataclass(frozen=True)
class Site:
    site_id: str
    name: str
    city: str
    lat: float
    lon: float
    region: str = ""
    country: str = "France"


SITES = [Site("quimper", "Biscuiterie de Quimper (cas d'usage, données synthétiques)", "Quimper", 47.996, -4.102,
              region="Bretagne")]
MAIN_SITE = SITES[0].site_id

PRODUCT_ID = "petit_choco_noisette"
PRODUCT_NAME = "Petit biscuit chocolat-noisette"
PRODUCT_LIST_PRICE_EUR_PER_KG = 14.0      # average net selling price

CHANNELS = {
    "gms_ouest": "GMS Grand Ouest",
    "epiceries_fines": "Épiceries fines (national)",
    "boutiques": "Boutiques propres (Quimper + littoral)",
    "ecommerce": "E-commerce",
    "export": "Export",
}


@dataclass(frozen=True)
class Material:
    material_id: str
    name: str
    unit: str                    # 'kg' or 'unit'
    shelf_life_weeks: int        # caps forward buying
    holding_cost_pct_week: float # storage + capital cost, % of value per week


MATERIALS = [
    Material("farine", "Farine de blé", "kg", 26, 0.05),
    Material("beurre", "Beurre AOP", "kg", 8, 0.15),
    Material("sucre", "Sucre", "kg", 104, 0.03),
    Material("chocolat", "Chocolat noir 55%", "kg", 52, 0.06),
    Material("noisettes", "Noisettes torréfiées", "kg", 39, 0.06),
    Material("oeufs", "Œufs (ovoproduits)", "kg", 4, 0.20),
    Material("sachets", "Sachets 150 g", "unit", 104, 0.02),
    Material("cartons", "Cartons x24", "unit", 104, 0.02),
]
MATERIALS_BY_ID = {m.material_id: m for m in MATERIALS}

# per kg of finished biscuit
BOM = {
    "farine": 0.35, "beurre": 0.20, "sucre": 0.18, "chocolat": 0.15,
    "noisettes": 0.08, "oeufs": 0.04,
    "sachets": 1 / 0.150, "cartons": 1 / (0.150 * 24),
}
PRODUCTION_YIELD = 0.95          # ingredients: need = demand * BOM / yield (packaging not affected)
PACKAGING = {"sachets", "cartons"}


@dataclass(frozen=True)
class Supplier:
    supplier_id: str
    name: str                    # FICTITIOUS supplier
    material_id: str
    city: str
    lat: float
    lon: float
    nominal_lead_weeks: int
    min_order: float             # in material unit
    country: str = "France"


SUPPLIERS = [
    Supplier("minoterie_finistere", "Minoterie du Finistère (fictif)", "farine", "Châteaulin", 48.197, -4.090, 1, 500),
    Supplier("moulin_beauce", "Moulins de Beauce (fictif)", "farine", "Chartres", 48.446, 1.489, 2, 1000),
    Supplier("beurrerie_bretonne", "Beurrerie Bretonne (fictif)", "beurre", "Landerneau", 48.450, -4.250, 1, 200),
    Supplier("laiterie_normande", "Laiterie Normande (fictif)", "beurre", "Isigny-sur-Mer", 49.318, -1.102, 2, 500),
    Supplier("sucrerie_picardie", "Sucrerie de Picardie (fictif)", "sucre", "Roye", 49.700, 2.790, 2, 1000),
    Supplier("sucrerie_champagne", "Sucrerie de Champagne (fictif)", "sucre", "Bazancourt", 49.370, 4.170, 2, 1000),
    Supplier("chocolatier_rhone", "Chocolaterie du Rhône (fictif)", "chocolat", "Tain-l'Hermitage", 45.070, 4.850, 3, 200),
    Supplier("chocolatier_basque", "Chocolaterie Basque (fictif)", "chocolat", "Bayonne", 43.490, -1.470, 3, 200),
    Supplier("noisettes_piemont", "Noisettes du Piémont (fictif)", "noisettes", "Alba (IT)", 44.700, 8.030, 4, 100, country="Italie"),
    Supplier("noisettes_turquie", "Fındık Karadeniz (fictif)", "noisettes", "Giresun (TR)", 40.910, 38.390, 8, 500, country="Turquie"),
    Supplier("oeufs_bretagne", "Ovoproduits de Bretagne (fictif)", "oeufs", "Loudéac", 48.180, -2.750, 1, 100),
    Supplier("emballages_rennes", "Emballages de Rennes (fictif)", "sachets", "Rennes", 48.110, -1.680, 3, 10000),
    Supplier("cartonnerie_vannes", "Cartonnerie de Vannes (fictif)", "cartons", "Vannes", 47.660, -2.760, 2, 1000),
]
SUPPLIERS_BY_ID = {s.supplier_id: s for s in SUPPLIERS}

# --------------------------------------------------------------------------- forecasting
# target -> how its series are keyed (series_id convention used in `forecasts`)
TARGETS = {
    "demand": "channel_id",        # weekly kg sold per channel (5 series)
    "price": "supplier_id",        # weekly EUR per unit per supplier (13 series)
    "delay": "supplier_id",        # weekly mean delivery delay in days per supplier
    "volume": "supplier_id",       # weekly available capacity (fill rate 0..1) per supplier
}


@dataclass(frozen=True)
class Variable:
    name: str
    kind: str          # 'past' (known only up to decision) | 'known' (known over horizon too) | 'categorical_known'
    targets: tuple     # targets it may help
    source: str        # where it lives: weekly_features | real_indices | external_signals
    description: str = ""


# Base variables visible to agents from the start (stored in `weekly_features` / `real_indices`).
# Signals discovered later by the H agent are added dynamically from `external_signals`.
BASE_VARIABLES = [
    Variable("christmas_season", "known", ("demand",), "weekly_features", "Semaines de Noël (rampe déc.)"),
    Variable("easter", "known", ("demand",), "weekly_features", "Semaine de Pâques ±1"),
    Variable("school_holidays_b", "known", ("demand",), "weekly_features", "Vacances scolaires zone B"),
    Variable("summer_tourism", "known", ("demand",), "weekly_features", "Saison touristique bretonne"),
    Variable("gms_promo", "known", ("demand",), "weekly_features", "Promotions GMS planifiées"),
    Variable("list_price", "known", ("demand",), "weekly_features", "Prix de vente catalogue €/kg"),
    Variable("temperature_quimper", "past", ("demand",), "weekly_features", "Température moyenne Quimper (réelle)"),
    Variable("rain_quimper", "past", ("demand",), "weekly_features", "Pluie Quimper (réelle)"),
    Variable("wind_quimper", "past", ("demand",), "weekly_features", "Vent Quimper (réel)"),
    Variable("social_mentions", "past", ("demand",), "weekly_features", "Mentions réseaux sociaux"),
    Variable("cocoa_index", "past", ("price", "volume"), "real_indices", "FRED PCOCOUSDM (réel)"),
    Variable("sugar_index", "past", ("price",), "real_indices", "FRED PSUGAISAUSDM (réel)"),
    Variable("wheat_index", "past", ("price",), "real_indices", "FRED PWHEAMTUSDM (réel)"),
    Variable("winter", "known", ("delay", "volume"), "weekly_features", "Hiver (déc.–fév.)"),
]
BASE_VARIABLES_BY_NAME = {v.name: v for v in BASE_VARIABLES}

FRED_SERIES = {"cocoa_index": "PCOCOUSDM", "sugar_index": "PSUGAISAUSDM", "wheat_index": "PWHEAMTUSDM"}

# --------------------------------------------------------------------------- prescription
SERVICE_QUANTILE = 0.9           # plan against P90 demand
BUDGET_EUR_PER_WEEK_CAP = None   # optional purchasing cap


def langfuse_base_url() -> str:
    return os.environ.get("LANGFUSE_BASE_URL", "https://cloud.langfuse.com").rstrip("/")
