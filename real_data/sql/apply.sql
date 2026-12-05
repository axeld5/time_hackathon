-- Apply: copy accepted proposals into the sandbox, once each.
-- Reads the latest decision only; proposals without a yes never get here.
--
--   clickhouse-client --database biscuit < sql/apply.sql

INSERT INTO sandbox_actions (proposal_id, action, subject, source, quantity)
SELECT proposal_id, action, subject, source, quantity
FROM proposal_status
WHERE status = 'accepted'
  AND proposal_id NOT IN (SELECT proposal_id FROM sandbox_actions);
