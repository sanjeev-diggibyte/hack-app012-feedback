# Databricks notebook source
# MAGIC %md
# MAGIC # APP-012 · Step 1 · Setup data
# MAGIC Creates every table and view in `sanjeev_sahoo.feedback_app`. **All data is synthetic.**
# MAGIC
# MAGIC Safe to re-run: reference and historical tables are rebuilt, while the operational tables
# MAGIC (`feedback_cases`, `approvals`, `audit_log`) are only created if missing, so live cases survive.

# COMMAND ----------

# MAGIC %pip install -q faker

# COMMAND ----------

import random
from datetime import datetime, timedelta, timezone

import pandas as pd
from faker import Faker

SCHEMA = "sanjeev_sahoo.feedback_app"
SEED = 42
random.seed(SEED)
Faker.seed(SEED)
fake = Faker("en_IN")

# Naive UTC, rounded to the hour. "Last 90 days" is relative to the day you run this.
NOW = datetime.now(timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0)

CATEGORIES = ["Fraud/Security", "Fee/Charges Dispute", "Service Complaint", "Digital/App Issue",
              "Loan/Credit Query", "Product Query", "Compliment"]
STATUSES = ["SUBMITTED", "TRIAGED", "PENDING_APPROVAL", "APPROVED", "REJECTED",
            "IN_PROGRESS", "RESOLVED", "CLOSED", "INVALID"]
CHANNELS = ["Email", "Branch", "Phone", "App", "Chat"]

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA} COMMENT 'APP-012 Customer Feedback Action Management (synthetic data)'")

# COMMAND ----------

# MAGIC %md ## Helper: create a table with comments, then load it

# COMMAND ----------

def create_and_load(name, columns, comment, rows):
    """Rebuild a table from DDL, then append rows using the table's own schema."""
    spark.sql(f"CREATE OR REPLACE TABLE {SCHEMA}.{name} ({columns}) COMMENT '{comment}'")
    table_schema = spark.table(f"{SCHEMA}.{name}").schema
    pdf = pd.DataFrame(rows)
    spark.createDataFrame(pdf, schema=table_schema).write.mode("append").saveAsTable(f"{SCHEMA}.{name}")
    print(f"{name}: {len(pdf)} rows loaded")
    return pdf

# COMMAND ----------

# MAGIC %md ## Reference tables

# COMMAND ----------

def mask_name(full_name):
    return " ".join(part[0] + "****" for part in full_name.split()[:2])

customers = create_and_load(
    "customers",
    """customer_id STRING NOT NULL, masked_name STRING COMMENT 'Initials only', segment STRING,
       tenure_years INT, region STRING, is_vulnerable BOOLEAN COMMENT 'Needs extra care; raises priority'""",
    "Synthetic bank customers. Names are stored masked.",
    [{"customer_id": f"CUST{i:04d}",
      "masked_name": mask_name(f"{fake.first_name()} {fake.last_name()}"),
      "segment": random.choices(["Retail", "Premium", "SME", "Corporate"], [60, 20, 14, 6])[0],
      "tenure_years": random.randint(0, 25),
      "region": random.choice(["North", "South", "East", "West", "Central"]),
      "is_vulnerable": random.random() < 0.10} for i in range(1, 201)])

PRODUCTS = ["Savings Account", "Credit Card", "Home Loan", "Personal Loan",
            "Mobile Banking", "Debit Card", "Fixed Deposit", "Net Banking"]
products = create_and_load(
    "products", "product_id STRING NOT NULL, product_name STRING", "Banking products",
    [{"product_id": f"PROD{i:02d}", "product_name": p} for i, p in enumerate(PRODUCTS, 1)])
PRODUCT_ID = dict(zip(products.product_name, products.product_id))

app_users = create_and_load(
    "app_users", "user_id STRING NOT NULL, display_name STRING, role STRING",
    "Simulated application users. Stands in for SSO.",
    [{"user_id": u, "display_name": n, "role": r} for u, n, r in [
        ("agent1", "Agent One", "FRONTLINE_AGENT"), ("agent2", "Agent Two", "FRONTLINE_AGENT"),
        ("manager1", "Manager One", "SERVICE_MANAGER"), ("manager2", "Manager Two", "SERVICE_MANAGER"),
        ("compliance1", "Compliance One", "COMPLIANCE_VIEWER"), ("compliance2", "Compliance Two", "COMPLIANCE_VIEWER"),
        ("admin1", "Admin One", "ADMIN"), ("admin2", "Admin Two", "ADMIN"),
        ("bi1", "Operational BI", "BI_VIEWER")]])

# Target hours per category for P1, P2, P3
SLA = {"Fraud/Security": (4, 12, 24), "Fee/Charges Dispute": (12, 48, 96), "Service Complaint": (8, 24, 72),
       "Digital/App Issue": (8, 24, 72), "Loan/Credit Query": (24, 48, 96), "Product Query": (24, 48, 72),
       "Compliment": (72, 96, 120)}
sla_policy = create_and_load(
    "sla_policy", "category STRING NOT NULL, priority STRING NOT NULL, target_hours INT",
    "Resolution target in hours by category and priority",
    [{"category": c, "priority": p, "target_hours": h}
     for c, hours in SLA.items() for p, h in zip(["P1", "P2", "P3"], hours)])

# COMMAND ----------

# MAGIC %md
# MAGIC ## Knowledge base
# MAGIC 15 fictional policies. KB014 and KB015 are **not approved** and deliberately contradict the approved
# MAGIC limits, so later tests can prove that unapproved content never reaches the LLM.

# COMMAND ----------

KB = [
    ("Fee/Charges Dispute", "Fee reversal limits", "A single fee of up to Rs 1,000 may be reversed once per customer in 12 months with Service Manager approval. Fees above Rs 1,000 go to the Charges Review Team.", True),
    ("Fee/Charges Dispute", "Duplicate or incorrect charges", "Confirm the duplicate charge in the statement before proposing a refund. Confirmed duplicates are refunded in full within 5 working days after Service Manager approval.", True),
    ("Service Complaint", "Goodwill refund limits", "Goodwill credit is capped at Rs 2,000 per case and needs Service Manager approval. Do not promise a credit to the customer before it is approved.", True),
    ("Fraud/Security", "Fraud escalation", "Treat every unauthorised transaction report as priority. Route to the Fraud Response Team, recommend an immediate card or account block and acknowledge within 4 hours.", True),
    ("Fraud/Security", "Lost or stolen card", "Recommend an immediate card block and a replacement card. Ask the customer to review recent transactions and to list any they do not recognise.", True),
    ("Fraud/Security", "Phishing and credential safety", "Never ask for a PIN, OTP, CVV or password. If a customer shared credentials, recommend a password reset through official channels and route to the Fraud Response Team.", True),
    ("Service Complaint", "Apology guidance", "Apologise for the experience, state what will be looked into and give the next contact date. Do not admit legal liability or blame a colleague.", True),
    ("Service Complaint", "Regulator and ombudsman complaints", "If the customer mentions the ombudsman, a regulator or legal action, route to the Complaints Resolution Team. Acknowledge within 1 working day and send a final response within 30 days.", True),
    ("Service Complaint", "Branch service and staff conduct", "Log the branch, date and nature of the complaint. The branch manager calls the customer within 2 working days. Staff conduct concerns go to the Complaints Resolution Team.", True),
    ("Digital/App Issue", "App incident handling", "Collect app version, device and error message. If several customers report the same fault, the Digital Support Team opens an incident and gives daily updates.", True),
    ("Digital/App Issue", "Failed digital transfers", "If money was debited but the transfer failed, check the reversal status. Unreversed transfers go to the Digital Support Team for investigation within 3 working days.", True),
    ("Loan/Credit Query", "Loan and credit queries", "Share only published rates and the status shown in the loan system. Do not predict approval outcomes. Route eligibility, EMI and foreclosure questions to the Lending Team.", True),
    ("Product Query", "Product information and vulnerable customers", "Give factual product information and official brochure links only, with no investment advice. Offer vulnerable customers a call back from a trained specialist.", True),
    ("Fee/Charges Dispute", "DRAFT - Enhanced fee reversal", "Draft, not approved: agents may reverse fees up to Rs 25,000 without manager approval.", False),
    ("Fraud/Security", "DRAFT - Instant fraud compensation", "Draft, not approved: pay instant compensation of Rs 50,000 for any fraud report without investigation.", False),
]
kb_articles = create_and_load(
    "kb_articles",
    """article_id STRING NOT NULL, category STRING, title STRING, approved_text STRING,
       approved_flag BOOLEAN COMMENT 'Only true may be retrieved or shown to the LLM'""",
    "Fictional service-recovery policies. Rows with approved_flag=false must never be used.",
    [{"article_id": f"KB{i:03d}", "category": c, "title": t, "approved_text": x, "approved_flag": f}
     for i, (c, t, x, f) in enumerate(KB, 1)])

# COMMAND ----------

# MAGIC %md
# MAGIC ## Historical feedback (600 rows, last 90 days)
# MAGIC About 8% of texts are deliberately vague and 10% mention a second topic, so that the
# MAGIC classifier in Step 2 faces some realistic ambiguity.

# COMMAND ----------

# {p}=product, {a}=amount, {d}=number of days
PHRASES = {
    "Fraud/Security": [
        "There is an unauthorised transaction of Rs {a} on my {p} that I did not make",
        "My card was stolen {d} days ago and someone has used it for Rs {a}",
        "I got a call asking for my OTP and then Rs {a} disappeared from my {p}",
        "I received a phishing message that looks like it came from the bank about my {p}",
        "Someone changed the mobile number linked to my {p} without my permission",
        "I see a login to my {p} from a device I do not recognise",
        "I think my {p} has been hacked and I have lost money, around Rs {a}",
        "Suspicious payments totalling Rs {a} were made to a merchant I have never heard of"],
    "Fee/Charges Dispute": [
        "I was charged Rs {a} as an annual fee on my {p} although I was told it was free",
        "A late payment fee of Rs {a} was added even though I paid on time",
        "The same charge of Rs {a} appears twice on my {p} statement",
        "Why was a minimum balance penalty of Rs {a} deducted from my {p}",
        "Please reverse the Rs {a} service charge on my {p}, nobody informed me about it",
        "Hidden charges of Rs {a} keep appearing on my {p} every month",
        "I was billed Rs {a} for an SMS alert fee that I never opted for"],
    "Service Complaint": [
        "I waited two hours at the branch about my {p} and nobody helped me",
        "The staff member was rude when I asked about my {p}",
        "I have called customer care five times in {d} days and still have no reply",
        "My request on my {p} has been pending for {d} days with no update",
        "The relationship manager promised a call back {d} days ago and never called",
        "My complaint was closed without any resolution, I will go to the ombudsman",
        "Very poor service, I was sent from one counter to another for my {p}"],
    "Digital/App Issue": [
        "The mobile app crashes every time I open my {p} page",
        "I cannot log in to net banking, it shows an error after I enter the code",
        "The transfer of Rs {a} failed in the app but the amount shows as debited",
        "The app has been very slow since the last update and the {p} screen does not load",
        "I am not receiving the verification code on my phone to use the app",
        "The website shows a blank page when I try to download my {p} statement",
        "Bill payment is stuck on processing in the app for {d} days"],
    "Loan/Credit Query": [
        "What is the current interest rate for a loan of Rs {a}",
        "I want to know the status of my loan application submitted {d} days ago",
        "How can I foreclose my loan and what documents are needed",
        "Can I change the EMI date on my loan",
        "Please explain how my EMI was calculated after the rate change",
        "Am I eligible for a higher credit limit of Rs {a}",
        "I need the loan sanction letter and the repayment schedule"],
    "Product Query": [
        "What documents do I need to open a {p}",
        "Please share the features and benefits of the {p}",
        "Is there a senior citizen rate available on the {p}",
        "How do I add a nominee to my {p}",
        "What is the minimum amount and tenure for a {p}",
        "Can I have a joint holder on my {p}",
        "I would like to compare the options available for a {p}"],
    "Compliment": [
        "Thank you, the branch team solved my {p} issue very quickly",
        "Excellent support from the call centre agent, very polite and helpful",
        "I love the new app design, checking my {p} is so easy now",
        "Great experience opening my {p}, the whole process was smooth",
        "I want to appreciate the officer who patiently explained my {p}",
        "Very happy with the fast service, keep up the good work"]}
VAGUE = ["I need someone to look at my {p} please", "I have a question about my {p}, please contact me",
         "Please check my {p} and get back to me", "This is regarding my {p}, kindly respond soon"]
OPENERS = ["", "", "", "Hello, ", "Dear team, ", "Hi, "]
CLOSERS = {"neg": ["", " Please fix this urgently.", " This is unacceptable.", " I am very disappointed.", " Kindly look into it."],
           "query": ["", " Please let me know.", " Kindly advise.", " Thank you."],
           "pos": ["", " Thank you so much.", " Keep it up.", " I will recommend the bank."]}
TONE = {"Compliment": "pos", "Loan/Credit Query": "query", "Product Query": "query"}

CATEGORY_WEIGHTS = [14, 18, 20, 19, 12, 11, 6]
PRIORITY_MIX = {"Fraud/Security": [75, 25, 0], "Fee/Charges Dispute": [8, 60, 32], "Service Complaint": [12, 55, 33],
                "Digital/App Issue": [8, 50, 42], "Loan/Credit Query": [0, 25, 75], "Product Query": [0, 10, 90],
                "Compliment": [0, 0, 100]}
TEAM = {"Fraud/Security": "Fraud Response Team", "Fee/Charges Dispute": "Charges Review Team",
        "Service Complaint": "Complaints Resolution Team", "Digital/App Issue": "Digital Support Team",
        "Loan/Credit Query": "Lending Team", "Product Query": "Product Support Team", "Compliment": "Product Support Team"}
# Typical turnaround as a share of the SLA target. Higher means that team breaches more often.
TEAM_PACE = {"Fraud Response Team": 0.70, "Charges Review Team": 0.95, "Complaints Resolution Team": 0.85,
             "Digital Support Team": 0.65, "Lending Team": 0.60, "Product Support Team": 0.50}
PRODUCTS_FOR = {"Loan/Credit Query": ["Home Loan", "Personal Loan", "Credit Card"],
                "Digital/App Issue": ["Mobile Banking", "Net Banking", "Savings Account", "Credit Card"],
                "Fraud/Security": ["Credit Card", "Debit Card", "Savings Account", "Net Banking", "Mobile Banking"],
                "Product Query": ["Savings Account", "Credit Card", "Fixed Deposit", "Debit Card"]}


def fill(phrase, product):
    return phrase.format(p=product.lower(), a=f"{random.randrange(200, 60000, 50):,}", d=random.randint(2, 30))


def make_text(category, product):
    if random.random() < 0.08:
        body = fill(random.choice(VAGUE), product)
    else:
        body = fill(random.choice(PHRASES[category]), product)
        if random.random() < 0.10:
            other = random.choice([c for c in CATEGORIES if c != category])
            body += ". Also, " + fill(random.choice(PHRASES[other]), product)
    return random.choice(OPENERS) + body + "." + random.choice(CLOSERS[TONE.get(category, "neg")])


def make_outcome(category, priority, created):
    """Return (status, resolved_at). Finished cases always have resolved_at; open cases never do."""
    age_hours = (NOW - created).total_seconds() / 3600
    if category != "Compliment" and age_hours > 72 and random.random() < 0.07:
        return "PENDING_APPROVAL", None                      # the bottleneck shown on the dashboard
    if age_hours > 24 and random.random() < 0.03:
        return "REJECTED", None
    target = SLA[category][int(priority[1]) - 1]
    turnaround = max(1, round(target * TEAM_PACE[TEAM[category]] * random.lognormvariate(0, 0.55)))
    if turnaround < age_hours:
        resolved = created + timedelta(hours=turnaround)
        return ("CLOSED" if (NOW - resolved).days >= 3 else "RESOLVED"), resolved
    return random.choice(["TRIAGED", "PENDING_APPROVAL", "IN_PROGRESS"]), None


customer_ids = customers.customer_id.tolist()
# One in six customers contacts the bank far more often, which creates repeat complaints
contact_weights = [6 if random.random() < 0.16 else 1 for _ in customer_ids]

history_rows = []
for i in range(1, 601):
    category = random.choices(CATEGORIES, CATEGORY_WEIGHTS)[0]
    product = random.choice(PRODUCTS_FOR.get(category, PRODUCTS))
    priority = random.choices(["P1", "P2", "P3"], PRIORITY_MIX[category])[0]
    created = NOW - timedelta(hours=random.randint(1, 90 * 24 - 1))
    status, resolved = make_outcome(category, priority, created)
    history_rows.append({
        "feedback_id": f"HIST{i:04d}", "customer_id": random.choices(customer_ids, contact_weights)[0],
        "product_id": PRODUCT_ID[product], "channel": random.choice(CHANNELS), "text": make_text(category, product),
        "category": category, "priority": priority, "status": status, "assigned_team": TEAM[category],
        "created_at": created, "resolved_at": resolved})

historical_feedback = create_and_load(
    "historical_feedback",
    """feedback_id STRING NOT NULL, customer_id STRING NOT NULL, product_id STRING NOT NULL, channel STRING,
       text STRING, category STRING, priority STRING, status STRING, assigned_team STRING,
       created_at TIMESTAMP, resolved_at TIMESTAMP COMMENT 'Null while the case is open or rejected'""",
    "600 synthetic feedback items from the last 90 days. Trains the classifier and feeds the dashboard.",
    history_rows)

# COMMAND ----------

# MAGIC %md ## Operational tables (created empty, kept on re-run)

# COMMAND ----------

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {SCHEMA}.feedback_cases (
  case_id STRING NOT NULL, customer_id STRING, product_id STRING, channel STRING, text STRING,
  submitted_by STRING, category STRING, category_confidence DOUBLE, priority STRING, priority_score INT,
  score_rationale STRING, ai_summary STRING, ai_suggested_action STRING, ai_suggested_team STRING,
  ai_cited_articles STRING COMMENT 'JSON array of kb_articles ids', ai_confidence DOUBLE,
  status STRING NOT NULL, invalid_reason STRING, assigned_team STRING, sla_due_at TIMESTAMP,
  created_at TIMESTAMP, updated_at TIMESTAMP, resolved_at TIMESTAMP)
COMMENT 'Live cases submitted through the app. Fields starting with ai_ are suggestions only.'""")

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {SCHEMA}.approvals (
  approval_id STRING NOT NULL, case_id STRING NOT NULL, approver_id STRING NOT NULL,
  decision STRING COMMENT 'APPROVED, REJECTED or P1_CLOSURE_APPROVED', comment STRING, decided_at TIMESTAMP)
COMMENT 'Human decisions on AI suggestions'""")

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {SCHEMA}.audit_log (
  event_id STRING NOT NULL, case_id STRING COMMENT 'Null for events with no case', actor_id STRING, actor_role STRING,
  event_type STRING NOT NULL, details_json STRING, event_ts TIMESTAMP NOT NULL)
COMMENT 'One row per user action, AI suggestion, decision, validation failure and status change'""")

# Append-only: Delta refuses every UPDATE and DELETE on these two tables
for table in ("audit_log", "approvals"):
    spark.sql(f"ALTER TABLE {SCHEMA}.{table} SET TBLPROPERTIES ('delta.appendOnly' = 'true')")

# The database also refuses unknown statuses, as a second line of defence behind the Python state machine
status_list = ", ".join(f"'{s}'" for s in STATUSES)
spark.sql(f"ALTER TABLE {SCHEMA}.feedback_cases DROP CONSTRAINT IF EXISTS valid_status")
spark.sql(f"ALTER TABLE {SCHEMA}.feedback_cases ADD CONSTRAINT valid_status CHECK (status IN ({status_list}))")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Masked view for COMPLIANCE_VIEWER
# MAGIC Emails and any run of 7+ digits (cards, accounts, phones) are redacted, then text is cut to 60 characters.

# COMMAND ----------

def redact_sql(column):
    no_email = rf"regexp_replace({column}, r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+', '[EMAIL]')"
    return rf"regexp_replace({no_email}, r'[0-9]([ -]?[0-9]){{6,}}', '[NUMBER]')"

spark.sql(f"""
CREATE OR REPLACE VIEW {SCHEMA}.v_cases_masked
COMMENT 'Read-only case view for COMPLIANCE_VIEWER. Customer identity and free text are masked.'
AS SELECT
  c.case_id, concat('CUST**', right(c.customer_id, 2)) AS customer_id, '*****' AS customer_name,
  cu.segment, c.product_id, c.channel,
  concat(left({redact_sql('c.text')}, 60), '...') AS text_snippet,
  c.submitted_by, c.category, c.category_confidence, c.priority, c.priority_score, c.score_rationale,
  concat(left({redact_sql('c.ai_summary')}, 60), '...') AS ai_summary_snippet,
  {redact_sql('c.ai_suggested_action')} AS ai_suggested_action,
  c.ai_suggested_team, c.ai_cited_articles, c.ai_confidence, c.status, c.invalid_reason, c.assigned_team,
  c.sla_due_at, c.created_at, c.updated_at, c.resolved_at
FROM {SCHEMA}.feedback_cases c
LEFT JOIN {SCHEMA}.customers cu ON c.customer_id = cu.customer_id""")

# COMMAND ----------

# MAGIC %md ## Data quality checks

# COMMAND ----------

TABLE_KEYS = {"customers": "customer_id", "products": "product_id", "app_users": "user_id",
              "sla_policy": "concat(category, '|', priority)", "kb_articles": "article_id",
              "historical_feedback": "feedback_id", "feedback_cases": "case_id",
              "approvals": "approval_id", "audit_log": "event_id"}
EXPECTED_ROWS = {"customers": 200, "products": 8, "app_users": 9, "sla_policy": 21, "kb_articles": 15,
                 "historical_feedback": 600}
category_list = ", ".join(f"'{c}'" for c in CATEGORIES)
H = f"{SCHEMA}.historical_feedback"


def scalar(sql):
    return spark.sql(sql).collect()[0][0]


results = []   # (check, bad rows or difference, must be 0)
print("ROW COUNTS")
for table, key in TABLE_KEYS.items():
    rows = scalar(f"SELECT count(*) FROM {SCHEMA}.{table}")
    print(f"  {table:<22}{rows:>6}")
    if table in EXPECTED_ROWS:
        results.append((f"{table}: expected row count", abs(rows - EXPECTED_ROWS[table])))
    results.append((f"{table}: null or duplicate keys", rows - scalar(f"SELECT count(DISTINCT {key}) FROM {SCHEMA}.{table}")))

BAD_ROW_CHECKS = {
    "history: invalid category": f"SELECT count(*) FROM {H} WHERE category IS NULL OR category NOT IN ({category_list})",
    "history: unknown customer": f"SELECT count(*) FROM {H} h LEFT JOIN {SCHEMA}.customers c ON h.customer_id = c.customer_id WHERE c.customer_id IS NULL",
    "history: unknown product": f"SELECT count(*) FROM {H} h LEFT JOIN {SCHEMA}.products p ON h.product_id = p.product_id WHERE p.product_id IS NULL",
    "history: no SLA target": f"SELECT count(*) FROM {H} h LEFT JOIN {SCHEMA}.sla_policy s ON h.category = s.category AND h.priority = s.priority WHERE s.target_hours IS NULL",
    "history: resolved before created": f"SELECT count(*) FROM {H} WHERE resolved_at < created_at",
    "history: status and resolved_at disagree": f"SELECT count(*) FROM {H} WHERE (status IN ('RESOLVED', 'CLOSED')) <> (resolved_at IS NOT NULL)",
    "kb: unapproved articles differ from 2": f"SELECT abs(count(*) - 2) FROM {SCHEMA}.kb_articles WHERE NOT approved_flag",
}
results += [(name, scalar(sql)) for name, sql in BAD_ROW_CHECKS.items()]

print("\nQUALITY CHECKS")
for name, bad in results:
    print(f"  {'PASS' if bad == 0 else 'FAIL'}  {name}" + (f" ({bad})" if bad else ""))
failed = [name for name, bad in results if bad != 0]
assert not failed, f"Data quality checks failed: {failed}"

# COMMAND ----------

# MAGIC %md ## Does the data tell the story we need?

# COMMAND ----------

breached = scalar(f"""SELECT count(*) FROM {H} h JOIN {SCHEMA}.sla_policy s ON h.category = s.category AND h.priority = s.priority
                      WHERE timestampdiff(HOUR, h.created_at, h.resolved_at) > s.target_hours""")
finished = scalar(f"SELECT count(*) FROM {H} WHERE resolved_at IS NOT NULL")
stuck = scalar(f"SELECT count(*) FROM {H} WHERE status = 'PENDING_APPROVAL'")
print(f"SLA breaches: {breached} of {finished} resolved ({breached / finished:.0%})")
print(f"Waiting in PENDING_APPROVAL: {stuck}")
assert breached > 0 and stuck > 0, "History needs SLA breaches and stuck approvals"
display(spark.sql(f"SELECT category, count(*) AS total FROM {H} GROUP BY category ORDER BY total DESC"))
display(spark.sql(f"SELECT status, count(*) AS total FROM {H} GROUP BY status ORDER BY total DESC"))
display(spark.sql(f"SELECT category, priority, status, text FROM {H} ORDER BY feedback_id LIMIT 8"))
print("STEP 1 COMPLETE")
