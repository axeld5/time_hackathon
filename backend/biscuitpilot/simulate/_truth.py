"""
HIDDEN mechanisms of the simulated world (ground truth).

Nothing in this module is ever written to `weekly_features` or `external_signals`. Its outputs
reach the agents only *through their effects* on sales, prices, fill rates and delays. Event
definitions and the true demand are stored in `{db}_truth` (read only by the simulator tests).

The idea: handcraft the environment, not the results. The tuner (Vibe) and the discovery agent
(H) should be able to rediscover these mechanisms from the visible data and from the web.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

from .. import config


def rng_for(name: str, seed: int = config.SEED) -> np.random.Generator:
    """Independent, stable random stream per component (adding one does not shift the others)."""
    return np.random.default_rng([seed, zlib.crc32(name.encode())])


def W(y: int, m: int, d: int) -> date:
    return config.monday(date(y, m, d))


# --------------------------------------------------------------------------- events
@dataclass(frozen=True)
class Event:
    name: str
    start_week: date
    end_week: date          # inclusive
    scope: str              # channel_id | supplier_id | material_id
    effect: float
    description: str
    ramp_weeks: int = 0     # linear ramp in/out (inside [start, end])


FROST_START, FROST_END = W(2025, 8, 4), W(2026, 6, 29)
STRIKE_2023 = (W(2023, 3, 6), W(2023, 3, 27))     # real: pension-reform strikes, ports/dockers/fuel
STRIKE_2025 = (W(2025, 10, 6), W(2025, 10, 20))   # synthetic port strike
STRIKE_DELAYS = {"noisettes_turquie": 8.0, "noisettes_piemont": 6.0,
                 "chocolatier_rhone": 5.0, "chocolatier_basque": 5.0}
BUTTER_SPIKE = (W(2025, 9, 15), W(2025, 12, 22))
# Festival de Cornouaille, Quimper (real; Wednesday-Sunday in the 4th week of July)
FESTIVAL_WEEKS = [W(2023, 7, 19), W(2024, 7, 24), W(2025, 7, 23), W(2026, 7, 22)]

EVENTS: list[Event] = [
    Event("gel_noisettes_turquie_2025", FROST_START, FROST_END, "noisettes_turquie", 0.45,
          "Gel d'avril 2025 en Turquie (réel) : de la récolte d'août 2025 à juin 2026, taux de service "
          "du fournisseur turc ~45 % (+1,5 j de délai).", 3),
    Event("gel_noisettes_turquie_2025_prix_tr", FROST_START, FROST_END, "noisettes_turquie", 0.60,
          "Prix noisettes Turquie +60 % (récolte 2025 amputée par le gel).", 4),
    Event("gel_noisettes_turquie_2025_prix_piemont", FROST_START, FROST_END, "noisettes_piemont", 0.35,
          "Prix noisettes Piémont +35 % (report de la demande mondiale), taux de service ×0,85.", 4),
    *[Event("greve_retraites_2023", *STRIKE_2023, s, d,
            "Grèves contre la réforme des retraites, mars 2023 (réel) : ports et transport perturbés, "
            f"+{d:g} j de délai (moitié la semaine suivante), taux de service ×0,92.")
      for s, d in STRIKE_DELAYS.items()],
    *[Event("greve_portuaire_2025", *STRIKE_2025, s, d - (1.0 if s == "noisettes_turquie" else 0.0),
            "Grève portuaire/transport d'octobre 2025 (SYNTHÉTIQUE) : "
            f"+{d - (1.0 if s == 'noisettes_turquie' else 0.0):g} j de délai, taux de service ×0,92.")
      for s, d in STRIKE_DELAYS.items()],
    *[Event(f"festival_cornouaille_{w.year}", w, w, "boutiques", 0.40,
            "Festival de Cornouaille à Quimper (réel) : boutiques +40 % cette semaine.")
      for w in FESTIVAL_WEEKS],
    Event("choc_cacao", config.HISTORY_START, config.HISTORY_END, "chocolat", 0.45,
          "Prix chocolat = base × (1 + 0,45 × (cacao/cacao_2023 − 1)), indice FRED PCOCOUSDM "
          "décalé de 2 mois (Rhône) / 3 mois (Basque) ; taux de service baisse quand le cacao flambe. "
          "Apprenable depuis la variable visible cocoa_index."),
    Event("flambee_beurre_2025", *BUTTER_SPIKE, "beurre", 0.35,
          "Flambée du prix du beurre à l'automne 2025 (SYNTHÉTIQUE) : jusqu'à +35 %, taux de service ×0,9.", 4),
]


def events_frame() -> pd.DataFrame:
    return pd.DataFrame([{"name": e.name, "start_week": e.start_week, "end_week": e.end_week,
                          "scope": e.scope, "effect": float(e.effect), "description": e.description}
                         for e in EVENTS])


def window(weeks_: list[date], start: date, end: date, ramp: int = 0) -> np.ndarray:
    """0..1 intensity per week: 1 inside [start, end], linear ramps of `ramp` weeks inside the edges."""
    out = np.zeros(len(weeks_))
    for i, w in enumerate(weeks_):
        if start <= w <= end:
            if ramp:
                a = ((w - start).days // 7 + 1) / ramp
                b = ((end - w).days // 7 + 1) / ramp
                out[i] = min(1.0, a, b)
            else:
                out[i] = 1.0
    return out


# --------------------------------------------------------------------------- demand
CHANNEL_LEVEL = {"gms_ouest": 2500.0, "epiceries_fines": 900.0, "boutiques": 700.0,
                 "ecommerce": 400.0, "export": 500.0}
CHRISTMAS_MULT = {"gms_ouest": 1.6, "epiceries_fines": 2.5, "boutiques": 1.8,
                  "ecommerce": 3.0, "export": 1.4}
SUMMER_MULT = {"boutiques": 2.2, "epiceries_fines": 1.05, "gms_ouest": 1.0,
               "ecommerce": 0.9, "export": 1.0}
TREND_PER_YEAR = {"ecommerce": 0.08, "export": 0.10, "gms_ouest": 0.0,
                  "epiceries_fines": 0.02, "boutiques": 0.01}
EASTER_MULT = 1.3
PROMO_MULT, POST_PROMO_MULT = 1.5, 0.9
PRICE_ELASTICITY = -1.2
PRICE_REF = 13.0                    # 2023 list price
HOT_WEEK_C, HOT_WEEK_MULT = 22.0, 0.90
SCHOOL_HOLIDAY_BOUTIQUES = 0.15     # boutiques +15 % × holiday fraction
RAINY_WEEK_MM, RAINY_BOUTIQUES_MULT = 35.0, 0.92
DEMAND_NOISE_SD = 0.08


def true_demand(cal: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    """cal: calendar features indexed by week; weather: weekly weather indexed by week (same weeks)."""
    weeks_ = list(cal.index)
    temp = weather.reindex(weeks_)["temperature_quimper"].to_numpy()
    rain = weather.reindex(weeks_)["rain_quimper"].to_numpy()
    years = np.array([(w - config.HISTORY_START).days / 365.25 for w in weeks_])
    promo = cal["gms_promo"].to_numpy()
    post_promo = np.r_[0.0, promo[:-1]] * (1 - promo)
    price_eff = (cal["list_price"].to_numpy() / PRICE_REF) ** PRICE_ELASTICITY
    hot = np.where(temp > HOT_WEEK_C, HOT_WEEK_MULT, 1.0)
    rows = []
    for ch, level in CHANNEL_LEVEL.items():
        m = level * np.ones(len(weeks_))
        m *= 1 + (CHRISTMAS_MULT[ch] - 1) * cal["christmas_season"].to_numpy()
        m *= 1 + (SUMMER_MULT[ch] - 1) * cal["summer_tourism"].to_numpy()
        m *= 1 + (EASTER_MULT - 1) * cal["easter"].to_numpy()
        m *= (1 + TREND_PER_YEAR[ch]) ** years
        m *= price_eff * hot
        if ch == "gms_ouest":
            m *= np.where(promo > 0, PROMO_MULT, 1.0) * np.where(post_promo > 0, POST_PROMO_MULT, 1.0)
        if ch == "boutiques":
            m *= 1 + SCHOOL_HOLIDAY_BOUTIQUES * cal["school_holidays_b"].to_numpy()
            m *= np.where(rain > RAINY_WEEK_MM, RAINY_BOUTIQUES_MULT, 1.0)
            for e in EVENTS:
                if e.name.startswith("festival_cornouaille"):
                    m *= 1 + e.effect * window(weeks_, e.start_week, e.end_week)
        eps = rng_for(f"demand:{ch}").normal(0, DEMAND_NOISE_SD, len(weeks_))
        m *= np.exp(eps - DEMAND_NOISE_SD ** 2 / 2)
        rows.append(pd.DataFrame({"week": weeks_, "channel_id": ch, "demand_kg": np.round(m, 2)}))
    return pd.concat(rows, ignore_index=True)


# --------------------------------------------------------------------------- suppliers
BASE_PRICE = {"farine": 0.55, "beurre": 7.5, "sucre": 0.85, "chocolat": 6.5, "noisettes": 9.0,
              "oeufs": 3.2, "sachets": 0.04, "cartons": 0.35}
# material -> (FRED index, pass-through beta); base prices are 2023 levels => ref = 2023 mean index
INDEX_LINK = {"farine": ("wheat_index", 0.35), "sucre": ("sugar_index", 0.50),
              "chocolat": ("cocoa_index", 0.45)}
INDEX_LAG_DAYS = {"minoterie_finistere": 61, "moulin_beauce": 61, "sucrerie_picardie": 61,
                  "sucrerie_champagne": 61, "chocolatier_rhone": 61, "chocolatier_basque": 91}
DRIFT_PER_YEAR = {"beurre": 0.03, "oeufs": 0.02, "noisettes": 0.01, "sachets": 0.02, "cartons": 0.02}
MARKUP = {"minoterie_finistere": 1.03, "moulin_beauce": 0.98, "beurrerie_bretonne": 1.04,
          "laiterie_normande": 0.99, "sucrerie_picardie": 1.00, "sucrerie_champagne": 1.02,
          "chocolatier_rhone": 1.05, "chocolatier_basque": 0.98, "noisettes_piemont": 1.12,
          "noisettes_turquie": 0.92, "oeufs_bretagne": 1.00, "emballages_rennes": 1.00,
          "cartonnerie_vannes": 1.00}
BRITTANY = {"minoterie_finistere", "beurrerie_bretonne", "oeufs_bretagne", "emballages_rennes",
            "cartonnerie_vannes"}
BASE_DELAY = {s.supplier_id: 0.5 if s.supplier_id in BRITTANY else 1.0 for s in config.SUPPLIERS}
BASE_DELAY.update({"noisettes_piemont": 2.0, "noisettes_turquie": 4.0})
WINTER_DELAY = {s.supplier_id: 0.4 if s.supplier_id in BRITTANY else 0.8 for s in config.SUPPLIERS}
WINTER_DELAY.update({"noisettes_piemont": 1.2, "noisettes_turquie": 1.0})
BASE_FILL = {s.supplier_id: 0.98 if s.supplier_id in BRITTANY else 0.965 for s in config.SUPPLIERS}
BASE_FILL.update({"noisettes_piemont": 0.95, "noisettes_turquie": 0.93})
CAPACITY_FACTOR = 1.6   # weekly capacity offered to us vs our average need share


def _index_ratio(indices: pd.DataFrame, index_id: str, weeks_: list[date], lag_days: int) -> np.ndarray:
    from .realdata import monthly_to_weekly

    s = indices[indices.index_id == index_id]
    ref = s[pd.to_datetime(s.month).dt.year == 2023].value.mean()
    return monthly_to_weekly(indices, index_id, weeks_, lag_days) / ref


def supplier_truth(weeks_: list[date], cal: pd.DataFrame, indices: pd.DataFrame,
                   avg_need: dict[str, float], share: dict[str, float]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (material_prices, supplier_weekly) over `weeks_`."""
    n = len(weeks_)
    years = np.array([(w - config.HISTORY_START).days / 365.25 for w in weeks_])
    win = cal.reindex(weeks_)["winter"].to_numpy()
    frost = window(weeks_, FROST_START, FROST_END, 3)
    butter = window(weeks_, *BUTTER_SPIKE, 4)
    strike = np.zeros(n)
    for a, b in (STRIKE_2023, STRIKE_2025):
        strike = np.maximum(strike, window(weeks_, a, b))
        strike = np.maximum(strike, 0.5 * window(weeks_, b + timedelta(weeks=1), b + timedelta(weeks=1)))
    strike_mag = {s: np.zeros(n) for s in STRIKE_DELAYS}
    for e in EVENTS:
        if e.name.startswith("greve_"):
            w_ = window(weeks_, e.start_week, e.end_week)
            after = 0.5 * window(weeks_, e.end_week + timedelta(weeks=1), e.end_week + timedelta(weeks=1))
            strike_mag[e.scope] += e.effect * np.maximum(w_, after)
    ev = {e.name: e for e in EVENTS}

    prices, reli = [], []
    for s in config.SUPPLIERS:
        sid, mat = s.supplier_id, s.material_id
        rng = rng_for(f"supplier:{sid}")
        factor = np.ones(n)
        if mat in INDEX_LINK:
            idx, beta = INDEX_LINK[mat]
            ratio = _index_ratio(indices, idx, weeks_, INDEX_LAG_DAYS[sid])
            factor *= 1 + beta * (ratio - 1)
        factor *= (1 + DRIFT_PER_YEAR.get(mat, 0.0)) ** years
        if mat == "beurre":
            month = np.array([(w + timedelta(days=3)).month for w in weeks_])
            factor *= 1 + 0.03 * np.cos(2 * np.pi * (month - 11) / 12)   # winter milk-fat premium
            factor *= 1 + ev["flambee_beurre_2025"].effect * butter
        if sid == "noisettes_turquie":
            factor *= 1 + ev["gel_noisettes_turquie_2025_prix_tr"].effect * window(weeks_, FROST_START, FROST_END, 4)
        if sid == "noisettes_piemont":
            factor *= 1 + ev["gel_noisettes_turquie_2025_prix_piemont"].effect * window(weeks_, FROST_START, FROST_END, 4)
        # sticky quotes: AR(1) multiplicative noise
        z, noise = 0.0, np.empty(n)
        for i in range(n):
            z = 0.8 * z + rng.normal(0, 0.008)
            noise[i] = z
        price = BASE_PRICE[mat] * MARKUP[sid] * factor * np.exp(noise)
        prices.append(pd.DataFrame({"week": weeks_, "supplier_id": sid, "material_id": mat,
                                    "price": np.round(price, 4)}))

        # delays (days late vs promised date)
        delay = BASE_DELAY[sid] + WINTER_DELAY[sid] * win
        if sid in strike_mag:
            delay = delay + strike_mag[sid]
        if sid == "noisettes_turquie":
            delay = delay + 1.5 * frost
        delay = delay + rng.normal(0, 0.15 + 0.12 * BASE_DELAY[sid], n)
        delay = np.clip(delay, 0.0, None)

        # fill rate (share of an order actually delivered)
        fill = BASE_FILL[sid] - np.abs(rng.normal(0, 0.02, n))
        if sid == "noisettes_turquie":
            fill = fill * (1 - frost) + frost * (ev["gel_noisettes_turquie_2025"].effect + rng.normal(0, 0.04, n))
        if sid == "noisettes_piemont":
            fill = fill * (1 - 0.15 * frost)
        if mat == "beurre":
            fill = fill * (1 - 0.10 * butter)
        if mat == "chocolat":
            ratio = _index_ratio(indices, "cocoa_index", weeks_, INDEX_LAG_DAYS[sid])
            fill = fill - 0.06 * np.clip(ratio - 1, 0, 2.5)
        if sid in STRIKE_DELAYS:
            fill = fill * (1 - 0.08 * strike)
        fill = np.clip(fill, 0.05, 1.0)
        capacity = CAPACITY_FACTOR * avg_need[mat] * share[sid]
        reli.append(pd.DataFrame({"week": weeks_, "supplier_id": sid, "avg_delay_days": np.round(delay, 2),
                                  "fill_rate": np.round(fill, 4),
                                  "available_qty": np.round(capacity * fill, 1)}))
    return pd.concat(prices, ignore_index=True), pd.concat(reli, ignore_index=True)
