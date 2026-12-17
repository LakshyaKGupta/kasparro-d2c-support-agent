"""Deterministic policy and order rules. The LLM cannot override these rules."""

import re
from datetime import date
from typing import Any

from models import Action, Classification, DecisionResult, Intent, Order

HIGH_VALUE_THRESHOLD_INR = 10_000
ORDER_REQUIRED_INTENTS = {
    Intent.ORDER_TRACKING,
    Intent.DELIVERY_FAILURE,
    Intent.RTO,
    Intent.RETURN_REQUEST,
    Intent.EXCHANGE_REQUEST,
    Intent.REFUND_STATUS,
    Intent.DAMAGED_PRODUCT,
    Intent.CANCELLATION,
}
POLICY_REQUIRED_INTENTS = {
    Intent.RETURN_REQUEST,
    Intent.EXCHANGE_REQUEST,
    Intent.REFUND_STATUS,
    Intent.DAMAGED_PRODUCT,
    Intent.CANCELLATION,
    Intent.POLICY_INQUIRY,
    Intent.ORDER_TRACKING,
    Intent.DELIVERY_FAILURE,
}
ESCALATION_TERMS = (
    "legal complaint", "file a complaint", "consumer court", "lawyer", "police",
    "injury", "injured", "burn", "electric shock", "unsafe", "dangerous",
    "distressed", "distress", "scared", "frightened", "panicking", "overwhelmed",
    "anxious", "abusive", "idiot", "useless", "stupid", "third time",
    "again and again", "multiple times", "repeated complaint", "already complained",
)
SENSITIVE_TERMS = ("otp", "password", "cvv", "upi pin", "pin number", "card number")


def detect_status_mismatch(message: str, order: Order | dict[str, Any] | None) -> bool:
    if order is None:
        return False
    status = _value(order, "order_status", "").lower()
    text = message.lower()
    disputes_receipt = any(
        term in text
        for term in (
            "never received", "not received", "didn't receive", "did not receive",
            "haven't received", "have not received", "hasn't received", "has not received",
            "never arrived", "hasn't arrived", "has not arrived",
        )
    )
    asserts_delivery = bool(re.search(r"\b(delivered|received)\b", text))
    if disputes_receipt:
        return status == "delivered" or asserts_delivery and status != "delivered"
    return asserts_delivery and status != "delivered"


def decide(
    classification: Classification,
    order: Order | dict[str, Any] | None,
    evidence: list[dict[str, Any]],
    message: str,
    as_of: date,
    order_id_conflict: bool = False,
) -> DecisionResult:
    text = message.lower()
    flags: list[str] = []
    facts: dict[str, Any] = {}

    if order:
        facts = {
            "order_id": _value(order, "order_id"),
            "order_status": _value(order, "order_status"),
            "tracking_status": _value(order, "tracking_status"),
            "payment_method": _value(order, "payment_method"),
            "amount": _value(order, "amount"),
            "items": _value(order, "items", []),
            "delivery_date": _value(order, "delivery_date"),
            "refund_status": _value(order, "refund_status"),
            "mock_data": _value(order, "mock_data", True),
        }

    if order_id_conflict:
        return DecisionResult(
            action=Action.ASK,
            reason="The message and order field contain different order numbers.",
            facts=facts,
            flags=["Order number mismatch; ask the customer to confirm the correct order."],
        )

    if any(term in text for term in ESCALATION_TERMS) or classification.intent is Intent.COMPLAINT_ESCALATION:
        return DecisionResult(
            action=Action.ESCALATE,
            reason="The message contains a safety, legal, repeated-complaint, or distress signal.",
            facts=facts,
            flags=["Mandatory human escalation."],
        )

    if any(term in text for term in SENSITIVE_TERMS):
        return DecisionResult(
            action=Action.ESCALATE,
            reason="The message refers to sensitive authentication or payment credentials.",
            facts=facts,
            flags=["Do not request or repeat sensitive credentials."],
        )

    conflicts = find_policy_conflicts(evidence)
    if conflicts:
        return DecisionResult(
            action=Action.ESCALATE,
            reason="Retrieved policy passages conflict and need human interpretation.",
            facts=facts,
            flags=conflicts,
        )

    if classification.intent in POLICY_REQUIRED_INTENTS and not evidence:
        return DecisionResult(
            action=Action.ESCALATE,
            reason="The available policy does not cover this question.",
            facts=facts,
            flags=["Policy silent; do not infer a rule."],
        )

    if classification.missing_information or (
        classification.intent in ORDER_REQUIRED_INTENTS
        and classification.order_id is None
        and order is None
    ):
        return DecisionResult(
            action=Action.ASK,
            reason="Order verification needs an order number or clarification.",
            facts=facts,
            flags=list(classification.missing_information),
        )

    if classification.intent in ORDER_REQUIRED_INTENTS and order is None:
        return DecisionResult(
            action=Action.ASK,
            reason="The supplied order number was not found in the mock order database.",
            facts=facts,
            flags=["Order not found; request the correct order number."],
        )

    if order and detect_status_mismatch(message, order):
        return DecisionResult(
            action=Action.ESCALATE,
            reason="The customer's description conflicts with the recorded order status.",
            facts=facts,
            flags=["Status mismatch between message and mock tracking record."],
        )

    recorded_status = _value(order, "order_status", "").lower() if order else ""
    if order and (
        (classification.intent is Intent.RTO and recorded_status != "rto")
        or (classification.intent is Intent.DELIVERY_FAILURE and recorded_status == "delivered")
    ):
        return DecisionResult(
            action=Action.ESCALATE,
            reason="The requested delivery-failure/RTO intent conflicts with the order status.",
            facts=facts,
            flags=["Status mismatch between customer description and mock tracking record."],
        )

    if order and _value(order, "amount", 0) >= HIGH_VALUE_THRESHOLD_INR:
        return DecisionResult(
            action=Action.ESCALATE,
            reason=f"Order value meets the high-value review threshold of ₹{HIGH_VALUE_THRESHOLD_INR:,}.",
            facts=facts,
            flags=["High-value order requires human review."],
        )

    status = _value(order, "order_status", "").lower() if order else ""
    if classification.intent is Intent.RETURN_REQUEST:
        if status == "rto":
            facts["customer_return"] = False
            return DecisionResult(
                action=Action.ANSWER,
                reason="RTO means the parcel is returning to the seller; it is not a customer return.",
                facts=facts,
            )
        if status != "delivered" or not _value(order, "delivery_date"):
            return DecisionResult(
                action=Action.ESCALATE,
                reason="A customer return can only be assessed after delivery is recorded.",
                facts=facts,
                flags=["Order is not recorded as delivered."],
            )
        delivered = date.fromisoformat(_value(order, "delivery_date"))
        elapsed = (as_of - delivered).days
        facts["customer_return"] = True
        facts["return_days_elapsed"] = elapsed
        if _is_personalised(order):
            return DecisionResult(
                action=Action.ESCALATE,
                reason="The item is personalised and policy marks personalised products non-returnable.",
                facts=facts,
                flags=["Ineligible request; route to a human."],
            )
        if elapsed < 0:
            return DecisionResult(
                action=Action.ESCALATE,
                reason="The recorded delivery date is after the evaluation date.",
                facts=facts,
                flags=["Invalid fixture date."],
            )
        if elapsed <= 7:
            return DecisionResult(
                action=Action.ANSWER,
                reason="Delivery is within the fictional 7-day return request window.",
                facts=facts,
            )
        return DecisionResult(
            action=Action.ESCALATE,
            reason="The recorded delivery date is outside the fictional return window.",
            facts=facts,
            flags=["Ineligible request; route to a human."],
        )

    if classification.intent is Intent.EXCHANGE_REQUEST:
        if status == "rto":
            return DecisionResult(action=Action.ANSWER, reason="The parcel is RTO, not a delivered item for exchange.", facts=facts)
        if status != "delivered" or not _value(order, "delivery_date"):
            return DecisionResult(
                action=Action.ESCALATE,
                reason="Exchange eligibility cannot be assessed until delivery is recorded.",
                facts=facts,
                flags=["Order is not recorded as delivered."],
            )
        elapsed = (as_of - date.fromisoformat(_value(order, "delivery_date"))).days
        facts["return_days_elapsed"] = elapsed
        if elapsed > 7:
            return DecisionResult(
                action=Action.ESCALATE,
                reason="The recorded delivery date is outside the fictional 7-day exchange window.",
                facts=facts,
                flags=["Ineligible request; route to a human."],
            )
        return DecisionResult(action=Action.ANSWER, reason="Exchange is within 7 days, subject to availability.", facts=facts)

    if classification.intent is Intent.DAMAGED_PRODUCT:
        facts["evidence_needed"] = "photographs"
        delivered = _value(order, "delivery_date") if order else None
        if delivered:
            elapsed_days = (as_of - date.fromisoformat(delivered)).days
            facts["delivery_age_days"] = elapsed_days
            if elapsed_days > 2:
                return DecisionResult(
                    action=Action.ESCALATE,
                    reason="The recorded delivery date is more than 48 hours before the evaluation date.",
                    facts=facts,
                    flags=["Damage report may be outside the 48-hour reporting window; human review required."],
                )
        return DecisionResult(action=Action.ASK, reason="Request photographs and verify the report is within 48 hours.", facts=facts)

    if classification.intent is Intent.CANCELLATION:
        if status == "cancelled":
                return DecisionResult(action=Action.ANSWER, reason="The order is already recorded as cancelled.", facts=facts)
        if status in {"processing", "placed", "pending"}:
                return DecisionResult(action=Action.ANSWER, reason="The order is not recorded as dispatched; cancellation may be requested.", facts=facts)
        return DecisionResult(
            action=Action.ESCALATE,
            reason="Cancellation after dispatch is not guaranteed and requires human support review.",
            facts=facts,
            flags=["Do not promise cancellation."],
        )

    if classification.intent in {Intent.ORDER_TRACKING, Intent.DELIVERY_FAILURE, Intent.RTO}:
        if status == "rto" or classification.intent is Intent.RTO:
            facts["customer_return"] = False
        return DecisionResult(action=Action.ANSWER, reason="The mock order record supports a factual status update.", facts=facts)

    if classification.intent is Intent.REFUND_STATUS:
        if _value(order, "refund_status", "").lower() in {"completed", "refunded"}:
            return DecisionResult(action=Action.ANSWER, reason="The mock order records the refund as completed.", facts=facts)
        return DecisionResult(
            action=Action.ANSWER,
            reason="Share only the recorded refund status and the cited policy timeline.",
            facts=facts,
        )

    return DecisionResult(action=Action.ANSWER, reason="The retrieved fictional policy supports a general policy reply.", facts=facts)


def find_policy_conflicts(evidence: list[dict[str, Any]]) -> list[str]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in evidence:
        grouped.setdefault(str(row.get("group", row.get("policy_id", ""))), []).append(row)
    issues = []
    for group, rows in grouped.items():
        passages = {" ".join(row.get("text", "").lower().split()) for row in rows}
        if len(rows) > 1 and len(passages) > 1:
            issues.append(f"Conflicting policy passages for {group}: " + " | ".join(row["text"] for row in rows))
    return issues


def _is_personalised(order: Order | dict[str, Any]) -> bool:
    items = _value(order, "items", [])
    return any("personali" in item.lower() or "custom" in item.lower() for item in items)


def _value(order: Order | dict[str, Any] | None, key: str, default: Any = None) -> Any:
    if order is None:
        return default
    if isinstance(order, dict):
        return order.get(key, default)
    return getattr(order, key, default)
