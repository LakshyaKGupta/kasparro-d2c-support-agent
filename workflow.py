"""End-to-end support workflow with a fixed decision and a human-review gate."""

from dataclasses import dataclass
from datetime import date
from time import perf_counter
from typing import Any

from agent import OfflineProvider, SupportProvider, resolve_order_id
from decision_engine import ORDER_REQUIRED_INTENTS, decide
from evaluator import evaluate_draft, merge_llm_judge
from models import Action, Classification, DecisionResult, DraftOutput, Order, ValidationReport
from order_store import OrderStore, OrderStoreError
from policy_store import PolicyStore


@dataclass
class WorkflowResult:
    classification: Classification
    order: Order | None
    evidence: list[dict[str, Any]]
    decision: DecisionResult
    draft: DraftOutput
    validation: ValidationReport
    review_status: str
    provider_name: str
    latency_ms: float
    usage: dict[str, int] | None = None


def process_message(
    message: str,
    provided_order_id: str | None = None,
    order_store: OrderStore | None = None,
    policy_store: PolicyStore | None = None,
    provider: SupportProvider | None = None,
    as_of: date | None = None,
    use_gemini_judge: bool = False,
    policy_overrides: list[dict[str, Any]] | None = None,
) -> WorkflowResult:
    started = perf_counter()
    order_store = order_store or OrderStore.from_file("mock_orders.json")
    policy_store = policy_store or PolicyStore.from_file("policy.json")
    provider = provider or OfflineProvider()
    evaluation_date = as_of or date.fromisoformat(order_store.as_of_date)

    classification = provider.classify(message, provided_order_id)
    resolved_id, order_id_conflict = resolve_order_id(message, provided_order_id)
    classification.order_id = None if order_id_conflict else resolved_id
    try:
        order = order_store.get_order(classification.order_id) if classification.order_id else None
    except Exception as exc:
        if isinstance(exc, OrderStoreError):
            raise
        raise OrderStoreError("Mock order lookup tool failed safely.") from exc
    if order_id_conflict and not any("order number" in item.lower() for item in classification.missing_information):
        classification.missing_information.append("Confirm which order number is correct.")
    elif classification.intent in ORDER_REQUIRED_INTENTS:
        if classification.order_id is None and not any("order number" in item.lower() for item in classification.missing_information):
            classification.missing_information.append("Share the order number so the order can be verified.")
        elif classification.order_id and order is None and not any("not found" in item.lower() for item in classification.missing_information):
            classification.missing_information.append("Confirm the order number; no matching mock order was found.")
    if classification.confidence < 0.65 and not classification.missing_information:
        classification.missing_information.append("Clarify the type of help you need.")

    active_policy_store = policy_store.with_overrides(policy_overrides or [])
    evidence = active_policy_store.retrieve(classification.intent, message)
    decision = decide(
        classification=classification,
        order=order,
        evidence=evidence,
        message=message,
        as_of=evaluation_date,
        order_id_conflict=order_id_conflict,
    )
    draft = provider.draft(message, classification, decision, order, evidence)
    validation = evaluate_draft(
        draft=draft.draft,
        classification=classification,
        decision=decision,
        order=order,
        evidence=evidence,
        message=message,
        as_of=evaluation_date,
        known_orders=order_store.all_orders(),
    )

    if use_gemini_judge:
        provider_label = str(getattr(provider, "name", "selected provider")).replace("_", " ").title()
        if not hasattr(provider, "evaluate"):
            validation = validation.model_copy(update={
                "passed": False,
                "issues": [*validation.issues, f"{provider_label} evaluator is unavailable in this mode."],
                "evaluator": f"deterministic + {provider_label} (unavailable)",
            })
        else:
            try:
                judge = provider.evaluate({
                    "customer_message": message,
                    "order": order.model_dump() if order else None,
                    "policy_evidence": evidence,
                    "decision": decision.model_dump(),
                    "draft": draft.draft,
                })
                validation = merge_llm_judge(validation, judge)
            except Exception as exc:
                validation = validation.model_copy(update={
                    "passed": False,
                    "issues": [*validation.issues, f"{provider_label} evaluator unavailable: {type(exc).__name__}."],
                    "evaluator": f"deterministic + {provider_label} (failed)",
                })

    review_status = "Pending human review"
    if not validation.passed:
        review_status = "Blocked: validation failed; human review required"
    elif decision.action is Action.ESCALATE:
        review_status = "Escalated: pending human review"

    usage = getattr(provider, "usage", None)
    return WorkflowResult(
        classification=classification,
        order=order,
        evidence=evidence,
        decision=decision,
        draft=draft,
        validation=validation,
        review_status=review_status,
        provider_name=provider.name,
        latency_ms=(perf_counter() - started) * 1000,
        usage=usage,
    )
