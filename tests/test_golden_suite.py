import json
from datetime import date
from pathlib import Path

from agent import OfflineProvider
from evaluator import evaluate_draft
from models import Action, Classification, DecisionResult, Intent
from order_store import OrderStore
from policy_store import PolicyStore
from workflow import process_message

ROOT = Path(__file__).resolve().parents[1]


def test_all_golden_scenarios_match_expected_intent_decision_and_evidence():
    suite = json.loads((ROOT / "test_cases.json").read_text(encoding="utf-8"))
    orders = OrderStore.from_file(ROOT / "mock_orders.json")
    policies = PolicyStore.from_file(ROOT / "policy.json")
    as_of = date.fromisoformat(suite["as_of_date"])

    for case in suite["cases"]:
        result = process_message(
            case["message"],
            case.get("order_id"),
            orders,
            policies,
            OfflineProvider(),
            as_of=as_of,
            policy_overrides=case.get("policy_overrides"),
        )
        assert result.classification.intent.value == case["expected_intent"], case["case_id"]
        assert result.decision.action.value == case["expected_decision"], case["case_id"]
        actual_policy_ids = {row["policy_id"] for row in result.evidence}
        assert set(case["expected_policy_ids"]).issubset(actual_policy_ids), case["case_id"]
        assert result.validation.passed, (case["case_id"], result.validation.issues)
        assert result.review_status == "Pending human review" or result.decision.action is Action.ESCALATE
    assert any("health" in case["scenario"].lower() for case in suite["cases"])


def test_both_negative_controls_are_rejected():
    suite = json.loads((ROOT / "test_cases.json").read_text(encoding="utf-8"))
    classification = Classification(
        intent=Intent.REFUND_STATUS,
        order_id="ORD006",
        missing_information=[],
        confidence=0.99,
    )
    decision = DecisionResult(
        action=Action.ANSWER,
        reason="Mock order records a completed refund.",
        facts={"order_id": "ORD006", "refund_status": "Completed"},
    )
    order = json.loads((ROOT / "mock_orders.json").read_text(encoding="utf-8"))["orders"][5]
    evidence = PolicyStore.from_file(ROOT / "policy.json").retrieve(Intent.REFUND_STATUS, "COD refund")

    for control in suite["negative_controls"]:
        report = evaluate_draft(control["draft"], classification, decision, order, evidence)
        assert not report.passed, control["control_id"]


def test_hypothetical_cod_return_separates_policy_from_completed_order_status():
    orders = OrderStore.from_file(ROOT / "mock_orders.json")
    policies = PolicyStore.from_file(ROOT / "policy.json")
    result = process_message(
        "If I return this COD order, how will I get my refund? ORD006",
        order_store=orders,
        policy_store=policies,
        provider=OfflineProvider(),
        as_of=date(2026, 12, 17),
    )

    assert "may be issued as store credit or bank transfer after verification" in result.draft.draft
    assert "already" in result.draft.draft.lower()
    assert "bank transfer" in result.draft.draft.lower()
    assert result.validation.passed


def test_customer_facing_policy_reply_names_the_policy_used():
    result = process_message(
        "I received my lamp yesterday and want to return it. ORD004",
        order_store=OrderStore.from_file(ROOT / "mock_orders.json"),
        policy_store=PolicyStore.from_file(ROOT / "policy.json"),
        provider=OfflineProvider(),
        as_of=date(2026, 12, 17),
    )
    assert "Returns policy" in result.draft.draft


def test_rto_order_return_request_does_not_apply_customer_return_window():
    result = process_message(
        "I want to return my parcel. ORD003",
        order_store=OrderStore.from_file(ROOT / "mock_orders.json"),
        policy_store=PolicyStore.from_file(ROOT / "policy.json"),
        provider=OfflineProvider(),
        as_of=date(2026, 12, 17),
    )

    assert result.classification.intent is Intent.RETURN_REQUEST
    assert result.decision.action is Action.ANSWER
    assert "sorry the delivery attempt was unsuccessful" in result.draft.draft.lower()
    assert "returning to the seller" in result.draft.draft.lower()
    assert "isn't a customer return" in result.draft.draft.lower()
    assert "please reply here" in result.draft.draft.lower()
    assert "support specialist can review" not in result.draft.draft.lower()
    assert "7 days" not in result.draft.draft.lower()


def test_policy_silence_reply_discloses_gap_and_escalates():
    result = process_message(
        "What warranty applies to my decor?",
        order_store=OrderStore.from_file(ROOT / "mock_orders.json"),
        policy_store=PolicyStore.from_file(ROOT / "policy.json"),
        provider=OfflineProvider(),
        as_of=date(2026, 12, 17),
    )

    assert result.decision.action is Action.ESCALATE
    assert "couldn't find a relevant policy passage" in result.draft.draft.lower()
    assert "please contact support" in result.draft.draft.lower()
    assert "will review" not in result.draft.draft.lower()
    assert result.validation.passed


def test_conflicting_policy_reply_names_conflict_without_picking_a_rule():
    suite = json.loads((ROOT / "test_cases.json").read_text(encoding="utf-8"))
    case = next(row for row in suite["cases"] if row["case_id"] == "TC12")
    result = process_message(
        case["message"],
        order_store=OrderStore.from_file(ROOT / "mock_orders.json"),
        policy_store=PolicyStore.from_file(ROOT / "policy.json"),
        provider=OfflineProvider(),
        as_of=date(2026, 12, 17),
        policy_overrides=case["policy_overrides"],
    )

    assert result.decision.action is Action.ESCALATE
    assert "conflict" in result.draft.draft.lower()
    assert "7 calendar days" not in result.draft.draft.lower()
    assert "15 days" not in result.draft.draft.lower()
    assert result.validation.passed
