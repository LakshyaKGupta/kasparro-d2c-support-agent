# UrbanNest Support Agent — Product Intent

## Problem and objective

D2C support teams answer repetitive order and policy questions while avoiding wrong promises about refunds, returns, delivery, and cancellation. This MVP turns a customer message into a verified, evidence-linked draft and routes uncertain or sensitive cases to a human. The product objective is accurate triage, not autonomous customer service.

**Target user:** A support agent reviewing customer requests for a fictional Indian home and lifestyle brand.

## Scope and non-goals

The app classifies one message, retrieves the relevant fictional policy passages, looks up one synthetic order, applies Python decision rules, drafts a reply, validates its claims, scores it, and holds it for review. It has no channel integration, customer PII, shipment API, or write access to an order system. It does not send messages or perform refunds, cancellations, exchanges, or shipping changes.

## Ten intents

`order_tracking`, `delivery_failure`, `rto`, `return_request`, `exchange_request`, `refund_status`, `damaged_product`, `cancellation`, `policy_inquiry`, and `complaint_escalation`.

## Decision and escalation rules

- Python alone selects `ANSWER`, `ASK`, or `ESCALATE`. Gemini can classify and draft but cannot change the action.
- Ask for an order number when an order-specific intent has no verified order; ask for clarification when confidence is below 0.65 or the customer and form supply different IDs.
- Answer with verified status and retrieved policy only. A return is eligible for a request within 7 calendar days of recorded delivery; a request outside that window is escalated. Exchanges also depend on availability.
- An RTO is a failed delivery returning to the seller, not a customer return. Cancellation after dispatch is not guaranteed. A damaged-item request asks for photos and requires a report within 48 hours.
- Escalate legal threats, safety or health concerns, explicit distress or abusive language, repeated-complaint signals, high-value orders at or above ₹10,000, policy silence, conflicting passages, status mismatch, and ineligible requests.
- Validation failure blocks human approval. Every generated draft remains unsent.

## Order lifecycle

```text
Order placed → Processing → Dispatched → In transit → Delivered
                                │              │            │
                                │              └─ NDR → RTO │
                                │                           ↓
                                │                 Customer return request
                                │                           ↓
                                │                 Eligibility / human review
                                │                           ↓
                                │                 Return inspection → refund decision
```

RTO ends in return-to-seller after unsuccessful delivery. It does not enter the customer return flow.

## Output contract

```json
{
  "intent": "return_request",
  "order_id": "ORD004",
  "missing_information": [],
  "confidence": 0.92,
  "decision": "ANSWER",
  "verified_facts": {"order_status": "Delivered", "delivery_date": "2026-12-15"},
  "policy_evidence": [{"policy_id": "returns", "source_id": "UrbanNest fictional policy v1", "source_url": "https://github.com/LakshyaKGupta/kasparro-d2c-support-agent/blob/main/policy.json", "retrieved_at": "2026-12-17"}],
  "draft": "...",
  "validation": {"passed": true, "issues": []},
  "review_status": "Pending human review"
}
```

## Edge cases and human boundary

The MVP demonstrates policy silence, conflicting policy fixtures, ineligible returns, delivery-status mismatch, order-not-found handling, and RTO versus customer return. A human is always responsible for reviewing a draft; the review control only marks the local demo as reviewed and cannot send anything.
