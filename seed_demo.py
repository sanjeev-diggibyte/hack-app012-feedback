"""Add six realistic demo cases through the real workflow (6 short AI calls). Run: python seed_demo.py
Skipped when the demo cases already exist. Use --force to add another set."""
import sys

import db
import service
from samples import SAMPLES

# (customer, product, channel, text, final status)
FRAUD, FEE, OMBUDSMAN, TRANSFER, DEPOSIT = list(SAMPLES.values())[:5]
PLAN = [(FEE, "CUST0101", "PENDING_APPROVAL"), (OMBUDSMAN, "CUST0102", "IN_PROGRESS"), (TRANSFER, "CUST0103", "RESOLVED"),
        (DEPOSIT, "CUST0104", "IN_PROGRESS"), (FRAUD, "CUST0105", "CLOSED"),
        ({**FRAUD, "product_id": "PROD06", "channel": "Chat", "text": "My debit card was stolen this morning and someone has used it for "
          "₹8,500. I reported it at the branch but nobody has called me back."}, "CUST0106", "PENDING_APPROVAL")]
PATH = ["APPROVED", "IN_PROGRESS", "RESOLVED", "CLOSED"]


def main():
    existing = db.query(f"SELECT count(*) AS n FROM {db.SCHEMA}.feedback_cases WHERE customer_id BETWEEN 'CUST0101' AND 'CUST0106'")[0]["n"]
    if existing and "--force" not in sys.argv:
        print(f"{existing} demo cases already exist. Nothing to do.")
        return
    agent_one, manager = service.get_user("agent1"), service.get_user("manager1")
    for sample, customer, final in PLAN:
        case = service.submit_case(agent_one, customer, sample["product_id"], sample["channel"], sample["text"])
        status = case["status"]
        if status == "PENDING_APPROVAL" and final != status:
            service.approve_case(case["case_id"], manager, "Agreed with the suggested step")
            status = "APPROVED"
        while status in PATH and final in PATH and PATH.index(status) < PATH.index(final):
            status = PATH[PATH.index(status) + 1]
            service.change_status(case["case_id"], manager, status, "Customer informed" if status == "RESOLVED" else "Reviewed and signed off")
        print(case["case_id"], case["category"], case["priority"], "->", status)


if __name__ == "__main__":
    main()
