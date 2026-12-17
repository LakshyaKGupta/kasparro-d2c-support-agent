from datetime import date

import pytest

from decision_engine import decide
from models import Action, Classification, Intent
from order_store import OrderStore
from policy_store import PolicyStore


@pytest.fixture
def stores():
    return OrderStore.from_file("mock_orders.json"), PolicyStore.from_file("policy.json")


def classify(intent: Intent) -> Classification:
    return Classification(intent=intent, order_id=None, missing_information=[], confidence=0.99)


def test_return_inside_window_answers(stores):
    orders, policies = stores
    order = orders.get_order("ORD004")
    result = decide(
        classify(Intent.RETURN_REQUEST),
        order,
        policies.retrieve(Intent.RETURN_REQUEST),
        "I want to return my lamp",
        as_of=date(2026, 12, 17),
    )
    assert result.action is Action.ANSWER
    assert result.facts["return_days_elapsed"] == 2


def test_return_outside_window_escalates(stores):
    orders, policies = stores
    result = decide(
        classify(Intent.RETURN_REQUEST),
        orders.get_order("ORD005"),
        policies.retrieve(Intent.RETURN_REQUEST),
        "I want to return this",
        as_of=date(2026, 12, 17),
    )
    assert result.action is Action.ESCALATE
    assert "return window" in result.reason.lower()


def test_rto_is_not_a_customer_return(stores):
    orders, policies = stores
    result = decide(
        classify(Intent.RETURN_REQUEST),
        orders.get_order("ORD003"),
        policies.retrieve(Intent.RETURN_REQUEST),
        "I want to return my order",
        as_of=date(2026, 12, 17),
    )
    assert result.action is Action.ANSWER
    assert result.facts["order_status"] == "RTO"
    assert result.facts["customer_return"] is False


@pytest.mark.parametrize(
    ("message", "intent"),
    [
        ("I will file a legal complaint", Intent.COMPLAINT_ESCALATION),
        ("The product shocked me and caused a burn", Intent.DAMAGED_PRODUCT),
        ("I am distressed and furious", Intent.COMPLAINT_ESCALATION),
        ("You are useless and I have already complained twice", Intent.COMPLAINT_ESCALATION),
        ("This is the third time I have contacted support", Intent.COMPLAINT_ESCALATION),
    ],
)
def test_sensitive_or_distressed_cases_escalate(stores, message, intent):
    orders, policies = stores
    result = decide(
        classify(intent),
        orders.get_order("ORD004"),
        policies.retrieve(intent),
        message,
        as_of=date(2026, 12, 17),
    )
    assert result.action is Action.ESCALATE


def test_high_value_order_escalates(stores):
    orders, policies = stores
    result = decide(
        classify(Intent.ORDER_TRACKING),
        orders.get_order("ORD008"),
        policies.retrieve(Intent.ORDER_TRACKING),
        "Where is my order ORD008?",
        as_of=date(2026, 12, 17),
    )
    assert result.action is Action.ESCALATE
    assert "high-value" in result.reason.lower()


def test_missing_or_unknown_order_asks_for_identifier(stores):
    orders, policies = stores
    missing = decide(
        classify(Intent.RETURN_REQUEST),
        None,
        policies.retrieve(Intent.RETURN_REQUEST),
        "I want a return",
        as_of=date(2026, 12, 17),
    )
    unknown = decide(
        classify(Intent.RETURN_REQUEST),
        orders.get_order("ORD999"),
        policies.retrieve(Intent.RETURN_REQUEST),
        "I want a return for ORD999",
        as_of=date(2026, 12, 17),
    )
    assert missing.action is Action.ASK
    assert unknown.action is Action.ASK


def test_policy_silence_and_conflicts_escalate(stores):
    orders, policies = stores
    silent = decide(
        classify(Intent.POLICY_INQUIRY),
        None,
        [],
        "What is the warranty period?",
        as_of=date(2026, 12, 17),
    )
    conflict_evidence = policies.retrieve(Intent.RETURN_REQUEST) + [
        {
            "policy_id": "return-window-conflict",
            "group": "return_window",
            "name": "Return window (test conflict)",
            "text": "Returns accepted within 15 days of delivery.",
            "source_id": "test-conflict-fixture",
            "retrieved_at": "2026-12-17",
        }
    ]
    conflict = decide(
        classify(Intent.RETURN_REQUEST),
        orders.get_order("ORD004"),
        conflict_evidence,
        "Can I return this?",
        as_of=date(2026, 12, 17),
    )
    assert silent.action is Action.ESCALATE
    assert conflict.action is Action.ESCALATE
    assert "conflict" in conflict.reason.lower()


def test_tracking_status_mismatch_escalates(stores):
    orders, policies = stores
    result = decide(
        classify(Intent.ORDER_TRACKING),
        orders.get_order("ORD001"),
        policies.retrieve(Intent.ORDER_TRACKING),
        "The app says delivered, but I never received it. ORD001",
        as_of=date(2026, 12, 17),
    )
    assert result.action is Action.ESCALATE
    assert any("status mismatch" in issue.lower() for issue in result.flags)


def test_delivered_but_customer_did_not_receive_escalates(stores):
    orders, policies = stores
    delivered_order = orders.get_order("ORD004").model_copy(update={
        "order_status": "Delivered",
        "tracking_status": "Delivered",
    })
    result = decide(
        classify(Intent.ORDER_TRACKING),
        delivered_order,
        policies.retrieve(Intent.ORDER_TRACKING),
        "Tracking says delivered, but my parcel never arrived.",
        as_of=date(2026, 12, 17),
    )
    assert result.action is Action.ESCALATE
    assert "status mismatch" in result.flags[0].lower()


def test_not_received_is_normal_while_order_is_still_in_transit(stores):
    orders, policies = stores
    result = decide(
        classify(Intent.ORDER_TRACKING),
        orders.get_order("ORD001"),
        policies.retrieve(Intent.ORDER_TRACKING),
        "My parcel has not arrived yet.",
        as_of=date(2026, 12, 17),
    )
    assert result.action is Action.ANSWER


def test_damage_report_outside_48_hours_escalates(stores):
    orders, policies = stores
    result = decide(
        classify(Intent.DAMAGED_PRODUCT),
        orders.get_order("ORD005"),
        policies.retrieve(Intent.DAMAGED_PRODUCT),
        "The vase arrived damaged. ORD005",
        as_of=date(2026, 12, 17),
    )
    assert result.action is Action.ESCALATE
    assert result.facts["delivery_age_days"] == 16


def test_personalised_item_return_escalates(stores):
    orders, policies = stores
    order = orders.get_order("ORD004").model_copy(update={"items": ["Personalized name plaque"]})
    result = decide(
        classify(Intent.RETURN_REQUEST),
        order,
        policies.retrieve(Intent.RETURN_REQUEST, "return personalized item"),
        "I want to return my personalized item ORD004",
        as_of=date(2026, 12, 17),
    )
    assert result.action is Action.ESCALATE


def test_rto_intent_conflicting_with_delivered_status_escalates(stores):
    orders, policies = stores
    result = decide(
        classify(Intent.RTO),
        orders.get_order("ORD004"),
        policies.retrieve(Intent.RTO),
        "My parcel is returning to seller ORD004",
        as_of=date(2026, 12, 17),
    )
    assert result.action is Action.ESCALATE
    assert any("status mismatch" in issue.lower() for issue in result.flags)


def test_conflicting_order_numbers_require_confirmation():
    from agent import resolve_order_id

    order_id, conflict = resolve_order_id("Please check ORD001 and ORD002", None)
    assert order_id == "ORD001"
    assert conflict is True
