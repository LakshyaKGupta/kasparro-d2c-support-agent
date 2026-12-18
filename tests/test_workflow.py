from datetime import date

import pytest

from agent import OfflineProvider
from models import Classification, Intent
from order_store import OrderStore, OrderStoreError
from policy_store import PolicyStore
from workflow import process_message


class BrokenOrderTool:
    as_of_date = "2026-12-17"

    def get_order(self, order_id):
        raise RuntimeError("simulated tool failure")


class DraftSpy(OfflineProvider):
    drafted = False

    def classify(self, message, provided_order_id):
        return Classification(intent=Intent.ORDER_TRACKING, order_id="ORD001", confidence=0.99)

    def draft(self, *args, **kwargs):
        self.drafted = True
        return super().draft(*args, **kwargs)


def test_order_lookup_tool_error_stops_before_draft_creation():
    provider = DraftSpy()

    with pytest.raises(OrderStoreError):
        process_message(
            "Where is my order ORD001?",
            order_store=BrokenOrderTool(),
            policy_store=PolicyStore.from_file("policy.json"),
            provider=provider,
            as_of=date(2026, 12, 17),
        )

    assert provider.drafted is False


def test_classifier_cannot_invent_an_order_id_and_missing_info_is_recorded():
    class HallucinatingProvider(OfflineProvider):
        def classify(self, message, provided_order_id):
            return Classification(
                intent=Intent.ORDER_TRACKING,
                order_id="ORD006",
                missing_information=[],
                confidence=0.99,
            )

    result = process_message(
        "Where is my order?",
        order_store=OrderStore.from_file("mock_orders.json"),
        policy_store=PolicyStore.from_file("policy.json"),
        provider=HallucinatingProvider(),
        as_of=date(2026, 12, 17),
    )

    assert result.classification.order_id is None
    assert result.order is None
    assert result.decision.action.value == "ASK"
    assert any("order number" in item.lower() for item in result.classification.missing_information)
    assert result.validation.passed


def test_unknown_order_is_recorded_as_missing_information():
    result = process_message(
        "Where is my order? ORD999",
        order_store=OrderStore.from_file("mock_orders.json"),
        policy_store=PolicyStore.from_file("policy.json"),
        provider=OfflineProvider(),
        as_of=date(2026, 12, 17),
    )

    assert result.order is None
    assert result.decision.action.value == "ASK"
    assert any("no matching mock order was found" in item.lower() for item in result.classification.missing_information)


def test_conflicting_order_numbers_do_not_lookup_or_expose_either_order():
    orders = OrderStore.from_file("mock_orders.json")
    orders.get_order = lambda order_id: (_ for _ in ()).throw(AssertionError("ambiguous order must not be looked up"))

    result = process_message(
        "Where is my order ORD001? I meant ORD002.",
        order_store=orders,
        policy_store=PolicyStore.from_file("policy.json"),
        provider=OfflineProvider(),
        as_of=date(2026, 12, 17),
    )

    assert result.order is None
    assert result.decision.action.value == "ASK"
    assert any("which order number" in item.lower() for item in result.classification.missing_information)


def test_live_judge_failure_message_uses_selected_provider_name():
    class GroqJudgeUnavailable(OfflineProvider):
        name = "groq"

        def evaluate(self, payload):
            raise RuntimeError("temporary provider error")

    result = process_message(
        "Where is my order ORD001?",
        order_store=OrderStore.from_file("mock_orders.json"),
        policy_store=PolicyStore.from_file("policy.json"),
        provider=GroqJudgeUnavailable(),
        as_of=date(2026, 12, 17),
        use_gemini_judge=True,
    )

    assert any("Groq evaluator unavailable" in issue for issue in result.validation.issues)
    assert not any("Gemini evaluator unavailable" in issue for issue in result.validation.issues)
