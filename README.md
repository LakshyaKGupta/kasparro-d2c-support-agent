# Kasparro D2C Support Agent

An accuracy-first support triage and reply-drafting MVP for the Kasparro AI Product Manager assignment. The demo uses **UrbanNest**, a fictional Indian home and lifestyle brand, and synthetic order data.

The system checks a customer message against a small policy snapshot and read-only mock order data, makes a deterministic `ANSWER`, `ASK`, or `ESCALATE` decision, drafts a response, validates its claims, and leaves it for human review. It never sends a message or changes an order.

## What this demonstrates

- Groq-first Live intent classification and evidence-bound drafting, Gemini compatibility, and an explicitly labeled offline demo mode.
- Python-owned policy decisions; neither model provider can approve a return or choose the final action.
- Traceable policy evidence and order facts from local JSON sources.
- A browsable **Brand & policy** page with the fictional brand context, every policy rule, source link, and retrieval date.
- Deterministic checks for unsupported claims (including refund methods), sensitive-data requests, policy conflicts, and escalation rules.
- Customer-facing RTO wording explains failed delivery plainly and asks whether the customer wants next steps checked, without implying a human was already notified.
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
    G --> H[Live provider judge]
    H --> I[Pending human review]
```

Python owns `ANSWER`, `ASK`, and `ESCALATE`, return eligibility, verified order facts, deterministic claim checks, and the final pass/fail gate. Live mode prefers Groq when `GROQ_API_KEY` is configured and otherwise uses Gemini. The LLM classifies and drafts, then supplies a structured evidence judgment; code recomputes the final score and blocks inconsistent or failing judge results. On provider failure the app creates no draft and offers retry or an explicit Offline demo rerun of the same message.

## Run locally

Requires Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

Open the local URL printed by Streamlit. The app pins a high-contrast light theme for consistent text and control visibility. It defaults to **Live (Groq)** when a Groq key is configured, **Live (Gemini)** when only a Gemini key is configured, and **Offline demo** when no key is configured. You can switch modes in the sidebar.

To configure credentials locally, copy the example file and add your own key values:

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# Edit .streamlit/secrets.toml on your machine
streamlit run app.py
```

The example contains blank Groq and Gemini entries. The real `secrets.toml` is local-only and excluded by `.gitignore`.

Groq defaults to `openai/gpt-oss-20b`; set `GROQ_MODEL` to choose another active Groq model. If both keys are present, choose either provider in the sidebar; Groq is selected by default. Gemini defaults to `gemini-3.5-flash-lite`. Keys are never shown in the interface and must not be committed. The local `secrets.toml` is ignored by Git; only the empty `.example` template is tracked.

## Run the checks

```bash
python -m pytest tests -q
python scripts/run_golden_suite.py --iterations 3
```

The offline golden suite records each case's intent, decision, evidence, draft, score, latency, and pass/fail status. Negative controls check that a fabricated 15-day return window and an instant-refund promise are rejected.

The golden-suite runner's optional `--live` mode currently uses Gemini; the Streamlit app supports both Groq and Gemini:

```bash
python scripts/run_golden_suite.py --iterations 3 --live --output data/gemini_live_results.json
```

That command can make up to 165 Gemini calls (18 cases × 3 runs × classification, drafting, and judge; plus 3 judge-calibration examples), in addition to retry attempts. It records provider errors and continues so the report is still written. Review your account's usage before running it.

## Validation evidence

| Check | Observed result |
| --- | --- |
| Offline golden suite | 18/18 in each of 3 runs; 100% intent and decision accuracy and stability |
| Automated tests | 76 passed after Groq logic regressions; see validation report |
| Groq Live smoke cases | TC01 96/100; TC02 86/100; TC04–TC06 96/100 after fixes; RTO-as-return TC16 86/100 |
| Negative controls | 2/2 rejected |
| Offline fallback | RTO return request produced the corrected RTO explanation, passed checks, and stayed pending human review |

The Groq results are smoke cases rather than full-suite accuracy or repeatability evidence. The validation report records provider-specific evaluation details and offline measurement boundaries. Offline latency and rubric scores are not model-performance claims.

## Assignment materials

- Open **Brand & policy** in the app sidebar to browse the policy fixture and brand context. The linked source is the repository's `policy.json`; UrbanNest is fictional and the rules are assignment data, not a real retailer's terms.

- [Product intent document](docs/product_intent_document.md)
- [Product intent document, Word format](docs/product_intent_document.docx)
- [Fictional policy snapshot](data/policy_snapshot.md)
- [Validation report](docs/validation_report.md)
- [Six-minute walkthrough script](docs/loom_walkthrough.md)

**Loom recording:** Not recorded yet. The walkthrough script is included; add a real recording URL here after recording. No recording is claimed to exist.

**Coding-agent session:** No shareable session link is included. The repository source and validation artifacts are the reviewable implementation record; add a sanitized session link separately if required.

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
agent.py                       Offline, Groq, and Gemini providers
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
