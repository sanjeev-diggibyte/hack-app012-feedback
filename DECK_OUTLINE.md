# Deck outline (7 slides)

## 1. Urgent banking feedback gets lost in manual triage
- Feedback arrives by email, branch, phone, app and chat, and is sorted by hand
- A fraud report can wait behind a routine question
- It is hard to show later who decided what, and why
- *Visual: five channels feeding one crowded queue*

## 2. AI suggests, rules control, people decide
- A model sorts each item into one of 7 categories
- A transparent score sets the priority: P1, P2 or P3
- The AI proposes a next step from approved policies
- A Service Manager approves or rejects it
- *Visual: the three roles side by side*

## 3. Everything runs on Databricks
- Unity Catalog tables, scikit-learn with MLflow, Claude and BGE models, Databricks Apps, AI/BI dashboard
- One rules layer sits between the app, the AI and the data
- *Visual: architecture diagram from the README*

## 4. One fraud case, from report to closure
- The agent submits the report, and the card number is removed
- It is scored P1 with the reasons shown, and the AI cites the fraud policy
- The manager approves, the case is resolved, and closure needs a sign-off
- *Visual: screenshots of the result card, approval and audit history*

## 5. The AI cannot act, and unsafe requests stop early
- The AI has no tools and cannot remove the need for approval
- Unapproved policies are never retrieved, and invented amounts are discarded
- Prompt injection and off-topic requests get a polite refusal
- If the AI fails, the case goes to manual triage
- *Visual: the safeguards between customer text and action*

## 6. Results on synthetic data
- Classifier: 90.8% accuracy on 120 unseen, generated rows
- End-to-end test on Databricks with live AI: 29 of 29 checks passed
- 27% of resolved cases were late; complaints (39%) and charges (37%) were late most often
- Bottleneck: 47 cases waiting for approval, 42 days old on average
- Planned saving: 12 minutes per AI-triaged case (an assumption, not a measurement)
- *Say aloud: the history is generated, so these numbers show the tool working, not a real bank's performance*
- *Visual: four large numbers and the late-by-team chart*

## 7. What it would take to go live
- Today: simulated sign-in, generated English text, fictional policies
- Next: single sign-on, testing on real consented feedback, an append-only audit log, more languages
- Ask: a pilot with one service team
