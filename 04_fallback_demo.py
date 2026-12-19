# Databricks notebook source
# MAGIC %md
# MAGIC # APP-012 · Fallback demo
# MAGIC Use this if the Streamlit app cannot be deployed. It calls the same `service.py`, so all rules still apply.
# MAGIC Set the widgets at the top, then run the last cell. Submitting makes up to 1 LLM call.

# COMMAND ----------

# MAGIC %pip install -q -r requirements-notebook.txt

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

dbutils.widgets.dropdown("user", "agent1", ["agent1", "agent2", "manager1", "manager2", "compliance1", "compliance2", "admin1", "admin2"])
dbutils.widgets.dropdown("action", "view queue", ["view queue", "submit", "view case", "approve", "reject", "IN_PROGRESS", "RESOLVED", "CLOSED"])
dbutils.widgets.text("customer_id", "CUST0001")
dbutils.widgets.text("product_id", "PROD02")
dbutils.widgets.dropdown("channel", "Phone", ["Email", "Branch", "Phone", "App", "Chat"])
dbutils.widgets.text("text", "There is an unauthorised transaction of Rs 45,000 on my credit card")
dbutils.widgets.text("case_id", "")
dbutils.widgets.text("comment", "")

# COMMAND ----------

import json
import pandas as pd
import service

w = {n: dbutils.widgets.get(n).strip() for n in ("user", "action", "customer_id", "product_id", "channel", "text", "case_id", "comment")}
try:
    user = service.get_user(w["user"])
    print(f"Signed in as {user['display_name']} ({user['role']})")
    if w["action"] == "submit":
        print(json.dumps(service.submit_case(user, w["customer_id"], w["product_id"], w["channel"], w["text"]), indent=2, default=str))
    elif w["action"] == "view queue":
        display(pd.DataFrame(service.get_cases(user)).astype(str))
    else:
        if w["action"] == "approve":
            service.approve_case(w["case_id"], user, w["comment"])
        elif w["action"] == "reject":
            service.reject_case(w["case_id"], user, w["comment"])
        elif w["action"] != "view case":
            service.change_status(w["case_id"], user, w["action"], w["comment"])
        detail = service.get_case_detail(w["case_id"], user)
        print(json.dumps(detail["case"], indent=2, default=str))
        display(pd.DataFrame(detail["audit"]).astype(str))
except service.ValidationFailed as error:
    print("Please correct these fields:\n" + json.dumps(error.errors, indent=2))
except service.ServiceError as error:
    print("Not possible:", error)
