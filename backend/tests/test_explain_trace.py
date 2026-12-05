"""How a Mistral explanation call is shown in Langfuse: readable input, markdown output, reasoning apart."""

from __future__ import annotations

import json
from contextlib import contextmanager
from types import SimpleNamespace as NS

from biscuitpilot import config
from biscuitpilot.prescribe import explain, procurement


class FakeObs:
    def __init__(self, log: list, **kw):
        self.log, self.kw = log, kw
        log.append(("start", kw))

    def update(self, **kw):
        self.log.append(("update", kw))
        return self

    def start_observation(self, **kw):
        return FakeObs(self.log, **kw)

    def end(self):
        self.log.append(("end", self.kw.get("name")))


class FakeLangfuse:
    def __init__(self):
        self.log: list = []

    @contextmanager
    def start_as_current_observation(self, **kw):
        yield FakeObs(self.log, **kw)

    def get_current_trace_id(self):
        return "trace-1"

    def flush(self):
        pass


def test_split_content_separates_reasoning():
    content = [
        NS(type="thinking", thinking=[NS(type="text", text="compare origins"), NS(type="text", text="check lead")]),
        NS(type="text", text='{"explanations": []}'),
    ]
    assert explain.split_content(content) == ('{"explanations": []}', "compare origins\ncheck lead")
    assert explain.split_content("plain") == ("plain", "")
    assert explain.split_content(None) == ("", "")


def test_explanation_trace_is_readable(fixture_db, monkeypatch):
    plan = procurement.build_plan(config.LIVE_DECISION, config.BUDGET_EUR_PER_PERIOD_CAP)
    orders = plan["orders"]
    for i, o in enumerate(orders):
        o["proposal_id"] = f"P-{i}"
    material = orders[0]["material_id"]
    mine = [o for o in orders if o["material_id"] == material]
    answer = {"explanations": [{"proposal_id": mine[0]["proposal_id"], "explanation": "Order now: stock runs out."}]}
    resp = NS(
        choices=[
            NS(
                message=NS(
                    content=[
                        NS(type="thinking", thinking=[NS(type="text", text="stock goes negative in month 2")]),
                        NS(type="text", text=json.dumps(answer)),
                    ]
                )
            )
        ],
        usage=NS(prompt_tokens=1000, completion_tokens=200, prompt_tokens_details=None),
    )
    lf = FakeLangfuse()
    monkeypatch.setenv("MISTRAL_API_KEY", "test")
    monkeypatch.setattr(explain, "_call_mistral", lambda messages: resp)
    monkeypatch.setattr(explain.tracing, "langfuse", lambda: lf)

    explain.explain_material(material, mine, plan, "run-1")

    start = next(kw for ev, kw in lf.log if ev == "start" and kw.get("as_type") == "generation")
    user = start["input"][1]["content"]
    assert "```json\n{\n" in user  # pretty-printed planner data, not one long line
    assert json.loads(user.split("```json\n", 1)[1].rsplit("\n```", 1)[0])["material"]["material_id"] == material

    reasoning = next(kw for ev, kw in lf.log if ev == "start" and kw.get("name") == "reasoning")
    assert reasoning["output"] == "stock goes negative in month 2"

    out = [kw["output"] for ev, kw in lf.log if ev == "update" and "output" in kw][-1]
    assert isinstance(out, str) and out.startswith("## ")
    assert "Order now: stock runs out." in out
    assert f"`{mine[0]['reason_code']}`" in out
    if len(mine) > 1:  # proposals Mistral did not explain fall back to the template, and say so
        assert "_(template: no Mistral answer)_" in out
    assert mine[0]["explanation_source"] == "mistral" and mine[0]["langfuse_trace_id"] == "trace-1"
