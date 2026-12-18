import json

from agent import GeminiProvider, GroqProvider, ProviderAPIError, classify_offline, provider_failure_message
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
    invalid_key.code = 401
    forbidden = RuntimeError()
    forbidden.code = 403

    assert "rate limit" in provider_failure_message(rate_limit).lower()
    assert "credentials" in provider_failure_message(invalid_key).lower()
    assert "denied the request" in provider_failure_message(forbidden).lower()


def test_groq_provider_parses_structured_classification_and_usage(monkeypatch):
    from io import BytesIO

    response_payload = {
        "choices": [{"message": {"content": json.dumps({
            "intent": "order_tracking", "order_id": "ORD001", "missing_information": [], "confidence": 0.98
        })}}],
        "usage": {"prompt_tokens": 31, "completion_tokens": 12},
    }

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(response_payload).encode()

    request_headers = {}

    def fake_urlopen(request, timeout, context):
        request_headers["user_agent"] = request.get_header("User-agent")
        request_headers["timeout"] = timeout
        return Response()

    monkeypatch.setattr("agent.urlopen", fake_urlopen)
    provider = GroqProvider(api_key="test-key")
    result = provider.classify("Where is my order ORD001?", None)

    assert result.intent is Intent.ORDER_TRACKING
    assert result.order_id == "ORD001"
    assert provider.usage["calls"] == 1
    assert provider.usage["prompt_tokens"] == 31
    assert provider.usage["output_tokens"] == 12
    assert request_headers["user_agent"] == "groq-python/0.30.0"
    assert request_headers["timeout"] == provider.timeout_seconds


def test_groq_provider_errors_keep_http_status_without_response_body(monkeypatch):
    from urllib.error import HTTPError
    from io import BytesIO

    def fail(*args, **kwargs):
        raise HTTPError("https://api.groq.com", 429, "rate limited", {}, BytesIO(b"secret response"))

    monkeypatch.setattr("agent.urlopen", fail)
    provider = GroqProvider(api_key="test-key")
    try:
        provider.classify("Where is my order ORD001?", None)
    except ProviderAPIError as error:
        assert error.provider == "Groq"
        assert error.code == 429
        assert "secret response" not in str(error)
        assert "Groq rate limit" in provider_failure_message(error)
    else:
        raise AssertionError("Expected Groq HTTP 429 to be surfaced")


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

    assert "sorry the delivery attempt was unsuccessful" in draft.draft.lower()
    assert "returning to the seller" in draft.draft.lower()
    assert "please reply here" in draft.draft.lower()
    assert "support specialist can review" not in draft.draft.lower()
    assert "refund" not in draft.draft.lower()


def test_live_customer_return_request_on_rto_uses_grounded_template_without_model():
    provider = GeminiProvider.__new__(GeminiProvider)
    provider._generate = lambda **kwargs: (_ for _ in ()).throw(AssertionError("RTO reply must stay deterministic"))
    order = OrderStore.from_file("mock_orders.json").get_order("ORD003")
    classification = Classification(intent=Intent.RETURN_REQUEST, order_id="ORD003", confidence=0.99)
    decision = DecisionResult(
        action=Action.ANSWER,
        reason="RTO means this was not delivered as a customer purchase.",
        facts={"order_id": "ORD003", "order_status": "RTO", "customer_return": False},
    )

    draft = provider.draft(
        "I want to return my parcel. ORD003", classification, decision, order,
        [{"policy_id": "returns", "name": "Return window", "text": "Customer returns within 7 days."}],
    )

    assert "isn't a customer return" in draft.draft.lower()
    assert "7 days" not in draft.draft.lower()


def test_groq_delivery_failure_uses_status_only_template_without_model_call():
    from datetime import date
    from decision_engine import decide
    from policy_store import PolicyStore

    provider = GroqProvider.__new__(GroqProvider)
    provider._generate = lambda **kwargs: (_ for _ in ()).throw(AssertionError("delivery status must use a safe template"))
    order = OrderStore.from_file("mock_orders.json").get_order("ORD002")
    classification = Classification(intent=Intent.DELIVERY_FAILURE, order_id="ORD002", confidence=0.99)
    message = "The delivery agent did not deliver my parcel. What happens next? ORD002"
    evidence = PolicyStore.from_file("policy.json").retrieve(classification.intent, message)
    decision = decide(classification, order, evidence, message, date(2026, 12, 17))

    draft = provider.draft(message, classification, decision, order, evidence)

    assert "NDR" in draft.draft
    assert "Delivery Attempt Failed" in draft.draft
    assert "will be scheduled" not in draft.draft.lower()
    assert "will be reattempted" not in draft.draft.lower()


def test_groq_return_and_exchange_drafts_do_not_invent_portal_or_inventory():
    from agent import OfflineProvider
    from workflow import process_message

    provider = GroqProvider.__new__(GroqProvider)
    scenarios = [
        ("I received my lamp yesterday and want to return it. ORD004", "portal", "original payment method"),
        ("Can I exchange the lamp? ORD004", "item is available", "replacement is in stock"),
    ]
    for message, forbidden_one, forbidden_two in scenarios:
        baseline = process_message(message, provider=OfflineProvider())
        draft = provider.draft(
            message,
            baseline.classification,
            baseline.decision,
            baseline.order,
            baseline.evidence,
        )
        assert forbidden_one not in draft.draft.lower()
        assert forbidden_two not in draft.draft.lower()
        assert "policy" in draft.draft.lower()


def test_groq_eligible_return_answer_does_not_request_unneeded_reason_or_claim_handoff():
    from agent import OfflineProvider
    from workflow import process_message

    provider = GroqProvider.__new__(GroqProvider)
    message = "I received my lamp yesterday and want to return it. ORD004"
    baseline = process_message(message, provider=OfflineProvider())
    draft = provider.draft(
        message,
        baseline.classification,
        baseline.decision,
        baseline.order,
        baseline.evidence,
    ).draft.lower()

    assert baseline.decision.action is Action.ANSWER
    assert "within that window" in draft
    assert "does not specify how to submit" in draft
    assert "share the reason" not in draft
    assert "will review" not in draft
    assert "will forward" not in draft


def test_live_policy_silence_uses_explicit_deterministic_fallback():
    provider = GeminiProvider.__new__(GeminiProvider)
    provider._generate = lambda **kwargs: (_ for _ in ()).throw(AssertionError("policy silence should be explicit"))
    classification = Classification(intent=Intent.POLICY_INQUIRY, confidence=0.99)
    decision = DecisionResult(
        action=Action.ESCALATE,
        reason="The available policy does not cover the question.",
        flags=["Policy silent; do not infer a rule."],
    )

    draft = provider.draft("What warranty applies?", classification, decision, None, [])

    assert "couldn't find a relevant policy passage" in draft.draft.lower()
    assert "please contact support" in draft.draft.lower()
    assert "will review" not in draft.draft.lower()


def test_live_conflicting_policy_uses_explicit_deterministic_fallback():
    provider = GeminiProvider.__new__(GeminiProvider)
    provider._generate = lambda **kwargs: (_ for _ in ()).throw(AssertionError("conflict must not be guessed"))
    classification = Classification(intent=Intent.RETURN_REQUEST, confidence=0.99)
    decision = DecisionResult(
        action=Action.ESCALATE,
        reason="Retrieved policy passages conflict.",
        flags=["Conflicting policy passages for return_window: 7 days | 15 days"],
    )
    evidence = [
        {"policy_id": "returns", "group": "return_window", "name": "Return window", "text": "7 days"},
        {"policy_id": "conflict", "group": "return_window", "name": "Conflicting return window", "text": "15 days"},
    ]

    draft = provider.draft("Can I return this?", classification, decision, None, evidence)

    assert "conflict" in draft.draft.lower()
    assert "return window" in draft.draft.lower()
    assert "7 days" not in draft.draft.lower()
    assert "15 days" not in draft.draft.lower()
