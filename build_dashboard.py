"""Generate feedback_ops.lvdash.json (the AI/BI dashboard) from dashboard_dataset.sql.
Run: python build_dashboard.py"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CATEGORY_COLORS = {"Fraud/Security": "#257de0", "Fee/Charges Dispute": "#f47230", "Service Complaint": "#00b894",
                   "Digital/App Issue": "#f2a600", "Loan/Credit Query": "#ee7fac", "Product Query": "#008a17",
                   "Compliment": "#6a4ce2", "Not set": "#9c9c9c"}
BLUE = "#257de0"
layout = []


def add(name, x, y, width, height, spec, fields, disaggregated=False):
    query = {"datasetName": "feedback", "disaggregated": disaggregated,
             "fields": [{"name": n, "expression": e} for n, e in fields.items()]}
    layout.append({"widget": {"name": name, "queries": [{"name": "main_query", "query": query}], "spec": spec},
                   "position": {"x": x, "y": y, "width": width, "height": height}})


def frame(title, description=None):
    return {"showTitle": True, "title": title, **({"showDescription": True, "description": description} if description else {})}


def counter(name, x, title, expression, number_format=None, description=None):
    value = {"fieldName": "value", "displayName": title, **({"format": number_format} if number_format else {})}
    add(name, x, 3, 1, 3, {"version": 2, "widgetType": "counter", "encodings": {"value": value},
                           "frame": frame(title, description)}, {"value": expression})


def bar(name, position, title, x, y, fields, color=None, description=None, y_format=None, horizontal=False):
    def axis(column, label, kind):
        return {"fieldName": column, "scale": {"type": kind}, "displayName": label}
    measure = axis(*y, "quantitative")
    if y_format:
        measure["format"] = y_format
    dimension = axis(x[0], x[1], x[2])
    if horizontal:
        dimension["scale"]["sort"] = {"by": "x-reversed"}
    encodings = {"x": measure, "y": dimension} if horizontal else {"x": dimension, "y": measure}
    spec = {"version": 3, "widgetType": "bar", "encodings": encodings, "frame": frame(title, description)}
    if color:
        encodings["color"] = {"fieldName": color, "displayName": "Category", "scale": {
            "type": "categorical", "mappings": [{"value": k, "color": v} for k, v in CATEGORY_COLORS.items()]}}
    else:
        encodings["label"] = {"show": True}
        spec["mark"] = {"colors": [BLUE]}
    add(name, *position, spec, fields)


def table(name, position, title, columns, description=None):
    """columns: {field: (expression, title, number format or None)}"""
    specs = [{"fieldName": f, "displayName": label, "title": label, "visible": True, "order": i,
              "type": "float" if fmt else "string", "displayAs": "number" if fmt else "string",
              "alignContent": "right" if fmt else "left", **({"numberFormat": fmt} if fmt else {})}
             for i, (f, (_, label, fmt)) in enumerate(columns.items())]
    add(name, *position, {"version": 1, "widgetType": "table", "encodings": {"columns": specs}, "frame": frame(title, description),
                          "itemsPerPage": 25, "condensed": True, "withRowNumber": False, "invisibleColumns": [],
                          "allowHTMLByDefault": False, "paginationSize": "default"},
        {f: expression for f, (expression, _, _) in columns.items()})


def date_or_list_filter(name, x, title, column, kind):
    fields = {column: f"`{column}`"}
    if kind != "filter-date-range-picker":
        fields[f"{column}_associativity"] = "COUNT_IF(`associative_filter_predicate_group`)"
    add(name, x, 1, 2, 2, {"version": 2, "widgetType": kind, "frame": frame(title), "encodings": {
        "fields": [{"fieldName": column, "displayName": title, "queryName": "main_query"}]}}, fields)


PERCENT = {"type": "number-percent", "decimalPlaces": {"type": "max", "places": 0}}
BREACH = "SUM(`breached`) / COUNT(`breached`)"

layout.append({"widget": {"name": "heading", "textbox_spec": (
    "# Feedback Ops – Banking\nSynthetic data: 90 days of history plus cases submitted in the app. Filters apply to every chart.")},
    "position": {"x": 0, "y": 0, "width": 6, "height": 1}})
date_or_list_filter("filter_date", 0, "Date received", "created_date", "filter-date-range-picker")
date_or_list_filter("filter_category", 2, "Category", "category", "filter-multi-select")
date_or_list_filter("filter_priority", 4, "Priority", "priority", "filter-multi-select")

counter("kpi_total", 0, "Valid feedback", "COUNT_IF(`invalid` = 0)")
counter("kpi_breach", 1, "Resolved late", BREACH, PERCENT, "Share of resolved cases over SLA")
counter("kpi_pending", 2, "Waiting for approval", "COUNT_IF(`status` = 'PENDING_APPROVAL')")
counter("kpi_accept", 3, "AI suggestions accepted", "COUNT_IF(`decision` = 'APPROVED') / COUNT(`decision`)", PERCENT,
        "Approved out of all decisions")
counter("kpi_invalid", 4, "Invalid or unsupported", "SUM(`invalid`)", None, "Refused forms and requests")
counter("kpi_hours", 5, "Hours saved (estimate)", "SUM(`minutes_saved`) / 60", {"type": "number-plain", "decimalPlaces": {
    "type": "max", "places": 1}}, "Assumes 12 minutes per AI-triaged case")

bar("volume", (0, 6, 6, 6), "Feedback received per day, by category", ("created_date", "Date received", "temporal"),
    ("items", "Feedback items"), {"created_date": "`created_date`", "category": "`category`", "items": "COUNT(`item_id`)"}, "category")
bar("status", (0, 12, 2, 6), "Cases by status", ("status", "Status", "categorical"), ("items", "Cases"),
    {"status": "`status`", "items": "COUNT(`item_id`)"}, horizontal=True)
table("turnaround", (2, 12, 4, 6), "Turnaround against SLA target, by category (hours)", {
    "category": ("`category`", "Category", None),
    "avg_hours": ("AVG(`turnaround_hours`)", "Average", "0.0"),
    "p90_hours": ("PERCENTILE(`turnaround_hours`, 0.9)", "P90", "0.0"),
    "target": ("AVG(CASE WHEN `turnaround_hours` IS NOT NULL THEN `target_hours` END)", "Average SLA target", "0.0"),
    "breach": (BREACH, "Resolved late", "0%")}, "P90 means 90% of cases were resolved within this time")
bar("breach_by_team", (0, 18, 3, 6), "Resolved late, by team", ("assigned_team", "Team", "categorical"),
    ("breach", "Share resolved late"), {"assigned_team": "`assigned_team`", "breach": BREACH}, y_format=PERCENT, horizontal=True)
table("bottlenecks", (3, 18, 3, 6), "Where open cases are stuck", {
    "status": ("`status`", "Status", None),
    "items": ("COUNT(`open_age_hours`)", "Open cases", "0"),
    "age_days": ("AVG(`open_age_hours`) / 24", "Average age (days)", "0.0"),
    "flag": ("MAX(`bottleneck`)", "Note", None)}, "Finished statuses show 0 open cases")

dashboard = {
    "datasets": [{"name": "feedback", "displayName": "Feedback (history + live)",
                  "queryLines": open(os.path.join(HERE, "dashboard_dataset.sql"), encoding="utf8").readlines()}],
    "pages": [{"name": "overview", "displayName": "Overview", "pageType": "PAGE_TYPE_CANVAS", "layout": layout}]}

if __name__ == "__main__":
    path = os.path.join(HERE, "feedback_ops.lvdash.json")
    with open(path, "w", encoding="utf8", newline="\n") as f:
        json.dump(dashboard, f, indent=1, ensure_ascii=False)
    print("Wrote", path, "with", len(layout), "widgets")
