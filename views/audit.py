"""Step 5: the audit log, in plain language and masked."""
import json

import pandas as pd
import streamlit as st

import ui

GROUPS = {"All events": None, "AI decisions": ("AI_SUGGESTION", "AI_FALLBACK", "CASE_SCORED"),
          "Manager decisions": ("DECISION_APPROVED", "DECISION_REJECTED", "DECISION_P1_CLOSURE_APPROVED"),
          "Refused attempts": ("ACTION_DENIED", "VALIDATION_FAILED"), "Submissions": ("CASE_SUBMITTED",),
          "Views and checks": ("VIEWED_BY_COMPLIANCE", "VIEWED_BY_ADMIN", "AI_CHECKED")}


def describe(event):
    """One readable sentence for an audit entry."""
    d, kind = json.loads(event["details_json"] or "{}"), event["event_type"]
    if kind == "STATUS_CHANGED":
        return f"{ui.STATUS[d['from']][0]} → {ui.STATUS[d['to']][0]}" + (f" · {d['comment']}" if d.get("comment") else "")
    if kind == "AI_SUGGESTION":
        s = d["suggestion"]
        return f"Refused: {s['unsupported_reason']}" if s["intent"] == "UNSUPPORTED" else f"{s['suggested_action']} (policy {', '.join(s['cited_articles'])})"
    if kind == "CASE_SCORED":
        return f"{d['category']}, {d['priority']}, {d['priority_score']} out of 100"
    if kind == "VALIDATION_FAILED":
        return " ".join(d["errors"].values())
    if kind == "CASE_SUBMITTED":
        return f"Received by {d['channel']}"
    if kind == "AI_FALLBACK":
        return "No valid AI suggestion. Sent for manual triage."
    return d.get("reason") or d.get("comment") or (f"Opened the {d['scope']}" if d.get("scope") else "No comment")


def table(events, show_case_id=True):
    if not events:
        st.info("No entries match.")
        return
    rows = pd.DataFrame([{
        "Time (UTC)": f"{e['event_ts']:%d %b %Y, %H:%M:%S}", "Case": e.get("case_id") or "None",
        "Event": f"{ui.EVENT[e['event_type']][1]} {ui.EVENT[e['event_type']][0]}" if e["event_type"] in ui.EVENT else e["event_type"],
        "Who": "AI and system" if e["actor_id"] == "system" else e["actor_id"], "What happened": describe(e)} for e in events])
    st.dataframe(rows if show_case_id else rows.drop(columns="Case"), hide_index=True, use_container_width=True,
                 column_config={"What happened": st.column_config.TextColumn(width="large")})


def render(user):
    st.header("Audit log")
    masking = "Sensitive data is masked" if user["role"] == "COMPLIANCE_VIEWER" else "Card, phone, account and email details are never stored"
    st.caption(f"Entries can be added but not edited or deleted. {masking}, and opening this page is logged.")
    events = ui.audit_for(user)
    tiles = st.columns(4)
    for tile, (label, group) in zip(tiles, [("Entries shown", None), ("AI suggestions", ("AI_SUGGESTION", "AI_FALLBACK")),
                                            ("Manager decisions", GROUPS["Manager decisions"]), ("Refused attempts", GROUPS["Refused attempts"])]):
        with tile.container(border=True):
            st.metric(label, sum(group is None or e["event_type"] in group for e in events))
    left, right = st.columns(2)
    group = GROUPS[left.selectbox("Show", GROUPS)]
    case_ids = sorted({e["case_id"] for e in events if e["case_id"]})
    case_id = right.selectbox("Case", ["All cases", *case_ids])
    shown = [e for e in events if (group is None or e["event_type"] in group) and case_id in ("All cases", e["case_id"])]
    table(shown)
    st.caption("Shows the latest 500 entries.")
    with st.expander("Technical details of one entry"):
        if shown:
            i = st.selectbox("Entry", range(len(shown)), format_func=lambda n: f"{shown[n]['event_ts']:%d %b, %H:%M:%S} · {shown[n]['event_type']}")
            st.json(json.loads(shown[i]["details_json"]))
