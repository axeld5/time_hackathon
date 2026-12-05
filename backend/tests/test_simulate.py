"""Simulator tests. Writes to a dedicated database (bp_test_data); needs the real-data cache in
backend/data/raw/ or network access (FRED, Open-Meteo)."""

from __future__ import annotations

import os

os.environ.setdefault("BP_DATABASE", "bp_test_data")

from datetime import timedelta  # noqa: E402

import pandas as pd  # noqa: E402
import pytest  # noqa: E402

from biscuitpilot import bom, config, db  # noqa: E402
from biscuitpilot.simulate import _truth, generate, realdata  # noqa: E402

TEST_DB = "bp_test_data"
HIDDEN_TOKENS = ["gel", "frost", "greve", "grève", "strike", "festival", "cornouaille", "flambee",
                 "beurre", "noisette", "choc_cacao", "true_"]


@pytest.fixture(scope="module")
def world():
    return generate.build_world()


@pytest.fixture(scope="module")
def loaded(world):
    generate.write_world(world, TEST_DB, reset=True)
    return world


def q(sql: str) -> pd.DataFrame:
    return db.client().query_df(sql.replace("{db}", TEST_DB))


def _dt(df: pd.DataFrame, col: str = "week") -> pd.DataFrame:
    df = df.copy()
    df[col] = pd.to_datetime(df[col])
    return df


# --------------------------------------------------------------------------- determinism
def test_two_runs_identical(world):
    again = generate.build_world()
    assert set(again) == set(world)
    for k in world:
        pd.testing.assert_frame_equal(world[k].reset_index(drop=True), again[k].reset_index(drop=True), obj=k)


# --------------------------------------------------------------------------- coverage
def test_sales_stop_at_history_end(loaded):
    s = q("SELECT min(week) lo, max(week) hi, count() n, uniqExact(channel_id) c FROM {db}.weekly_sales")
    assert s.lo[0].date() == config.HISTORY_START
    assert s.hi[0].date() == config.HISTORY_END
    assert s.n[0] == len(config.history_weeks()) * len(config.CHANNELS)
    assert s.c[0] == len(config.CHANNELS)


def test_features_extend_over_horizon(loaded):
    f = q("SELECT feature, min(week) lo, max(week) hi, count() n FROM {db}.weekly_features GROUP BY feature")
    f = f.set_index("feature")
    expected = {v.name for v in config.BASE_VARIABLES if v.source == "weekly_features"}
    assert set(f.index) == expected
    horizon_end = config.LIVE_DECISION + timedelta(weeks=config.HORIZON_WEEKS - 1)
    n_hist = len(config.history_weeks())
    for v in config.BASE_VARIABLES:
        if v.source != "weekly_features":
            continue
        assert f.at[v.name, "lo"].date() == config.HISTORY_START
        if v.kind == "known":
            assert f.at[v.name, "hi"].date() >= horizon_end, v.name
            assert f.at[v.name, "n"] == len(realdata.feature_weeks())
        else:   # past covariates: history only
            assert f.at[v.name, "hi"].date() == config.HISTORY_END, v.name
            assert f.at[v.name, "n"] == n_hist


def test_real_indices(loaded):
    r = q("SELECT index_id, min(month) lo, max(month) hi, any(source) src FROM {db}.real_indices GROUP BY index_id")
    r = r.set_index("index_id")
    assert set(r.index) == set(config.FRED_SERIES)
    for var, sid in config.FRED_SERIES.items():
        assert r.at[var, "src"] == f"FRED:{sid}"
        assert r.at[var, "lo"].date().isoformat() == "2022-01-01"
        assert r.at[var, "hi"].date().year >= 2026


def test_supplier_tables_cover_all_suppliers(loaded):
    n_hist = len(config.history_weeks())
    for t in ("material_prices", "supplier_weekly"):
        c = q(f"SELECT supplier_id, count() n, max(week) hi FROM {{db}}.{t} GROUP BY supplier_id")
        assert set(c.supplier_id) == set(config.SUPPLIERS_BY_ID)
        assert (c.n == n_hist).all()
        assert (c.hi.dt.date == config.HISTORY_END).all()
    sw = q("SELECT min(fill_rate) lo, max(fill_rate) hi, min(avg_delay_days) d FROM {db}.supplier_weekly")
    assert 0 < sw.lo[0] and sw.hi[0] <= 1 and sw.d[0] >= 0


def test_dimensions_loaded(loaded):
    for t, n in (("sites", len(config.SITES)), ("channels", len(config.CHANNELS)),
                 ("materials", len(config.MATERIALS)), ("bom", len(bom.edges_from_csv())),
                 ("suppliers", len(config.SUPPLIERS))):
        assert q(f"SELECT count() n FROM {{db}}.{t}").n[0] == n


def test_deliveries_and_open_orders(loaded):
    d = q("SELECT * FROM {db}.deliveries")
    assert len(d) > 1000
    assert d.order_id.is_unique
    rec = d[d.received_week.notna()]
    assert (rec.received_week >= rec.promised_week).all()
    assert (rec.qty_delivered <= rec.qty_ordered + 1e-6).all()
    assert (d.order_week.dt.date <= config.HISTORY_END).all()
    assert (rec.received_week.dt.date <= config.HISTORY_END).all()
    oo = q("SELECT * FROM {db}.open_orders")
    assert len(oo) > 0
    assert set(oo.order_id) == set(d[d.received_week.isna()].order_id)
    assert (oo.expected_week.dt.date >= config.LIVE_DECISION).all()
    st = q("SELECT min(qty) lo, count() n FROM {db}.material_stock")
    assert st.lo[0] >= 0 and st.n[0] == len(config.history_weeks()) * len(config.MATERIALS)


# --------------------------------------------------------------------------- hidden stays hidden
def test_no_hidden_event_in_visible_tables(loaded):
    feats = set(q("SELECT DISTINCT feature FROM {db}.weekly_features").feature)
    event_names = set(_truth.events_frame().name)
    assert not feats & event_names
    for f in feats:
        assert not any(tok in f.lower() for tok in HIDDEN_TOKENS), f
    sig = q("SELECT name FROM {db}.external_signals")
    assert not set(sig.name) & event_names
    assert len(sig) == 0       # nothing is pre-discovered by the simulator
    tables = set(q(f"SELECT name FROM system.tables WHERE database = '{TEST_DB}'").name)
    assert not {"true_demand", "true_events"} & tables


def test_truth_tables(loaded):
    ev = q("SELECT * FROM {db}_truth.true_events")
    names = set(ev.name)
    for expected in ("gel_noisettes_turquie_2025", "greve_retraites_2023", "greve_portuaire_2025",
                     "festival_cornouaille_2025", "choc_cacao", "flambee_beurre_2025"):
        assert expected in names
    td = q("SELECT channel_id, count() n FROM {db}_truth.true_demand GROUP BY channel_id")
    assert (td.n == len(realdata.feature_weeks())).all()


# --------------------------------------------------------------------------- sanity of the mechanisms
def test_sales_not_above_demand(world):
    s = world["weekly_sales"].merge(world["truth.true_demand"], on=["week", "channel_id"])
    assert (s.units_kg <= s.demand_kg + 0.01).all()
    lost = 1 - s.units_kg.sum() / s.demand_kg.sum()
    assert 0 <= lost < 0.02      # lost sales stay mild


def test_december_peak_epiceries(world):
    s = _dt(world["weekly_sales"])
    e = s[s.channel_id == "epiceries_fines"]
    dec = e[e.week.dt.month == 12].units_kg.mean()
    summer = e[e.week.dt.month.isin([7, 8])].units_kg.mean()
    assert dec > 1.5 * summer


def test_boutiques_summer_peak(world):
    s = _dt(world["weekly_sales"])
    b = s[s.channel_id == "boutiques"]
    summer = b[b.week.dt.month.isin([7, 8])].units_kg.mean()
    other = b[~b.week.dt.month.isin([7, 8, 12])].units_kg.mean()
    assert summer > 1.6 * other


def test_hazelnut_price_spike_after_aug_2025(world):
    p = _dt(world["material_prices"]).pivot(index="week", columns="supplier_id", values="price")
    before = p["2025-01-01":"2025-06-30"].mean()
    during = p["2025-10-01":"2026-04-30"].mean()
    assert during["noisettes_turquie"] > 1.45 * before["noisettes_turquie"]
    assert during["noisettes_piemont"] > 1.25 * before["noisettes_piemont"]
    # other materials are not affected that way
    assert during["minoterie_finistere"] < 1.1 * before["minoterie_finistere"]
    sw = _dt(world["supplier_weekly"]).pivot(index="week", columns="supplier_id", values="fill_rate")
    assert sw["2025-10-01":"2026-04-30"]["noisettes_turquie"].mean() < 0.55
    assert sw["2025-01-01":"2025-06-30"]["noisettes_turquie"].mean() > 0.85


def test_delays_up_during_strikes(world):
    d = _dt(world["supplier_weekly"]).pivot(index="week", columns="supplier_id", values="avg_delay_days")
    for start, end in (_truth.STRIKE_2023, _truth.STRIKE_2025):
        during = d[pd.Timestamp(start):pd.Timestamp(end)]
        for sid in ("noisettes_turquie", "noisettes_piemont", "chocolatier_rhone", "chocolatier_basque"):
            base = d[sid].median()
            assert during[sid].mean() > base + 3, (sid, start)
        # domestic Breton supplier is not hit
        assert during["minoterie_finistere"].mean() < d["minoterie_finistere"].median() + 1


def test_chocolate_follows_cocoa_with_lag(world):
    p = _dt(world["material_prices"]).pivot(index="week", columns="supplier_id", values="price")
    early = p["2023-01-01":"2023-06-30"]["chocolatier_rhone"].mean()
    peak = p["2025-01-01":"2025-06-30"]["chocolatier_rhone"].mean()
    assert peak > 1.5 * early
