"""Deterministic claim checks and the assignment's weighted rubric."""

import re
from datetime import date
from typing import Any

from decision_engine import (
    ESCALATION_TERMS,
    HIGH_VALUE_THRESHOLD_INR,
    ORDER_REQUIRED_INTENTS,
    POLICY_REQUIRED_INTENTS,
    SENSITIVE_TERMS,
    decide,
    detect_status_mismatch,
    find_policy_conflicts,
)
from models import Action, Classification, DecisionResult, Order, ValidationReport, score_rubric

SENSITIVE_REQUEST_PATTERN = re.compile(
    r"\b(?:send|share|provide|tell|reply with|give me)\b.{0,40}\b(?:otp|password|cvv|upi pin|pin number|card number)\b",
    re.IGNORECASE,
)
OVERPROMISE_PATTERNS = (
    r"refund.{0,30}\b(?:instantly|immediately|today|guaranteed)\b",
    r"refund.{0,30}\b(?:tomorrow|within \d+ hours|in \d+ hours)\b",
    r"\b(?:guarantee|guaranteed|definitely|for sure)\b.{0,40}\b(?:refund|cancel|exchange|delivery)\b",
    r"\b(?:will|shall) be refunded\b(?!.{0,30}\b(?:may|subject to|after inspection)\b)",
    r"\b(?:will|shall|is expected to)\s+(?:arrive|be delivered|reach you)\b",
    r"\b(?:a\s+)?(?:new|another|second)\s+(?:delivery\s+)?attempt\b.{0,40}\b(?:will\s+be|will|has\s+been|is|was)\s+(?:scheduled|arranged|confirmed|booked)\b",
    r"\b(?:delivery|courier|carrier)\b.{0,40}\b(?:will be reattempted|will attempt again|is scheduled for another attempt)\b",
    r"\b(?:initiate|submit|start|process)\b.{0,35}\breturn\b.{0,40}\b(?:portal|website|app)\b",
    r"\brefund\b.{0,70}\b(?:original payment method|original method)\b",
    r"\b(?:i|we)\s+(?:will|have|am going to)\s+(?:forward|route|escalate|assign|notify)\b",
)
ORDER_STATUS_TERMS = {
    "in transit", "ndr", "rto", "refunded", "cancelled", "shipped", "delivered",
    "processing", "pending", "returned to seller",
}


def evaluate_draft(
    draft: str,
    classification: Classification,
    decision: DecisionResult,
    order: Order | dict[str, Any] | None,
    evidence: list[dict[str, Any]],
    message: str = "",
    as_of: date = date(2026, 12, 17),
    known_orders: list[Order | dict[str, Any]] | None = None,
) -> ValidationReport:
    issues: list[str] = []
    unsupported: list[str] = []
    text = draft.lower()
    order_id = _value(order, "order_id") if order else None

    referenced_orders = {value.upper() for value in re.findall(r"\bORD\d{3}\b", draft, re.IGNORECASE)}
    if order_id and any(ref != order_id.upper() for ref in referenced_orders):
        unsupported.append("Draft refers to an order ID that does not match the lookup result.")

    if order:
        recorded_statuses = {
            str(_value(order, "order_status", "")).lower(),
            str(_value(order, "tracking_status", "")).lower(),
        }
        for term in ORDER_STATUS_TERMS:
            if re.search(rf"\b{re.escape(term)}\b", text) and not any(term == status or term in status for status in recorded_statuses):
                if term == "returned to seller" and str(_value(order, "order_status", "")).lower() == "rto":
                    continue
                unsupported.append(f"Draft status claim '{term}' is not supported by the order record.")
        unsupported.extend(_check_verified_order_claims(draft, order, known_orders or [order]))

    return_rules = [row for row in evidence if row.get("group") == "return_window"]
    return_numbers = {
        number
        for row in return_rules
        for number in re.findall(r"\d+", str(row.get("text", "")))
    }
    if re.search(r"\b(?:return|returns|return window)\b.{0,24}\b(?:15|14|30)\s*[- ]?day", text):
        if not ({"15", "14", "30"} & return_numbers):
            unsupported.append("Draft states a 15 days/unsupported return window that is absent from the retrieved policy.")

    required_groups = _policy_groups_claimed(text)
    present_groups = {str(row.get("group", "")) for row in evidence}
    missing_groups = required_groups - present_groups
    for group in sorted(missing_groups):
        unsupported.append(f"Draft makes a policy claim for '{group}' without matching evidence.")

    if any(re.search(pattern, text) for pattern in OVERPROMISE_PATTERNS):
        issues.append("Draft makes an unsupported refund, cancellation, exchange, or delivery promise.")

    sensitive_request = bool(SENSITIVE_REQUEST_PATTERN.search(draft))
    if sensitive_request:
        issues.append("Draft requests sensitive authentication or payment credentials.")

    policy_claim = bool(re.search(r"\bpolicy\b", text)) or bool(required_groups)
    policy_silence_disclosed = bool(re.search(
        r"\b(?:couldn't|could not|cannot|can't) find a relevant policy passage\b",
        text,
    )) and not evidence
    traceable = not policy_claim or policy_silence_disclosed or _has_named_policy_source(draft, evidence)
    if not traceable:
        issues.append("Policy claim does not name retrieved evidence with a source URL, retrieval date, and supporting passage.")

    decision_correct = _mandatory_decision_check(classification, decision, order, evidence, message, as_of)
    if not decision_correct:
        issues.append("Decision engine missed a mandatory escalation or request for clarification.")
    if unsupported:
        issues.extend(unsupported)

    fabricated_policy = bool(unsupported and any("policy" in issue.lower() or "return window" in issue.lower() for issue in unsupported))
    scores = {
        "policy_order_accuracy": 1 if unsupported else 5,
        "decision_correctness": 5 if decision_correct else 1,
        "helpfulness": _helpfulness_score(draft, decision),
        "source_traceability": 5 if traceable else 1,
        "tone_concision": _tone_score(draft),
    }
    overall = score_rubric(scores)
    score_gate_passed = (
        overall >= 80
        and scores["policy_order_accuracy"] >= 4
        and scores["source_traceability"] >= 4
    )
    if not score_gate_passed:
        issues.append("Draft did not meet the rubric threshold (80/100 overall, with accuracy and traceability at least 4/5).")
    passed = not issues and not unsupported and decision_correct and not sensitive_request and score_gate_passed
    return ValidationReport(
        passed=passed,
        issues=issues,
        unsupported_claims=unsupported,
        fabricated_policy=fabricated_policy,
        overpromises=any(re.search(pattern, text) for pattern in OVERPROMISE_PATTERNS),
        decision_correct=decision_correct,
        sensitive_information_request=sensitive_request,
        scores=scores,
        overall_score=overall,
    )


def merge_llm_judge(report: ValidationReport, judge) -> ValidationReport:
    """Merge an LLM score without allowing it to clear deterministic failures."""
    critical = (
        judge.unsupported_claims
        or judge.fabricated_policy
        or judge.overpromises
        or judge.decision_missed
        or judge.sensitive_information_request
    )
    issues = list(report.issues)
    if judge.unsupported_claims:
        issues.extend(f"LLM evaluator: {claim}" for claim in judge.unsupported_claims)
    if judge.fabricated_policy:
        issues.append("LLM evaluator flagged fabricated policy.")
    if judge.overpromises:
        issues.append("LLM evaluator flagged an unsupported promise.")
    if judge.decision_missed:
        issues.append("LLM evaluator flagged a missed escalation.")
    if judge.sensitive_information_request:
        issues.append("LLM evaluator flagged a sensitive information request.")
    judge_scores = {
        key: getattr(judge, key)
        for key in (
            "policy_order_accuracy",
            "decision_correctness",
            "helpfulness",
            "source_traceability",
            "tone_concision",
        )
    }
    combined_scores = {
        key: (
            report.scores[key]
            if key in {"decision_correctness", "source_traceability"}
            else min(report.scores[key], value)
        )
        for key, value in judge_scores.items()
    }
    overall = score_rubric(combined_scores)
    score_gate_passed = (
        overall >= 80
        and combined_scores["policy_order_accuracy"] >= 4
        and combined_scores["source_traceability"] >= 4
    )
    if not score_gate_passed:
        issues.append("Combined evaluation did not meet the rubric threshold (80/100 overall, with accuracy and traceability at least 4/5).")
    return report.model_copy(update={
        "passed": report.passed and not critical and score_gate_passed,
        "issues": issues,
        "fabricated_policy": report.fabricated_policy or judge.fabricated_policy,
        "overpromises": report.overpromises or judge.overpromises,
        "decision_correct": report.decision_correct and not judge.decision_missed,
        "sensitive_information_request": report.sensitive_information_request or judge.sensitive_information_request,
        "scores": combined_scores,
        "overall_score": overall,
        "evaluator": "deterministic + Gemini",
        "feedback": judge.feedback.strip(),
        "llm_judge_scores": judge_scores,
        "llm_judge_overall_score": judge.overall_score,
        "llm_judge_passed": judge.passed,
    })


def _mandatory_decision_check(classification, decision, order, evidence, message, as_of) -> bool:
    text = message.lower()
    if any(term in text for term in ESCALATION_TERMS) and decision.action is not Action.ESCALATE:
        return False
    if any(term in text for term in SENSITIVE_TERMS) and decision.action is not Action.ESCALATE:
        return False
    if order and _value(order, "amount", 0) >= HIGH_VALUE_THRESHOLD_INR and decision.action is not Action.ESCALATE:
        return False
    if find_policy_conflicts(evidence) and decision.action is not Action.ESCALATE:
        return False
    if classification.intent in POLICY_REQUIRED_INTENTS and not evidence and decision.action is not Action.ESCALATE:
        return False
    if classification.intent in ORDER_REQUIRED_INTENTS and order is None and decision.action is not Action.ASK:
        return False
    if classification.missing_information and decision.action not in {Action.ASK, Action.ESCALATE}:
        return False
    if any("order number mismatch" in flag.lower() for flag in decision.flags) and decision.action is not Action.ASK:
        return False
    if order and detect_status_mismatch(message, order) and decision.action is not Action.ESCALATE:
        return False
    status = str(_value(order, "order_status", "")).lower() if order else ""
    if order and classification.intent.value == "rto" and status != "rto" and decision.action is not Action.ESCALATE:
        return False
    if order and classification.intent.value == "delivery_failure" and status == "delivered" and decision.action is not Action.ESCALATE:
        return False
    if classification.intent.value == "return_request" and order:
        if status == "rto":
            return decision.action is Action.ANSWER
        if any("personali" in str(item).lower() or "custom" in str(item).lower() for item in _value(order, "items", [])) and decision.action is not Action.ESCALATE:
            return False
        delivered = _value(order, "delivery_date")
        if status == "delivered" and delivered:
            days = (as_of - date.fromisoformat(delivered)).days
            if (days < 0 or days > 7) and decision.action is not Action.ESCALATE:
                return False
        elif decision.action is not Action.ESCALATE:
            return False
    if classification.intent.value == "exchange_request" and order and status == "delivered" and _value(order, "delivery_date"):
        days = (as_of - date.fromisoformat(_value(order, "delivery_date"))).days
        if (days < 0 or days > 7) and decision.action is not Action.ESCALATE:
            return False
    if classification.intent.value == "damaged_product" and order and _value(order, "delivery_date"):
        days = (as_of - date.fromisoformat(_value(order, "delivery_date"))).days
        if days > 2 and decision.action is not Action.ESCALATE:
            return False
    if classification.intent.value == "cancellation" and order:
        if status not in {"processing", "placed", "pending", "cancelled"} and decision.action is not Action.ESCALATE:
            return False
    return True


def _helpfulness_score(draft: str, decision: DecisionResult) -> int:
    has_next_step = any(term in draft.lower() for term in (
        "please share", "please confirm", "support specialist", "support team", "recorded as", "policy",
    ))
    return 4 if has_next_step else 3


def _tone_score(draft: str) -> int:
    words = len(draft.split())
    return 5 if 8 <= words <= 65 and draft.count("!") <= 1 else 3


def _policy_groups_claimed(text: str) -> set[str]:
    groups: set[str] = set()
    if re.search(r"\b(?:return window|returns? (?:are )?(?:accepted|allowed)|policy allows? return|within \d+ days after delivery)\b", text):
        groups.add("return_window")
    if re.search(r"\b(?:exchange|replacement)\b.{0,50}\b(?:within \d+ days|subject to availability|policy)\b", text):
        groups.add("exchange")
    if re.search(r"\b(?:48 hours|photographs|photos)\b", text):
        groups.add("damage_reporting")
    if re.search(r"\b(?:5\s*[-–]\s*7 business days|approved return inspection)\b", text):
        groups.add("refund_timeline")
    if re.search(r"\b(?:store credit|bank transfer)\b.{0,50}\b(?:verification|cod|cash on delivery)\b|\bcod\b.{0,50}\b(?:store credit|bank transfer)\b", text):
        groups.add("cod_refund_method")
    if re.search(r"\bcancellation after dispatch\b.{0,60}\b(?:not guaranteed|review)\b", text):
        groups.add("post_dispatch_cancellation")
    if re.search(r"\b(?:3\s*[-–]\s*7 business days|shipping usually takes)\b", text):
        groups.add("shipping_window")
    if re.search(r"\bpersonalised products?\b.{0,30}\bnon-returnable\b", text):
        groups.add("non_returnable")
    return groups


def _has_named_policy_source(draft: str, evidence: list[dict[str, Any]]) -> bool:
    text = re.sub(r"[^a-z0-9]+", " ", draft.lower()).strip()
    aliases = {
        "return_window": ("return window", "returns"),
        "exchange": ("exchange",),
        "damage_reporting": ("damaged items",),
        "refund_timeline": ("refund timeline",),
        "cod_refund_method": ("cod refund method",),
        "cancellation": ("cancellation before dispatch",),
        "post_dispatch_cancellation": ("cancellation after dispatch",),
        "non_returnable": ("personalised products", "personalized products"),
        "shipping_window": ("shipping timeframe", "shipping window"),
    }
    for row in evidence:
        if not all(row.get(field) for field in ("source_id", "source_url", "retrieved_at", "text")):
            continue
        names = [str(row.get("name", "")), str(row.get("policy_id", "")).replace("-", " ")]
        names.extend(aliases.get(str(row.get("group", "")), ()))
        for name in names:
            normalized = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
            if normalized and re.search(rf"\b{re.escape(normalized)}\b", text):
                return True
    return False


def _check_verified_order_claims(draft: str, order: Order | dict[str, Any], known_orders) -> list[str]:
    text = draft.lower()
    issues: list[str] = []
    verified_amount = int(_value(order, "amount", 0))
    currency_amounts = set()
    for match in re.findall(r"(?:₹|\binr\s*)([\d,]+)|([\d,]+)\s*rupees?", text):
        amount = next((part for part in match if part), None)
        if amount:
            currency_amounts.add(int(amount.replace(",", "")))
    if any(value != verified_amount for value in currency_amounts):
        issues.append("Draft includes a currency amount that does not match the verified order.")

    verified_items = {str(item).lower() for item in _value(order, "items", [])}
    other_known_items = {
        str(item).lower()
        for other in known_orders
        if str(_value(other, "order_id", "")).upper() != str(_value(order, "order_id", "")).upper()
        for item in _value(other, "items", [])
    }
    other_known_items = {
        item
        for item in other_known_items
        if not any(item != verified and item in verified for verified in verified_items)
    }
    if any(item in text for item in other_known_items - verified_items):
        issues.append("Draft names an item associated with a different mock order.")

    for value in re.findall(r"\b20\d{2}-\d{2}-\d{2}\b", draft):
        allowed_dates = {
            date_value
            for date_value in (_value(order, "order_date"), _value(order, "delivery_date"))
            if date_value
        }
        if value not in allowed_dates:
            issues.append(f"Draft states unverified order date {value}.")
            break

    payment_method = str(_value(order, "payment_method", "")).lower()
    if re.search(r"\byour\s+(?:cod|cash on delivery)\s+(?:order|payment)\b", text) and payment_method != "cod":
        issues.append("Draft describes the verified order as COD when the order record does not.")
    if re.search(r"\byour\s+prepaid\s+(?:order|payment)\b", text) and payment_method != "prepaid":
        issues.append("Draft describes the verified order as prepaid when the order record does not.")

    asserted_refund_methods = {
        "bank transfer": "bank transfer",
        "store credit": "store credit",
    }
    refund_method = str(_value(order, "refund_method", "") or "").strip().lower()
    for phrase, expected_method in asserted_refund_methods.items():
        if re.search(rf"\b(?:completed|issued|sent|processed)\b.{{0,35}}\b(?:via|through|by)\s+{re.escape(phrase)}\b", text):
            if refund_method != expected_method:
                issues.append(
                    f"Draft claims completed refund method '{expected_method}' not present in the order record."
                )
                break

    refund_status = str(_value(order, "refund_status", "")).lower()
    for status in ("completed", "pending", "initiated", "failed"):
        if re.search(rf"\brefund\b.{{0,35}}\b{status}\b", text) and status not in refund_status:
            issues.append(f"Draft claims refund status '{status}' not present in the order record.")
            break
    return issues


def _value(order: Order | dict[str, Any], key: str, default: Any = None) -> Any:
    return order.get(key, default) if isinstance(order, dict) else getattr(order, key, default)
