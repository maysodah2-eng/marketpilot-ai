# MarketPilot AI — Main Agent & Integration (Role 2)

## Notes for contributors
- This folder is the Main Agent (Role 2: Mays). Hand-over to Role 5 (dashboard / UI): start with `docs/HANDOFF_ROLE5.md`.
- Never print, copy, or commit `.env` or any API key.
- Ask before destructive commands: deleting files, `docker compose down -v` (wipes the database), dropping tables, force-push.
- The shared contract in the repo is `docs/contracts.md` (v1.3: adds `data` to §9, accepted as an additive change). The copy below is a snapshot; **`docs/contracts.md` wins on any conflict**. Changes to it are agreed in the team group first.

## Project
Course: Applied AI Studio (Selected Topics in AI 1), Al-Zaytoonah University. Team "Digital Minds" (Group 6), 5 members.
Product: a multi-company platform. A company registers, enters its data once, connects Instagram / WhatsApp / its website, and uses a dashboard. Customers keep messaging on their usual channels; a **Main Agent** routes each message to one of three agents: Customer Service, Marketing, SEO.
First real company (test data only): a furniture store in Amman.

Stack: **n8n** (self-hosted, Docker) · **PostgreSQL 16** · OpenAI or Anthropic API for LLM calls · simple HTML frontend (no React).

## My role (Role 2 — Main Agent & Integration)
1. Router (classifies each message)
2. Stubs for the 3 agents, then integrating the real agents when teammates deliver them
3. Escalation to the owner + `escalations` table
4. Channels: web chat widget first, then WhatsApp
5. `agent_logs` table (every decision is logged)
6. Router evaluation (accuracy on the labeled 150 messages)
7. Hosting + backup demo video

Other roles: Role 1 = data & labeling · Role 3 = Customer Service agent + products/prices data · Role 4 = Marketing / SEO agents · Role 5 = dashboard + `business_profile`, `conversations`, `messages` tables.

## Repository layout (Main Agent files inside the shared repo)
```
n8n/main_agent/docker-compose.yml     n8n + Postgres (run from this folder: docker compose up -d → http://localhost:5678)
n8n/main_agent/.env.example           copy to .env here — secrets, never commit
n8n/main_agent/router_workflow.json   Router workflow (import into n8n, after the agent workflows)
n8n/main_agent/router_prompt.md       Router system prompt (readable copy)
n8n/main_agent/agents/                agent_<name>_stub.json — stub sub-workflows (Marketing/SEO stubs are kept for reference only since v0.8)
database/main_agent/init.sql          Main Agent tables (schema mp) — only runs on the FIRST start of an empty DB
database/main_agent/migrations/       SQL for an existing DB (never `down -v`): 002_escalation_triggers.sql
eval/main_agent/eval_router.py        Router evaluation script (test sets stay on Drive — see eval/main_agent/README.md)
docs/router_internals.md              Router-internal details (sub_intent mapping, logging)
docs/contracts.md                     the shared team contract (v1.3)
docs/HANDOFF_ROLE5.md                 hand-over to Role 5
docs/limitations.md                   what works now / current limitations
docs/RUN_LOCAL.md                     run the whole system on one machine
```

## TEAM CONTRACT v1.2 (source of truth for every agent)
v1.2 = merged team version (renumbered rules 1–11, §9 Response to UI, §10 Table ownership). Same content as the v1.1 this file used to carry; section numbers below follow the team file.

### 1. Input (Main Agent → any agent)
```json
{
  "request_id": "uuid",
  "company_id": "uuid",
  "conversation_id": "uuid",
  "channel": "whatsapp | instagram | web_chat | dashboard | test",
  "source": "customer | owner",
  "intent": "customer_service | marketing | seo | escalate | other",
  "sub_intent": "price_inquiry | complaint | ...",
  "discount_request": false,
  "message": "text",
  "attachments": [{"type": "image | shared_post | story_reaction", "url": "..."}],
  "history": [{"role": "customer | agent | owner", "text": "..."}]
}
```

### 2. Output (any agent → Main Agent)
```json
{
  "request_id": "uuid",
  "agent": "customer_service | marketing | seo",
  "status": "success | needs_info | escalated | error",
  "reply": "text sent to the customer or owner",
  "escalate": false,
  "escalation_reason": null,
  "confidence": 0.0,
  "data": {},
  "sources": ["product:123", "faq:45"]
}
```

### 3–4. Field rules and `data` shape
- `escalate = true` **only if** `status = "escalated"`; then `escalation_reason` is required, in Arabic (the owner reads it).
- `confidence < 0.6` → Main Agent escalates to the owner.
- `sub_intent`, `discount_request` come from the Router; agents must not change them.
- `channel = "test"` → evaluation traffic, hidden from the dashboard.
- `attachments`: each item `{type, url}`, `type` ∈ `image` / `shared_post` / `story_reaction`.
- `data` per agent: CS `{lead:{product,size,color,area,date}, price_range:{min,max}}` · Marketing `{posts:[{platform,caption,hashtags,suggested_time}]}` · SEO `{platforms:[{name,reason,source}], keywords:[], descriptions:[]}` · any error `{error:"..."}`.

### 5. Shared rules
1. Each agent is a separate n8n sub-workflow named `agent_<name>`. If it is built outside n8n (e.g. Leen's Python server), it must expose a Webhook that accepts and returns the same JSON.
2. Every DB query filters by `company_id`.
3. **No company-specific data in prompts or code** — everything comes from `business_profile`.
4. Table and field names: English snake_case.
5. Replies use the company's tone from `business_profile.tone`.
6. Agents never send anything outside; only the Main Agent sends.
7. On error: `status = "error"`, details in `data.error` (`{"error": "..."}`). The Main Agent escalates to the owner and writes `escalation_reason` in Arabic.
8. Agent doesn't answer within 30 s → treated as error → escalated. **Every real agent workflow must set `settings.executionTimeout = 30`** (same as the stubs) — the Execute Workflow node has no timeout option of its own.
9. `marketing` and `seo` only when `source = "owner"`.
10. Any change to this contract is agreed in the team group first.
11. `source = "owner"` is accepted **only when `channel` is `dashboard` or `test`**; any other channel sending it gets HTTP 400. (Otherwise a customer on a public channel could claim to be the owner and unlock marketing / seo.)

### 6. Names and fixed values
- Tables: plural English snake_case; columns snake_case, id = `<table>_id`. Workflows: `agent_<name>` (agents), `tool_<name>` (tools).
- Channels: `whatsapp`, `instagram`, `web_chat`, `dashboard`, `test`.
- Dates ISO 8601 with Jordan time (`2026-12-05T14:30:00+03:00`). Currency always `JOD`, price is a number, not a string.

### 8. LLM
Anthropic for all agents, one model for everyone (decided by the team). Any model / provider change needs team approval and is documented in the team contract.

### 10. Table ownership
- `business_profile`, `conversations`, `messages`: Role 5
- `agent_logs`, `escalations`: Role 2 (Mays)
- products / prices: Role 3

### 9. Response to UI (Main Agent → Role 5)
What the webhook `POST /webhook/main-agent` returns to the UI / dashboard:
```json
{
  "request_id": "uuid",
  "conversation_id": "uuid | null",
  "reply": "text to show/send to the customer",
  "escalated": false,
  "escalation_reason": null,
  "agent": "customer_service | marketing | seo | null",
  "intent": "customer_service | marketing | seo | escalate | other",
  "sub_intent": "price_inquiry | complaint | ...",
  "data": {}
}
```
- **`data` (v1.3, accepted — additive):** object, may be empty. The agent's `data` (e.g. `posts` for marketing, `lead` / `price_range` for CS) when an agent was called, its output is valid and `status != "error"`; otherwise `{}` (error, timeout, invalid output, escalate / other branches). Technical error details are never put in it (log only). Additive: no other field changes.
- `intent` = the final route after the Router rules (discount / low confidence / Rule 9), not the raw LLM intent.
- `escalated = true` when: Router escalates, the agent returns `status = "escalated"` or `"error"`, the agent times out / returns an invalid output, or `confidence < 0.6`. `escalation_reason` is then in Arabic.
- `agent = null` when no agent was called (escalate / other).
- `conversation_id` is echoed from the request; `null` until Role 5 creates conversations.
- When `channel = "test"` the response also carries `router`, `final_intent`, `prompt_tokens`, `completion_tokens`, `latency_ms`, `total_latency_ms`, `model` (read by `eval/eval_router.py`). Real channels never get these (`provider` is also included).
- Errors: HTTP 400 `{"error":"invalid_request","details":[...]}` for a bad request (e.g. `company_id` not a UUID, `channel` not in the list, `source = owner` from a channel other than `dashboard` / `test`).

## Real agents wired in (v0.8 / v0.9)
- **Marketing + SEO are real**: Leen's Python server (`POST {AGENT_MARKETING_SEO_URL}/agent`, default `http://host.docker.internal:8000`). The nodes `Agent: marketing` / `Agent: seo` in `router_workflow.json` are HTTP Request nodes (no longer Execute Workflow): body = the agent Input JSON from `Build agent request`, timeout 30000 ms (rule 8), **no `X-API-Key` header for now (`sendHeaders` is off — the JSON-headers expression was rejected by n8n as invalid JSON)**; `MARKETPILOT_API_KEY` stays in docker-compose / `.env.example` for later but is unused, On Error → Continue (regular output) so `Build final response` turns a failure / timeout / bad output into `status=error` + escalation. The response of the HTTP call is read exactly like the stub output.
- **Customer Service is the real agent** (Role 3's `agent_cs`, `n8n/agent_cs.json`) via Execute Workflow, `AGENT_CS_WORKFLOW_ID` = its workflow id. The CS stub is kept for tests. `AGENT_MARKETING_WORKFLOW_ID` / `AGENT_SEO_WORKFLOW_ID` are no longer used by the Router.
- Leen's server must echo `request_id` (otherwise the response is treated as invalid → escalated) and return the Output of the contract (`status`, `reply`, `confidence`, ...).

## Router facts
- Labels: 19 `sub_intent` values from Role 1 (labeled set on Drive, not in this repo). `intent` is derived by a fixed mapping, not chosen by the LLM (mapping in docs/router_internals.md §2).
- Non-text messages (image / shared post / story reaction without text) → rule, no LLM call (owner with no text → `other`).
- The webhook accepts the v1.2 Input (`message`, `history`, `attachments`, `source`, `conversation_id`) and the legacy format (`message_text`, `message_type`, `context.last_store_message`, used by the eval). `company_id` must be a UUID (test company: `00000000-0000-4000-8000-000000000001`), otherwise 400. `request_id` is generated (UUID) if missing; `source` defaults to `customer`.
- Logging: every decision → `mp.agent_logs` (+ `mp.escalations` if escalated) via the n8n Postgres credential `marketpilot_db`, **after** `Respond (final)` — a DB failure never affects the reply. `channel` must be one of the 5 channels and `request_id` / `conversation_id` must be UUIDs (else 400). Details: `docs/router_internals.md` §6.
- The Router prompt is generic (no company data, Shared rule 3). It sees SOURCE + the last 4 history messages. For `source = owner` the label is restricted to `marketing_request` / `seo_request` / `other` (enforced in code too).
- **Tune the prompt on `router_dev_30.csv` only.** Run `router_test_120.csv` once for the final reported number — never tune on test errors.
- Most important metric: escalation recall (a missed complaint is worse than a wrong price answer).
- Router LLM: **Anthropic (`claude-haiku-5-5`)** via `POST /v1/messages` — chosen because the whole team uses Anthropic. Selected by `LLM_PROVIDER=anthropic` (default) + `ROUTER_MODEL` + `ANTHROPIC_API_KEY` in `.env`. **Groq (`openai/gpt-oss-120b`) stays as a comparison option**: `LLM_PROVIDER=groq`, `ROUTER_MODEL=openai/gpt-oss-120b`, `GROQ_API_KEY`; `reasoning_effort: "low"` is sent only for `openai/gpt-oss*` models. The webhook accepts a `model` override only when `channel = "test"`. Test responses also carry `provider`; `eval_router.py` writes it in the report (`--sleep` defaults to 2 s for anthropic, 8 s for groq).
- Dev-machine only: Kaspersky HTTPS scanning breaks n8n→Anthropic/Groq (`SELF_SIGNED_CERT_IN_CHAIN`). Fix: root cert saved at `/home/node/.n8n/kaspersky-root.pem` (inside the n8n volume) + `NODE_EXTRA_CA_CERTS` in `.env`. Never set it on the server. Don't disable TLS verification instead.
- Router confidence threshold is **internal to the Router and per provider**: `ROUTER_CONFIDENCE_THRESHOLD_ANTHROPIC` = 0.5, `ROUTER_CONFIDENCE_THRESHOLD_GROQ` = 0.6 (legacy `ROUTER_CONFIDENCE_THRESHOLD` is only a fallback). It is different from the agents' `confidence < 0.6` rule of Contract v1.2. It changes `final_intent` only, never `router.intent`, so the eval's accuracy / escalation recall are unaffected by it (only "Sent to owner" moves).
- Groq-only limit: **200K tokens/day per model** → don't run dev and test on the same day.

## Known pending decisions (owner: Mays — don't decide them)
- Do photos (`media_share`) go to the CS agent or to the owner until vision is added?
- Final escalation cases — waiting for the store owner's answers.
