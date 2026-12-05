"""The cost recorded on a Langfuse generation: token counts times the prices per million tokens."""

import pytest

from biscuitpilot.tracing import generation_cost

PRICES = {"input_price": 2.0, "cached_input_price": 0.5, "output_price": 6.0}  # USD per million tokens


def test_cached_input_tokens_are_billed_at_the_cached_price():
    cost = generation_cost(1_000_000, 500_000, 400_000, **PRICES)
    # 600k uncached x 2.0 + 400k cached x 0.5 = 1.4 ; 500k output x 6.0 = 3.0
    assert cost == pytest.approx({"input": 1.4, "output": 3.0, "total": 4.4})


def test_without_cached_tokens_every_input_token_is_billed_at_the_input_price():
    expected = pytest.approx({"input": 2.0, "output": 3.0, "total": 5.0})
    assert generation_cost(1_000_000, 500_000, **PRICES) == expected
    assert generation_cost(1_000_000, 500_000, None, **PRICES) == expected


def test_no_cost_without_a_token_count_or_a_price():
    assert generation_cost(None, 500_000, **PRICES) is None
    assert generation_cost(1_000_000, None, **PRICES) is None
    for missing in PRICES:
        assert generation_cost(1_000_000, 500_000, **{**PRICES, missing: None}) is None
    # zero tokens is a known usage: the cost is 0, not missing
    assert generation_cost(0, 0, **PRICES) == {"input": 0.0, "output": 0.0, "total": 0.0}
