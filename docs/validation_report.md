# Validation and Testing Report

## Current verification

- **Latest offline repeat run:** 18 December 2026, rerun after the Groq and customer-facing RTO changes.

### Groq provider addition (18 December 2026)

- Added a Groq Chat Completions adapter using JSON mode, Pydantic response validation, an 18-second request timeout, and a Groq SDK-style User-Agent. Live mode prefers Groq when `GROQ_API_KEY` is configured; Gemini is separately selectable.
- Initial HTTP calls received a Cloudflare 403 because the raw HTTP client used Python's default User-Agent. The same configured credential received HTTP 200 after sending the Groq SDK-style User-Agent; no TLS verification was disabled.
- Automated tests: 70 passed, including mocked Groq structured-response parsing and HTTP error handling.
- End-to-end Groq smoke case: `Where is my order ORD001?` produced `order_tracking / ANSWER`, a draft, and evaluator PASS at 96/100. Three model calls (classification, draft, judge) completed in 2.53 seconds; status remained `Pending human review`.
- RTO customer-return case after copy correction: `I want to return my parcel. ORD003` produced `return_request / ANSWER`, used the empathetic customer-facing RTO template, and passed Live validation at 86/100 in 2.36 seconds across classification and judge calls. The reply asks the customer to reply if they want the next steps checked; it does not imply that a support agent was notified.
- A targeted live audit of TC02, TC04, TC05, and TC06 exposed unsafe model-written copy: a promised redelivery schedule, an invented returns portal and original-payment refund method, implied human routing, and an unverified stock claim. TC04's first draft passed the judge despite unsupported workflow details, so the judge alone was not a sufficient guard. The fix makes Groq and Gemini use deterministic drafts for policy-sensitive intents, all ASK/ESCALATE decisions, and conflicts; strengthens the code-level overpromise checks; and asks only for details required by the decision.
- After the fix, the actual Groq classifier and judge completed TC04, TC05, and TC06: all three had the expected intent/action, passed deterministic plus LLM validation at 96/100, and took 1.96–2.21 seconds each. Their replies no longer promise a return portal/refund route, human notification, or inventory. A separate TC02 live check passed at 86/100 with a status-only NDR reply and no redelivery promise. One additional deterministic review found TC04's ANSWER draft unnecessarily asked for a return reason; that copy was removed and a regression test added. The complete live 18-case suite was not run after the fix.
- The initial live audit hit HTTP 429 after ten successful model calls, so provider quota limited full-suite coverage. This is recorded as a provider availability limit, not a decision-logic pass or failure.
- A direct Gemini smoke attempt still returned HTTP 429 before producing a draft. Gemini Live is therefore not verified; Groq Live is the working provider path tested here. No key or provider response body is recorded in this report.

- **Run date:** 17 December 2026
- **Evaluation date:** 17 December 2026 (fixed fixture date)
- **Runtime:** Python 3.14.0
- **Provider/model:** Groq Live uses `openai/gpt-oss-20b`; Gemini Live is separately selectable and uses `gemini-3.5-flash-lite`; Offline demo makes no model calls.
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
| Average latency per case | 0.260 ms | 0.152 ms | 0.140 ms |

- **Decision stability:** 100% across all 18 cases.
- **Negative controls:** 2/2 rejected (fabricated 15-day return window and instant-refund promise).
- **Automated tests:** 76 passed after the Groq logic fixes and evaluator regressions.
- **Offline latency and rubric scores:** latest run is local deterministic checks only; not model performance or human evaluation.

The weighted rubric is policy/order accuracy 30%, decision correctness 25%, helpfulness 20%, source traceability 15%, and tone/concision 10%. A draft passes at >=80/100, accuracy and traceability each >=4/5, and no critical claim or decision failure. Code checks the fixed action and named policy evidence. Judge decision and source-traceability ratings remain visible diagnostics and cannot override those code checks.

## Historical Gemini suite verification

The earlier full three-iteration attempt on the expanded 17-case suite returned HTTP 429 for every scenario in every run. No model decision or draft was produced. The subsequent one-iteration attempt against the then-current 18-case suite also returned HTTP 429 for all 18 scenarios. All three judge-calibration calls failed as well. A new one-case Gemini smoke attempt on 18 December also returned HTTP 429. These Gemini failures do not apply to the Groq smoke results above.

| Historical 18-case Gemini attempt | Observed result |
| --- | --- |
| Golden cases | 0/18 completed; all 18 requests returned HTTP 429 |
| Intent accuracy | Not measured; 0 model intents returned |
| Decision accuracy | Not measured; 0 model decisions returned |
| Decision stability | Not measured; this was one run and no decisions were returned |
| Judge calibration | 0/3 completed; provider errors prevented scoring |
| Successful token usage | 0 input/output tokens returned; billing is not known from this run |

The machine-readable historical report is [`../data/live_gemini_results_2026-12-17_current_18_case.json`](../data/live_gemini_results_2026-12-17_current_18_case.json). The three-iteration 17-case report is [`../data/live_gemini_results_2026-12-17_step_by_step.json`](../data/live_gemini_results_2026-12-17_step_by_step.json). The runner records pass rate as zero for failed requests, but reports intent accuracy, decision accuracy, and stability as **not measured** when there are no model decisions; a provider outage is not counted as an incorrect decision.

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
| LLM judge calibration | Two negative controls and three hand-scored examples exist; Gemini calibration was blocked by HTTP 429 and Groq calibration has not been run |

## Evaluation changes and failure/fix history

| Version | Live result | Observed latency/cost | Finding |
| --- | --- | --- | --- |
| Earlier 15-case source-traceability run | First iteration 15/15; later runs 7/15 and 0/15 after 22 HTTP 429 errors | 64 successful calls; estimated $0.0220554 from measured tokens | One successful run was not repeatability evidence; later run and judge calibration were quota-limited. See [`../data/live_gemini_results_2026-12-18_traceability.json`](../data/live_gemini_results_2026-12-18_traceability.json). |
| Historical 18-case Gemini suite | 0/18 returned a model output because all requests received HTTP 429 | 0 tokens returned; no billing measurement | The Gemini request quota blocked that run. |

Other recorded iterations are retained in [`../data/live_gemini_results_2026-12-18_paced.json`](../data/live_gemini_results_2026-12-18_paced.json) and [`../data/live_gemini_results_2026-12-18_final.json`](../data/live_gemini_results_2026-12-18_final.json). They used earlier versions of the RTO reply and evaluation gate and are historical diagnostics, not results for the current code.

Failures found and fixes made:

- A customer asking to return an RTO parcel could receive the ordinary 7-day customer-return policy. A red regression test reproduced it. The current workflow now uses a deterministic RTO-specific reply in both providers, names the shipment as returning to the seller, and does not apply customer-return eligibility.
- Policy-silent and conflicting-policy cases previously received a generic escalation draft. They now explicitly disclose that no relevant passage was found or that the named passages conflict, without choosing a rule. Live drafting bypasses the model for these safety-critical cases.
- Groq could write fluent but unsupported return, refund, exchange, delivery, and handoff instructions; one unsupported return draft passed the LLM judge. Both providers now use deterministic customer copy for policy-sensitive intents and every ASK/ESCALATE decision, while evaluator code rejects known unsupported return portals, refund methods, redelivery schedules, and claims of human routing.
- An eligible return ANSWER had asked for an optional return reason. It now states the supported eligibility result and directs the customer to contact support because the published fixture does not specify the submission process.
- A classifier could return an order ID that the customer had not supplied. The workflow now accepts IDs only from the message or optional field; no-ID and ambiguous-ID cases do not call the order lookup, and missing details are shown explicitly.
- Failed Live requests were previously counted as zero-percent decision accuracy. The runner now reports accuracy and stability as unavailable when no decisions were returned, while still counting failed cases in the pass rate.

## Remaining limitations

- The CLI golden-suite runner's `--live` option currently runs Gemini only; a full repeated Groq suite and Groq judge calibration have not been run. The targeted Groq audit was limited by HTTP 429 during the initial suite; the later targeted cases completed.
- The Loom walkthrough remains with Lakshya, as requested.
- Mock orders contain delivery dates but no delivery timestamps; a human must confirm the exact 48-hour damaged-item cutoff.
- Repeated-complaint detection uses signals in the one current message; there is no conversation-history store.
- Offline helpfulness and tone scores use simple heuristics, not a human evaluator.

See [`../data/golden_test_results.json`](../data/golden_test_results.json) for the latest expected-versus-actual Offline results.
