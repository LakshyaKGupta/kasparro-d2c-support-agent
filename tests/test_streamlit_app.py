from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def select_offline(app):
    app.radio[1].set_value("Offline demo").run()


def test_streamlit_app_runs_offline_demo_without_exceptions():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    select_offline(app)
    assert not app.exception
    assert [item.label for item in app.text_area] == ["Customer message"]
    assert app.button[0].label == "Analyze and draft"

    app.text_area[0].set_value("Where is my order ORD001?")
    app.button[0].click().run()

    assert not app.exception
    draft_blocks = [
        item.value for item in app.markdown if 'aria-label="Customer-facing draft"' in item.value
    ]
    assert len(draft_blocks) == 1
    assert "ORD001" in draft_blocks[0]
    assert "Pending human review" in [item.value for item in app.success]
    assert [button.label for button in app.button] == ["Analyze and draft", "Mark reviewed — do not send"]
    app.button[1].click().run()
    assert not app.exception
    assert any("Reviewed locally. No customer communication was sent." in item.value for item in app.info)


def test_brand_policy_page_shows_context_and_public_policy_source():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.radio[0].set_value("Brand & policy").run()

    assert not app.exception
    assert any("fictional Indian home and lifestyle retailer" in item.value for item in app.markdown)
    assert len(app.expander) == 9
    assert any(
        "github.com/LakshyaKGupta/kasparro-d2c-support-agent/blob/main/policy.json" in item.value
        for item in app.markdown
    )


def test_provider_error_can_reprocess_same_message_offline():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.session_state["workflow_error"] = "Gemini is temporarily unavailable (HTTP 503)."
    app.session_state["customer_message"] = "Where is my order ORD001?"
    app.run()

    recovery = next(button for button in app.button if button.label == "Use Offline demo")
    recovery.click().run()

    assert not app.exception
    assert any("Pending human review" in item.value for item in app.success)
    assert "Where is my order ORD001?" in [item.value for item in app.text_area]


def test_changing_sample_replaces_customer_message_and_order_number():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.selectbox[0].set_value("Return within 7 days").run()

    assert app.text_area[0].value == "I received my lamp yesterday and want to return it. ORD004"
    assert app.text_input[0].value == ""


def test_changing_sample_replaces_message_and_clears_previous_result():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    select_offline(app)
    app.text_area[0].set_value("Where is my order ORD001?")
    app.button[0].click().run()
    assert any('aria-label="Customer-facing draft"' in item.value for item in app.markdown)

    app.selectbox[0].set_value("Return within 7 days").run()

    assert app.text_area[0].value == "I received my lamp yesterday and want to return it. ORD004"
    assert not any('aria-label="Customer-facing draft"' in item.value for item in app.markdown)


def test_order_tool_error_does_not_offer_unrelated_offline_recovery():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.session_state["workflow_error"] = "Mock order lookup failed. No draft was created."
    app.session_state["workflow_error_kind"] = "order_lookup"
    app.run()

    assert not app.exception
    assert any("Mock order lookup failed" in item.value for item in app.error)
    assert "Retry analysis" in [button.label for button in app.button]
    assert "Use Offline demo" not in [button.label for button in app.button]


def test_missing_information_and_judge_feedback_are_visible():
    from workflow import process_message

    result = process_message("??")
    result.validation.feedback = "The wording is concise and evidence-bound."
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    app.session_state["workflow_result"] = result
    app.run()

    assert not app.exception
    assert any("Clarify what you need help with" in item.value for item in app.info)
    assert any("Evaluator feedback" in item.value for item in app.info)
    assert any("Verified decision facts" in item.value for item in app.markdown)
    assert any("Assumptions" in item.value for item in app.markdown)


def test_missing_order_number_says_lookup_was_not_performed():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    select_offline(app)
    app.text_area[0].set_value("I want to return it, but I can't find the order number.")
    app.button[0].click().run()

    assert not app.exception
    assert any("No order lookup ran" in item.value for item in app.info)
    assert any("Share the order number" in item.value for item in app.info)


def test_unknown_order_number_says_it_was_not_found():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    select_offline(app)
    app.text_area[0].set_value("Where is my order ORD999?")
    app.button[0].click().run()

    assert not app.exception
    assert any("ORD999 was not found" in item.value for item in app.info)
