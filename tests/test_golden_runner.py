from scripts.run_golden_suite import estimate_cost


def test_gemini_cost_estimate_includes_thinking_tokens():
    cost = estimate_cost(
        "gemini-3.8-flash",
        {"prompt_tokens": 1_000_000, "output_tokens": 1_000_000, "thinking_tokens": 1_000_000},
    )
    assert cost == 8.25


def test_cost_is_unavailable_for_unpriced_or_unknown_model():
    assert estimate_cost("unknown-model", {"prompt_tokens": 100, "output_tokens": 100}) is None
