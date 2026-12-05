"""Guard against prompt overfitting: agent prompts must not hard-code the company name nor hint at the
events we hope the agents find in the data or on the web (the Turkish hazelnut collapse is in the real
import data: naming it would make discovery circular). The company lives in trace metadata."""

import re

from biscuitpilot import context
from biscuitpilot.discover.events import HISTORY_TEMPLATE, TASK_TEMPLATE, build_history_task, build_task
from biscuitpilot.discover.fetch import TASK_TEMPLATE as FETCH_TEMPLATE
from biscuitpilot.prescribe.explain import SYSTEM_PROMPT
from biscuitpilot.tuner.run import PROMPT as TUNER_PROMPT
from biscuitpilot.tuner.run import build_prompt

EXPECTED_EVENT_HINTS = re.compile(
    r"frost|turkey|türkiye|black sea|hazelnut|harvest 2025|shortage of|strike|cocoa|ukraine|war\b", re.I
)
COMPANY_HINTS = re.compile(r"biscuiterie|quimper|bretagne|brittany|breton", re.I)
FRENCH = re.compile(r"[éèàùç]|\b(les|des|une|pour|avec)\b", re.I)


def test_templates_are_generic_and_english():
    for name, text in {
        "discover": TASK_TEMPLATE,
        "discover-history": HISTORY_TEMPLATE,
        "tuner": TUNER_PROMPT,
        "explain": SYSTEM_PROMPT,
        "fetch-series": FETCH_TEMPLATE,
    }.items():
        assert not COMPANY_HINTS.search(text), f"{name} prompt hard-codes the company/location"
        assert not EXPECTED_EVENT_HINTS.search(text), f"{name} prompt hints at an expected event"
        assert not FRENCH.search(text), f"{name} prompt is not in English"
    assert "in English" in SYSTEM_PROMPT


def test_rendered_prompts_never_contain_company_name():
    name = context.business_context()["company_name"]
    assert name not in build_task("harvests")
    assert name not in build_prompt("demand", 15, 0.003)
    for target in ("price", "volume"):
        assert name not in build_prompt(target, 40)
        assert not EXPECTED_EVENT_HINTS.search(build_prompt(target, 40))
    assert name not in context.render_profile()
    assert name == context.trace_metadata()["ctx_company_name"]  # ...it is metadata instead


def test_profile_is_injected_from_config():
    task = build_task()
    ctx = context.business_context()
    assert ctx["site_city"] in task and ctx["product"] in task
    assert "6 months ahead" in build_prompt("demand", 15, 0.003)


def test_discover_window_comes_from_config():
    from biscuitpilot import config

    task = build_task()
    first = min(config.VALIDATION_DECISIONS + config.TEST_DECISIONS)
    assert f"{first:%Y-%m}" in task and f"{config.LIVE_DECISION:%Y-%m}" in task
    assert f"{config.HISTORY_END:%Y-%m}" in task


def test_history_windows_come_from_config():
    from biscuitpilot import config

    task = build_history_task()
    name = context.business_context()["company_name"]
    assert name not in task
    for d in config.VALIDATION_DECISIONS + config.TEST_DECISIONS:
        end = config.add_periods(d, config.HORIZON - 1)
        assert f"decision {d:%Y-%m-%d}" in task and f"and {end:%Y-%m}" in task
    one = build_history_task([config.HOLDOUT_DECISION])
    assert "test window" in one and "validation fold" not in one
