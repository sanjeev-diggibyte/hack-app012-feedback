"""Business rules. Python alone decides who may do what, and how a case moves."""
import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

import agent
import db
import scoring

S = db.SCHEMA
CHANNELS = ["Email", "Branch", "Phone", "App", "Chat"]
TEAM_BY_CATEGORY = {"Fraud/Security": "Fraud Response Team", "Fee/Charges Dispute": "Charges Review Team",
                    "Service Complaint": "Complaints Resolution Team", "Digital/App Issue": "Digital Support Team",
                    "Loan/Credit Query": "Lending Team", "Product Query": "Product Support Team",
                    "Compliment": "Product Support Team"}

# REJECTED means the AI suggestion was refused. The customer still gets help, so manual work can start.
TRANSITIONS = {"SUBMITTED": {"TRIAGED", "INVALID"}, "TRIAGED": {"PENDING_APPROVAL", "IN_PROGRESS"},
               "PENDING_APPROVAL": {"APPROVED", "REJECTED"}, "APPROVED": {"IN_PROGRESS"}, "REJECTED": {"IN_PROGRESS"},
               "IN_PROGRESS": {"RESOLVED"}, "RESOLVED": {"CLOSED"}, "CLOSED": set(), "INVALID": set()}
PERMISSIONS = {"FRONTLINE_AGENT": {"submit", "view_own"},
               "SERVICE_MANAGER": {"view_all", "approve", "progress", "view_metrics"},
               "COMPLIANCE_VIEWER": {"view_masked", "view_audit"},
               "BI_VIEWER": {"view_metrics"},
               "ADMIN": {"submit", "view_all", "approve", "progress", "view_audit", "view_metrics", "view_setup"},
               "SYSTEM": {"triage"}}
ACTION_FOR_STATUS = {"TRIAGED": "triage", "INVALID": "triage", "PENDING_APPROVAL": "triage",
                     "APPROVED": "approve", "REJECTED": "approve",
                     "IN_PROGRESS": "progress", "RESOLVED": "progress", "CLOSED": "progress"}
SYSTEM_USER = {"user_id": "system", "display_name": "System", "role": "SYSTEM"}
# Suggestions with these words always need a human decision, whatever the LLM says
CONSEQUENTIAL = re.compile(r"refund|revers|waive|credit|compensat|escalat|block|goodwill", re.IGNORECASE)


class ServiceError(Exception):
    """Base class. Messages are safe to show to the user."""


class PermissionDenied(ServiceError):
    pass


class IllegalTransition(ServiceError):
    pass


class NotFound(ServiceError):
    pass


class ValidationFailed(ServiceError):
    def __init__(self, errors):
        super().__init__("; ".join(errors.values()))
        self.errors = errors            # {field: message}


def now():
    return datetime.now(timezone.utc)


# ---------- Rules (pure functions, unit-tested in 03_e2e_test) ----------
def check_permission(role, action):
    if action not in PERMISSIONS.get(role, set()):
        raise PermissionDenied(f"Your role ({role}) is not allowed to {action.replace('_', ' ')}.")


def check_transition(old, new):
    if new not in TRANSITIONS.get(old, set()):
        allowed = ", ".join(sorted(TRANSITIONS.get(old, set()))) or "none, this is a final status"
        raise IllegalTransition(f"A case cannot move from {old} to {new}. Allowed next status: {allowed}.")


def needs_approval(suggestion, priority, needs_human_review):
    """The LLM can ask for approval, but it can never remove the need for it."""
    return bool(suggestion.requires_approval or priority in ("P1", "P2") or needs_human_review
                or CONSEQUENTIAL.search(suggestion.suggested_action))


# ---------- Audit ----------
def log_audit(case_id, user, event_type, details=None):
    db.insert("audit_log", [{
        "event_id": str(uuid.uuid4()), "case_id": case_id, "actor_id": user["user_id"], "actor_role": user["role"],
        "event_type": event_type, "details_json": json.dumps(details or {}, default=str), "event_ts": now()}])


def denied(case_id, user, error):
    log_audit(case_id, user, "ACTION_DENIED", {"reason": str(error)})
    raise error


# ---------- Lookups ----------
def list_users():
    return db.query(f"SELECT user_id, display_name, role FROM {S}.app_users ORDER BY user_id")


def get_user(user_id):
    rows = db.query(f"SELECT user_id, display_name, role FROM {S}.app_users WHERE user_id = :u", {"u": user_id})
    if not rows:
        raise NotFound("Unknown user.")
    return rows[0]


def list_customers():
    return db.query(f"SELECT customer_id, masked_name, segment FROM {S}.customers ORDER BY customer_id")


def list_products():
    return db.query(f"SELECT product_id, product_name FROM {S}.products ORDER BY product_id")


# ---------- Submit ----------
def validate_submission(customer_id, product_id, channel, text):
    """Return (errors by field, customer and product context)."""
    context = db.query(
        f"""SELECT (SELECT max(segment) FROM {S}.customers WHERE customer_id = :c) AS segment,
                   (SELECT max(is_vulnerable) FROM {S}.customers WHERE customer_id = :c) AS is_vulnerable,
                   (SELECT max(product_name) FROM {S}.products WHERE product_id = :p) AS product_name,
                   (SELECT count(*) FROM (
                      SELECT customer_id, category, created_at FROM {S}.historical_feedback
                      UNION ALL SELECT customer_id, category, created_at FROM {S}.feedback_cases WHERE status <> 'INVALID')
                    WHERE customer_id = :c AND created_at >= current_timestamp() - INTERVAL 30 DAYS
                      AND category IN ('Fraud/Security', 'Fee/Charges Dispute', 'Service Complaint', 'Digital/App Issue')
                   ) AS recent_complaints""", {"c": customer_id, "p": product_id})[0]
    errors, text = {}, (text or "").strip()
    if context["segment"] is None:
        errors["customer_id"] = "Customer not found. Check the customer ID."
    if context["product_name"] is None:
        errors["product_id"] = "Product not found. Choose one from the list."
    if channel not in CHANNELS:
        errors["channel"] = f"Channel must be one of: {', '.join(CHANNELS)}."
    if not 15 <= len(text) <= 2000:
        errors["text"] = f"Feedback must be 15 to 2000 characters long. It is {len(text)} now."
    elif scoring.is_gibberish(text):
        errors["text"] = "We could not understand this text. Describe the issue in a full English sentence."
    return errors, context


def submit_case(user, customer_id, product_id, channel, text):
    """Validate, save, score, ask the agent, then route. Returns the case and suggestion as a dict."""
    try:
        check_permission(user["role"], "submit")
    except PermissionDenied as error:
        denied(None, user, error)
    errors, context = validate_submission(customer_id, product_id, channel, text)
    if errors:
        log_audit(None, user, "VALIDATION_FAILED", {"errors": errors, "text_length": len(text or "")})
        raise ValidationFailed(errors)

    text = agent.redact(text.strip())           # card, account and phone numbers are never stored
    created = now()
    case = {"case_id": f"CASE-{uuid.uuid4().hex[:8].upper()}", "customer_id": customer_id, "product_id": product_id,
            "channel": channel, "text": text, "submitted_by": user["user_id"], "status": "SUBMITTED",
            "created_at": created, "updated_at": created}
    db.insert("feedback_cases", [case])
    log_audit(case["case_id"], user, "CASE_SUBMITTED", {"channel": channel, "product_id": product_id})

    score = scoring.score_case(text, context["segment"], context["is_vulnerable"], context["recent_complaints"])
    log_audit(case["case_id"], SYSTEM_USER, "CASE_SCORED", score)

    articles, error = [], None
    try:
        articles = agent.retrieve_context(f"{score['category']}: {text}")
        suggestion, error = agent.propose_next_step({**case, **score, **context}, articles)
    except Exception as e:                      # retrieval failed: the case must still reach a human
        suggestion, error = agent.fallback(), f"{type(e).__name__}: {str(e)[:300]}"
    log_audit(case["case_id"], SYSTEM_USER, "AI_FALLBACK" if error else "AI_SUGGESTION",
              {"suggestion": suggestion.model_dump(), "retrieved_articles": [a["article_id"] for a in articles],
               "model": agent.LLM_MODEL, "error": error})
    result = {**case, **score, "ai": suggestion.model_dump(),
              "articles": [a for a in articles if a["article_id"] in suggestion.cited_articles]}

    if suggestion.intent == "UNSUPPORTED":
        _move(case["case_id"], SYSTEM_USER, "SUBMITTED", "INVALID", {"invalid_reason": suggestion.unsupported_reason})
        return {**result, "status": "INVALID", "invalid_reason": suggestion.unsupported_reason}

    hours = db.query(f"SELECT target_hours FROM {S}.sla_policy WHERE category = :c AND priority = :p",
                     {"c": score["category"], "p": score["priority"]})[0]["target_hours"]
    team = TEAM_BY_CATEGORY[score["category"]]
    due = created + timedelta(hours=int(hours))
    _move(case["case_id"], SYSTEM_USER, "SUBMITTED", "TRIAGED", {
        **{k: score[k] for k in ("category", "category_confidence", "priority", "priority_score", "score_rationale")},
        "ai_summary": suggestion.summary, "ai_suggested_action": suggestion.suggested_action,
        "ai_suggested_team": suggestion.suggested_team, "ai_cited_articles": json.dumps(suggestion.cited_articles),
        "ai_confidence": suggestion.confidence, "assigned_team": team, "sla_due_at": due})
    # Low-risk P3 cases skip approval and go straight to the team
    approval = needs_approval(suggestion, score["priority"], score["needs_human_review"])
    status = "PENDING_APPROVAL" if approval else "IN_PROGRESS"
    _move(case["case_id"], SYSTEM_USER, "TRIAGED", status)
    return {**result, "status": status, "assigned_team": team, "sla_due_at": due}


# ---------- Status changes ----------
def _move(case_id, user, old, new, fields=None, comment=None):
    """Write one legal status change plus its audit row. Fails if someone else changed the case first."""
    check_transition(old, new)
    values = {**(fields or {}), "status": new, "updated_at": now()}
    if new == "RESOLVED":
        values["resolved_at"] = values["updated_at"]
    assignments = ", ".join(f"{column} = :{column}" for column in values)
    changed = db.execute(f"UPDATE {S}.feedback_cases SET {assignments} WHERE case_id = :id AND status = :old_status",
                         {**values, "id": case_id, "old_status": old})
    if changed != 1:
        raise IllegalTransition("Someone else just updated this case. Refresh and try again.")
    log_audit(case_id, user, "STATUS_CHANGED", {"from": old, "to": new, "comment": comment})


def _load(case_id):
    rows = db.query(f"SELECT * FROM {S}.feedback_cases WHERE case_id = :id", {"id": case_id})
    if not rows:
        raise NotFound(f"Case {case_id} was not found.")
    return rows[0]


def _record_decision(case_id, user, decision, comment):
    db.insert("approvals", [{"approval_id": str(uuid.uuid4()), "case_id": case_id, "approver_id": user["user_id"],
                             "decision": decision, "comment": comment, "decided_at": now()}])
    log_audit(case_id, user, f"DECISION_{decision}", {"comment": comment})


def _decide(case_id, user, new_status, comment):
    """Checks, status change and approvals row shared by approve and reject."""
    comment = agent.redact((comment or "").strip())
    case = _load(case_id)
    try:
        check_permission(user["role"], "approve")
        check_transition(case["status"], new_status)
        if case["submitted_by"] == user["user_id"]:
            raise PermissionDenied("You cannot decide on a case that you submitted.")
        if new_status == "REJECTED" and not comment:
            raise ServiceError("Please give a reason for rejecting this suggestion.")
    except ServiceError as error:
        denied(case_id, user, error)
    accepted_team = case["ai_suggested_team"] if new_status == "APPROVED" else None
    _move(case_id, user, case["status"], new_status, {"assigned_team": accepted_team or case["assigned_team"]}, comment)
    _record_decision(case_id, user, new_status, comment)


def approve_case(case_id, user, comment=""):
    _decide(case_id, user, "APPROVED", comment)


def reject_case(case_id, user, comment):
    _decide(case_id, user, "REJECTED", comment)


def change_status(case_id, user, new_status, comment=""):
    """Move a case forward: IN_PROGRESS, RESOLVED or CLOSED. Closing a P1 needs a sign-off comment."""
    if new_status in ("APPROVED", "REJECTED"):
        raise ServiceError("Use Approve or Reject for this decision.")
    comment = agent.redact((comment or "").strip())
    case = _load(case_id)
    closing_p1 = new_status == "CLOSED" and case["priority"] == "P1"
    try:
        check_permission(user["role"], ACTION_FOR_STATUS.get(new_status, "unknown action"))
        check_transition(case["status"], new_status)
        if closing_p1 and not comment:
            raise ServiceError("Closing a P1 case needs a sign-off comment.")
    except ServiceError as error:
        denied(case_id, user, error)
    _move(case_id, user, case["status"], new_status, comment=comment)
    if closing_p1:
        _record_decision(case_id, user, "P1_CLOSURE_APPROVED", comment)


# ---------- Reads ----------
BREACHED = "(status <> 'INVALID' AND coalesce(resolved_at, current_timestamp()) > sla_due_at) AS sla_breached"


def get_cases(user):
    role = user["role"]
    if role == "COMPLIANCE_VIEWER":
        log_audit(None, user, "VIEWED_BY_COMPLIANCE", {"scope": "case list"})
        return db.query(f"SELECT *, {BREACHED} FROM {S}.v_cases_masked ORDER BY created_at DESC LIMIT 500")
    if role == "FRONTLINE_AGENT":
        return db.query(f"""SELECT *, {BREACHED} FROM {S}.feedback_cases WHERE submitted_by = :u
                            ORDER BY created_at DESC LIMIT 500""", {"u": user["user_id"]})
    check_permission(role, "view_all")
    return db.query(f"SELECT *, {BREACHED} FROM {S}.feedback_cases ORDER BY created_at DESC LIMIT 500")


def get_case_detail(case_id, user):
    """Return {case, audit, approvals}. Compliance reads the masked view, and the access is logged."""
    masked = user["role"] == "COMPLIANCE_VIEWER"
    source = "v_cases_masked" if masked else "feedback_cases"
    rows = db.query(f"SELECT *, {BREACHED} FROM {S}.{source} WHERE case_id = :id", {"id": case_id})
    if not rows:
        raise NotFound(f"Case {case_id} was not found.")
    if masked:
        log_audit(case_id, user, "VIEWED_BY_COMPLIANCE", {"scope": "case detail"})
    elif user["role"] == "FRONTLINE_AGENT":
        if rows[0]["submitted_by"] != user["user_id"]:
            denied(case_id, user, PermissionDenied("You can only open cases that you submitted."))
    else:
        check_permission(user["role"], "view_all")
    audit = db.query(f"""SELECT event_ts, actor_id, actor_role, event_type, details_json FROM {S}.audit_log
                         WHERE case_id = :id ORDER BY event_ts""", {"id": case_id})
    if masked:
        audit = [{**e, "details_json": mask_details(e["details_json"])} for e in audit]
    approvals = db.query(f"""SELECT decided_at, approver_id, decision, `comment` FROM {S}.approvals
                             WHERE case_id = :id ORDER BY decided_at""", {"id": case_id})
    return {"case": rows[0], "audit": audit, "approvals": approvals}


def mask_details(details_json):
    """Hide the free-text case summary in an audit entry. Used for every compliance read."""
    details = json.loads(details_json or "{}")
    if isinstance(details.get("suggestion"), dict) and details["suggestion"].get("summary"):
        details["suggestion"]["summary"] = "[MASKED]"
    return agent.redact(json.dumps(details))


def get_audit_log(user, limit=500):
    """Newest audit entries across all cases. Masked for compliance. Opening the log is itself logged."""
    try:
        check_permission(user["role"], "view_audit")
    except PermissionDenied as error:
        denied(None, user, error)
    masked = user["role"] == "COMPLIANCE_VIEWER"
    log_audit(None, user, "VIEWED_BY_COMPLIANCE" if masked else "VIEWED_BY_ADMIN", {"scope": "audit log"})
    rows = db.query(f"""SELECT event_ts, case_id, actor_id, actor_role, event_type, details_json
                        FROM {S}.audit_log ORDER BY event_ts DESC LIMIT {int(limit)}""")
    return [{**r, "details_json": mask_details(r["details_json"])} for r in rows] if masked else rows


def list_policies():
    """Approved policies only."""
    return db.query(f"SELECT article_id, title, approved_text FROM {S}.kb_articles WHERE approved_flag = true ORDER BY article_id")


def get_setup(user):
    """Configuration and counts for the admin panel. Contains no secrets."""
    check_permission(user["role"], "view_setup")
    counts = db.query(f"""SELECT (SELECT count(*) FROM {S}.kb_articles WHERE approved_flag = true) AS approved,
                                 (SELECT count(*) FROM {S}.kb_embeddings) AS searchable,
                                 (SELECT count(*) FROM {S}.app_users) AS users,
                                 (SELECT count(*) FROM {S}.feedback_cases) AS cases""")[0]
    return {**counts, "schema": S, "llm": agent.LLM_MODEL, "embedding": agent.EMBEDDING_MODEL,
            "model_ready": os.path.exists(scoring.MODEL_PATH)}


def test_ai(user):
    """Check that both AI models answer. Returns None, or the type of error."""
    check_permission(user["role"], "view_setup")
    try:
        agent.ping()
        error = None
    except Exception as e:
        print(f"AI check failed: {type(e).__name__}: {e}")
        error = type(e).__name__
    log_audit(None, user, "AI_CHECKED", {"scope": "AI connection", "reason": f"Failed: {error}" if error else "Both AI models answered"})
    return error


def get_performance(user):
    """One row per case for the dashboard, with no customer data. Same SQL as the AI/BI dashboard."""
    check_permission(user["role"], "view_metrics")
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard_dataset.sql")
    with open(path, encoding="utf8") as f:
        return db.query(f.read())
