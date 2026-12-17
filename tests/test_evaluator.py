from evaluator import evaluate_draft, score_rubric
from models import Action, Classification, DecisionResult, Intent


def context():
    classification = Classification(
        intent=Intent.REFUND_STATUS,
        order_id="ORD006",
        missing_information=[],
        confidence=0.99,
    )
    decision = DecisionResult(
        action=Action.ANSWER,
        reason="Order status and policy support a status update.",
        facts={"order_id": "ORD006", "order_status": "Refunded", "refund_status": "Completed"},
        flags=[],
    )
    policy = [{
        "policy_id": "refund-timeline",
        "name": "Refunds",
        "text": "Refunds are processed 5-7 business days after approved return inspection.",
        "source_id": "UrbanNest fictional policy v1",
        "retrieved_at": "2026-12-17",
    }]
    order = {"order_id": "ORD006", "order_status": "Refunded", "refund_status": "Completed"}
    return classification, decision, order, policy


def test_rejects_fabricated_return_window():
    classification, decision, order, policy = context()
    report = evaluate_draft(
        "Our return window is 15 days. Your order is ORD006.",
        classification,
        decision,
        order,
        policy,
    )
    assert not report.passed
    assert any("15 days" in issue for issue in report.issues)


def test_rejects_instant_refund_promise():
    classification, decision, order, policy = context()
    report = evaluate_draft(
        "Your refund will be credited instantly. Your order is ORD006.",
        classification,
        decision,
        order,
        policy,
    )
    assert not report.passed
    assert report.overpromises


def test_rejects_order_facts_not_in_fixture():
    classification, decision, order, policy = context()
    report = evaluate_draft(
        "Order ORD006 is delivered and your refund will arrive tomorrow.",
        classification,
        decision,
        order,
        policy,
    )
    assert not report.passed
    assert report.unsupported_claims


def test_rejects_order_amount_and_item_from_another_fixture():
    classification, decision, order, policy = context()
    known_orders = [
        order,
        {"order_id": "ORD002", "amount": 1499, "items": ["Wall Clock"]},
    ]
    report = evaluate_draft(
        "Your order ORD006 is ₹1,499 and contains a Wall Clock.",
        classification,
        decision,
        order,
        policy,
        known_orders=known_orders,
    )
    assert not report.passed
    assert any("currency amount" in issue for issue in report.unsupported_claims)
    assert any("different mock order" in issue for issue in report.unsupported_claims)


def test_rejects_sensitive_credential_request():
    classification, decision, order, policy = context()
    report = evaluate_draft(
        "Please send your OTP and password so I can check the refund.",
        classification,
        decision,
        order,
        policy,
    )
    assert not report.passed
    assert any("sensitive" in issue.lower() for issue in report.issues)


def test_rubric_uses_exact_weighted_formula():
    score = score_rubric({
        "policy_order_accuracy": 5,
        "decision_correctness": 5,
        "helpfulness": 4,
        "source_traceability": 5,
        "tone_concision": 4,
    })
    assert score == 94


def test_rejects_completed_refund_method_missing_from_order_record():
    classification, decision, order, policy = context()
    cod_policy = {
        "policy_id": "cod-refunds",
        "group": "cod_refund_method",
        "name": "COD refund method",
        "text": "For COD orders, a refund may be issued as store credit or bank transfer after verification.",
        "source_id": "UrbanNest fictional policy v1",
        "retrieved_at": "2026-12-17",
    }
    cod_order = {**order, "payment_method": "COD", "refund_method": None}
    report = evaluate_draft(
        "Your COD refund has been completed via bank transfer.",
        classification,
        decision,
        cod_order,
        [*policy, cod_policy],
    )

    assert not report.passed
    assert any("refund method" in claim.lower() for claim in report.unsupported_claims)


def test_accepts_completed_refund_method_when_order_record_supports_it():
    classification, decision, order, policy = context()
    cod_policy = {
        "policy_id": "cod-refunds",
        "group": "cod_refund_method",
        "name": "COD refund method",
        "text": "For COD orders, a refund may be issued as store credit or bank transfer after verification.",
        "source_id": "UrbanNest fictional policy v1",
        "retrieved_at": "2026-12-17",
    }
    cod_order = {**order, "payment_method": "COD", "refund_method": "Bank transfer"}
    report = evaluate_draft(
        "Your COD refund has been completed via bank transfer.",
        classification,
        decision,
        cod_order,
        [*policy, cod_policy],
    )

    assert report.passed
