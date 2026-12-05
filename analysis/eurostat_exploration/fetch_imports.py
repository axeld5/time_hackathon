"""Download French imports for every partner country, in tonnes and euros, and write
imports_all_partners.csv next to this file.

    uv run --no-project --with httpx --with pandas python analysis/eurostat_exploration/fetch_imports.py

Source: Eurostat Comext, dataset DS-045409, reporter FR, flow 1 (imports), monthly.
Products: the HS6 codes already present in observations_imports.csv.
Unlike observations_imports.csv, which keeps the 191 flows that trade almost every month, this
file keeps every partner country and only the months Comext reports. A missing month means no
declared trade.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

import httpx
import pandas as pd

HERE = Path(__file__).parent
API = "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-045409"
SINCE = "2015-01"
# Later months only hold trade with countries outside the EU so far, so they are left out.
LAST_COMPLETE_MONTH = "2026-08"
OUT = HERE / "imports_all_partners.csv"


def products() -> list[str]:
    ids = pd.read_csv(HERE / "observations_imports.csv", usecols=["series_id"])["series_id"]
    return sorted(ids.str.split("/").str[1].unique())


def fetch(hs6: str, raw_dir: Path) -> dict:
    path = raw_dir / f"comext_FR_{hs6}_{SINCE}.json"
    if path.exists():
        return json.loads(path.read_text())
    params = [("format", "JSON"), ("lang", "en"), ("freq", "M"), ("reporter", "FR"), ("flow", "1"),
              ("indicators", "QUANTITY_IN_100KG"), ("indicators", "VALUE_IN_EUROS"),
              ("sinceTimePeriod", SINCE), ("product", hs6)]
    r = httpx.get(API, params=params, timeout=180, follow_redirects=True)
    r.raise_for_status()
    path.write_text(r.text)
    return r.json()


def to_frame(d: dict) -> pd.DataFrame:
    """JSON-stat answer -> one row per partner and month, with qty_t and value_eur."""
    dims, sizes = d["id"], d["size"]
    labels = []
    for name in dims:
        index = d["dimension"][name]["category"]["index"]
        labels.append(sorted(index, key=index.get) if isinstance(index, dict) else list(index))
    rows = []
    for flat, value in d["value"].items():
        if value is None:
            continue
        i, coords = int(flat), []
        for size in reversed(sizes):
            coords.append(i % size)
            i //= size
        coords.reverse()
        rows.append([labels[j][c] for j, c in enumerate(coords)] + [float(value)])
    long = pd.DataFrame(rows, columns=dims + ["value"])
    wide = long.pivot(index=["product", "partner", "time"], columns="indicators", values="value").reset_index()
    return pd.DataFrame({
        "series_id": "import/" + wide["product"] + "/" + wide["partner"],
        "partner": wide["partner"],
        "ts": wide["time"] + "-01",
        "qty_t": (wide["QUANTITY_IN_100KG"] / 10).round(4),
        "value_eur": wide["VALUE_IN_EUROS"].round(2),
    })


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--raw", type=Path, default=Path(tempfile.gettempdir()) / "comext_raw",
                   help="folder for the raw API answers; an answer already there is reused")
    a = p.parse_args()
    a.raw.mkdir(parents=True, exist_ok=True)

    frames = []
    for hs6 in products():
        d = fetch(hs6, a.raw)
        if not d.get("value"):
            raise SystemExit(f"{hs6}: Comext returned no values")
        frames.append(to_frame(d))
        print(f"{hs6}: {len(frames[-1])} rows")
    df = pd.concat(frames, ignore_index=True)
    # Country codes only (two letters); drops aggregates such as EU27_2020 and France itself.
    df = df[df["partner"].str.fullmatch("[A-Z]{2}") & (df["partner"] != "FR") & (df["ts"] <= LAST_COMPLETE_MONTH + "-01")]
    df = df.drop(columns="partner").sort_values(["series_id", "ts"])
    df.to_csv(OUT, index=False)
    print(f"{OUT.name}: {len(df)} rows, {df['series_id'].nunique()} flows, {df['ts'].min()} to {df['ts'].max()}")


if __name__ == "__main__":
    main()
