"""Step 3: the manager approval gate."""
import streamlit as st

import service
import ui


def decide(action, case_id, user, new_status):
    comment = st.session_state.get(f"decision_{case_id}", "")
    done = "approved. Start the work below." if new_status == "APPROVED" else "rejected. It can now be handled manually."
    if ui.run_action(action, case_id, user, comment, case_id=case_id, new_status=new_status, success=f"Case {case_id} {done}"):
        st.session_state["open_case"] = case_id
        st.session_state[f"page_{st.session_state['role']}"] = "Cases"


def let_ai_try(case_id):
    """Run the real approve function as the AI. The service refuses it and writes the attempt to the audit log."""
    try:
        service.approve_case(case_id, service.SYSTEM_USER, "")
        ui.flash("error", "Unexpected: the AI was able to approve this case.")
    except service.PermissionDenied:
        ui.flash("info", "⛔ Refused. The AI tried to approve this case and was blocked. The attempt is now in the audit log.")
    except Exception as error:
        ui.flash("error", ui.error_text(error))
    ui.refresh()


def render(user):
    st.header("Approvals")
    st.caption("The AI recommends. You decide.")
    waiting = [c for c in ui.cases_for(user) if c["status"] == "PENDING_APPROVAL"]
    if not waiting:
        st.success("Nothing is waiting for your decision.")
        return
    waiting.sort(key=lambda c: (c["priority"], c["created_at"]))
    by_id = {c["case_id"]: c for c in waiting}
    tracked = st.session_state.get("tracked", (None,))[0]
    case_id = st.selectbox(f"Waiting for a decision ({len(waiting)})", by_id, index=list(by_id).index(tracked) if tracked in by_id else 0,
                           format_func=lambda i: f"{ui.priority_text(by_id[i]['priority'])} · {by_id[i]['category']} · {i}")
    case = by_id[case_id]
    ui.track(case_id, case["status"])

    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.subheader("📋 The case")
            ui.badges(case)
            ui.message("Customer message", case["text"])
            a, b = st.columns(2)
            with a:
                ui.field("Category", case["category"])
                ui.field("Customer", case["customer_id"])
            with b:
                ui.field("Channel", case["channel"])
                ui.field("Resolve by", f"{case['sla_due_at']:%d %b, %H:%M} UTC")
        ui.score_card(case)
    with right:
        ui.recommendation_card(case["ai_summary"], case["ai_suggested_action"], case["ai_suggested_team"], ui.cited_ids(case), case["ai_confidence"])
        with st.container(border=True):
            st.subheader("Your decision")
            own = case["submitted_by"] == user["user_id"]
            if own:
                st.warning("You submitted this case, so someone else must decide. Switch to Manager One to continue.")
            st.text_input("Comment (needed to reject)", key=f"decision_{case_id}", disabled=own)
            yes, no = st.columns(2)
            yes.button("✓ Approve", type="primary", use_container_width=True, disabled=own, on_click=decide,
                       args=(service.approve_case, case_id, user, "APPROVED"))
            no.button("✕ Reject", use_container_width=True, disabled=own, on_click=decide, args=(service.reject_case, case_id, user, "REJECTED"))
        with st.container(border=True):
            st.subheader("🔒 The AI cannot act on its own")
            st.markdown("It can read the message and draft a suggestion. It cannot approve, pay, block a card or close a case.")
            st.button("Test it: let the AI try to approve", on_click=let_ai_try, args=(case_id,))
