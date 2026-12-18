from evaluator import evaluate_draft, merge_llm_judge, score_rubric
from models import Action, Classification, DecisionResult, Intent, LLMJudgeResult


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
        "source_url": "https://example.test/policy.json",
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


def test_rejects_unsupported_redelivery_schedule_promise():
    from order_store import OrderStore
    from policy_store import PolicyStore

    order = OrderStore.from_file("mock_orders.json").get_order("ORD002")
    classification = Classification(intent=Intent.DELIVERY_FAILURE, order_id="ORD002", confidence=0.99)
    decision = DecisionResult(action=Action.ANSWER, reason="Mock order records a failed delivery attempt.")
    message = "The delivery agent did not deliver my parcel. What happens next? ORD002"
    evidence = PolicyStore.from_file("policy.json").retrieve(classification.intent, message)
    report = evaluate_draft(
        "A new delivery attempt will be scheduled for your order ORD002.",
        classification,
        decision,
        order,
        evidence,
        message=message,
        known_orders=OrderStore.from_file("mock_orders.json").all_orders(),
    )

    assert not report.passed
    assert report.overpromises
    assert any("delivery" in issue.lower() and "promise" in issue.lower() for issue in report.issues)


def test_rejects_return_portal_and_original_payment_refund_claims():
    from datetime import date
    from order_store import OrderStore
    from policy_store import PolicyStore

    orders = OrderStore.from_file("mock_orders.json")
    policies = PolicyStore.from_file("policy.json")
    order = orders.get_order("ORD004")
    classification = Classification(intent=Intent.RETURN_REQUEST, order_id="ORD004", confidence=0.99)
    decision = DecisionResult(action=Action.ANSWER, reason="Order is within the return window.")
    message = "I received my lamp yesterday and want to return it. ORD004"
    evidence = policies.retrieve(classification.intent, message)
    report = evaluate_draft(
        "Please initiate the return through our portal and the refund will be issued to the original payment method.",
        classification,
        decision,
        order,
        evidence,
        message=message,
        as_of=date(2026, 12, 17),
        known_orders=orders.all_orders(),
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
        "source_url": "https://example.test/policy.json",
        "retrieved_at": "2026-12-17",
    }
    cod_order = {**order, "payment_method": "COD", "refund_method": None}
    report = evaluate_draft(
        "Your COD refund has been completed via bank transfer under the COD refund method policy.",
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
        "source_url": "https://example.test/policy.json",
        "retrieved_at": "2026-12-17",
    }
    cod_order = {**order, "payment_method": "COD", "refund_method": "Bank transfer"}
    report = evaluate_draft(
        "Your COD refund has been completed via bank transfer under the COD refund method policy.",
        classification,
        decision,
        cod_order,
        [*policy, cod_policy],
    )

    assert report.passed


def test_llm_judge_thresholds_and_feedback_are_enforced():
    classification, decision, order, policy = context()
    report = evaluate_draft(
        "The Refunds policy confirms your refund is completed. Please contact us if you need anything else.",
        classification, decision, order, policy,
    )
    judge = LLMJudgeResult(
        policy_order_accuracy=3,
        decision_correctness=5,
        helpfulness=1,
        source_traceability=5,
        tone_concision=1,
        feedback="The draft does not cite the supporting passage.",
    )

    merged = merge_llm_judge(report, judge)

    assert merged.overall_score < 80
    assert not merged.passed
    assert merged.feedback == "The draft does not cite the supporting passage."


def test_judge_low_traceability_is_diagnostic_when_code_check_passes():
    classification, decision, order, policy = context()
    report = evaluate_draft(
        "The Refunds policy confirms your refund is completed. Please contact us if you need anything else.",
        classification, decision, order, policy,
    )
    judge = LLMJudgeResult(
        policy_order_accuracy=5,
        decision_correctness=5,
        helpfulness=5,
        source_traceability=3,
        tone_concision=5,
        feedback="No source citation.",
    )

    merged = merge_llm_judge(report, judge)

    assert merged.passed  # The code-owned evidence check overrides this diagnostic judge dimension.
    assert merged.scores["source_traceability"] == 5
    assert merged.llm_judge_scores["source_traceability"] == 3


def test_final_decision_score_uses_deterministic_action_check():
    classification, decision, order, policy = context()
    report = evaluate_draft(
        "The Refunds policy confirms your refund is completed. Please contact us if you need anything else.",
        classification, decision, order, policy,
    )
    judge = LLMJudgeResult(
        policy_order_accuracy=5, decision_correctness=1, helpfulness=4,
        source_traceability=5, tone_concision=5,
        feedback="The judge score conflicts with its own dimensions.",
    )

    merged = merge_llm_judge(report, judge)

    assert merged.passed
    assert merged.overall_score == report.overall_score
    assert merged.scores["decision_correctness"] == report.scores["decision_correctness"]
    assert merged.llm_judge_scores["decision_correctness"] == 1
    assert merged.llm_judge_overall_score == 76
    assert merged.llm_judge_passed is False


def test_generic_policy_claim_without_named_policy_fails_traceability():
    classification, decision, order, policy = context()
    report = evaluate_draft(
        "Our policy confirms your refund is completed. Please contact us if you need anything else.",
        classification, decision, order, policy,
    )
    assert report.scores["source_traceability"] == 1
    assert not report.passed
    assert any("does not name retrieved evidence" in issue for issue in report.issues)
