# APP-012 · Customer Feedback Action Management – Banking Edition

Front-line staff submit customer feedback. The app classifies and prioritises it, suggests a next step based on approved
policies, and waits for a Service Manager to decide. Every step is recorded. **All data is synthetic.**

## Live links
- **App:** https://app012-feedback-web-7474644116043573.aws.databricksapps.com/
- **Dashboard:** https://app012-feedback-web-7474644116043573.aws.databricksapps.com/dashboard

Sign in with your Databricks account to open them.

## Problem
Banking feedback arrives through five channels and is triaged by hand. Urgent cases such as fraud can wait behind routine
questions, staff apply policies inconsistently, and it is hard to show later who decided what.

## Architecture
```mermaid
flowchart LR
  U[Agent, Manager, Compliance, BI] --> W[Web app<br/>web/]
  W -->|JSON API| A[Web server<br/>server.py]
  A --> S[Business rules<br/>service.py]
  S --> M[Category model and priority score<br/>scoring.py]
  S --> G[AI agent<br/>agent.py]
  G -->|top 3 approved policies| K[(kb_articles<br/>kb_embeddings)]
  G -->|redacted text only| L[Claude Sonnet 5.5<br/>BGE embeddings]
  S -->|parameterised SQL| D[(feedback_cases<br/>approvals<br/>audit_log)]
  D --> B[AI/BI dashboard]
  H[(historical_feedback)] --> M
  H --> B
```

Case statuses. Only Python changes them; the AI cannot.
```mermaid
stateDiagram-v2
  [*] --> SUBMITTED
  SUBMITTED --> INVALID: unsupported or unsafe
  SUBMITTED --> TRIAGED
  TRIAGED --> PENDING_APPROVAL: P1, P2, consequential or uncertain
  TRIAGED --> IN_PROGRESS: low-risk P3
  PENDING_APPROVAL --> APPROVED
  PENDING_APPROVAL --> REJECTED
  APPROVED --> IN_PROGRESS
  REJECTED --> IN_PROGRESS: handled manually
  IN_PROGRESS --> RESOLVED
  RESOLVED --> CLOSED: P1 needs a sign-off comment
```

## Set up
You need Python 3.10+, the Databricks CLI, the `sanjeev_sahoo` catalog, the `sanjeev_sahoo` SQL warehouse, and access to
`system.ai.claude-sonnet-5-5` and `system.ai.bge-large-en` through Unity Gateway. Sonnet 5.5 does not accept a
temperature setting, so none is sent.

```
databricks auth login --host https://<your-workspace> --profile app012
python deploy.py --profile app012
```
The script runs these steps in order. Use `--steps` to run only some of them, for example `--steps dashboard,app`.

| Step | What it does |
|---|---|
| `upload` | Copies the files to `/Workspace/Users/<you>/app012-feedback-web/` |
| `data` | Runs `01_setup_data`: tables, masked view, data quality checks |
| `model` | Runs `02_model`: trains and registers the classifier, embeds policies, tests the agent |
| `test` | Runs `03_e2e_test`: the full journey with a PASS/FAIL summary |
| `dashboard` | Creates and publishes "Feedback Ops – Banking" |
| `app` | Creates the app, grants access to its service principal and deploys it |

**One step needs a catalog admin.** Granting `USE CATALOG` requires `MANAGE` on the catalog. If you don't have it,
`deploy.py` prints the exact statement for an admin to run. Until then the app opens but cannot read any data.

### Run the app on your own computer
This uses your own Databricks access, so it works without the admin step. You need [uv](https://docs.astral.sh/uv/). In PowerShell:
```
powershell -ExecutionPolicy Bypass -File run_local.ps1
```
Then open http://localhost:8000. For another workspace, change the addresses at the top of the script.

### Demo data
`01_setup_data` creates 600 past cases. `python seed_demo.py` adds six live cases at different stages by running them through
the real workflow (six short AI calls). Set the same environment variables as in `run_local.ps1` first.

### Manual app deployment
1. **Compute > Apps > Create app > Custom**, name it `app012-feedback-web`.
2. Add the SQL warehouse `sanjeev_sahoo` as a resource with key `sql-warehouse` and permission **Can use**.
3. Copy the service principal's client ID from the app page, then run:
   ```sql
   GRANT USE CATALOG ON CATALOG sanjeev_sahoo TO `<client-id>`;
   GRANT USE SCHEMA, SELECT, MODIFY ON SCHEMA sanjeev_sahoo.feedback_app TO `<client-id>`;
   ```
4. If cases show "Manual triage required", ask an admin to give the same service principal access to the two
   `system.ai` models.
5. Deploy from `/Workspace/Users/<you>/app012-feedback-web/`.

If the app cannot be deployed, open the `04_fallback_demo` notebook. It uses the same rules through notebook widgets.

### Manual dashboard build
Import `feedback_ops.lvdash.json` from **Dashboards > Create > Import**. To build it by hand, create one dataset from
`dashboard_dataset.sql`, then add these widgets and the date, category and priority filters:

| Widget | Type | Fields |
|---|---|---|
| Feedback per day | Stacked bar | `created_date`, count of `item_id`, colour `category` |
| Cases by status | Bar | `status`, count of `item_id` |
| Turnaround against SLA | Table | `category`, average and P90 of `turnaround_hours`, average `target_hours` |
| Resolved late, by team | Bar | `assigned_team`, `SUM(breached) / COUNT(breached)` |
| Where cases are stuck | Table | `status`, average `open_age_hours` / 24, `bottleneck` |
| AI suggestions accepted | Counter | approved ÷ all decisions, from `decision` |
| Invalid or unsupported | Counter | `SUM(invalid)` |
| Hours saved (estimate) | Counter | `SUM(minutes_saved) / 60` |

## Screens and roles
Switch roles at the bottom left. The workflow tracker follows one case and offers a button to the next step.
Every page and case has its own address, **Ctrl K** searches pages, roles and cases, and the layout works on phones.

| Role in the app | User | Screens |
|---|---|---|
| Customer / Agent One | `agent1` | Submit feedback, own cases |
| Manager One | `manager1` | Approvals, all cases, dashboard |
| Compliance | `compliance1` | Masked audit log, masked cases. Every view is logged |
| Operational BI | `bi1` | Dashboard only, with no customer data |
| Admin | `admin1` | Every screen, clickable workflow steps, and a Setup page with an AI connection test |

`agent2`, `manager2`, `compliance2` and `admin2` also exist for tests and the fallback notebook. Admins can do
everything except decide on their own cases.

## Responsible AI
- **The AI only suggests.** It has no tools and cannot change a case. Python decides permissions and status changes.
- **Approval cannot be switched off by the AI.** P1, P2, uncertain and consequential cases always go to a manager.
- **Grounded answers.** Only approved policies are retrieved. A reply that cites an unknown policy, or suggests an amount
  found in neither the policies nor the feedback, is discarded.
- **Safe failure.** If the AI is unavailable or its answer is invalid, the case shows "Manual triage required".
- **Explainable priority.** The score is a fixed sum of named signals, shown with the case.

## Security
- Emails and any run of 7 or more digits are removed before storage and before any AI call.
- All values are passed as SQL parameters. The database also rejects unknown statuses.
- Obvious prompt injection is stopped before the AI is called; the AI's own rules are a second layer.
- Denied actions, failed validation and compliance views are all written to `audit_log`.

## Assumptions
- The role switcher stands in for single sign-on.
- Policies, limits and SLA targets are fictional and are not regulatory guidance.
- A rejected suggestion still moves to manual handling, so the customer is not left without help.
- The dashboard's time saving assumes 12 minutes of manual effort per AI-triaged case.

## Limitations
- Anyone who can open the app can choose any role. Real use needs SSO and group-based roles.
- The classifier learned from generated text, so its accuracy will be lower on real feedback.
- Redaction does not remove names or addresses typed into the feedback.
- A status change and its audit row are two separate writes, so a failure between them could lose an audit row.
- `audit_log` and `approvals` are append-only: Delta refuses updates and deletes. The table owner can still turn this off,
  so real use needs a separate owner.
- Feedback must be in English.

## Files
| File | Purpose |
|---|---|
| `01_setup_data.py`, `02_model.py`, `03_e2e_test.py`, `04_fallback_demo.py` | Notebooks |
| `service.py` | Validation, permissions, status changes, audit |
| `scoring.py`, `agent.py`, `db.py` | Model and score, AI agent, SQL access |
| `server.py`, `samples.py` | Web server: JSON API over `service.py`, sample messages |
| `web/` | Web app in plain HTML, CSS and JavaScript, with no build step. `app.js` is the shell, `views.js` the screens, `dashboard.js` the dashboard, `charts.js` the charts, `ui.js` the shared parts |
| `app.py`, `ui.py`, `views/`, `.streamlit/` | The earlier Streamlit app. Not used or deployed |
| `app.yaml`, `requirements.txt`, `run_local.ps1`, `seed_demo.py` | App settings, local run, demo cases |
| `requirements-notebook.txt` | Packages for the notebooks, without the web server |
| `dashboard_dataset.sql`, `build_dashboard.py`, `deploy.py` | Dashboard and deployment |
| `DEMO_SCRIPT.md`, `DECK_OUTLINE.md` | Submission material |
