"""Operational BI: headline numbers and four charts. Uses the same dataset as the AI/BI dashboard."""
import os

import altair as alt
import pandas as pd
import streamlit as st

import ui

BLUE, ORANGE, GREY = "#257de0", "#f47230", "#5b6673"
PERIODS = {"Last 90 days": 90, "Last 30 days": 30, "Last 7 days": 7}


def load(user):
    data = pd.DataFrame(ui.performance_for(user))
    for column in ("turnaround_hours", "target_hours", "breached", "open_age_hours", "invalid"):
        data[column] = pd.to_numeric(data[column].astype(float))
    data["created_date"] = pd.to_datetime(data.created_date)
    return data


def hbar(frame, value, category, title, axis_format, label_format, tooltip):
    base = alt.Chart(frame).encode(
        x=alt.X(f"{value}:Q", title=title, scale=alt.Scale(domain=[0, float(frame[value].max()) * 1.12], nice=False), axis=alt.Axis(format=axis_format, gridColor="#e9edf2", tickCount=5)),
        y=alt.Y(f"{category}:N", title=None, sort="-x", axis=alt.Axis(labelLimit=220)), tooltip=tooltip)
    return (base.mark_bar(color=BLUE, size=16, cornerRadiusEnd=4)
            + base.mark_text(align="left", dx=5, color="#37424f").encode(text=alt.Text(f"{value}:Q", format=label_format)))


def render(user):
    st.header("Operational dashboard")
    data = load(user)
    a, b, c = st.columns(3)
    period = a.selectbox("Period", PERIODS)
    category = b.selectbox("Category", ["All categories", *sorted(set(data.category) - {"Not set"})])
    priority = c.selectbox("Priority", ["All priorities", "P1", "P2", "P3"], format_func=lambda p: ui.PRIORITY[p][0] if p in ui.PRIORITY else p)
    data = data[data.created_date >= pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - pd.Timedelta(days=PERIODS[period])]
    if category != "All categories":
        data = data[data.category == category]
    if priority != "All priorities":
        data = data[data.priority == priority]
    valid = data[data.invalid == 0]
    opened, done = valid[valid.open_age_hours.notna()], valid[valid.breached.notna()]
    if valid.empty:
        st.info("No cases match these filters.")
        return

    for tile, (label, value, help_text) in zip(st.columns(4), [
            ("Open cases", f"{len(opened):,}", "Analysed, waiting for approval, approved or in progress"),
            ("P1 alerts open", f"{(opened.priority == 'P1').sum():,}", "High-risk cases that are not resolved yet"),
            ("SLA compliance", f"{1 - done.breached.mean():.0%}" if len(done) else "No data", "Share of resolved cases finished within their target time"),
            ("Waiting for approval", f"{(opened.status == 'PENDING_APPROVAL').sum():,}", "Cases a manager must decide on")]):
        with tile.container(border=True):
            st.metric(label, value, help=help_text)

    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader("Cases received per week")
        weekly = valid.assign(week=valid.created_date.dt.to_period("W").dt.start_time).groupby("week").size().reset_index(name="cases")
        weekly["label"] = weekly.week.dt.strftime("%d %b")
        st.altair_chart(alt.Chart(weekly).mark_bar(color=BLUE, size=22, cornerRadiusEnd=4).encode(
            x=alt.X("label:O", title="Week starting (first and last weeks are partial)", sort=list(weekly.label),
                    axis=alt.Axis(labelAngle=0, labelOverlap=True, grid=False)),
            y=alt.Y("cases:Q", title="Cases", axis=alt.Axis(gridColor="#e9edf2", tickCount=5)),
            tooltip=[alt.Tooltip("label:O", title="Week starting"), alt.Tooltip("cases:Q", title="Cases")]
        ).properties(height=260), use_container_width=True)
    with right.container(border=True):
        st.subheader("Where open cases are waiting")
        if opened.empty:
            st.info("No open cases.")
        else:
            waiting = opened.groupby("status").agg(cases=("item_id", "size"), days=("open_age_hours", lambda h: h.mean() / 24)).reset_index()
            waiting["status"] = waiting.status.map(lambda s: ui.STATUS[s][0])
            st.altair_chart(hbar(waiting, "cases", "status", "Open cases", "d", "d", [
                alt.Tooltip("status:N", title="Status"), alt.Tooltip("cases:Q", title="Cases"),
                alt.Tooltip("days:Q", title="Average age (days)", format=".1f")]).properties(height=260), use_container_width=True)

    if len(done):
        with st.container(border=True):
            st.subheader("Every resolved case against its target")
            st.caption("Each mark is one case. Above the 100% line means it took longer than its SLA target. Hover to see the case.")
            points = done.assign(used=done.turnaround_hours / done.target_hours,
                                 result=done.breached.map({0: "On time", 1: "Late"}))
            chart = alt.Chart(points).mark_point(filled=True, size=65, opacity=0.75).encode(
                x=alt.X("created_date:T", title="Date received", axis=alt.Axis(format="%d %b", grid=False)),
                y=alt.Y("used:Q", title="Share of target time used", axis=alt.Axis(format="%", gridColor="#e9edf2", tickCount=6)),
                color=alt.Color("result:N", title=None, scale=alt.Scale(domain=["On time", "Late"], range=[BLUE, ORANGE]), legend=alt.Legend(orient="top")),
                shape=alt.Shape("result:N", title=None, scale=alt.Scale(domain=["On time", "Late"], range=["circle", "triangle-up"])),
                tooltip=[alt.Tooltip("item_id:N", title="Case"), alt.Tooltip("category:N", title="Category"), alt.Tooltip("priority:N", title="Priority"),
                         alt.Tooltip("turnaround_hours:Q", title="Hours taken", format=".1f"), alt.Tooltip("target_hours:Q", title="Target hours")])
            line = alt.Chart(pd.DataFrame({"y": [1]})).mark_rule(color=GREY, strokeDash=[5, 4]).encode(y="y:Q")
            st.altair_chart((chart + line).properties(height=320), use_container_width=True)
        with st.container(border=True):
            st.subheader("SLA compliance by category")
            by_category = done.groupby("category").agg(rate=("breached", lambda b: 1 - b.mean()), cases=("item_id", "size")).reset_index()
            st.altair_chart(hbar(by_category, "rate", "category", "Resolved within target", "%", ".0%", [
                alt.Tooltip("category:N", title="Category"), alt.Tooltip("rate:Q", title="Within target", format=".0%"),
                alt.Tooltip("cases:Q", title="Resolved cases")]).properties(height=260), use_container_width=True)

    if len(opened):
        with st.container(border=True):
            st.subheader("Open cases that need attention first")
            st.caption("Cases starting with HIST are sample history. They count in the charts but cannot be opened in this app.")
            first = opened.assign(over=opened.open_age_hours - opened.target_hours).sort_values(["priority", "over"], ascending=[True, False]).head(10)
            st.dataframe(pd.DataFrame({
                "Case": first.item_id, "Priority": first.priority.map(ui.priority_text), "Status": first.status.map(ui.status_text),
                "Category": first.category, "Team": first.assigned_team, "Age (days)": (first.open_age_hours / 24).round(1),
                "SLA": first.over.map(lambda h: "⏰ Late" if h > 0 else "On time")}), hide_index=True, use_container_width=True)
    url = os.getenv("DASHBOARD_URL", "")
    if url.startswith("https://"):
        st.link_button("Open the Databricks AI/BI dashboard", url)
