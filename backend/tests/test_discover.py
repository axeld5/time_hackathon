from datetime import date

from biscuitpilot.discover.events import Signal, to_rows


def test_to_rows_normalises_and_drops_undated():
    sigs = [
        Signal(
            name="Turkey Hazelnut Frost",
            kind="supply shock",
            description="frost",
            start_date="2025-04-09",
            end_date="2025-09-30",
            announced_on="2025-04-10",
            scope="hazelnuts",
            value=1,
            source_url="u",
        ),
        Signal(
            name="mystery",
            kind="event",
            description="?",
            start_date="2025-01-01",
            end_date="",
            announced_on="unknown",
            scope="mars",
            value=1,
            source_url="u",
        ),
        Signal(
            name="strike",
            kind="event",
            description="f",
            start_date="2025-07-27",
            end_date="2025-07-22",
            announced_on="2025-02-01",
            scope="All_Channels",
            value=1,
            source_url="u",
        ),
    ]
    df, skipped = to_rows(sigs)
    assert len(df) == 2 and len(skipped) == 1
    frost = df.iloc[0]
    assert frost["name"] == "turkey_hazelnut_frost" and frost["start_period"] == date(2025, 4, 1)
    assert frost["end_period"] == date(2025, 9, 1)
    assert frost["discovered_by"] == "h-agent" and frost["announced_on"] == date(2025, 4, 10)
    strike = df.iloc[1]
    assert strike["scope"] == "all_channels" and strike["start_period"] <= strike["end_period"]
