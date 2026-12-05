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


def test_fetch_parses_year_by_month_tables():
    """Climate-style CSV: a title line, one row per year, one column per month plus summary columns."""
    from biscuitpilot.discover.fetch import parse

    lines = ["Some title", "Year,Jan,Feb,Mar,Apr,May,Jun,Jul,Aug,Sep,Oct,Nov,Dec,J-D,DJF"]
    for y in range(2014, 2018):
        lines.append(",".join([str(y)] + [f"{y - 2000}.{m:02d}" for m in range(1, 13)] + ["9.9", "***"]))
    s = parse("\n".join(lines).encode(), "csv", "Year", "J-D", "")
    assert len(s) == 36 and str(s.index.min().date()) == "2015-01-01"
    assert s.loc["2016-03-01"] == 16.03
