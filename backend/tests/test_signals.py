"""One usability rule for external signals (discover/signals.py), shared by the covariates (bp vars,
search-vars, experiment, the backtest's enriched method) and the live event overlay."""

from datetime import date

import pandas as pd

from biscuitpilot import config
from biscuitpilot.discover import signals
from biscuitpilot.forecast import backtest, features

D = date(2025, 9, 1)


def test_rule_is_pure_and_conservative():
    assert signals.usable("verified", date(2025, 4, 14), date(2025, 4, 14), D)
    assert signals.usable("verified", date(2025, 4, 14), None, D)  # page date unknown: announced_on decides
    assert signals.status("unverified", date(2024, 1, 1), None, D) == "not_verified"
    assert signals.status("", date(2024, 1, 1), None, D) == "not_verified"
    assert signals.status("verified", date(2025, 9, 2), None, D) == "announced_after_decision"
    assert signals.status("verified", date(2025, 1, 1), date(2025, 9, 2), D) == "announced_after_decision"
    assert signals.usable("verified", D, D, D)  # on the decision day is allowed
    df = pd.DataFrame(
        {
            "verification_status": ["verified", "unverified", "verified"],
            "announced_on": [date(2025, 1, 1)] * 3,
            "source_published": [None, None, date(2025, 10, 1)],
        }
    )
    assert signals.usable_mask(df, D).tolist() == [True, False, False]
    assert not signals.usable_mask(df.drop(columns=["verification_status"]), D).any()  # no status: unverified


def test_unverified_and_late_page_signals_are_not_covariates(loaded_db):
    at_fold = {v["name"] for v in features.available_variables("price", D)}
    assert "hazelnut_frost" in at_fold  # verified, announced 2025-04-14
    assert "unverified_rumour" not in at_fold  # announced 2024 but never verified
    assert "late_page_alert" not in at_fold  # verified, but the source page is dated 2025-10-01
    later = {v["name"] for v in features.available_variables("price", config.HOLDOUT_DECISION)}
    assert "late_page_alert" in later and "unverified_rumour" not in later
    assert "unverified_rumour" not in set(features.announced_signals(config.LIVE_DECISION)["var"])


def test_enriched_backtest_method_uses_only_usable_signals(loaded_db):
    extra = backtest.enriched_variables("price", ["cocoa_price"], config.HOLDOUT_DECISION)
    assert "hazelnut_frost" in extra and "late_page_alert" in extra
    assert "unverified_rumour" not in extra and "port_strike" not in extra


def test_tuner_listing_follows_the_rule(loaded_db):
    from biscuitpilot.tuner import cli

    tunable = cli.tunable_variables("price")
    assert "hazelnut_frost" in tunable
    assert "unverified_rumour" not in tunable and "late_page_alert" not in tunable
    assert cli.unknown_variables("price", ["unverified_rumour"]) == ["unverified_rumour"]
