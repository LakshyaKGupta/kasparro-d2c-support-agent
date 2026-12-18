# Product Intent and Workflow

**Kasparro D2C Support and Returns Agent**

**Demo brand:** UrbanNest, fictional Indian home and lifestyle retailer

**Document date:** 18 December 2026; **fixture evaluation date:** 17 December 2026

## 1. User, problem, and scope

A support agent needs to answer repetitive order and returns questions without inventing store rules, misreading shipment status, or promising an outcome the store has not approved. This MVP turns one customer message into one `ANSWER`, `ASK`, or `ESCALATE` decision, an evidence-backed reply draft, and a validation result for a human reviewer.

The demo supports a single message and an optional order number. It uses a fictional policy snapshot and eight synthetic orders. Live mode supports Groq and Gemini for structured intent classification, drafting, and a rubric judge; Groq is selected by default when both keys are configured. Python retrieves policy and order evidence, owns the final action and eligibility rules, checks claims, and applies the pass gate. Offline demo mode uses deterministic classification and templates and makes no model calls. The policy source is an assignment fixture, not a live website or real retailer's terms; policy retrieval searches that local snapshot.

This MVP has no Shopify, carrier, inventory, payment, or inbox integration. It stores no conversation history and does not send replies, issue refunds, cancel orders, edit records, or make inventory reservations.

## 2. Workflow and decision logic

1. **Capture:** accept the message and optional order ID. Treat message text as untrusted data.
2. **Classify:** return one of ten intents and confidence. Extract an ID only from the message or supplied field. An unclear intent below 0.65 confidence prompts clarification.
3. **Retrieve evidence:** select matching policy passages from [`policy.json`](../policy.json). Each passage carries its source URL and retrieval date. Test-only overrides exercise conflicting-policy behavior.
4. **Look up the order:** call the read-only mock order tool only for a resolved, supplied ID. Missing or conflicting IDs skip lookup. Unknown IDs are reported as not found; tool errors stop the workflow before drafting.
5. **Decide in Python:** resolve ID conflicts; apply safety, legal, credential, policy-silence/conflict and status checks; ask for missing or unverified order details; then apply high-value and intent-specific rules. The model cannot alter this action.
6. **Draft and validate:** draft only from verified order facts and retrieved passages. Deterministic checks and a weighted rubric check the draft. Live mode adds a structured judge from the selected provider; code recomputes its score and enforces the final gate.
7. **Review:** show evidence, decision reason, assumptions, missing information, draft, validation, and status. A reviewer can mark the local demo reviewed; this does not send anything.

**Action rule:** `ASK` is used when required information is absent, ambiguous, or unverified. `ESCALATE` is used for must-review conditions, unsupported policy, conflicting rules, status mismatch, and ineligible requests. `ANSWER` is used only when available order facts and policy support a safe response. A draft passes at 80/100 or higher, with policy/order accuracy and traceability each at least 4/5 and no critical unsupported claim, fabricated policy, overpromise, or missed mandatory escalation. A failed check blocks approval and remains with a human.

When order IDs conflict, the current workflow asks for clarification first and skips lookup. If a must-escalate signal is also present, the validation gate blocks approval so the case remains with a human.

```text
Order placed → Processing → Dispatched → In transit → Delivered
                                  │             │           │
                                  └─ failed delivery (NDR)   └─ customer return request
                                              ↓                           ↓
                                      RTO to seller              7-day eligibility check
                                      (not a return)              → human/inspection review
                                                                      → refund decision
```

The fixture contains dates but not delivery timestamps. The damaged-item 48-hour check is therefore date-based; a human must verify borderline timing. Exchange availability is not checked by a tool.

## 3. Intents and handling

| Intent and example | Normal path | Fallback or escalation |
| --- | --- | --- |
| **Order tracking** — “Where is ORD001?” | Answer with mock status and relevant shipping passage. | Ask if ID is missing/not found; escalate status mismatch or high value. |
| **Delivery failure (NDR)** — “The delivery attempt failed for ORD002.” | Answer with the recorded failed-attempt status. | Ask for ID; escalate a mismatch or must-review signal. |
| **RTO** — “Is ORD003 going back to you?” | Explain only the recorded return-to-seller status. | Ask for ID; escalate if the order record does not show RTO. |
| **Return request** — “Can I return ORD004?” | Answer within 7 calendar days of recorded delivery for an eligible item. | Ask for ID; explain RTO is not a customer return; escalate outside-window, personalized, undelivered, or high-value cases. |
| **Exchange request** — “Can I exchange ORD004?” | Answer within 7 days, subject to availability. | Ask for ID; escalate outside-window, RTO/undelivered eligibility uncertainty, or high-value cases. No inventory lookup exists. |
| **Refund status** — “Has the refund for ORD006 completed?” | Use the order’s refund status and method; otherwise cite the 5–7 business-day policy after approved inspection. | Ask for ID; never promise a completion date or method absent from evidence. Escalate conflicting rules or high value. |
| **Damaged product** — “ORD004 arrived cracked.” | Ask for photos and check the 48-hour policy window. | Escalate a report more than two fixture days after delivery or any safety concern. The date-only fixture cannot prove exact hours. |
| **Cancellation** — “Please cancel ORD001.” | If not dispatched, say cancellation may be requested; if already cancelled, state the recorded status. | Ask for ID; after dispatch, escalate without promising cancellation. |
| **Policy inquiry** — “What is your return window?” | Answer from the retrieved passage and show its source. | If no passage exists or passages conflict, state the limitation and escalate; never choose a rule. |
| **Complaint escalation** — “I’ll take this to consumer court.” | None; route to human review. | Escalate legal threats, safety/health concerns, distress or abusive language, repeated-complaint signals, sensitive credential references, and orders worth ₹10,000 or more. Never request OTPs, passwords, CVVs, UPI PINs, or full card details. |

## 4. Failure handling and output

If a Live provider fails or is rate-limited, the app creates no draft and offers a retry or an explicit **Use Offline demo** action. The offline path reruns the retained message and ID with deterministic logic; it is not represented as a model result. An order-tool exception stops before a draft is generated. Invalid or unsupported drafts fail closed into human review. The latest Gemini request returned HTTP 429; Groq completed two documented smoke cases, but a full Groq suite has not been run.

The result includes intent and confidence; supplied/resolved order ID; missing information; verified order facts and assumptions; retrieved policy excerpts, source URL and retrieval date; action and reason; draft with evidence IDs; validation issues and five rubric scores; optional judge scores/feedback; provider/latency metadata; and review status. Every outcome remains unsent. No human confirmation is interpreted as permission to send or alter an order.
