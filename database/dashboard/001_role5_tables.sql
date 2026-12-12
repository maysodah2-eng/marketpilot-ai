-- MarketPilot AI — Role 5 (App, Dashboard & Deploy) tables, in the same `mp` schema as the Main Agent.
-- Contract v1.2 §10: business_profile, conversations and messages belong to Role 5.
-- Rules followed: plural / snake_case names, every row has company_id (contract §5 rule 2), ids are <table>_id,
-- channels / roles use the contract's fixed values (§6), money is JOD numbers.
--
-- Safe to run more than once. Never deletes data.
-- Run (from n8n/main_agent/):
--   docker compose exec -T postgres psql -U <POSTGRES_USER> -d <POSTGRES_DB> < ../../database/dashboard/001_role5_tables.sql
-- The dashboard can also run it for you: Project setup → Team connections → "Create the dashboard tables".

CREATE SCHEMA IF NOT EXISTS mp;

-- One row per company: everything the agents may know about the business (contract §5 rule 3: no company facts in code)
CREATE TABLE IF NOT EXISTS mp.business_profile (
    company_id      UUID PRIMARY KEY REFERENCES mp.companies(company_id),
    name            TEXT NOT NULL,
    business_type   TEXT,
    description     TEXT,
    city            TEXT,
    country         TEXT DEFAULT 'Jordan',
    currency        TEXT NOT NULL DEFAULT 'JOD',
    tone            TEXT,                                   -- language / dialect for replies (contract §5 rule 5)
    channels        JSONB NOT NULL DEFAULT '[]'::jsonb,     -- [{"channel": "Instagram", "handle": "...", "primary": true}]
    open_days       JSONB NOT NULL DEFAULT '[]'::jsonb,
    open_time       TEXT,
    close_time      TEXT,
    marketing_goal  TEXT CHECK (marketing_goal IS NULL OR marketing_goal IN ('', 'followers', 'reviews', 'sales', 'awareness')),
    paid_ads        BOOLEAN NOT NULL DEFAULT FALSE,
    ads_budget      NUMERIC(12,2),                          -- monthly, JOD
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- A chat thread (web chat / WhatsApp / Instagram / the owner's chat in the dashboard)
CREATE TABLE IF NOT EXISTS mp.conversations (
    conversation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id      UUID NOT NULL REFERENCES mp.companies(company_id),
    channel         TEXT NOT NULL CHECK (channel IN ('whatsapp','instagram','web_chat','dashboard','test')),
    source          TEXT NOT NULL DEFAULT 'customer' CHECK (source IN ('customer','owner')),
    customer_id     TEXT,
    status          TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_message_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_conv_company_time ON mp.conversations (company_id, last_message_at DESC);

-- Every message in a conversation; the dashboard sends the last ones as `history` (the Router keeps no memory)
CREATE TABLE IF NOT EXISTS mp.messages (
    message_id      BIGSERIAL PRIMARY KEY,
    conversation_id UUID NOT NULL REFERENCES mp.conversations(conversation_id),
    company_id      UUID NOT NULL REFERENCES mp.companies(company_id),
    role            TEXT NOT NULL CHECK (role IN ('customer','agent','owner')),
    text            TEXT NOT NULL,
    request_id      UUID,                                   -- links an agent reply to mp.agent_logs.request_id
    agent           TEXT CHECK (agent IN ('customer_service','marketing','seo')),
    intent          TEXT CHECK (intent IN ('customer_service','marketing','seo','escalate','other')),
    sub_intent      TEXT,
    escalated       BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_msg_conv_time ON mp.messages (conversation_id, created_at);
