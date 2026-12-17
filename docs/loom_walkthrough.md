# Loom Walkthrough Script (6 minutes)

Record the running app and source code. The project does not create a Loom recording or publish it.

| Time | Demo |
| --- | --- |
| 0:00–0:40 | State the problem and the accuracy-first objective. Point out that UrbanNest and all order data are fictional. |
| 0:40–1:30 | Show the architecture: Gemini classifier/drafter, JSON policy and orders, deterministic decision engine, evaluator, human-review boundary. |
| 1:30–2:40 | Run “Return within 7 days.” Show ORD004, the delivery date calculation, exact return evidence, draft, and score. |
| 2:40–3:40 | Run “COD order in RTO.” Show ORD003 and explain why an RTO is not a customer return. |
| 3:40–4:40 | Run one negative control in the validation report. Show the 15-day return claim or instant-refund promise being rejected. |
| 4:40–5:40 | Show the 14-case golden suite, three repeat runs, weighted rubric, and honest offline/API measurement status. |
| 5:40–6:20 | Explain the classifier failure and phrase-matching fix documented in the report. Mark a draft reviewed locally and show it remains unsent. |

Before recording, add a Gemini API key if demonstrating live model calls. Otherwise label the shown path “offline deterministic demo.” Add the resulting Loom link to the README before submission.
