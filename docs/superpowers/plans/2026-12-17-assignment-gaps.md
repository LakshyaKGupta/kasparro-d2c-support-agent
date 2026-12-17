# Assignment completion plan — 2026-12-17

## Goal
Close the remaining non-Loom assignment requirements in the Kasparro D2C support MVP, verify with automated and live evidence where credentials/provider availability allow, update submission docs, and publish the verified result. Loom remains owned by Lakshya.

## Acceptance criteria
- Deterministic evaluation enforces rubric score >= 80 and policy/order accuracy + source traceability >= 4/5; Gemini judge output is retained and cannot clear deterministic failures.
- UI displays missing information, evidence, judge feedback, and pending-human-review status clearly.
- Order lookup errors are distinguishable from provider failures and do not produce an ungrounded draft.
- Golden suite has at least 12 cases and includes health/safety escalation; negative controls include judge calibration notes and hand-scored comparison drafts.
- Repeatable suite records per-case failures instead of aborting, pass rate, decision stability, latency, tokens, and cost only when a verifiable model rate exists.
- Offline suite runs three times; Live suite is attempted with the configured model and reports partial/failure results honestly.
- Assignment docs and HANDOFF are updated; tests/CI pass; GitHub main and submission ZIP match the verified commit.

## Ordered tasks
1. Strengthen score threshold gates and preserve/display judge feedback. Add failing evaluator/UI tests first.
2. Handle order-store lookup errors explicitly; test short-circuit/no-draft behavior and UI recovery text.
3. Add health/safety golden coverage, judge calibration fixtures for negative controls and hand-scored drafts, and resilient live-run recording. Test runner outputs and evaluation contract.
4. Refresh provider model default and cost basis against official Gemini docs; update README and validation report with dated, truthful results.
5. Run tests and three offline repeats; attempt the full Live repeat suite if a key is available, recording failures without aborting; browser-smoke the UI where practical.
6. Self-review, update HANDOFF, refresh ZIP, commit/push with existing user authorization, and confirm CI.

## Constraints and rulings
- No message sending, refunds, cancellations, order mutation, or real customer data.
- No secret values in output or tracked files. User previously authorized GitHub updates; proceed with publishing after verification.
- Do not create or claim a Loom recording.
- Live checks may be limited by external Gemini availability; record measured evidence and do not represent unavailable checks as passing.
