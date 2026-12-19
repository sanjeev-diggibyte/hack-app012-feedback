"""Deploy APP-012 end to end with the Databricks CLI. Safe to re-run.
Run:  python deploy.py --profile app012 [--steps upload,data,model,test,dashboard,app]"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG, SCHEMA, WAREHOUSE = "sanjeev_sahoo", "sanjeev_sahoo.feedback_app", "sanjeev_sahoo"
DASHBOARD_NAME = "Feedback Ops – Banking"
FILES = ["01_setup_data.py", "02_model.py", "03_e2e_test.py", "04_fallback_demo.py", "db.py", "scoring.py", "agent.py",
         "feedback_classifier.joblib", "service.py", "server.py", "samples.py", "web/index.html", "web/styles.css", "web/theme.js", "web/ui.js", "web/charts.js", "web/dashboard.js",
         "web/views.js", "web/app.js", "web/icon.svg", "web/manifest.webmanifest", "README.md", "DEMO_SCRIPT.md", "DECK_OUTLINE.md", "requirements.txt", "requirements-notebook.txt", "dashboard_dataset.sql"]

parser = argparse.ArgumentParser()
parser.add_argument("--profile", default="app012")
parser.add_argument("--steps", default="upload,data,model,test,dashboard,app")
parser.add_argument("--app", default="app012-feedback-web", help="app name; each app has its own URL and workspace folder")
args = parser.parse_args()
APP_NAME = args.app     # the earlier Streamlit app is app012-feedback, in the folder app012. It is left alone.


def cli(*command, body=None, allow_fail=False):
    """Run a CLI command and return its JSON output, or None if it failed and allow_fail is set."""
    full, path = ["databricks", *command, "-p", args.profile, "-o", "json"], None
    if body is not None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf8") as f:
            json.dump(body, f)
            path = f.name
        full += ["--json", "@" + path]
    try:
        done = subprocess.run(full, capture_output=True, text=True, encoding="utf8")
    finally:
        if path:
            os.unlink(path)
    if done.returncode:
        if allow_fail:
            return None
        sys.exit(f"FAILED: databricks {' '.join(command)}\n{done.stderr.strip()}")
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {}


def run_notebook(name):
    print(f"Running {name} on serverless compute...", flush=True)
    run = cli("jobs", "submit", "--no-wait", body={"run_name": f"app012 {name}", "tasks": [
        {"task_key": "main", "notebook_task": {"notebook_path": f"{FOLDER}/{name}", "source": "WORKSPACE"}}]})
    while True:
        info = cli("jobs", "get-run", str(run["run_id"]))
        if info["status"]["state"] == "TERMINATED":
            break
        time.sleep(5)
    print("  ", info["status"]["termination_details"]["code"], info.get("run_page_url", ""), flush=True)
    if info["status"]["termination_details"]["code"] != "SUCCESS":
        output = cli("jobs", "get-run-output", str(info["tasks"][0]["run_id"])) or {}
        sys.exit(f"{name} failed: {output.get('error')}\n{(output.get('error_trace') or '')[-3000:]}")


def sql(statement, allow_fail=False):
    result = cli("api", "post", "/api/2.0/sql/statements",
                 body={"warehouse_id": WAREHOUSE_ID, "statement": statement, "wait_timeout": "50s"})
    if result["status"]["state"] != "SUCCEEDED" and allow_fail:
        return False
    if result["status"]["state"] != "SUCCEEDED":
        sys.exit(f"SQL failed: {statement}\n{result['status']}")
    return True


ME = cli("current-user", "me")["userName"]
FOLDER = f"/Workspace/Users/{ME}/{APP_NAME}"
found = [w["id"] for w in cli("warehouses", "list") if w["name"] == WAREHOUSE]
if not found:
    sys.exit(f"Warehouse '{WAREHOUSE}' not found in this workspace.")
WAREHOUSE_ID = found[0]
steps = args.steps.split(",")


def upload(name, local=None):
    notebook = name[:2].isdigit()
    target = f"{FOLDER}/{name[:-3] if notebook else name}"
    options = ["--format", "SOURCE", "--language", "PYTHON"] if notebook else ["--format", "RAW"]
    cli("workspace", "import", target, "--file", local or os.path.join(HERE, name), "--overwrite", *options)


if "upload" in steps:
    for folder in ("", "/web"):
        cli("workspace", "mkdirs", FOLDER + folder)
    for file in FILES:
        upload(file)
    print("Uploaded", len(FILES), "files to", FOLDER)
for step, notebook in (("data", "01_setup_data"), ("model", "02_model"), ("test", "03_e2e_test")):
    if step in steps:
        run_notebook(notebook)

dashboard = next((d for d in cli("lakeview", "list") or [] if d["display_name"] == DASHBOARD_NAME), None)
if "dashboard" in steps:
    subprocess.run([sys.executable, os.path.join(HERE, "build_dashboard.py")], check=True)
    with open(os.path.join(HERE, "feedback_ops.lvdash.json"), encoding="utf8") as f:
        body = {"display_name": DASHBOARD_NAME, "warehouse_id": WAREHOUSE_ID, "serialized_dashboard": f.read()}
    if dashboard:
        cli("lakeview", "update", dashboard["dashboard_id"], body=body)
    else:
        dashboard = cli("lakeview", "create", body={**body, "parent_path": FOLDER})
    cli("lakeview", "publish", dashboard["dashboard_id"], body={"warehouse_id": WAREHOUSE_ID, "embed_credentials": False})

if "app" in steps:
    details = cli("auth", "describe")["details"]
    host, workspace_id = details["host"].rstrip("/"), details["configuration"]["workspace_id"]["value"]
    with open(os.path.join(HERE, "app.yaml"), encoding="utf8") as f:
        text = f.read()
    if dashboard:
        url = f"{host}/dashboardsv3/{dashboard['dashboard_id']}/published?o={workspace_id}"
        text = text.replace('name: DASHBOARD_URL\n    value: ""', f'name: DASHBOARD_URL\n    value: "{url}"')
        print("Dashboard:", url)
    with tempfile.TemporaryDirectory() as temp:
        local = os.path.join(temp, "app.yaml")
        with open(local, "w", encoding="utf8") as f:
            f.write(text)
        upload("app.yaml", local)
    resources = {"resources": [{"name": "sql-warehouse", "sql_warehouse": {"id": WAREHOUSE_ID, "permission": "CAN_USE"}}]}
    if cli("apps", "get", APP_NAME, allow_fail=True) is None:
        print("Creating the app (this can take a few minutes)...", flush=True)
        cli("apps", "create", body={"name": APP_NAME, "description": "APP-012 Customer Feedback Action Management", **resources})
    else:
        cli("apps", "update", APP_NAME, body=resources)
    principal = cli("apps", "get", APP_NAME)["service_principal_client_id"]
    catalog_grant = f"GRANT USE CATALOG ON CATALOG {CATALOG} TO `{principal}`"
    if not sql(catalog_grant, allow_fail=True):
        print(f"ACTION NEEDED: you cannot grant access to the catalog. Ask an admin to run:\n  {catalog_grant};")
    sql(f"GRANT USE SCHEMA, SELECT, MODIFY ON SCHEMA {SCHEMA} TO `{principal}`")
    cli("apps", "deploy", APP_NAME, "--source-code-path", FOLDER)
    print("App:", cli("apps", "get", APP_NAME)["url"])
print("DONE:", ", ".join(steps))
