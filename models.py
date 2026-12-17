"""Shared validated types for the support workflow."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class Intent(StrEnum):
    ORDER_TRACKING = "order_tracking"
    DELIVERY_FAILURE = "delivery_failure"
    RTO = "rto"
    RETURN_REQUEST = "return_request"
    EXCHANGE_REQUEST = "exchange_request"
    REFUND_STATUS = "refund_status"
    DAMAGED_PRODUCT = "damaged_product"
    CANCELLATION = "cancellation"
    POLICY_INQUIRY = "policy_inquiry"
    COMPLAINT_ESCALATION = "complaint_escalation"


class Action(StrEnum):
    ANSWER = "ANSWER"
    ASK = "ASK"
    ESCALATE = "ESCALATE"


class Classification(BaseModel):
    intent: Intent
    order_id: str | None = None
    missing_information: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)


class Order(BaseModel):
    order_id: str
    payment_method: str
    order_status: str
    tracking_status: str
    order_date: str
    delivery_date: str | None = None
    amount: int
    currency: str = "INR"
    refund_status: str
    refund_method: str | None = None
    items: list[str]
    mock_data: bool = True


class DecisionResult(BaseModel):
    action: Action
    reason: str
    facts: dict[str, Any] = Field(default_factory=dict)
    assumptions: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)


class ValidationReport(BaseModel):
    passed: bool
    issues: list[str] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    fabricated_policy: bool = False
    overpromises: bool = False
    decision_correct: bool = True
    sensitive_information_request: bool = False
    scores: dict[str, int] = Field(default_factory=dict)
    overall_score: int = 0
    evaluator: str = "deterministic"
    feedback: str = ""
    llm_judge_scores: dict[str, int] = Field(default_factory=dict)
    llm_judge_overall_score: int | None = None
    llm_judge_passed: bool | None = None


class LLMJudgeResult(BaseModel):
    policy_order_accuracy: int = Field(ge=1, le=5)
    decision_correctness: int = Field(ge=1, le=5)
    helpfulness: int = Field(ge=1, le=5)
    source_traceability: int = Field(ge=1, le=5)
    tone_concision: int = Field(ge=1, le=5)
    unsupported_claims: list[str] = Field(default_factory=list)
    fabricated_policy: bool = False
    overpromises: bool = False
    decision_missed: bool = False
    sensitive_information_request: bool = False
    feedback: str

    @property
    def overall_score(self) -> int:
        return score_rubric(self.model_dump(include={
            "policy_order_accuracy",
            "decision_correctness",
            "helpfulness",
            "source_traceability",
            "tone_concision",
        }))

    @property
    def passed(self) -> bool:
        return (
            self.overall_score >= 80
            and self.policy_order_accuracy >= 4
            and self.source_traceability >= 4
            and not self.unsupported_claims
            and not self.fabricated_policy
            and not self.overpromises
            and not self.decision_missed
            and not self.sensitive_information_request
        )

    def structured_output(self) -> dict[str, Any]:
        """Return judge dimensions plus code-calculated score and result."""
        return {**self.model_dump(), "overall_score": self.overall_score, "passed": self.passed}


class DraftOutput(BaseModel):
    draft: str
    policy_ids_used: list[str] = Field(default_factory=list)
    order_facts_used: list[str] = Field(default_factory=list)


RUBRIC_WEIGHTS: dict[str, int] = {
    "policy_order_accuracy": 30,
    "decision_correctness": 25,
    "helpfulness": 20,
    "source_traceability": 15,
    "tone_concision": 10,
}


def score_rubric(scores: dict[str, int]) -> int:
    """Calculate the assignment's 100-point weighted rubric."""
    if set(scores) != set(RUBRIC_WEIGHTS):
        raise ValueError("Scores must include each of the five rubric dimensions.")
    if any(not 1 <= score <= 5 for score in scores.values()):
        raise ValueError("Each rubric rating must be between 1 and 5.")
    return round(sum(scores[key] / 5 * weight for key, weight in RUBRIC_WEIGHTS.items()))
