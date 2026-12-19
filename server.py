"""APP-012 web server: a thin JSON API over service.py, plus the static web app in web/.
No business rules here. Every permission, masking and status rule is enforced in service.py."""
import math
import os
import time
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import scoring
import service
from samples import SAMPLES

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
# Demo sign-in: the role switcher stands in for single sign-on.
ROLES = {"agent": "agent1", "manager": "manager1", "compliance": "compliance1", "bi": "bi1", "admin": "admin1"}

app = FastAPI(title="Feedback Action Management", docs_url=None, redoc_url=None, openapi_url=None)


# ---------- Helpers ----------
def plain(value):
    """Make database values safe for JSON. Times are always sent as UTC."""
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def reply(data, status=200):
    return JSONResponse(plain(data), status_code=status)


_cache = {}


def cached(name, load, seconds=600):
    """Reference data (users, customers, products, policies) rarely changes, so keep it for a while."""
    hit = _cache.get(name)
    if not hit or hit[0] < time.monotonic():
        hit = _cache[name] = (time.monotonic() + seconds, load())
    return hit[1]


class UnknownRole(service.ServiceError):
    pass


def current_user(x_role: str = Header(default="")):
    """The custom header also stops other websites from posting to this API."""
    if x_role not in ROLES:
        raise UnknownRole("Choose a role first.")
    users = {u["user_id"]: u for u in cached("users", service.list_users)}
    if ROLES[x_role] not in users:
        _cache.pop("users", None)
        raise service.NotFound(f"User '{ROLES[x_role]}' is missing. Run the 01_setup_data notebook again.")
    return users[ROLES[x_role]]


User = Depends(current_user)


# ---------- Errors: known ones are shown as they are, anything else is logged and hidden ----------
@app.exception_handler(service.ServiceError)
def known_error(request: Request, error: service.ServiceError):
    status = next((code for kind, code in ((UnknownRole, 401), (service.PermissionDenied, 403), (service.NotFound, 404),
                                           (service.IllegalTransition, 409), (service.ValidationFailed, 422))
                   if isinstance(error, kind)), 400)
    return JSONResponse({"error": str(error), "fields": getattr(error, "errors", {})}, status_code=status)


@app.exception_handler(RequestValidationError)
def bad_request(request: Request, error: RequestValidationError):
    return JSONResponse({"error": "The request was not complete. Refresh the page and try again."}, status_code=400)


@app.middleware("http")
async def guard(request: Request, call_next):
    try:
        response = await call_next(request)
    except Exception as error:
        print(f"Unexpected error: {type(error).__name__}: {error}")
        response = JSONResponse({"error": "Something went wrong while talking to Databricks. Please try again in a moment."},
                                status_code=503)
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'self'")
    return response


# ---------- Reads ----------
@app.get("/api/session")
def session(user=User):
    """What the app shell needs. It also proves that the database answers."""
    url = os.getenv("DASHBOARD_URL", "")
    policies = [] if user["role"] == "BI_VIEWER" else cached("policies", service.list_policies)
    return reply({"user": user, "permissions": sorted(service.PERMISSIONS[user["role"]]), "policies": policies,
                  "dashboard_url": url if url.startswith("https://") else ""})


@app.get("/api/form")
def form_options(user=User):
    service.check_permission(user["role"], "submit")
    samples = []
    for name, sample in SAMPLES.items():        # "📧 Email · Fraud: ..." becomes a kind and a title
        kind, title = name.split(" · ", 1)
        samples.append({"kind": kind.split(" ", 1)[1], "title": title, **sample})
    return reply({"samples": samples, "channels": service.CHANNELS, "customers": cached("customers", service.list_customers),
                  "products": cached("products", service.list_products)})


@app.get("/api/cases")
def cases(user=User):
    return reply(service.get_cases(user))


@app.get("/api/cases/{case_id}")
def case_detail(case_id: str, user=User):
    return reply(service.get_case_detail(case_id, user))


@app.get("/api/audit")
def audit(user=User):
    return reply(service.get_audit_log(user))


@app.get("/api/performance")
def performance(user=User):
    return reply(service.get_performance(user))


@app.get("/api/setup")
def setup(user=User):
    return reply(service.get_setup(user))


# ---------- Writes ----------
class Feedback(BaseModel):
    customer_id: str
    product_id: str
    channel: str
    text: str


class Decision(BaseModel):
    approve: bool
    comment: str = ""


class Progress(BaseModel):
    status: str
    comment: str = ""


@app.post("/api/cases")
def submit(body: Feedback, user=User):
    return reply(service.submit_case(user, body.customer_id, body.product_id, body.channel, body.text), 201)


@app.post("/api/cases/{case_id}/decision")
def decide(case_id: str, body: Decision, user=User):
    (service.approve_case if body.approve else service.reject_case)(case_id, user, body.comment)
    return reply({"status": "APPROVED" if body.approve else "REJECTED"})


@app.post("/api/cases/{case_id}/status")
def progress(case_id: str, body: Progress, user=User):
    service.change_status(case_id, user, body.status, body.comment)
    return reply({"status": body.status})


@app.post("/api/cases/{case_id}/ai-attempt")
def ai_attempt(case_id: str, user=User):
    """Run the real approve function as the AI. The service refuses it and writes the attempt to the audit log."""
    service.check_permission(user["role"], "approve")
    try:
        service.approve_case(case_id, service.SYSTEM_USER, "")
    except service.PermissionDenied:
        return reply({"blocked": True})
    return reply({"blocked": False})


@app.post("/api/setup/test-ai")
def test_ai(user=User):
    return reply({"error": service.test_ai(user)})


# ---------- The web app ----------
@app.api_route("/api/{path:path}", methods=["GET", "POST"])
def unknown_api(path: str):
    return JSONResponse({"error": "Not found."}, status_code=404)


app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.get("/{path:path}")
def page(path: str):
    """Every page address opens the same app, so links and the refresh button work."""
    return FileResponse(os.path.join(WEB, "index.html"))


if __name__ == "__main__":
    import uvicorn
    scoring.load_model()        # stop here if the model file is missing, instead of failing on the first submission
    hosted = os.getenv("DATABRICKS_APP_PORT")     # set by Databricks Apps; on your own computer only localhost can connect
    uvicorn.run(app, host="0.0.0.0" if hosted else "127.0.0.1", port=int(hosted or os.getenv("PORT", "8000")))
