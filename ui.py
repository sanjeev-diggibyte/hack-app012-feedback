"""Shared look and feel: styles, badges, cards, cached reads and the workflow tracker. No business rules here."""
import html
import json

import streamlit as st

import service

# ---------- Cached reads (cleared after every write) ----------
users = st.cache_data(ttl=600, show_spinner=False)(service.list_users)
customers = st.cache_data(ttl=600, show_spinner=False)(service.list_customers)
products = st.cache_data(ttl=600, show_spinner=False)(service.list_products)
policies = st.cache_data(ttl=600, show_spinner=False)(service.list_policies)
cases_for = st.cache_data(ttl=60, show_spinner="Loading cases...")(service.get_cases)
detail_for = st.cache_data(ttl=60, show_spinner="Loading the case...")(service.get_case_detail)
audit_for = st.cache_data(ttl=60, show_spinner="Loading the audit log...")(service.get_audit_log)
setup_for = st.cache_data(ttl=60, show_spinner=False)(service.get_setup)
performance_for = st.cache_data(ttl=60, show_spinner="Loading performance data...")(service.get_performance)


def refresh():
    for cached in (cases_for, detail_for, audit_for, performance_for, setup_for):
        cached.clear()


# ---------- Labels ----------
STATUS = {  # status: (label, icon, tone)
    "SUBMITTED": ("Submitted", "○", "grey"), "TRIAGED": ("Analysed", "◔", "blue"),
    "PENDING_APPROVAL": ("Pending approval", "⏳", "orange"), "APPROVED": ("Approved", "✓", "green"),
    "REJECTED": ("Rejected", "✕", "red"), "IN_PROGRESS": ("In progress", "▶", "blue"),
    "RESOLVED": ("Resolved", "✓", "green"), "CLOSED": ("Closed", "■", "grey"), "INVALID": ("Not accepted", "⊘", "red")}
PRIORITY = {"P1": ("P1 - High risk", "▲", "red"), "P2": ("P2 - Medium risk", "◆", "orange"), "P3": ("P3 - Low risk", "▼", "green")}
EVENT = {  # audit event: (label, icon)
    "CASE_SUBMITTED": ("Case submitted", "📝"), "CASE_SCORED": ("Priority scored", "📊"),
    "AI_SUGGESTION": ("AI suggestion", "🤖"), "AI_FALLBACK": ("AI unavailable, sent to a person", "🤖"),
    "STATUS_CHANGED": ("Status changed", "🔄"), "DECISION_APPROVED": ("Manager approved", "✅"),
    "DECISION_REJECTED": ("Manager rejected", "❌"), "DECISION_P1_CLOSURE_APPROVED": ("P1 closure signed off", "✅"),
    "ACTION_DENIED": ("Attempt refused", "⛔"), "VALIDATION_FAILED": ("Form refused", "⚠️"),
    "VIEWED_BY_COMPLIANCE": ("Viewed by compliance", "👁️"), "VIEWED_BY_ADMIN": ("Viewed by admin", "👁️"),
    "AI_CHECKED": ("AI connection checked", "🔌")}


def status_text(status):
    label, icon, _ = STATUS[status]
    return f"{icon} {label}"


def priority_text(priority):
    return f"{PRIORITY[priority][1]} {PRIORITY[priority][0]}" if priority in PRIORITY else "Not scored"


# ---------- Building blocks ----------
CSS = """<style>
.block-container {padding-top: 2.6rem; max-width: 1240px;}
[data-testid="stSidebar"] {background: #f5f7fa; border-right: 1px solid #e3e8ef;}
h3 {font-size: 1.15rem !important;}
.top {display: flex; flex-wrap: wrap; align-items: center; gap: 12px; padding: 14px 20px; border-radius: 12px; background: #12305a; color: #fff;}
.top .name {font-size: 1.25rem; font-weight: 650; flex: 1 1 320px;}
.top .sub {display: block; font-size: .82rem; font-weight: 400; color: #cbd8ea;}
.top .role {background: #fff; color: #12305a; border-radius: 99px; padding: 4px 14px; font-size: .85rem; font-weight: 600;}
.top .state {font-size: .85rem;}
.pill {display: inline-block; border-radius: 99px; padding: 3px 12px; margin: 0 6px 6px 0; font-size: .84rem; font-weight: 600; white-space: nowrap;}
.grey {background: #e9edf2; color: #37424f;} .blue {background: #dfeafb; color: #15427c;} .green {background: #dcf3e3; color: #125c2a;}
.orange {background: #fdebd3; color: #7a4300;} .red {background: #fde0e0; color: #8c1c1c;}
.lab {font-size: .78rem; color: #5b6673; margin: 10px 0 2px;}
.msg {background: #f5f7fa; border-radius: 8px; padding: 12px 14px; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.55;}
.hide {background: #12305a; color: #fff; border-radius: 4px; padding: 1px 6px; font-size: .8rem; font-weight: 600;}
.row {display: flex; align-items: center; gap: 10px; margin: 7px 0; font-size: .9rem;}
.row .n {flex: 0 0 46%; overflow-wrap: anywhere;} .row .t {flex: 1; background: #e9edf2; border-radius: 4px; height: 10px;}
.row .b {background: #257de0; border-radius: 4px; height: 10px;} .row .p {flex: 0 0 38px; text-align: right; font-weight: 600;}
.step {display: flex; gap: 10px; padding: 6px 8px; border-radius: 8px; font-size: .9rem; color: #5b6673;}
.step.now {background: #dfeafb; color: #12305a; font-weight: 650;} .step.done {color: #125c2a;} .step.stop {background: #fde0e0; color: #8c1c1c;}
[data-testid="stSidebar"] [class*="st-key-step_"] button {justify-content: flex-start;}
.step small {display: block; font-weight: 400; color: #5b6673;}
</style>"""


def esc(value):
    return html.escape(str(value if value is not None else ""))


def pill(text, tone):
    return f'<span class="pill {tone}">{esc(text)}</span>'


def badges(case, extra=""):
    parts = []
    if case.get("priority") in PRIORITY and case["status"] != "INVALID":
        parts.append(pill(priority_text(case["priority"]), PRIORITY[case["priority"]][2]))
    parts.append(pill(status_text(case["status"]), STATUS[case["status"]][2]))
    if case.get("sla_breached") and case["status"] not in ("CLOSED", "RESOLVED"):
        parts.append(pill("⏰ Past SLA target", "red"))
    st.html("".join(parts) + extra)


def field(label, value):
    st.html(f'<div class="lab">{esc(label)}</div><div>{esc(value) or "Not set"}</div>')


def message(label, text):
    """Show customer or AI text literally, with removed details highlighted."""
    body = esc(text)
    for tag, name in (("[NUMBER]", "number hidden"), ("[EMAIL]", "email hidden")):
        body = body.replace(tag, f'<span class="hide">{name}</span>')
    st.html(f'<div class="lab">{esc(label)}</div><div class="msg">{body}</div>')


def header(role_name, connected):
    state = "🟢 Connected to Databricks" if connected else "🔴 Databricks not reachable"
    st.html(f'<div class="top"><span class="name">🏦 Feedback Action Management<span class="sub">Banking service recovery · '
            f'synthetic data</span></span><span class="role">{esc(role_name)}</span><span class="state">{state}</span></div>')


# ---------- AI analysis ----------
def score_parts(rationale):
    """Read (signal, points) pairs back from the stored rationale, so every screen shows the same numbers."""
    if not rationale or ": " not in rationale:
        return []
    body = rationale.split(": ", 1)[1].split(". Category based", 1)[0]
    return [(name[:1].upper() + name[1:], int(points)) for name, points in (part.rsplit(" +", 1) for part in body.split("; "))]


def score_card(case):
    with st.container(border=True):
        st.subheader("How the priority was set")
        rows = "".join(f'<div class="row"><span class="n">{esc(n)}</span><span class="t"><div class="b" style="width:{p}%"></div></span>'
                       f'<span class="p">+{p}</span></div>' for n, p in score_parts(case["score_rationale"]))
        st.html(rows)
        total = sum(p for _, p in score_parts(case["score_rationale"]))
        capped = f" (signals add up to {total}; the maximum is 100)" if total > 100 else ""
        st.markdown(f"**Total: {case['priority_score']} out of 100**{capped}")
        st.caption("70 or more is P1, 40 to 69 is P2, below 40 is P3. Fixed rules add these points, not the AI.")


def recommendation_card(summary, action, team, cited, confidence):
    with st.container(border=True):
        st.subheader("🤖 AI recommendation")
        st.html(pill("Draft only · needs a person to act", "orange"))
        field("What happened", summary)
        message("Suggested recovery step", action)
        field("Suggested team", team)
        st.caption(f"AI confidence: {confidence or 0:.0%}. The AI can be wrong.")
        texts = {p["article_id"]: p for p in policies()}
        for article_id in cited:
            if article_id in texts:
                with st.expander(f"📄 Policy {article_id} · {texts[article_id]['title']}"):
                    st.write(texts[article_id]["approved_text"])


def cited_ids(case):
    return json.loads(case.get("ai_cited_articles") or "[]")


# ---------- Workflow tracker ----------
STEPS = [("Submit feedback", "Agent One"), ("AI analysis", "Automatic"), ("Manager decision", "Manager One"),
         ("Resolve and close", "Manager One"), ("Audit and report", "Compliance")]
CURRENT_STEP = {"SUBMITTED": 1, "TRIAGED": 1, "INVALID": 1, "PENDING_APPROVAL": 2, "APPROVED": 3, "REJECTED": 3,
                "IN_PROGRESS": 3, "RESOLVED": 3, "CLOSED": 4}


def track(case_id, status):
    """Follow one case across roles. Only the ID and status are kept, never customer data."""
    st.session_state["tracked"] = (case_id, status)


def tracker(on_step=None):
    """Draw the steps and return the index of the current one. With on_step, each step is a button."""
    case_id, status = st.session_state.get("tracked", (None, None))
    current = CURRENT_STEP[status] if status else 0
    rows = []
    for i, (name, who) in enumerate(STEPS):
        css, icon = ("done", "✓") if i < current else ("now", "●") if i == current else ("", "○")
        if i == current and status == "INVALID":
            css, icon, who = "stop", "⊘", "Stopped: request not accepted"
        if on_step:
            st.button(f"{icon} {i + 1}. {name}", key=f"step_{i}", on_click=on_step, args=(i,), use_container_width=True,
                      type="primary" if i == current else "secondary", help=who)
            continue
        rows.append(f'<div class="step {css}"><span>{icon}</span><span>{i + 1}. {name}<small>{who}</small></span></div>')
    if rows:
        st.html("".join(rows))
    st.caption(f"Following {case_id}" if case_id else "Submit a message to start.")
    return current


# ---------- Messages and errors ----------
def flash(kind, text):
    st.session_state["flash"] = (kind, text)


def show_flash():
    kind, text = st.session_state.pop("flash", (None, None))
    if kind:
        {"success": st.success, "error": st.error, "info": st.info}[kind](text)


def error_text(error):
    """Known errors are shown as they are. Anything else is logged and hidden from the user."""
    if isinstance(error, service.ServiceError):
        return str(error)
    print(f"Unexpected error: {type(error).__name__}: {error}")
    return "Something went wrong while talking to Databricks. Please try again in a moment."


def run_action(action, *args, case_id, new_status, success):
    """Button callback: run one service action, then report the result on the next screen."""
    try:
        action(*args)
    except Exception as error:
        flash("error", error_text(error))
        refresh()
        return False
    refresh()
    track(case_id, new_status)
    flash("success", success)
    return True
