"""Case list and case detail. Managers also move approved cases to Closed here (step 4)."""
import pandas as pd
import streamlit as st

import service
import ui
from views import audit

NEXT = {  # status: (next status, button, message)
    "APPROVED": ("IN_PROGRESS", "▶ Start work", "Work has started."),
    "REJECTED": ("IN_PROGRESS", "▶ Start manual handling", "Manual handling has started."),
    "IN_PROGRESS": ("RESOLVED", "✓ Mark as resolved", "The case is resolved."),
    "RESOLVED": ("CLOSED", "■ Close case", "The case is closed. The full history is below.")}
INTRO = {"FRONTLINE_AGENT": "The cases you submitted.", "COMPLIANCE_VIEWER": "Read-only. Customer data is masked and your access is logged."}


def progress(case_id, user, target, done):
    comment = st.session_state.get(f"progress_{case_id}_{target}", "")
    ui.run_action(service.change_status, case_id, user, target, comment, case_id=case_id, new_status=target, success=done)
    st.session_state["open_case"] = case_id


def render(user):
    st.header("Cases")
    st.caption(INTRO.get(user["role"], "All cases."))
    cases = ui.cases_for(user)
    if not cases:
        st.info("No cases yet. They appear here after feedback is submitted.")
        return
    by_id = {c["case_id"]: c for c in cases}
    wanted = st.session_state.get("open_case") or st.session_state.get("tracked", (None,))[0]
    case_id = st.selectbox("Open a case", by_id, index=list(by_id).index(wanted) if wanted in by_id else 0,
                           format_func=lambda i: f"{i} · {ui.status_text(by_id[i]['status'])} · {by_id[i]['category'] or 'No category'}")
    st.session_state["open_case"] = case_id
    detail_tab, list_tab = st.tabs(["Selected case", f"All {len(cases)} cases"])
    with detail_tab:
        show_case(case_id, user)
    with list_tab:
        show_list(cases)


def show_list(cases):
    frame = pd.DataFrame(cases)
    st.dataframe(pd.DataFrame({
        "Case": frame.case_id, "Priority": frame.priority.map(ui.priority_text), "Status": frame.status.map(ui.status_text),
        "Category": frame.category.fillna("Not set"), "Team": frame.assigned_team.fillna("Not assigned"),
        "SLA": ["Not applicable" if pd.isna(b) or s == "INVALID" else "⏰ Late" if b else "On time" for b, s in zip(frame.sla_breached, frame.status)],
        "Received (UTC)": frame.created_at.map(lambda t: f"{t:%d %b %Y, %H:%M}")}), hide_index=True, use_container_width=True)


def show_case(case_id, user):
    detail = ui.detail_for(case_id, user)
    case, masked = detail["case"], user["role"] == "COMPLIANCE_VIEWER"
    ui.track(case_id, case["status"])
    ui.badges(case)
    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.subheader("📋 The case")
            ui.message("Customer message" + (" (masked)" if masked else ""), case["text_snippet"] if masked else case["text"])
            ui.field("Customer", case["customer_id"])
            ui.field("Team", case["assigned_team"])
        if case["status"] != "INVALID":
            ui.score_card(case)
    with right:
        if case["status"] == "INVALID":
            st.warning("**This request was not accepted.** " + (case["invalid_reason"] or "").replace("$", "\\$"))
        else:
            ui.recommendation_card(case["ai_summary_snippet" if masked else "ai_summary"], case["ai_suggested_action"],
                                   case["ai_suggested_team"], ui.cited_ids(case), case["ai_confidence"])
        next_action(case, user)
    st.subheader("History")
    audit.table(detail["audit"], show_case_id=False)


def next_action(case, user):
    permissions, status = service.PERMISSIONS[user["role"]], case["status"]
    if status == "PENDING_APPROVAL":
        st.info("Waiting for a manager's decision. Managers decide on the Approvals page.")
    elif status in NEXT and "progress" in permissions:
        target, button, done = NEXT[status]
        signoff = target == "CLOSED" and case["priority"] == "P1"
        with st.container(border=True):
            st.subheader("Next step")
            st.text_input("Sign-off comment (required for P1)" if signoff else "Comment (optional)", key=f"progress_{case['case_id']}_{target}")
            st.button(button, type="primary", on_click=progress, args=(case["case_id"], user, target, done))
