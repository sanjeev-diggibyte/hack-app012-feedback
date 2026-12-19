"""APP-012 Feedback Action Management: page shell, role switcher and navigation.
Screens are in views/, shared look and feel in ui.py, and every rule in service.py."""
import streamlit as st

import ui
from views import approvals, audit, cases, dashboard, submit

st.set_page_config(page_title="Feedback Action Management", page_icon="🏦", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)

ROLES = {  # name on screen: (user in app_users, pages)
    "Customer / Agent One": ("agent1", {"Submit feedback": submit.render, "Cases": cases.render}),
    "Manager One": ("manager1", {"Approvals": approvals.render, "Cases": cases.render, "Dashboard": dashboard.render}),
    "Compliance": ("compliance1", {"Audit log": audit.render, "Cases": cases.render}),
    "Operational BI": ("bi1", {"Dashboard": dashboard.render})}
# Who acts at each workflow step, and on which page (None: the app does it)
STEP_OWNER = [("Customer / Agent One", "Submit feedback"), None, ("Manager One", "Approvals"),
              ("Manager One", "Cases"), ("Compliance", "Audit log")]


def go_to(role, page):
    st.session_state["role"] = role
    st.session_state[f"page_{role}"] = page


def new_case():
    for key in ("tracked", "open_case", "last_result", "form_errors"):
        st.session_state.pop(key, None)
    go_to(*STEP_OWNER[0])


def sidebar():
    with st.sidebar:
        role = st.selectbox("Switch role", ROLES, key="role")
        page = st.radio("Page", ROLES[role][1], key=f"page_{role}")
        st.divider()
        st.markdown("**Workflow**")
        tracker_slot = st.container()       # filled after the page runs, so it shows the latest status
        st.divider()
        st.caption("Demo: the role switcher stands in for single sign-on.")
    return role, page, tracker_slot


def draw_tracker(slot, role, page):
    with slot:
        step = ui.tracker()
        owner = STEP_OWNER[step]
        if owner and owner != (role, page):
            st.button(f"Go to step {step + 1}: {owner[0]}", on_click=go_to, args=owner, type="primary", use_container_width=True)
        if st.session_state.get("tracked"):
            st.button("Start a new case", on_click=new_case, use_container_width=True)


def main():
    role, page, tracker_slot = sidebar()
    if st.session_state.get("signed_in") != role:           # never carry customer text from one role to another
        st.session_state.pop("last_result", None)
        st.session_state.pop("form_errors", None)
        st.session_state["signed_in"] = role
    try:
        everyone = {u["user_id"]: u for u in ui.users()}
    except Exception as error:
        ui.header(role, connected=False)
        st.error(ui.error_text(error))
        return
    ui.header(role, connected=True)
    ui.show_flash()
    user_id, pages = ROLES[role]
    if user_id not in everyone:
        st.error(f"User '{user_id}' is missing. Run the 01_setup_data notebook again.")
        return
    try:
        pages[page](everyone[user_id])
    except Exception as error:
        st.error(ui.error_text(error))
    draw_tracker(tracker_slot, role, page)


main()
