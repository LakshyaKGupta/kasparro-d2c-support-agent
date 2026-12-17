# Validation and Testing Report

## Current verification

- **Run date:** 17 December 2026
- **Evaluation date:** 17 December 2026 (fixed fixture date)
- **Runtime:** Python 3.14.0
- **Provider/model:** Gemini Live uses `gemini-3.5-flash-lite`; Offline demo makes no model calls.
- **Policy source:** one-page UrbanNest fictional policy with repository URL and retrieval date; no real-store terms are presented.
- **Orders:** eight synthetic mock orders, all marked `mock_data: true`.
- **Intents:** ten (`order_tracking`, `delivery_failure`, `rto`, `return_request`, `exchange_request`, `refund_status`, `damaged_product`, `cancellation`, `policy_inquiry`, `complaint_escalation`).

## Offline repeated suite

The current golden set has 18 scenarios. All cases were run three times with the deterministic Offline provider.

| Metric | Run 1 | Run 2 | Run 3 |
| --- | ---: | ---: | ---: |
| Golden cases passed | 18/18 | 18/18 | 18/18 |
| Pass rate | 100% | 100% | 100% |
| Intent accuracy | 100% (18 observed) | 100% (18 observed) | 100% (18 observed) |
| Decision accuracy | 100% (18 observed) | 100% (18 observed) | 100% (18 observed) |
| Average latency per case | 0.240 ms | 0.140 ms | 0.139 ms |

- **Decision stability:** 100% across all 18 cases.
- **Negative controls:** 2/2 rejected (fabricated 15-day return window and instant-refund promise).
- **Automated tests:** 68 passed.
- **Offline latency and rubric scores:** local deterministic checks only; not model performance or human evaluation.

The weighted rubric is policy/order accuracy 30%, decision correctness 25%, helpfulness 20%, source traceability 15%, and tone/concision 10%. A draft passes at >=80/100, accuracy and traceability each >=4/5, and no critical claim or decision failure. Code checks the fixed action and named policy evidence. Judge decision and source-traceability ratings remain visible diagnostics and cannot override those code checks.

## Live Gemini verification

The full three-iteration attempt on the expanded 17-case suite returned HTTP 429 for every scenario in every run. No model decision or draft was produced. The subsequent one-iteration attempt against the current 18-case suite also returned HTTP 429 for all 18 scenarios. All three judge-calibration calls failed as well. The current Google quota/key therefore prevented an end-to-end Live model verification during this check.

| Latest 18-case Live attempt | Observed result |
| --- | --- |
| Golden cases | 0/18 completed; all 18 requests returned HTTP 429 |
| Intent accuracy | Not measured; 0 model intents returned |
| Decision accuracy | Not measured; 0 model decisions returned |
| Decision stability | Not measured; this was one run and no decisions were returned |
| Judge calibration | 0/3 completed; provider errors prevented scoring |
| Successful token usage | 0 input/output tokens returned; billing is not known from this run |

The machine-readable current report is [`../data/live_gemini_results_2026-12-17_current_18_case.json`](../data/live_gemini_results_2026-12-17_current_18_case.json). The three-iteration 17-case report is [`../data/live_gemini_results_2026-12-17_step_by_step.json`](../data/live_gemini_results_2026-12-17_step_by_step.json). The runner records pass rate as zero for failed requests, but now reports intent accuracy, decision accuracy, and stability as **not measured** when there are no model decisions; a provider outage is not counted as an incorrect decision.

In the browser, a fresh Live request displayed: “Gemini rate limit reached (HTTP 429). No draft was created. Wait and retry, or use Offline demo.” It offered Retry Live and Use Offline demo. Selecting Offline demo preserved the customer message and returned an ASK for the missing order number, explicitly said no order lookup ran, showed the relevant policy excerpt/source/retrieval date, passed validation, and kept the result pending human review. A prior RTO-return fallback check also produced the corrected RTO explanation. Thus the Live failure/recovery path was verified; Gemini generation itself remains blocked by the provider response.

## Assignment checklist

| Requirement | Verification evidence |
| --- | --- |
| One customer message and optional order ID | Streamlit input fields and workflow tests |
| Ten intents and missing-information capture | `docs/product_intent_document.md`; tests for absent, unknown, classifier-invented, and conflicting order IDs |
| Policy passages with URL and retrieval date | Nine fictional policy records; browser evidence panel shows excerpt, source URL, and retrieval date |
| Read-only mock order lookup and safe errors | Eight mock fixtures; tests prove missing IDs skip lookup, lookup errors stop before drafting, and ambiguous IDs are not looked up |
| Answer/ask/escalate and reason | Deterministic decision engine; 18 expected decision labels checked against actual Offline outputs |
| Evidence-grounded draft and validation | Policy/order claim checks, weighted rubric, negative controls, and source-title/URL/date requirement |
| Pending human review; no side effects | Browser showed unsent draft and review status; no send, refund, cancel, or order-write operation exists |
| Escalation triggers | Tests and cases cover legal threat, health/safety, distress, abusive/repeated complaint, high-value orders, status mismatch, policy silence, and conflict |
| Required golden scenarios | 18 cases cover tracking, NDR, RTO, RTO mistaken for customer return, returns in/out of window, exchange, COD refund, damage, cancellations, silence, conflict, missing/unknown order, legal/health, and high value |
| LLM judge calibration | Two negative controls and three hand-scored examples exist; Live calibration is currently incomplete because all provider requests were rate-limited |

## Evaluation changes and failure/fix history

| Version | Live result | Observed latency/cost | Finding |
| --- | --- | --- | --- |
| Earlier 15-case source-traceability run | First iteration 15/15; later runs 7/15 and 0/15 after 22 HTTP 429 errors | 64 successful calls; estimated $0.0220554 from measured tokens | One successful run was not repeatability evidence; later run and judge calibration were quota-limited. See [`../data/live_gemini_results_2026-12-18_traceability.json`](../data/live_gemini_results_2026-12-18_traceability.json). |
| Current 18-case suite | 0/18 returned a model output because all requests received HTTP 429 | 0 tokens returned; no billing measurement | Current Live service availability is the blocker. |

Other recorded iterations are retained in [`../data/live_gemini_results_2026-12-18_paced.json`](../data/live_gemini_results_2026-12-18_paced.json) and [`../data/live_gemini_results_2026-12-18_final.json`](../data/live_gemini_results_2026-12-18_final.json). They used earlier versions of the RTO reply and evaluation gate and are historical diagnostics, not results for the current code.

Failures found and fixes made:

- A customer asking to return an RTO parcel could receive the ordinary 7-day customer-return policy. A red regression test reproduced it. The current workflow now uses a deterministic RTO-specific reply in both providers, names the shipment as returning to the seller, and does not apply customer-return eligibility.
- Policy-silent and conflicting-policy cases previously received a generic escalation draft. They now explicitly disclose that no relevant passage was found or that the named passages conflict, without choosing a rule. Live drafting bypasses the model for these safety-critical cases.
- A classifier could return an order ID that the customer had not supplied. The workflow now accepts IDs only from the message or optional field; no-ID and ambiguous-ID cases do not call the order lookup, and missing details are shown explicitly.
- Failed Live requests were previously counted as zero-percent decision accuracy. The runner now reports accuracy and stability as unavailable when no decisions were returned, while still counting failed cases in the pass rate.

## Remaining limitations

- Re-run the three-iteration Live suite and judge calibration when Gemini requests can complete. The current 429 response prevents confirming Live classification, drafting, and judge behavior for the present code.
- The Loom walkthrough remains with Lakshya, as requested.
- Mock orders contain delivery dates but no delivery timestamps; a human must confirm the exact 48-hour damaged-item cutoff.
- Repeated-complaint detection uses signals in the one current message; there is no conversation-history store.
- Offline helpfulness and tone scores use simple heuristics, not a human evaluator.

See [`../data/golden_test_results.json`](../data/golden_test_results.json) for the latest expected-versus-actual Offline results.
