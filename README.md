# Kasparro D2C Support Agent

An accuracy-first support triage and reply-drafting MVP for the Kasparro AI Product Manager assignment. The demo uses **UrbanNest**, a fictional Indian home and lifestyle brand, and synthetic order data.

The system checks a customer message against a small policy snapshot and read-only mock order data, makes a deterministic `ANSWER`, `ASK`, or `ESCALATE` decision, drafts a response, validates its claims, and leaves it for human review. It never sends a message or changes an order.

## What this demonstrates

- Gemini intent classification and evidence-bound drafting, with an explicitly labeled offline demo mode.
- Python-owned policy decisions; Gemini cannot approve a return or choose the final action.
- Traceable policy evidence and order facts from local JSON sources.
- A browsable **Brand & policy** page with the fictional brand context, every policy rule, source link, and retrieval date.
- Deterministic checks for unsupported claims (including refund methods), sensitive-data requests, policy conflicts, and escalation rules.
- Scenario changes clear prior decisions and drafts so results cannot be confused with new input.
- A human-review boundary with no send, refund, cancellation, or order-write operation.

## Workflow

```mermaid
flowchart LR
    A[Customer message] --> B[Intent classification]
    B --> C[Policy retrieval]
    B --> D[Read-only mock order lookup]
    C --> E[Python decision engine]
    D --> E
    E --> F[Evidence-bound draft]
    F --> G[Deterministic validation]
    G --> H[Optional Gemini rubric review]
    H --> I[Pending human review]
```

Python owns `ANSWER`, `ASK`, and `ESCALATE`, return eligibility, verified order facts, and deterministic validation. The model classifies and drafts only. Live calls use one bounded retry; if Gemini remains unavailable, the app offers a retry or an explicit Offline demo rerun of the same message.

## Run locally

Requires Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

Open the local URL printed by Streamlit. The app pins a high-contrast light theme for consistent text and control visibility. Without a Gemini key, it opens in **Offline demo** mode and makes no model calls.

To enable Live Gemini, set a key in the current shell before starting Streamlit:

```bash
export GEMINI_API_KEY="your-key"
streamlit run app.py
```

`GOOGLE_API_KEY` is also accepted. The default model is `gemini-2.5-flash`; set `GEMINI_MODEL` to use another supported model. The key is never shown in the interface and should not be committed. `.env` and Streamlit secrets files are ignored by Git.

## Run the checks

```bash
python -m pytest tests -q
python scripts/run_golden_suite.py --iterations 3
```

The offline golden suite records each case's intent, decision, evidence, draft, score, latency, and pass/fail status. Negative controls check that a fabricated 15-day return window and an instant-refund promise are rejected.

An optional live run uses Gemini for classification, drafting, and evaluation:

```bash
python scripts/run_golden_suite.py --iterations 3 --live --output data/gemini_live_results.json
```

That command makes up to 126 model calls. Review the output and your account's usage before running it. Token usage is recorded; cost is reported only when the selected model has a verified pricing basis in the runner.

## Validation evidence

| Check | Observed result |
| --- | --- |
| Automated tests | 37 passed |
| Offline golden suite | 14/14 in each of 3 runs; 100% decision stability |
| Negative controls | 2/2 rejected |
| Live scenario review | 7 distinct requests; `ANSWER`, `ASK`, and `ESCALATE` paths all exercised; see validation report |
| Latest Live regression | Hypothetical COD return (`ORD006`) → `ANSWER`, validation pass, 92/100 |
| Latest Live model usage | `gemini-2.5-flash`; 3 calls; 1,551 input and 241 output tokens |
| Latest Live draft latency | 15,718 ms |
| API cost | Not measured |

The Live scenarios are individual interactive checks, not a repeated Live accuracy estimate or full golden-suite result. Offline latency and rubric scores are reported separately and are not model performance claims. See [`docs/validation_report.md`](docs/validation_report.md) for methodology, failure/fix history, and limitations.

## Assignment materials

- Open **Brand & policy** in the app sidebar to browse the policy fixture and brand context. The linked source is the repository's `policy.json`; UrbanNest is fictional and the rules are assignment data, not a real retailer's terms.

- [Product intent document](docs/product_intent_document.md)
- [Fictional policy snapshot](data/policy_snapshot.md)
- [Validation report](docs/validation_report.md)
- [Six-minute walkthrough script](docs/loom_walkthrough.md)

**Loom recording:** Not recorded yet. The walkthrough script is included; add a real recording URL here after recording. No recording is claimed to exist.

## Data and policy boundaries

- `mock_orders.json` contains eight synthetic orders, each marked as mock data.
- `policy.json` and the snapshot under `data/` describe fictional UrbanNest rules; they are not published policies for a real store.
- An RTO is a failed delivery returning to the seller. It is distinct from a customer return after delivery.
- The evaluation date is fixed at `2026-12-17` to keep delivered-order cases reproducible.
- The app has no authentication or production integrations and must not be used with real customer data.

## Repository layout

```text
app.py                         Streamlit review interface
.streamlit/config.toml         Consistent light theme and accessible contrast
agent.py                       Offline and Gemini providers
decision_engine.py             Deterministic ANSWER / ASK / ESCALATE rules
evaluator.py                    Claim checks and weighted rubric
models.py                       Typed data contracts
order_store.py                  Read-only mock order lookup
policy_store.py                 Fictional policy retrieval
workflow.py                     End-to-end processing and review gate
policy.json                     Fictional policy source
mock_orders.json                Synthetic, read-only order fixtures
test_cases.json                 Golden cases and negative controls
requirements.txt                Runtime and test dependencies
data/                           Policy snapshot and offline run results
docs/                           Product intent, validation, walkthrough
scripts/run_golden_suite.py     Repeatable offline or live suite runner
tests/                          Unit and Streamlit workflow tests
```
