"""Guard against prompt overfitting: agent prompts must not hard-code the company name nor hint at the
hidden events of the simulator (discovery would become circular). The company lives in trace metadata."""

import re

from biscuitpilot import context
from biscuitpilot.discover.events import TASK_TEMPLATE, build_task
from biscuitpilot.prescribe.explain import SYSTEM_PROMPT
from biscuitpilot.tuner.run import PROMPT as TUNER_PROMPT
from biscuitpilot.tuner.run import build_prompt

HIDDEN_EVENT_HINTS = re.compile(
    r"frost|\bgel\b|cornouaille|festival|strike|grève|greve|cocoa|cacao|black sea|harvest 2025|butter spike",
    re.I)
COMPANY_HINTS = re.compile(r"biscuiterie|quimper|bretagne|brittany|bretonne", re.I)


def test_templates_are_generic():
    for name, text in {"discover": TASK_TEMPLATE, "tuner": TUNER_PROMPT, "explain": SYSTEM_PROMPT}.items():
        assert not COMPANY_HINTS.search(text), f"{name} prompt hard-codes the company/location"
        assert not HIDDEN_EVENT_HINTS.search(text), f"{name} prompt hints at a hidden event"


def test_rendered_prompts_never_contain_company_name():
    name = context.business_context()["company_name"]
    assert name not in build_task("récoltes")
    assert name not in build_prompt("demand", 15, 0.003)
    assert name not in context.render_profile(lang="fr")
    assert name == context.trace_metadata()["ctx_company_name"]   # ...it is metadata instead


def test_profile_is_injected_from_config():
    task = build_task()
    ctx = context.business_context()
    assert ctx["site_city"] in task and ctx["product"] in task
