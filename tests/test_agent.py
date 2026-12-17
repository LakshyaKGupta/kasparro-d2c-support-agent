from agent import classify_offline, provider_failure_message
from models import Intent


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
