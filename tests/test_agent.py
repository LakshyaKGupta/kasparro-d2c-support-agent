from agent import GeminiProvider, classify_offline, provider_failure_message
from models import Action, Classification, DecisionResult, Intent
from order_store import OrderStore


def test_offline_classifier_recognizes_plain_language_delivery_failure():
    result = classify_offline("My parcel never arrived. ORD001")
    assert result.intent is Intent.DELIVERY_FAILURE
    assert result.order_id == "ORD001"


def test_provider_failure_messages_explain_transient_outage_and_recovery():
    error = RuntimeError("provider response body must not be shown")
    error.code = 503

    message = provider_failure_message(error)
    assert "temporarily unavailable (HTTP 503)" in message
    assert "Retry Live" in message
    assert "provider response body" not in message


def test_provider_failure_messages_distinguish_rate_limit_and_invalid_key():
    rate_limit = RuntimeError()
    rate_limit.code = 429
    invalid_key = RuntimeError()
    invalid_key.code = 403

    assert "rate limit" in provider_failure_message(rate_limit).lower()
    assert "credentials" in provider_failure_message(invalid_key).lower()


def test_live_provider_paces_model_calls():
    provider = GeminiProvider.__new__(GeminiProvider)
    now = [10.0]
    waits = []
    provider._min_request_interval_seconds = 4.0
    provider._last_request_at = 8.0
    provider._clock = lambda: now[0]
    def sleep(seconds):
        waits.append(seconds)
        now[0] += seconds
    provider._sleep = sleep

    provider._pace_request()

    assert waits == [2.0]
    assert provider._last_request_at == 12.0


def test_live_rto_draft_uses_grounded_template_without_calling_model():
    provider = GeminiProvider.__new__(GeminiProvider)
    provider._generate = lambda **kwargs: (_ for _ in ()).throw(AssertionError("LLM draft should be bypassed"))
    orders = OrderStore.from_file("mock_orders.json")
    order = orders.get_order("ORD003")
    classification = Classification(intent=Intent.RTO, order_id="ORD003", confidence=0.99)
    decision = DecisionResult(
        action=Action.ANSWER,
        reason="Order is recorded as RTO.",
        facts={"order_id": "ORD003", "order_status": "RTO"},
    )

    draft = provider.draft("My order is returning to seller. ORD003", classification, decision, order, [])

    assert "recorded as returning to the seller" in draft.draft
    assert "refund" not in draft.draft.lower()
