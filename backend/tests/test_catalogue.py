"""Candidate catalogue: stable names, scope, publication lags, pre-screening on pre-fold data only, the
tuner's search tool and the agent-workspace allow-list."""

import json
import subprocess
from datetime import date

import numpy as np
import pandas as pd
import pytest

from biscuitpilot import catalogue, config, db, screening
from biscuitpilot.forecast import features
from biscuitpilot.ingest import eurostat as publicdata
from biscuitpilot.tuner import cli, run

D = date(2025, 9, 1)
H = config.HORIZON


# ---------------------------------------------------------------- names, scope, lags
def test_names_are_stable_and_derived_from_the_series_id():
    assert catalogue.name_of("IT/C1082") == "prod_it_c1082"
    assert catalogue.name_of("EU/C10") == "prod_eu_c10"
    assert catalogue.name_of("COMEXT/080222/IT") == "imp_080222_it"
    assert catalogue.name_of("COMEXT/080222") == "imp_080222_all"
    assert catalogue.name_of("COMEXT_UV/080222/IT") == "uv_080222_it"
    assert catalogue.name_of("FRED/PCOCOUSDM") == "fred_pcocousdm"
    assert catalogue.split_scope("imp_080222_it@hazelnuts") == ("imp_080222_it", "hazelnuts")
    assert catalogue.split_scope("prod_fr_c10") == ("prod_fr_c10", "all")
    assert catalogue.scoped_name("x", "all") == "x" and catalogue.scoped_name("x", "salt") == "x@salt"


def test_publication_lag_follows_the_dataset():
    assert config.index_lag("COMEXT/080222/IT") == config.PUBLICATION_LAG["comext"]
    assert config.index_lag("COMEXT_UV/080222/IT") == config.PUBLICATION_LAG["comext"]
    assert config.index_lag("IT/C1082") == config.PUBLICATION_LAG["eurostat"]
    assert config.index_lag("FRED/EXUSEU") == config.PUBLICATION_LAG["fred"]
    assert config.index_lag("EXT/some_series/lag3") == 3
    assert config.index_lag("EXT/some_series") == config.PUBLICATION_LAG["external"]


def test_catalogue_build_keeps_covered_series_with_metadata():
    ms = config.periods(config.DATA_START, 100)
    ri = pd.concat(
        [
            pd.DataFrame({"period": ms, "index_id": "IT/C1082", "value": 100.0, "source": "t"}),
            pd.DataFrame({"period": ms[:50], "index_id": "IT/C1081", "value": 100.0, "source": "t"}),  # 50 %: dropped
            pd.DataFrame(
                {"period": ms, "index_id": "COMEXT/080222/IT", "value": [0.0] * 30 + [5.0] * 70, "source": "t"}
            ),
        ]
    )
    cat = catalogue.build(ri).set_index("name")
    assert set(cat.index) == {"prod_it_c1082"}  # imports: 70 % non-zero months < 80 %
    r = cat.loc["prod_it_c1082"]
    assert r["publication_lag"] == 1 and r["n_points"] == 100 and "Italy" in r["description"]
    assert "fat_reduced_cocoa" in r["materials"]  # C1082 is that material's NACE code


def test_partner_series_fill_zero_months_and_unit_values():
    ms = config.periods(config.DATA_START, 60)
    flows = pd.DataFrame({"period": ms, "hs6": "080222", "partner": "IT", "qty_t": 10.0, "value_eur": 60000.0})
    flows = flows.drop(index=5)  # a month without trade
    out = publicdata.partner_series(flows, ms[-1])
    t = out[out["index_id"] == "COMEXT/080222/IT"].set_index("period")["value"]
    assert len(t) == 60 and t.loc[ms[5]] == 0.0
    uv = out[out["index_id"] == "COMEXT_UV/080222/IT"].set_index("period")["value"]
    assert uv.loc[ms[6]] == pytest.approx(6.0) and ms[5] not in uv.index
    assert "COMEXT_UV/080222" in set(out["index_id"])


# ---------------------------------------------------------------- catalogue covariates
def test_catalogue_variable_scoped_to_one_material(loaded_db):
    x = features.build_inputs("volume", ["imp_080222_it@hazelnuts", "prod_fr_c1051"], D, H)
    ids = x["series_ids"]
    pc = x["past_covariates"]
    hz = [i for i, s in enumerate(ids) if s.startswith("hazelnuts__")]
    other = [i for i, s in enumerate(ids) if not s.startswith("hazelnuts__")]
    assert hz and other
    assert np.isfinite(pc[hz, 0]).all() and np.isnan(pc[other, 0]).all()  # other flows: masked row
    assert np.isfinite(pc[:, 1]).all()  # unscoped: every series
    np.testing.assert_allclose(pc[hz[0], 1], pc[other[0], 1])


def test_catalogue_variable_validation(loaded_db):
    assert features.catalogue_variable("imp_080222_it", "volume", D)["scope"] == "all"
    assert features.catalogue_variable("imp_080222_it@not_a_material", "volume", D) is None
    assert features.catalogue_variable("imp_080222_it@hazelnuts", "demand", D) is None  # no scope for demand
    assert features.catalogue_variable("prod_fr_c1072", "demand", D) is None  # demand anchor excluded
    assert features.catalogue_variable("prod_fr_c1072", "price", D) is not None
    assert features.catalogue_variable("nope_series", "price", D) is None
    with pytest.raises(ValueError):
        features.build_inputs("demand", ["prod_fr_c1072"], D, H)


def test_catalogue_variable_respects_publication_lag(loaded_db, monkeypatch):
    seen = []
    real = features.db.query_df

    def spy(sql, params=None):
        seen.append(dict(params or {}))
        return real(sql, params)

    monkeypatch.setattr(features.db, "query_df", spy)
    features.build_inputs("price", ["imp_080222_it", "prod_de_c105", "uv_080222_tr@hazelnuts"], D, H)
    cuts = {p["i"]: p["cut"] for p in seen if "i" in p}
    assert cuts["COMEXT/080222/IT"] == config.add_periods(D, -config.PUBLICATION_LAG["comext"])
    assert cuts["COMEXT_UV/080222/TR"] == config.add_periods(D, -config.PUBLICATION_LAG["comext"])
    assert cuts["DE/C105"] == config.add_periods(D, -config.PUBLICATION_LAG["eurostat"])


def test_experiment_accepts_catalogue_names(loaded_db, capsys, monkeypatch):
    monkeypatch.delenv("BP_METRIC", raising=False)
    assert (
        cli.main(
            [
                "experiment",
                "--target",
                "volume",
                "--vars",
                "imp_080222_it@hazelnuts",
                "--note",
                "substitution between origins",
            ]
        )
        == 0
    )
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["vars"] == ["imp_080222_it@hazelnuts"] and len(out["per_fold"]) == len(config.VALIDATION_DECISIONS)
    assert cli.main(["experiment", "--target", "volume", "--vars", "imp_999999_xx"]) == 1
    assert "unknown variables" in capsys.readouterr().out


# ---------------------------------------------------------------- screening
def test_screening_reads_only_data_before_the_earliest_fold(loaded_db, monkeypatch):
    fold = min(config.VALIDATION_DECISIONS)
    assert screening.screening_cutoff() == fold
    seen = []
    real = db.query_df

    def spy(sql, params=None):
        seen.append((sql, dict(params or {})))
        return real(sql, params)

    monkeypatch.setattr(screening.db, "query_df", spy)
    monkeypatch.setattr(features.db, "query_df", spy)
    df = screening.screen("volume")
    assert len(df) and set(df["cutoff"]) == {fold}
    target_ends = [p["end"] for s, p in seen if "supply_flows" in s and "end" in p]
    assert target_ends and max(target_ends) <= config.add_periods(fold, -config.target_lag("volume"))
    cand = [(p["ids"], p["cut"]) for s, p in seen if "real_indices" in s and "cut" in p]
    assert cand
    for ids, cut in cand:
        lags = {config.index_lag(i) for i in ids.split(",")}
        assert len(lags) == 1 and cut == config.add_periods(fold, -lags.pop())
    # usable lags only: at least 1 + max(candidate lag, target lag)
    lag_c = df["index_id"].map(config.index_lag)
    assert (df["best_lag"] >= 1 + np.maximum(lag_c, config.target_lag("volume"))).all()
    assert (df["best_lag"] < 1 + np.maximum(lag_c, config.target_lag("volume")) + H).all()


def test_screening_ignores_values_after_the_cutoff(loaded_db):
    fold = min(config.VALIDATION_DECISIONS)
    ent = catalogue.entries()
    ent = ent[ent["index_id"].isin(["DE/C105", "COMEXT/080222/IT"])]
    before = screening.screen("price", entries=ent).sort_values(["scope", "name"]).reset_index(drop=True)
    orig = db.query_df(
        "SELECT period, index_id, value, source FROM {db}.real_indices FINAL "
        "WHERE index_id IN ('DE/C105', 'COMEXT/080222/IT')"
    )
    cut = orig["index_id"].map(lambda i: config.add_periods(fold, -config.index_lag(i)))
    late = orig[pd.to_datetime(orig["period"]).dt.date >= cut].copy()  # not published at the fold
    assert len(late)
    try:
        db.insert_df("real_indices", late.assign(value=late["value"] * 50 + 1e6))  # FINAL: latest insert wins
        after = screening.screen("price", entries=ent).sort_values(["scope", "name"]).reset_index(drop=True)
        pd.testing.assert_frame_equal(before, after)
    finally:
        db.insert_df("real_indices", late)


def test_screening_excludes_own_flow_and_demand_anchor(loaded_db):
    own = screening.own_ids("volume", ["hazelnuts__TR"])
    assert own["hazelnuts__TR"] == {"COMEXT/080222/TR", "COMEXT_UV/080222/TR"}
    dem = screening.screen("demand")
    assert config.DEMAND_INDEX_ID not in set(dem["index_id"]) and set(dem["scope"]) == {"all"}
    vol = screening.screen("volume", top_k=3)
    assert {"all", "hazelnuts"} <= set(vol["scope"])
    assert (vol.groupby("scope")["top"].sum() <= 3).all()


# ---------------------------------------------------------------- search tool
def test_search_vars_output(loaded_db, capsys):
    assert screening.main(["screen-vars", "--target", "volume", "--top-k", "5"]) == 0
    capsys.readouterr()
    assert screening.main(["search-vars", "--target", "volume", "--material", "hazelnuts", "--top", "4"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["scope"] == "hazelnuts" and 0 < len(out["candidates"]) <= 4
    c = out["candidates"][0]
    assert set(c) >= {"name", "description", "score", "r", "lag", "n", "tried"}
    assert all(x["name"].endswith("@hazelnuts") for x in out["candidates"])
    assert out["screened_before"] == str(min(config.VALIDATION_DECISIONS))
    assert any(s["name"] == "hazelnut_frost" for s in out.get("signals", []))  # discovered signals too
    assert screening.main(["search-vars", "--target", "volume", "--query", "germany dairy"]) == 0
    q = json.loads(capsys.readouterr().out)
    assert q["candidates"] and all("germany" in x["description"].lower() for x in q["candidates"])
    assert screening.main(["search-vars", "--target", "demand", "--material", "salt"]) == 1
    assert "error" in capsys.readouterr().out


def test_wrapper_allows_search_vars_but_not_backtest(loaded_db):
    run.ensure_workspace()
    wrapper = config.AGENT_WORKSPACE / "bp"
    text = wrapper.read_text()
    assert "search-vars" in text and "backtest" not in text.split("case")[1].split("esac")[0]
    r = subprocess.run([str(wrapper), "backtest", "--target", "demand"], capture_output=True, text=True)
    assert r.returncode == 2 and "only" in r.stdout
    r = subprocess.run([str(wrapper), "search-vars", "--target", "nope"], capture_output=True, text=True)
    assert "only" not in r.stdout  # reached the bp command (argparse error)
    assert "search-vars" in (config.AGENT_WORKSPACE / "README.md").read_text()
