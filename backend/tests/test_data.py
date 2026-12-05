"""Public-data loader and synthetic company layer, offline (JSON-stat parsing, Comext cutoff, supplier
selection, calendar, company demand anchored on the real index, CSV fallback)."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from biscuitpilot import config, refdata
from biscuitpilot.ingest import eurostat as publicdata
from biscuitpilot.simulate import company


def test_jsonstat_frame():
    d = {
        "id": ["partner", "indicators", "time"],
        "size": [2, 1, 2],
        "dimension": {
            "partner": {"category": {"index": {"IT": 0, "TR": 1}}},
            "indicators": {"category": {"index": {"QUANTITY_IN_100KG": 0}}},
            "time": {"category": {"index": {"2025-01": 0, "2025-02": 1}}},
        },
        "value": {"0": 10.0, "1": 11.0, "3": 31.0},
    }
    df = publicdata.jsonstat_frame(d)
    assert len(df) == 3
    assert df.set_index(["partner", "time"])["value"].to_dict() == {
        ("IT", "2025-01"): 10.0,
        ("IT", "2025-02"): 11.0,
        ("TR", "2025-02"): 31.0,
    }


def test_comext_cutoff_drops_partially_published_months():
    ms = config.periods(date(2024, 1, 1), 20)
    qty = [100.0] * 18 + [40.0, 35.0]  # the last 2 months: only extra-EU trade published
    flows = pd.DataFrame({"period": ms, "hs6": "080222", "partner": "TR", "qty_t": qty, "value_eur": 0.0})
    assert publicdata.comext_cutoff(flows) == ms[17]


def test_calendar_features():
    cal = publicdata.calendar_features(date(2026, 5, 1), date(2026, 5, 1)).set_index("feature")["value"]
    assert cal["weekdays"] == 21  # May 2026
    assert cal["working_days_fr"] == 21 - 4  # 1 May, 8 May, Ascension 14 May, Whit Monday 25 May
    assert publicdata.easter_sunday(2026) == date(2026, 4, 5)


def test_select_suppliers_and_complete_flows(monkeypatch):
    monkeypatch.setattr(refdata, "supplier_companies", lambda: {"hazelnuts__TR": "Fındık Test A.Ş."})
    ms = config.periods(date(2023, 1, 1), 40)
    rows = []
    for iso, q in (("TR", 1000.0), ("IT", 300.0), ("NL", 200.0), ("XX", 5000.0), ("GE", 5.0)):
        rows.append(
            pd.DataFrame({"period": ms, "hs6": "080222", "partner": iso, "qty_t": q, "value_eur": q * 1000 * 6.0})
        )
    flows = pd.concat(rows, ignore_index=True)
    flows = flows[~((flows["partner"] == "TR") & (flows["period"] == ms[5]))]  # one missing month
    sup, sel = publicdata.select_suppliers(flows)
    hz = sup[sup["material_id"] == "hazelnuts"]
    # XX has no centroid (skipped), GE is under the minimum share
    assert list(hz["supplier_id"]) == ["hazelnuts__TR", "hazelnuts__IT", "hazelnuts__NL"]
    by_id = hz.set_index("supplier_id")
    tr = by_id.loc["hazelnuts__TR"]
    assert tr["country"] == "TR" and tr["name"] == "Fındık Test A.Ş. — Turkey (fictional company)"
    # no company row: the flow keeps its country label
    assert by_id.loc["hazelnuts__IT", "name"] == "Hazelnuts (shelled) — Italy (import flow)"
    assert (tr["lat"], tr["lon"]) == (refdata.countries()["TR"]["lat"], refdata.countries()["TR"]["lon"])
    assert "malt_extract__FR" in set(sup["supplier_id"])  # no HS6 -> one synthetic supplier
    full = publicdata.complete_flows(sel, ms[-1])
    t = full[full["supplier_id"] == "hazelnuts__TR"].set_index("period")
    assert len(t) == 40 and t.loc[ms[5], "qty_t"] == 0 and np.isnan(t.loc[ms[5], "unit_price"])
    assert t.loc[ms[6], "unit_price"] == pytest.approx(6.0)


def test_supplier_companies_file_matches_master_data():
    df = pd.read_csv(refdata.MASTER_DIR / "supplier_companies.csv", dtype=str, keep_default_na=False)
    assert df["supplier_id"].is_unique
    assert (df["company"] != "").all()
    flows = {
        refdata.supplier_id(m.material_id, iso) for m in refdata.materials() if m.hs6 for iso in refdata.countries()
    }
    assert set(df["supplier_id"]) <= flows  # a misspelt id would silently leave the country label


def test_company_demand_follows_the_index():
    ms = config.periods(
        date(2020, 1, 1), config.periods_between(date(2020, 1, 1), config.add_periods(config.HISTORY_END, 1))
    )
    idx = pd.Series(np.linspace(80, 110, len(ms)), index=ms)
    d = company.company_demand(idx)
    assert d.index[-1] == config.HISTORY_END
    ratio = d / idx
    assert ratio.std() / ratio.mean() < 0.1  # index x (1 +/- a few %)
    assert d.iloc[-60:].max() == pytest.approx(config.COMPANY_PEAK_MONTH_T, rel=0.1)
    need = company.average_need(d)
    assert need["hazelnuts"] == pytest.approx(d.iloc[-12:].mean() * 52, rel=1e-6)  # kg


@pytest.mark.skipif(not (config.DATASETS_DIR / "observations_imports.csv").exists(), reason="no real_data CSVs")
def test_offline_build_from_csv_snapshots():
    t = publicdata.build(offline=True)
    assert t["_comext_cutoff"] is not None
    ri = t["real_indices"]
    assert config.DEMAND_INDEX_ID in set(ri["index_id"])
    sup = t["suppliers"].set_index("supplier_id")
    assert "hazelnuts__TR" in sup.index and sup.loc["hazelnuts__TR", "source"] == "comext"
    assert t["supply_flows"]["unit_price"].isna().all()  # CSV snapshot: tonnes only, no euros
