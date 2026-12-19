-- One row per feedback item. Every dashboard widget uses this dataset, so the filters apply everywhere.
-- Assumption: each case triaged by the AI saves 12 minutes of manual effort.
WITH items AS (
  SELECT feedback_id AS item_id, category, priority, status, assigned_team, channel, product_id, created_at, resolved_at,
         CAST(NULL AS STRING) AS decision, 0 AS invalid, 0 AS minutes_saved
  FROM sanjeev_sahoo.feedback_app.historical_feedback
  UNION ALL
  SELECT c.case_id, coalesce(c.category, 'Not set'), coalesce(c.priority, 'Not set'), c.status,
         coalesce(c.assigned_team, 'Not assigned'), c.channel, c.product_id, c.created_at, c.resolved_at, a.decision,
         CASE WHEN c.status = 'INVALID' THEN 1 ELSE 0 END,
         CASE WHEN c.ai_suggested_action IS NOT NULL AND c.ai_suggested_action <> 'Manual triage required' THEN 12 ELSE 0 END
  FROM sanjeev_sahoo.feedback_app.feedback_cases c
  LEFT JOIN sanjeev_sahoo.feedback_app.approvals a
    ON a.case_id = c.case_id AND a.decision IN ('APPROVED', 'REJECTED')
  UNION ALL
  SELECT event_id, 'Not set', 'Not set', 'INVALID', 'Not assigned', NULL, NULL, event_ts, NULL, NULL, 1, 0
  FROM sanjeev_sahoo.feedback_app.audit_log
  WHERE event_type = 'VALIDATION_FAILED'
)
SELECT i.item_id, CAST(i.created_at AS DATE) AS created_date, i.category, i.priority, i.status, i.assigned_team,
       coalesce(i.channel, 'Not set') AS channel, coalesce(p.product_name, 'Not set') AS product,
       hour(i.created_at) AS created_hour, CAST(i.resolved_at AS DATE) AS resolved_date,
       i.decision, i.invalid, i.minutes_saved, s.target_hours,
       timestampdiff(SECOND, i.created_at, i.resolved_at) / 3600.0 AS turnaround_hours,
       CASE WHEN i.resolved_at IS NULL THEN NULL
            WHEN timestampdiff(SECOND, i.created_at, i.resolved_at) / 3600.0 > s.target_hours THEN 1
            ELSE 0 END AS breached,
       CASE WHEN i.status IN ('TRIAGED', 'PENDING_APPROVAL', 'APPROVED', 'IN_PROGRESS')
            THEN timestampdiff(SECOND, i.created_at, current_timestamp()) / 3600.0 END AS open_age_hours,
       CASE WHEN i.status = 'PENDING_APPROVAL' THEN '⚠ Waiting for a manager' ELSE '' END AS bottleneck
FROM items i
LEFT JOIN sanjeev_sahoo.feedback_app.sla_policy s ON s.category = i.category AND s.priority = i.priority
LEFT JOIN sanjeev_sahoo.feedback_app.products p ON p.product_id = i.product_id
