# Current Limitations and Remaining Tasks

_Status of the Main Agent integration: v0.9 (contract v1.3 accepted)._

## What works now

- **Router on Claude** (`claude-haiku-5-5`): classifies each message into one of 19 `sub_intent` values; `intent` comes from a fixed mapping. Non-text messages are handled by rules without an LLM call.
- **Customer Service agent** (Role 3's `agent_cs`) is called through **Execute Workflow** (`AGENT_CS_WORKFLOW_ID`).
- **Marketing and SEO agents** (Leen's Python server) are called through **HTTP** (`POST {AGENT_MARKETING_SEO_URL}/agent`, default `http://host.docker.internal:8000`).
- **Logging and escalations in Postgres:** every decision goes to `mp.agent_logs`, and escalated ones also to `mp.escalations`. Logging runs after the reply, so a DB failure never changes the reply.
- **Error handling:** **retry (3 tries, 3 s apart) on the Router LLM call only**; agent calls (CS, Marketing, SEO) have a 30 s timeout and **no retry**; request and response validation (a bad request returns HTTP 400; an invalid agent output is treated as an error). A failure, timeout or invalid output becomes `status = "error"` and an **escalation** to the owner with an Arabic reason.

## Current limitations (Main Agent v0.9)

- **The webhook has no authentication.** `POST /webhook/main-agent` accepts any caller; `MARKETPILOT_API_KEY` / the `X-API-Key` header are reserved but OFF.
- **Everything runs locally.** Leen's server and n8n run on a developer machine; there is no public URL, so WhatsApp / Instagram webhooks and other people cannot reach the system yet.
- **Logging goes to the local Postgres** (schema `mp`), not to Supabase.
- **Marketing replies are long and technical**.
- **Single caption on a specific topic is not supported.** A request like "اكتبلي كابشن لعرض غرف السفرة" still returns the default `write_captions` weekly result, because the adapter keeps the default for caption requests. Single caption on a specific topic needs topic support in Leen's `write_captions` (planned after Phase 4).
- **Adapter task routing (`contract_v12_input.py`) uses keywords.** The Router only sends `marketing_request` / `seo_request`, so the task is chosen from Arabic keywords in the message (posting times and performance → `analyze_performance`, "N بوستات" → `posts_per_week` 1-14, website / digital presence / keywords with `top_n` for SEO). Anything unmatched keeps the old default (`write_captions` / `keyword_research`). Posting times come from the performance analysis of past posts (`by_time_slot`, `by_weekday`), not from a dedicated task.
- **Not routed by the adapter:** `compare_competitors` and `search_console_performance` (the latter needs `start_date` / `end_date`).
- **`website_seo` currently returns `audit_status = not_applicable`** for the test company (the profile says the owner confirmed there is no website), so no real website audit runs yet.
- **`write_captions` can return `status = escalated`** with fewer posts than requested, because posts that need the owner's review are held back from `data.posts` (existing behaviour of Leen's agent).
- **SEO `data.platforms` is empty** (the contract shape is `platforms:[{name,reason,source}]`, but the agent does not fill it yet).
- **The dashboard company must use `company_id = 00000000-0000-4000-8000-000000000001`** (LeMoN). Leen's `company_map.json` maps this id to the `lemon` profile.
- **Router final run (26 Dec):** all 150 labelled messages, once, no prompt change: route 94.7%, message type 84.7%, escalation recall 85.7% (3 missed: 2 custom-size requests, 1 order question), precision 81.8% (4 false alarms, all predicted `purchase_intent`). About 29 of the 150 were used while developing the prompt, so the figures may be slightly optimistic.
- **Router `max_tokens` 2000:** with 500, Claude's thinking used the whole budget and every message came back as `other` (seen on demo day). Fixed in PR #17.
- **Emails (owner notification on escalation) are not built yet.**

## Pilot-level limitations

- Only one live channel (web chat). Other platforms get drafts that the owner approves.
- Prices are "starting from" ranges, because the pilot store has no fixed prices. The owner sets the final price.
- Instagram, TikTok and Facebook integrations need platform approval (business accounts / app review).
- Marketing and SEO agents are early versions.
- Evaluation uses a small, human-labeled test set.

## Remaining tasks

| Task | Owner (role) | Status |
|---|---|---|
| Main Agent: routing, checks, error handling | 2 | |
| Customer Service Agent and tools | 3 | |
| Marketing and SEO agents | 4 | |
| Owner dashboard and approval queue | 5 | |
| Customer web chat | 5 | |
| Database schema reviewed against the contract | 2, 3 | |
| Router test set (150 labeled messages) | 1 | |
| Evaluation: router, customer service, SUS | 1 | |
| End-to-end integration | 2 | |
| Demo video and progress report | All | |
