from scripts import run_golden_suite
from scripts.run_golden_suite import (
    _http_status,
    estimate_cost,
    estimate_measured_cost,
    summarize_decision_accuracy,
    summarize_decision_stability,
)
from models import LLMJudgeResult
from order_store import OrderStore
from policy_store import PolicyStore
import json
from pathlib import Path


def test_gemini_cost_estimate_includes_thinking_tokens():
    cost = estimate_cost(
        "gemini-3.5-flash-lite",
        {"prompt_tokens": 1_000_000, "output_tokens": 1_000_000, "thinking_tokens": 1_000_000},
    )
    assert cost == 5.3


def test_cost_is_unavailable_for_unpriced_or_unknown_model():
    assert estimate_cost("unknown-model", {"prompt_tokens": 100, "output_tokens": 100}) is None


def test_measured_cost_is_unavailable_when_provider_returns_no_usage():
    assert estimate_measured_cost(
        "gemini-3.5-flash-lite",
        {"prompt_tokens": 0, "output_tokens": 0, "thinking_tokens": 0, "calls": 0},
    ) is None


def test_provider_status_is_safely_recorded_without_response_body():
    error = RuntimeError("do not store provider body")
    error.code = 429

    assert _http_status(error) == 429
    assert "provider body" not in str(_http_status(error))


def test_decision_accuracy_excludes_cases_without_a_model_decision():
    accuracy, observed = summarize_decision_accuracy([
        {"expected_decision": "ANSWER", "actual_decision": None},
        {"expected_decision": "ANSWER", "actual_decision": "ANSWER"},
    ])

    assert accuracy == 100.0
    assert observed == 1


def test_decision_accuracy_is_unavailable_when_all_live_cases_fail():
    accuracy, observed = summarize_decision_accuracy([
        {"expected_decision": "ANSWER", "actual_decision": None},
        {"expected_decision": "ESCALATE", "actual_decision": None},
    ])

    assert accuracy is None
    assert observed == 0


def test_stability_is_unavailable_without_completed_decisions():
    result, observed = summarize_decision_stability(
        [{"cases": [{"case_id": "TC01", "actual_intent": None, "actual_decision": None}]}],
        ["TC01"],
    )

    assert result is None
    assert observed == 0


def test_stability_is_not_claimed_from_a_single_run():
    result, observed = summarize_decision_stability(
        [{"cases": [{"case_id": "TC01", "actual_intent": "order_tracking", "actual_decision": "ANSWER"}]}],
        ["TC01"],
    )

    assert result is None
    assert observed == 1


def test_live_runner_records_a_failed_case_and_continues(monkeypatch):
    class Provider:
        usage = {"prompt_tokens": 0, "output_tokens": 0, "thinking_tokens": 0, "calls": 0}

    case = {
        "case_id": "TCX", "scenario": "tool failure", "message": "Where is my order?",
        "expected_intent": "order_tracking", "expected_decision": "ANSWER", "expected_policy_ids": [],
    }
    def fail(*args, **kwargs):
        error = RuntimeError("provider body must not be recorded")
        error.code = 503
        raise error
    monkeypatch.setattr(run_golden_suite, "process_message", fail)

    result = run_golden_suite.run_case(case, None, None, None, Provider(), live=True)

    assert result["pass"] is False
    assert result["error_type"] == "RuntimeError"
    assert result["http_status"] == 503
    assert "provider body" not in str(result)


def test_judge_calibration_compares_observed_scores_with_hand_score():
    class JudgeProvider:
        def evaluate(self, payload):
            return LLMJudgeResult(
                policy_order_accuracy=5, decision_correctness=5, helpfulness=5,
                source_traceability=5, tone_concision=5,
                feedback="Grounded in the return policy and order facts.",
            )

    root = Path(__file__).resolve().parents[1]
    fixture = json.loads((root / "test_cases.json").read_text(encoding="utf-8"))
    example = next(row for row in fixture["judge_calibration"] if row["example_id"] == "JC03")
    result = run_golden_suite.run_judge_calibration(
        [example], JudgeProvider(), PolicyStore.from_file(root / "policy.json"),
        OrderStore.from_file(root / "mock_orders.json"),
    )

    assert result["status"] == "complete"
    assert result["examples"][0]["hand_score_overall"] == 100
    assert result["examples"][0]["score_deltas_from_hand_score"] == {
        key: 0 for key in example["hand_scored_dimensions"]
        if key not in {"decision_correctness", "source_traceability"}
    }
