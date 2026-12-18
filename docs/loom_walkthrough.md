# Loom Walkthrough Script (6 minutes)

The author records and shares the Loom. Do not show the local secrets file, terminal environment, or any API key while recording.

| Time | Demo |
| --- | --- |
| 0:00–0:35 | Introduce the assignment: one customer message becomes an answer, ask, or escalation with a draft. State that UrbanNest and all orders are fictional and nothing is sent. |
| 0:35–1:05 | Show the Brand & policy page and explain that retrieval searches the local policy snapshot, with source and retrieval date. |
| 1:05–2:05 | In Live (Groq), run “Where is my order ORD001?” Show the tracking classification, order facts, shipping evidence, customer draft, validator PASS, and pending human review. |
| 2:05–3:05 | Run TC16: “I want to return my parcel. ORD003”. Explain that RTO is a failed delivery returning to the seller, not a customer return after receiving an item. Show the revised customer-facing draft and its validation score. |
| 3:05–4:05 | Show the intent, draft, and judge prompts in `agent.py` without opening secrets. Explain that Python owns the action and final gate; the selected LLM only classifies, words the draft, and judges against supplied evidence. |
| 4:05–5:05 | Show the negative controls in the validation report: an invented 15-day return window and an instant-refund promise were both rejected. Briefly show the three-run Offline results (18/18 per run) and state that these are deterministic results, not Live model results. |
| 5:05–6:00 | Disclose that Gemini returned HTTP 429; show the recorded error/recovery evidence if it cannot be reproduced. State Groq passed two smoke cases but has not had a full repeated suite. Mark a draft reviewed locally and confirm it remains unsent. |

Use the sample scenarios from the app rather than typing real customer data. The local test confirms the app works without a key in Offline mode. Do not claim Gemini passed or that Groq has 100% accuracy; neither statement is supported by the recorded runs.
