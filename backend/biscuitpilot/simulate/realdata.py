"""
Real covariates (cached under backend/data/raw/, gitignored) + the visible calendar.

- FRED monthly commodity indices (cocoa, sugar, wheat), no API key -> `real_indices`.
- Open-Meteo archive (ERA5, CC BY 4.0) for Quimper -> weekly temperature / rain / wind.
- Calendar features (known-future covariates) for every week from HISTORY_START through
  LIVE_DECISION + HORIZON_WEEKS.

Everything produced here is VISIBLE to the agents (weekly_features / real_indices). Hidden
mechanisms live in `_truth.py`.
"""

from __future__ import annotations

import io
from datetime import date, timedelta
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from .. import config

RAW_DIR = config.DATA_DIR / "raw"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={id}"
FRED_START = date(2022, 1, 1)
METEO_URL = (
    "https://archive-api.open-meteo.com/v1/archive?latitude=47.996&longitude=-4.102"
    "&start_date={start}&end_date={end}"
    "&daily=temperature_2m_mean,precipitation_sum,wind_speed_10m_max&timezone=Europe/Paris&format=csv"
)
METEO_START = date(2022, 12, 26)

# Notes collected while loading real data (printed in the generate summary).
NOTES: list[str] = []


# --------------------------------------------------------------------------- weeks
def feature_weeks() -> list[date]:
    """HISTORY_START .. LIVE_DECISION + HORIZON_WEEKS (inclusive), Mondays."""
    end = config.LIVE_DECISION + timedelta(weeks=config.HORIZON_WEEKS)
    n = (end - config.HISTORY_START).days // 7 + 1
    return config.weeks(config.HISTORY_START, n)


# --------------------------------------------------------------------------- download helpers
def _download(url: str, path: Path, refresh: bool) -> str:
    if path.exists() and not refresh:
        return path.read_text()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = httpx.get(url, timeout=90, follow_redirects=True,
                      headers={"User-Agent": "biscuitpilot-simulator/0.1"})
        r.raise_for_status()
    except Exception as e:  # noqa: BLE001
        if path.exists():
            NOTES.append(f"Téléchargement impossible ({e}); cache conservé : {path.name}")
            return path.read_text()
        raise RuntimeError(f"Impossible de télécharger {url} et aucun cache dans {path}: {e}") from e
    path.write_text(r.text)
    return r.text


# --------------------------------------------------------------------------- FRED
def fred_indices(refresh: bool = False) -> pd.DataFrame:
    """Long table: month, index_id, value, source (2022-01 -> latest available)."""
    frames = []
    for var, sid in config.FRED_SERIES.items():
        text = _download(FRED_URL.format(id=sid), RAW_DIR / f"fred_{sid}.csv", refresh)
        df = pd.read_csv(io.StringIO(text), na_values=["."])
        df.columns = ["month", "value"]
        df["month"] = pd.to_datetime(df["month"]).dt.date
        df = df.dropna()
        df = df[df["month"] >= FRED_START]
        df["index_id"] = var
        df["source"] = f"FRED:{sid}"
        frames.append(df[["month", "index_id", "value", "source"]])
    out = pd.concat(frames, ignore_index=True).sort_values(["index_id", "month"]).reset_index(drop=True)
    for var in config.FRED_SERIES:
        last = out[out.index_id == var].month.max()
        NOTES.append(f"FRED {var}: dernier mois disponible {last}")
    return out


# --------------------------------------------------------------------------- weather
def _parse_meteo(text: str) -> pd.DataFrame:
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("time,"))
    df = pd.read_csv(io.StringIO("\n".join(lines[start:])))
    df.columns = ["day", "temp", "rain", "wind"]
    df["day"] = pd.to_datetime(df["day"])
    return df


def daily_weather(refresh: bool = False) -> pd.DataFrame:
    """Daily Quimper weather, METEO_START .. HISTORY_END + 6 d; gaps filled with climatology."""
    target_end = config.HISTORY_END + timedelta(days=6)
    end = min(target_end, date.today())   # the API rejects future end dates
    path = RAW_DIR / f"openmeteo_quimper_{METEO_START}_{target_end}.csv"
    if not path.exists() or refresh:
        # do not cache a partial download as if it were final if the archive lags
        text = _download(METEO_URL.format(start=METEO_START, end=end), path, refresh=True)
    else:
        text = path.read_text()
    df = _parse_meteo(text)
    full = pd.DataFrame({"day": pd.date_range(METEO_START, target_end, freq="D")})
    df = full.merge(df, on="day", how="left")
    missing = df[["temp", "rain", "wind"]].isna().any(axis=1)
    if missing.any():
        clim = climatology(df.dropna())
        doy = df["day"].dt.day_of_year.clip(upper=365)
        for col in ("temp", "rain", "wind"):
            df.loc[missing, col] = doy[missing].map(clim[col]).values
        days = df.loc[missing, "day"]
        NOTES.append(
            f"Open-Meteo : {int(missing.sum())} jour(s) manquant(s) ({days.min().date()} → "
            f"{days.max().date()}) complétés par la climatologie"
        )
    return df


def climatology(daily: pd.DataFrame) -> pd.DataFrame:
    """Smoothed day-of-year mean (index 1..365) of temp / rain / wind."""
    d = daily.copy()
    d["doy"] = d["day"].dt.day_of_year.clip(upper=365)
    clim = d.groupby("doy")[["temp", "rain", "wind"]].mean().reindex(range(1, 366)).interpolate(limit_direction="both")
    # circular 15-day smoothing
    ext = pd.concat([clim.iloc[-15:], clim, clim.iloc[:15]])
    sm = ext.rolling(15, center=True, min_periods=1).mean().iloc[15:-15]
    sm.index = range(1, 366)
    return sm


def weekly_weather(daily: pd.DataFrame) -> pd.DataFrame:
    """Monday-keyed: temperature_quimper (mean °C), rain_quimper (sum mm), wind_quimper (mean of daily max km/h)."""
    d = daily.copy()
    d["week"] = (d["day"] - pd.to_timedelta(d["day"].dt.day_of_week, unit="D")).dt.date
    g = d.groupby("week").agg(temperature_quimper=("temp", "mean"), rain_quimper=("rain", "sum"),
                              wind_quimper=("wind", "mean"), n=("temp", "size"))
    g = g[g["n"] == 7].drop(columns="n")
    return g


def future_weather_climatology(daily: pd.DataFrame, weeks_: list[date]) -> pd.DataFrame:
    """Climatological weekly weather for weeks without observations (used only by the truth)."""
    clim = climatology(daily)
    rows = []
    for w in weeks_:
        doys = [min((w + timedelta(days=i)).timetuple().tm_yday, 365) for i in range(7)]
        c = clim.loc[doys]
        rows.append({"week": w, "temperature_quimper": c.temp.mean(), "rain_quimper": c.rain.sum(),
                     "wind_quimper": c.wind.mean()})
    return pd.DataFrame(rows).set_index("week")


# --------------------------------------------------------------------------- calendar
def easter_sunday(year: int) -> date:
    """Anonymous Gregorian algorithm."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month, day = divmod(h + l_ - 7 * m + 114, 31)
    return date(year, month, day + 1)


# French school holidays, zone B (académie de Rennes), source: data.education.gouv.fr
# (fr-en-calendrier-scolaire, pupils). (first day off, first school day back).
SCHOOL_HOLIDAYS_B = [
    (date(2022, 12, 17), date(2023, 1, 3)),    # Noël 2022
    (date(2023, 2, 11), date(2023, 2, 27)),    # Hiver
    (date(2023, 4, 15), date(2023, 5, 2)),     # Printemps
    (date(2023, 5, 18), date(2023, 5, 22)),    # Pont de l'Ascension
    (date(2023, 7, 8), date(2023, 9, 4)),      # Été
    (date(2023, 10, 21), date(2023, 11, 6)),   # Toussaint
    (date(2023, 12, 23), date(2024, 1, 8)),    # Noël
    (date(2024, 2, 24), date(2024, 3, 11)),
    (date(2024, 4, 20), date(2024, 5, 6)),
    (date(2024, 5, 9), date(2024, 5, 13)),
    (date(2024, 7, 6), date(2024, 9, 2)),
    (date(2024, 10, 19), date(2024, 11, 4)),
    (date(2024, 12, 21), date(2025, 1, 6)),
    (date(2025, 2, 8), date(2025, 2, 24)),
    (date(2025, 4, 5), date(2025, 4, 22)),
    (date(2025, 5, 29), date(2025, 6, 2)),
    (date(2025, 7, 5), date(2025, 9, 1)),
    (date(2025, 10, 18), date(2025, 11, 3)),
    (date(2025, 12, 20), date(2026, 1, 5)),
    (date(2026, 2, 14), date(2026, 3, 2)),
    (date(2026, 4, 11), date(2026, 4, 27)),
    (date(2026, 5, 14), date(2026, 5, 18)),
    (date(2026, 7, 4), date(2026, 9, 1)),
    (date(2026, 10, 17), date(2026, 11, 2)),
    (date(2026, 12, 19), date(2027, 1, 4)),
    (date(2027, 2, 20), date(2027, 3, 8)),
    (date(2027, 4, 17), date(2027, 5, 3)),
    (date(2027, 5, 6), date(2027, 5, 10)),
    (date(2027, 7, 3), date(2027, 9, 2)),
]


def school_holiday_fraction(w: date) -> float:
    """Share of the week's school days (Mon-Fri) that are holidays."""
    days = [w + timedelta(days=i) for i in range(5)]
    off = sum(any(s <= d < e for s, e in SCHOOL_HOLIDAYS_B) for d in days)
    return off / 5


def christmas_season(w: date) -> float:
    """0..1: ramp from mid-November, peak the week before Christmas week, tail after."""
    for year in (w.year - 1, w.year):
        xmas_week = config.monday(date(year, 12, 25))
        peak = xmas_week - timedelta(weeks=1)
        k = (peak - w).days // 7          # weeks before peak (negative = after)
        if 0 <= k <= 5:
            return round(1 - k / 6, 4)
        if k == -1:
            return 0.7
        if k == -2:
            return 0.15
    return 0.0


def easter_feature(w: date) -> float:
    """1 for the week ending on Easter Sunday (Holy week), 0.5 for the weeks before/after."""
    e = easter_sunday((w + timedelta(days=3)).year)
    holy = config.monday(e)
    k = (w - holy).days // 7
    return {0: 1.0, -1: 0.5, 1: 0.5}.get(k, 0.0)


def summer_tourism(w: date) -> float:
    m = (w + timedelta(days=3)).month
    return 1.0 if m in (7, 8) else 0.4 if m in (6, 9) else 0.0


def winter(w: date) -> float:
    return 1.0 if (w + timedelta(days=3)).month in (12, 1, 2) else 0.0


# Planned GMS promotions (synthetic, negotiated a year ahead => known-future covariate).
# ISO weeks per year: late Jan, before Easter-ish, May, back-to-school, October, mid-November.
_GMS_PROMO_ISO_WEEKS = {
    2023: [5, 13, 20, 36, 41, 46],
    2024: [6, 12, 21, 37, 42, 46],
    2025: [5, 14, 20, 36, 41, 45],
    2026: [6, 13, 21, 37, 42, 46],
    2027: [5, 12, 20, 36, 41, 46],
}


def gms_promo(w: date) -> float:
    iso = w.isocalendar()
    return 1.0 if iso.week in _GMS_PROMO_ISO_WEEKS.get(iso.year, []) else 0.0


# Catalogue net selling price €/kg, step changes on the first week of January.
LIST_PRICE_BY_YEAR = {2023: 13.0}
LIST_PRICE_BY_YEAR[2024] = round(LIST_PRICE_BY_YEAR[2023] * 1.04, 2)   # +4 %
LIST_PRICE_BY_YEAR[2025] = round(LIST_PRICE_BY_YEAR[2024] * 1.07, 2)   # +7 % after the cocoa shock
LIST_PRICE_BY_YEAR[2026] = round(LIST_PRICE_BY_YEAR[2025] * 1.03, 2)   # +3 %
LIST_PRICE_BY_YEAR[2027] = round(LIST_PRICE_BY_YEAR[2026] * 1.02, 2)   # +2 %


def list_price(w: date) -> float:
    y = (w + timedelta(days=3)).year
    return LIST_PRICE_BY_YEAR.get(y, LIST_PRICE_BY_YEAR[max(LIST_PRICE_BY_YEAR)])


CALENDAR_FEATURES = {
    "christmas_season": christmas_season,
    "easter": easter_feature,
    "school_holidays_b": school_holiday_fraction,
    "summer_tourism": summer_tourism,
    "gms_promo": gms_promo,
    "list_price": list_price,
    "winter": winter,
}


def calendar_frame(weeks_: list[date] | None = None) -> pd.DataFrame:
    """Wide frame indexed by week with all calendar (known-future) features."""
    weeks_ = weeks_ or feature_weeks()
    return pd.DataFrame({name: [fn(w) for w in weeks_] for name, fn in CALENDAR_FEATURES.items()},
                        index=pd.Index(weeks_, name="week"))


def social_mentions(weeks_: list[date], rng: np.random.Generator) -> pd.Series:
    """Pure noise distractor: AR(1) around 120 weekly mentions, NO effect on anything."""
    x, out = 0.0, []
    for _ in weeks_:
        x = 0.7 * x + rng.normal(0, 18)
        out.append(max(0.0, round(120 + x)))
    return pd.Series(out, index=pd.Index(weeks_, name="week"), name="social_mentions")


def monthly_to_weekly(indices: pd.DataFrame, index_id: str, weeks_: list[date], lag_days: int = 0) -> np.ndarray:
    """Linear interpolation of a monthly index (placed mid-month) at (week Thursday - lag);
    held flat beyond the last published month."""
    s = indices[indices.index_id == index_id].sort_values("month")
    x = np.array([(m + timedelta(days=14)).toordinal() for m in s.month])
    y = s.value.to_numpy(dtype=float)
    t = np.array([(w + timedelta(days=3 - lag_days)).toordinal() for w in weeks_])
    return np.interp(t, x, y)
