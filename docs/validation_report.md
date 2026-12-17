# Validation and Testing Report

## Run metadata

- **Run date:** 18 December 2026
- **Evaluation date:** 17 December 2026 (fixed fixture date)
- **Golden suite:** 15 scenarios, 3 offline runs; a Live Gemini attempt using the same suite
- **Runtime:** Python 3.14.0
- **Live model:** `gemini-3.5-flash-lite`

## Offline results

| Metric | Run 1 | Run 2 | Run 3 |
| --- | ---: | ---: | ---: |
| Golden cases passed | 15/15 | 15/15 | 15/15 |
| Pass rate | 100% | 100% | 100% |
| Decision accuracy | 100% | 100% | 100% |
| Average latency per case | 0.243 ms | 0.137 ms | 0.135 ms |

- **Decision stability:** 100% across the 15 scenarios.
- **Negative controls:** 2/2 rejected.
- **Automated tests:** 49 passed.
- **Offline latency:** local deterministic processing only; it does not represent Gemini latency.

The weighted rubric is policy/order accuracy 30%, decision correctness 25%, helpfulness 20%, source traceability 15%, and tone/concision 10%. The code checks decision correctness and named policy source traceability. It requires a total of at least 80/100, accuracy and source traceability of at least 4/5, and no critical failure. The LLM judge's source-traceability and decision scores remain visible as diagnostics; they cannot override these code checks.

## Live repeated run

The runner completed three iterations but Google began returning HTTP 429 rate-limit errors during the second run. The first run completed, while later cases were recorded as failed and the runner continued.

| Metric | Run 1 | Run 2 | Run 3 |
| --- | ---: | ---: | ---: |
| Golden cases passed | 15/15 | 7/15 | 0/15 |
| Decision accuracy | 100% | 46.67% (remaining requests failed) | 0% (all requests failed) |
| Average reported case latency | 14,764 ms | 13,240 ms | 7,612 ms |

- **Decision stability:** not established; no case returned a result in all three runs, and failed requests are recorded with null decisions.
- **Provider errors:** 22 HTTP 429 failures across runs 2 and 3.
- **LLM judge calibration:** 0/3 completed; all calibration requests also received HTTP 429.
- **Measured usage:** 64 model calls, 27,993 input tokens, 5,463 output tokens.
- **Estimated cost:** $0.0220554 at Google's published Gemini 3.5 Flash-Lite standard paid-tier rates ($0.30 per million input tokens and $2.50 per million output tokens); account billing tier may differ. See the [Gemini pricing page](https://ai.google.dev/gemini-api/docs/pricing).

The first Live iteration's 15/15 pass is useful evidence for that single run, but does not establish repeatability. Do not interpret failed requests as decision mistakes or success. The full machine-readable results are in [`../data/live_gemini_results_2026-12-18_traceability.json`](../data/live_gemini_results_2026-12-18_traceability.json).

## Evaluation change history

| Evaluation version | Pass rate | Decision accuracy | Mean case latency | Estimated cost | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| Paced baseline, prior judge threshold | 14/15 in each of 3 runs (93.33%) | 100% each run | 15,347 ms | $0.04847 from measured tokens and the stated paid-tier rates | One RTO draft failed claim validation; judge calibration needed review. |
| After grounded RTO template and computed judge score/pass | 11/15 in each of 3 runs (73.33%) | 100% each run | 15,827 ms | $0.046625 recorded | RTO draft issue was removed; the LLM judge's low traceability rating blocked several otherwise supported drafts. |
| Current code-owned policy traceability gate | 15/15 in the one completed run (100%) | 100% | 14,764 ms | $0.014842 for that run | Named policy/source checks are deterministic; repeat was blocked by HTTP 429. |

These runs are not a fully controlled A/B test: the rubric merge and source-traceability ownership changed between versions, and the final version has only one completed Live iteration. The pass-rate movement is useful diagnostic evidence, not proof of a statistically stable model improvement. Raw baseline data is in [`../data/live_gemini_results_2026-12-18_paced.json`](../data/live_gemini_results_2026-12-18_paced.json) and [`../data/live_gemini_results_2026-12-18_final.json`](../data/live_gemini_results_2026-12-18_final.json).

## Judge calibration

Three examples are provided in `test_cases.json`: two negative controls (fabricated return window and instant refund promise) and one hand-scored supported draft. Calibration reports critical-flag agreement, judge dimension deltas, score difference, and feedback. The current Live calibration is **incomplete** because rate limits prevented all three calls. The application-side rule now computes final decision correctness and source traceability itself; the judge's values are retained as diagnostics.

## Scenario and UI checks

The suite covers order tracking, failed delivery, RTO, returns, exchanges, COD refund method, damaged items, cancellation, policy silence/conflict, missing orders, legal escalation, and a health/safety concern. Focused tests cover high-value orders, distress signals, status disagreement, personalised items, order-number mismatch, unsupported refund methods, fabricated policy terms, overpromises, and credential requests.

After restarting the current app, a browser smoke check ran the electric-shock/burn scenario in Offline demo mode. It returned `ESCALATE`, showed the order facts and retrieved policy with URL/retrieval date, displayed the draft and validation score, and showed “pending human review.” The Brand & policy page rendered all nine rules. At a 390-pixel viewport, the page had no horizontal overflow. These checks used Offline demo mode and do not count as Live model evidence.

## Failure and fix record

- Offline checks initially missed the phrase “return it”; plain-language matching and a golden case were added.
- A delivered-but-not-received message could be answered as normal tracking; mismatch handling now escalates.
- A hypothetical COD refund question was routed as a current refund-status question; it now routes to policy inquiry and separates the hypothetical method from the order record.
- The first Live suite attempt hit quota limits after one successful run. This report preserves the failure rather than calling the repeated evaluation complete.
- A generic “our policy” claim could pass without naming which retrieved evidence supported it. Validation now requires a named policy plus source URL, retrieval date, and passage; the LLM judge cannot downgrade this deterministic source check.

## Limitations and remaining work

- The repeated Live suite and LLM judge calibration remain incomplete due to provider HTTP 429 responses. Rerun after the account quota becomes available.
- Mock orders have delivery dates but no timestamps; a human must confirm the exact 48-hour damage-report window.
- Repeated-complaint detection sees one message only; the demo does not store conversation history.
- Offline helpfulness and tone dimensions use simple heuristics, not a human or external evaluation.
- UrbanNest and its policy are fictional assignment data, not published terms for a real retailer.
- Loom recording remains with Lakshya and is intentionally not claimed as complete.

See [`../data/golden_test_results.json`](../data/golden_test_results.json) for the latest deterministic per-case evidence.
