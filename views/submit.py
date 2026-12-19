"""Step 1 and 2: submit a message and see the AI analysis."""
import streamlit as st

import agent
import service
import ui
from samples import SAMPLES

OWN = "✏️ Write my own message"


def render(user):
    st.header("Submit feedback")
    st.caption("Choose a sample or write your own. The analysis usually takes 5 to 15 seconds.")
    choice = st.selectbox("Message", [*SAMPLES, OWN])
    sample = SAMPLES.get(choice, {})
    form(user, choice, sample)
    result = st.session_state.get("last_result")
    if result:
        show_result(result)


def form(user, choice, sample):
    people = {c["customer_id"]: f"{c['customer_id']} · {c['masked_name']} · {c['segment']}" for c in ui.customers()}
    items = {p["product_id"]: p["product_name"] for p in ui.products()}
    errors = st.session_state.get("form_errors", {})

    def pick(column, label, options, field, names=None):
        options = list(options)
        start = options.index(sample[field]) if sample.get(field) in options else 0
        value = column.selectbox(label, options, index=start, key=f"{field}_{choice}", format_func=lambda o: (names or {}).get(o, o))
        if field in errors:
            column.error(errors[field])
        return value

    with st.form("submit_form"):
        left, middle, right = st.columns(3)
        customer = pick(left, "Customer", people, "customer_id", people)
        product = pick(middle, "Product", items, "product_id", items)
        channel = pick(right, "Channel", service.CHANNELS, "channel")
        text = st.text_area("Customer message", value=sample.get("text", ""), height=130, max_chars=2000, key=f"text_{choice}")
        if "text" in errors:
            st.error(errors["text"])
        sent = st.form_submit_button("Submit and analyse", type="primary")
    if not sent:
        return
    st.session_state.pop("last_result", None)
    st.session_state["form_errors"] = {}
    try:
        with st.spinner("Removing sensitive data, scoring the case and drafting a recovery step..."):
            result = service.submit_case(user, customer, product, channel, text)
    except service.ValidationFailed as error:
        st.session_state["form_errors"] = error.errors
    except Exception as error:
        st.error(ui.error_text(error))
        return
    else:
        st.session_state["last_result"] = {**result, "original": text.strip()}      # original stays in this browser session
        ui.track(result["case_id"], result["status"])
    ui.refresh()
    st.rerun()


def show_result(result):
    st.divider()
    st.header(f"AI analysis · {result['case_id']}")
    ui.badges(result)
    if result["status"] == "INVALID":
        st.warning("**This request was not accepted.** " + result["invalid_reason"].replace("$", "\\$"))
        st.markdown("**What to do instead:** describe the customer's banking issue in plain words, such as a fee, a card, a loan, "
                    "the app or a branch visit. For anything urgent, contact your Service Manager.")
        return
    if result["status"] == "PENDING_APPROVAL":
        st.info("**Next:** a Service Manager must approve the recommendation. Nothing happens for the customer until then.")
    elif result["status"] == "IN_PROGRESS":
        st.success(f"Low-risk case sent to the {result['assigned_team']}. No approval is needed.")

    hidden = agent.redact(result["original"])
    with st.container(border=True):
        st.subheader("Sensitive data removed")
        before, after = st.columns(2)
        with before:
            ui.message("What you typed (only on this screen)", result["original"])
        with after:
            ui.message("What is saved and sent to the AI", hidden)
        count = hidden.count("[NUMBER]") + hidden.count("[EMAIL]")
        st.caption(f"{count} card, phone, account or email detail(s) removed." if count else "No card, phone, account or email details found.")

    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.subheader("Category")
            st.markdown(f"**{result['category']}** · {result['category_confidence']:.0%} sure")
            st.caption("Low confidence: a person must check the category." if result["needs_human_review"]
                       else "Sorted by a model trained on past feedback.")
        ui.score_card(result)
    with right:
        ai = result["ai"]
        ui.recommendation_card(ai["summary"], ai["suggested_action"], ai["suggested_team"], ai["cited_articles"], ai["confidence"])
