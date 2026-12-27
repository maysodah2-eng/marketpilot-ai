-- MarketPilot AI — Main Agent tables (role 2) — matches Team Contract v1.1 (see docs/contracts.md)
-- Loaded automatically by Postgres on first start (docker-entrypoint-initdb.d).
-- n8n keeps its own internal tables in the public schema; ours live in a separate schema: mp.

CREATE SCHEMA IF NOT EXISTS mp;

CREATE TABLE IF NOT EXISTS mp.companies (
    company_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    owner_contact   TEXT,                           -- where escalations are sent
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Test company with a fixed UUID (use this in tests / eval)
INSERT INTO mp.companies (company_id, name)
VALUES ('00000000-0000-4000-8000-000000000001', 'LeMoN Furniture')
ON CONFLICT DO NOTHING;

-- Every Main Agent decision (router + which agent handled it)
CREATE TABLE IF NOT EXISTS mp.agent_logs (
    log_id            BIGSERIAL PRIMARY KEY,
    request_id        UUID NOT NULL,
    company_id        UUID NOT NULL REFERENCES mp.companies(company_id),
    conversation_id   UUID,                         -- conversations table belongs to Role 5 → no FK
    channel           TEXT NOT NULL CHECK (channel IN ('whatsapp','instagram','web_chat','dashboard','test')),
    source            TEXT NOT NULL DEFAULT 'customer' CHECK (source IN ('customer','owner')),
    customer_id       TEXT,
    message_text      TEXT NOT NULL,
    sub_intent        TEXT,
    intent            TEXT NOT NULL CHECK (intent IN ('customer_service','marketing','seo','escalate','other')),
    discount_request  BOOLEAN NOT NULL DEFAULT FALSE,
    confidence        NUMERIC(4,3) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    reason            TEXT,
    routed_to         TEXT NOT NULL,                -- 'cs_agent' | 'marketing_agent' | 'seo_agent' | 'owner' | 'fallback'
    agent             TEXT CHECK (agent IN ('customer_service','marketing','seo')),  -- NULL if no agent ran
    agent_status      TEXT CHECK (agent_status IN ('success','needs_info','escalated','error')),
    escalated         BOOLEAN NOT NULL DEFAULT FALSE,
    model             TEXT,
    prompt_tokens     INT,
    completion_tokens INT,
    latency_ms        INT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_logs_company_time ON mp.agent_logs (company_id, created_at DESC);

-- Cases handed to the store owner
CREATE TABLE IF NOT EXISTS mp.escalations (
    escalation_id     BIGSERIAL PRIMARY KEY,
    request_id        UUID NOT NULL,
    company_id        UUID NOT NULL REFERENCES mp.companies(company_id),
    conversation_id   UUID,                         -- conversations table belongs to Role 5 → no FK
    channel           TEXT NOT NULL CHECK (channel IN ('whatsapp','instagram','web_chat','dashboard','test')),
    customer_id       TEXT,
    message_text      TEXT NOT NULL,
    trigger           TEXT NOT NULL CHECK (trigger IN ('discount_request','order_confirmation','complaint','custom_size','low_confidence','router_escalate','agent_error','source_not_owner','agent_escalated')),
    escalation_reason TEXT NOT NULL,                -- in Arabic: the owner reads it
    status            TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','in_progress','resolved')),
    owner_note        TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at       TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_esc_company_status ON mp.escalations (company_id, status);
-- Set by n8n/email/email_escalation_alert.json when the owner was emailed about the case (each case once)
ALTER TABLE mp.escalations ADD COLUMN IF NOT EXISTS emailed_at TIMESTAMPTZ;
