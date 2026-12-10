-- 002: allow the escalation triggers added in Router v0.4 / v0.6
--   source_not_owner  = marketing / seo request that did not come from the owner (Rule 9)
--   agent_escalated   = the agent itself returned status "escalated"
-- Safe to run more than once. Does NOT delete any data. (init.sql already has this for fresh databases.)
-- Run: docker compose exec -T postgres psql -U <POSTGRES_USER> -d <POSTGRES_DB> < database/main_agent/migrations/002_escalation_triggers.sql

BEGIN;
ALTER TABLE mp.escalations DROP CONSTRAINT IF EXISTS escalations_trigger_check;
ALTER TABLE mp.escalations ADD CONSTRAINT escalations_trigger_check
    CHECK (trigger IN ('discount_request','order_confirmation','complaint','custom_size','low_confidence','router_escalate','agent_error','source_not_owner','agent_escalated'));
COMMIT;
