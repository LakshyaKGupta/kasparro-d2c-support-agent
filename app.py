"""Streamlit review console for the UrbanNest support-agent assignment."""

import json
import os
from html import escape
from pathlib import Path

import streamlit as st

from agent import GeminiProvider, GroqProvider, OfflineProvider, provider_failure_message
from models import Action
from order_store import OrderStore, OrderStoreError
from policy_store import PolicyStore
from workflow import WorkflowResult, process_message

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="UrbanNest Support Review", page_icon="▦", layout="wide")


def read_api_key(name: str) -> str | None:
    key = os.getenv(name)
    if name == "GEMINI_API_KEY":
        key = key or os.getenv("GOOGLE_API_KEY")
    if key:
        return key
    try:
        key = st.secrets.get(name)
        if name == "GEMINI_API_KEY":
            key = key or st.secrets.get("GOOGLE_API_KEY")
        return key
    except (FileNotFoundError, AttributeError):
        return None


def load_cases() -> dict:
    return json.loads((ROOT / "test_cases.json").read_text(encoding="utf-8"))


def select_offline_recovery() -> None:
    """Switch providers before Streamlit instantiates the radio on rerun."""
    st.session_state["processing_mode"] = "Offline demo"
    st.session_state["run_offline_request"] = True


st.markdown(
    """
    <style>
    :root { color-scheme: light; }
    .block-container { max-width: 1180px; padding: 1.75rem 2rem 3rem; }
    [data-testid="stAppViewContainer"] { background: #f7f7f4; color: #1e2c25; }
    [data-testid="stHeader"] { background: transparent; }
    .stApp, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
    .stApp label, .stApp p, .stApp [data-testid="stCaptionContainer"] {
        color: #1e2c25;
    }
    .stApp [data-testid="stCaptionContainer"] { color: #526158; }
    div[data-baseweb="input"] input,
    div[data-baseweb="textarea"] textarea,
    div[data-baseweb="select"] > div {
        background: #fff !important;
        color: #1e2c25 !important;
        border-color: #b8c5bc !important;
    }
    div[data-baseweb="textarea"] textarea::placeholder,
    div[data-baseweb="input"] input::placeholder { color: #65746a !important; opacity: 1; }
    .stApp button[kind="primary"],
    .stApp button[kind="primary"] *,
    .stApp [data-testid="stFormSubmitButton"] button,
    .stApp [data-testid="stFormSubmitButton"] button * { color: #fff !important; }
    div[data-testid="stMetric"] {
        background: #fff; border: 1px solid #dce4de; padding: 1rem; border-radius: 12px;
    }
    .notice {
        background: #edf3ee; border: 1px solid #c7d7cb; border-radius: 10px;
        padding: .8rem 1rem; color: #294b3c; line-height: 1.55;
    }
    .draft-text {
        background: #fff; border: 1px solid #dce4de; border-radius: 12px;
        padding: 1rem 1.1rem; color: #1e2c25; line-height: 1.65;
        white-space: pre-wrap; overflow-wrap: anywhere;
    }
    :focus-visible { outline: 3px solid #315b49 !important; outline-offset: 2px; }
    @media (max-width: 640px) {
        .block-container { padding: 1.25rem 1rem 2rem; }
        h1 { font-size: 2rem !important; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

groq_api_key = read_api_key("GROQ_API_KEY")
gemini_api_key = read_api_key("GEMINI_API_KEY")
api_key = groq_api_key or gemini_api_key
case_file = load_cases()
case_by_name = {case["scenario"]: case for case in case_file["cases"]}
sample_options = ["Custom message", *case_by_name.keys()]

with st.sidebar:
    st.markdown("### Workspace")
    page = st.radio("Page", ["Support review", "Brand & policy"], label_visibility="collapsed")
    mode_options = ["Offline demo"]
    if gemini_api_key:
        mode_options.insert(0, "Live (Gemini)")
    if groq_api_key:
        mode_options.insert(0, "Live (Groq)")
    preferred_mode = "Live (Groq)" if groq_api_key else "Live (Gemini)" if gemini_api_key else "Offline demo"
    mode = st.radio("Processing mode", mode_options, index=mode_options.index(preferred_mode), key="processing_mode")
    if mode == "Offline demo":
        st.info("Deterministic classifier and draft templates are active. No LLM call is made.")
        if not api_key:
            st.caption("To enable Live mode, set GROQ_API_KEY or GEMINI_API_KEY and restart the app.")
    else:
        if mode == "Live (Groq)":
            st.caption(f"Provider: Groq · Model: {os.getenv('GROQ_MODEL', 'openai/gpt-oss-20b')}")
        else:
            st.caption(f"Provider: Gemini · Model: {os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite')}")
    st.divider()
    st.markdown("### Assignment assumptions")
    st.caption("High-value review threshold: ₹10,000")
    st.caption("Evaluation date: 17 Dec 2026")
    st.caption("Policy snapshot: fictional, created 17 Dec 2026")

if page == "Brand & policy":
    st.title("About UrbanNest")
    policies = PolicyStore.from_file(ROOT / "policy.json")
    st.write(
        "UrbanNest is a fictional Indian home and lifestyle retailer created for this assignment. "
        "This page makes the demo brand context and the exact policy fixture used by the support agent visible."
    )
    st.markdown("### Policy library")
    st.caption("These are assignment rules for a fictional brand, not terms from a real store.")
    for policy in policies.all_evidence():
        with st.expander(policy["name"], expanded=False):
            st.write(policy["text"])
            st.markdown(
                f"Source: [{policy['source_id']} — policy file]({policy['source_url']})  \n"
                f"Retrieved: {policy['retrieved_at']}"
            )
    st.stop()

st.title("Draft review")
st.caption("Evidence-backed customer support drafts. Every outcome stays in this review workspace.")
st.markdown(
    '<div class="notice"><strong>Demo workspace</strong> · Mock orders and fictional policy only · Nothing is sent and no order is changed</div>',
    unsafe_allow_html=True,
)

selected_sample = st.selectbox("Load a sample scenario", sample_options)
current_case = case_by_name.get(selected_sample)
current_message = current_case["message"] if current_case else ""
current_order = current_case.get("order_id", "") if current_case else ""
if st.session_state.get("last_sample") != selected_sample:
    if "last_sample" in st.session_state:
        st.session_state.pop("workflow_result", None)
        st.session_state.pop("workflow_error", None)
        st.session_state["review_marked"] = False
    st.session_state["customer_message"] = current_message
    st.session_state["order_number"] = current_order or ""
    st.session_state["last_sample"] = selected_sample

with st.form("support_request", clear_on_submit=False):
    message = st.text_area(
        "Customer message",
        key="customer_message",
        height=125,
        placeholder="Paste the customer's message here…",
    )
    order_id = st.text_input(
        "Order number (optional)",
        key="order_number",
        placeholder="e.g. ORD004",
        help="The message may also include an order number. Conflicting IDs require clarification.",
    )
    submitted = st.form_submit_button("Analyze and draft", type="primary", use_container_width=True)

retry_requested = st.session_state.pop("retry_live_request", False)
offline_requested = st.session_state.pop("run_offline_request", False)
should_process = submitted or retry_requested or offline_requested
if retry_requested or offline_requested:
    message = st.session_state.get("customer_message", message)
    order_id = st.session_state.get("order_number", order_id)

if should_process:
    if not message.strip():
        st.error("Enter a customer message to continue.")
    else:
        try:
            provider = GroqProvider(api_key=groq_api_key) if mode == "Live (Groq)" else (
                GeminiProvider(api_key=gemini_api_key) if mode == "Live (Gemini)" else OfflineProvider()
            )
            orders = OrderStore.from_file(ROOT / "mock_orders.json")
            policies = PolicyStore.from_file(ROOT / "policy.json")
            st.session_state["workflow_result"] = process_message(
                message=message.strip(),
                provided_order_id=order_id or None,
                order_store=orders,
                policy_store=policies,
                provider=provider,
                use_gemini_judge=(mode == "Live"),
                policy_overrides=(current_case or {}).get("policy_overrides"),
            )
            st.session_state["review_marked"] = False
            st.session_state.pop("workflow_error", None)
            st.session_state.pop("workflow_error_kind", None)
        except OrderStoreError:
            st.session_state.pop("workflow_result", None)
            st.session_state["workflow_error"] = (
                "Mock order lookup failed. No draft was created. Check the local order fixture and retry."
            )
            st.session_state["workflow_error_kind"] = "order_lookup"
        except Exception as exc:
            st.session_state.pop("workflow_result", None)
            st.session_state["workflow_error"] = provider_failure_message(exc)
            st.session_state["workflow_error_kind"] = "provider"

if st.session_state.get("workflow_error"):
    st.error(st.session_state["workflow_error"])
    if st.session_state.get("workflow_error_kind") == "order_lookup":
        if st.button("Retry analysis", use_container_width=True):
            st.session_state["retry_live_request"] = True
            st.rerun()
    else:
        retry_col, offline_col = st.columns(2)
        if mode.startswith("Live (") and api_key:
            if retry_col.button("Retry Live request", use_container_width=True):
                st.session_state["retry_live_request"] = True
                st.rerun()
        offline_col.button(
            "Use Offline demo",
            use_container_width=True,
            on_click=select_offline_recovery,
        )

result: WorkflowResult | None = st.session_state.get("workflow_result")
if result:
    st.divider()
    left, right = st.columns([1.05, 1.2], gap="large")
    with left:
        st.markdown("#### Decision and verified context")
        decision_color = {
            Action.ANSWER: "🟢",
            Action.ASK: "🟡",
            Action.ESCALATE: "🔴",
        }[result.decision.action]
        st.subheader(f"{decision_color} {result.decision.action.value}")
        st.caption(result.decision.reason)
        st.markdown("**Verified decision facts**")
        if result.decision.facts:
            st.json(result.decision.facts)
        else:
            st.caption("No order facts were used for this decision.")
        st.markdown("**Assumptions**")
        if result.decision.assumptions:
            for assumption in result.decision.assumptions:
                st.write(f"- {assumption}")
        else:
            st.caption("None recorded.")
        st.metric("Intent", result.classification.intent.value.replace("_", " ").title())
        st.metric("Classifier confidence", f"{result.classification.confidence:.0%}")
        if result.classification.missing_information:
            st.markdown("**Missing information**")
            for item in result.classification.missing_information:
                st.info(item)
        if result.order:
            st.markdown("**Mock order lookup**")
            st.json({
                "order_id": result.order.order_id,
                "payment_method": result.order.payment_method,
                "order_status": result.order.order_status,
                "tracking_status": result.order.tracking_status,
                "delivery_date": result.order.delivery_date,
                "amount": f"₹{result.order.amount:,}",
                "refund_status": result.order.refund_status,
                "refund_method": result.order.refund_method,
                "mock_data": result.order.mock_data,
            })
        elif result.classification.intent.value not in {"policy_inquiry", "complaint_escalation"}:
            if result.classification.order_id:
                st.info(f"Mock order {result.classification.order_id} was not found in the order records.")
            else:
                st.info("No order lookup ran because no order number was provided.")

    with right:
        st.markdown("#### Policy evidence")
        if result.evidence:
            for evidence in result.evidence:
                with st.expander(f"{evidence['name']} · {evidence['policy_id']}", expanded=True):
                    st.write(evidence["text"])
                    st.markdown(
                        f"Source: [{evidence['source_id']} — policy file]({evidence['source_url']})  \n"
                        f"Retrieved: {evidence['retrieved_at']}"
                    )
        else:
            st.warning("No supporting policy passage was found for this question.")

    st.markdown("#### Draft reply")
    st.markdown(
        f'<div class="draft-text" role="region" aria-label="Customer-facing draft">{escape(result.draft.draft)}</div>',
        unsafe_allow_html=True,
    )
    st.caption("This is a draft for review. It has not been sent.")

    metric_cols = st.columns(4)
    metric_cols[0].metric("Validation", "PASS" if result.validation.passed else "BLOCKED")
    metric_cols[1].metric("Weighted score", f"{result.validation.overall_score}/100")
    metric_cols[2].metric("Draft latency", f"{result.latency_ms:.0f} ms")
    if result.usage:
        metric_cols[3].metric(f"{result.provider_name.title()} calls", str(result.usage.get("calls", 0)))
        st.caption(
            f"Token usage: {result.usage.get('prompt_tokens', 0)} input · "
            f"{result.usage.get('output_tokens', 0)} output · "
            f"{result.usage.get('thinking_tokens', 0)} thinking · provider: {result.provider_name}"
        )
    else:
        metric_cols[3].metric("Processing mode", "Offline demo")
        st.caption("Offline metrics do not include provider tokens or API cost.")

    if result.validation.issues:
        st.error("Validation issues prevent review approval.")
        for issue in result.validation.issues:
            st.write(f"- {issue}")
    else:
        st.success(result.review_status)
    if result.validation.feedback:
        st.info(f"Evaluator feedback: {result.validation.feedback}")
    if result.validation.llm_judge_scores:
        st.caption(
            f"LLM judge raw score: {result.validation.llm_judge_overall_score}/100 · "
            f"{'PASS' if result.validation.llm_judge_passed else 'FAIL'}. "
            "The final score uses the code-checked decision dimension."
        )

    if result.decision.action is Action.ESCALATE:
        for flag in result.decision.flags:
            st.warning(flag)

    with st.expander("Deterministic checks and rubric", expanded=False):
        st.json({
            "unsupported_claims": result.validation.unsupported_claims,
            "fabricated_policy": result.validation.fabricated_policy,
            "overpromises": result.validation.overpromises,
            "decision_correct": result.validation.decision_correct,
            "sensitive_information_request": result.validation.sensitive_information_request,
            "scores": result.validation.scores,
            "evaluator": result.validation.evaluator,
        })

    if result.validation.passed and not st.session_state.get("review_marked"):
        if st.button("Mark reviewed — do not send", type="secondary"):
            st.session_state["review_marked"] = True
            st.rerun()
    if st.session_state.get("review_marked"):
        st.info("Reviewed locally. No customer communication was sent.")

st.divider()
st.caption("UrbanNest is fictional. All customer/order data in this demonstration is synthetic.")
