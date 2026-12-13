# MarketPilot AI — Router internals (v0.9)

> **The shared team contract (Input / Output / Field rules / Table ownership / Response to UI) lives in `docs/contracts.md` (v1.3). It is the source of truth.**
> This file only documents the Router's internal details. If anything here conflicts with `docs/contracts.md`, `docs/contracts.md` wins.

> **v0.4:** The webhook now accepts the contract v1.1 Input **and** the legacy format. `company_id` must be a UUID. `source` is validated (`owner` only from `dashboard` / `test`). The Router prompt is generic and sees `SOURCE` + the last 4 history messages. Added the owner labels `marketing_request` / `seo_request`.
> **v0.9 (contract v1.3, accepted — additive):** the Response to UI (§9 of the team contract) gets an additive `data` field (object, may be empty) = the agent's `data` when an agent was called, its output is valid and `status != error`; `{}` otherwise (error / timeout / invalid output / escalate / other). `data.error` is stripped, error details stay in `mp.agent_logs` only. Built in `Build final response`; `Respond (final)` still strips `_log`. Customer Service is now the real `agent_cs` (Execute Workflow, `AGENT_CS_WORKFLOW_ID`); Marketing / SEO are unchanged from v0.8. Workflow renamed "Main Agent v0.9 (Claude)".
> **v0.8:** Marketing and SEO are the real agents (Leen's Python server): `Agent: marketing` / `Agent: seo` are now HTTP Request nodes → `POST {AGENT_MARKETING_SEO_URL}/agent` (env, default `http://host.docker.internal:8000`), JSON body = the agent Input built by `Build agent request`, timeout 30 s, no `X-API-Key` header for now (`sendHeaders` off; `MARKETPILOT_API_KEY` is kept in the env but unused), On Error → Continue. `Build final response` is unchanged: an HTTP error / timeout produces `{error: ...}`, a bad body fails the `status` / `request_id` check; both → `agent_error` escalation. The Customer Service path is unchanged (stub, Execute Workflow). Workflow renamed "Main Agent v0.8 (Claude)". No change to the Router prompt or to the response to the UI.
> **v0.7:** Prompt: stricter `customization_request` (explicit request only; "do you make something like this?" → `product_inquiry`; measurements alone → `product_specification`), wider `other` (jokes/side comments even with a place name). Per-provider Router confidence threshold (§4.3).
> **v0.6:** The Router LLM provider is configurable: `LLM_PROVIDER=anthropic` (default, `claude-haiku-5-5`, Messages API) or `groq` (comparison). Workflow renamed "Main Agent v0.7 (Claude)"; the LLM node is `Router LLM`. Token counts are normalised to `prompt_tokens` / `completion_tokens` for both providers (Anthropic `usage.input_tokens` / `output_tokens`), so `mp.agent_logs` and the eval are unchanged. Responses for `channel = test` also carry `provider`. No contract v1.1 change.
> **v0.5:** Every decision is logged to `mp.agent_logs` (and `mp.escalations` when escalated) **after** the reply is sent (§6). New escalation triggers `source_not_owner` and `agent_escalated` (DB migration `database/main_agent/migrations/002_escalation_triggers.sql`). New 400 validation: `channel` must be one of the 5 channels; `request_id` / `conversation_id`, if sent, must be UUIDs.
> v0.4: the webhook accepts the v1.1 Input and the legacy format; `company_id` must be a UUID; `source` validated; generic prompt.
> v0.3: removed every format that conflicted with contract v1.1 (agent response shape, reply shape, `chat_widget`, etc.).

**Owner:** Mays (Role 2 — Main Agent & Integration)

---

## 1. Router webhook input

`POST /webhook/main-agent` — two formats are accepted (detected per field, not per request).

### 1a. Contract v1.1 (use this for new code)

```json
{
  "request_id": "7f1c2e9a-3b4d-4c1e-9a2f-1b2c3d4e5f60",
  "company_id": "00000000-0000-4000-8000-000000000001",
  "conversation_id": "9d2f6a10-5c3e-4b7a-8e21-0a1b2c3d4e5f",
  "channel": "web_chat",
  "source": "customer",
  "message": "كم سعر الكنباية الزاوية؟ وفي توصيل لإربد؟",
  "attachments": [{ "type": "image", "url": "https://..." }],
  "history": [{ "role": "agent", "text": "الكورنر ٦٧٥ دينار" }]
}
```

### 1b. Legacy (still used by `eval/eval_router.py`)

```json
{
  "request_id": "7f1c2e9a-3b4d-4c1e-9a2f-1b2c3d4e5f60",
  "company_id": "00000000-0000-4000-8000-000000000001",
  "channel": "test",
  "message_type": "text",
  "message_text": "كم سعر الكنباية الزاوية؟",
  "context": { "last_store_message": "الكورنر ٦٧٥ دينار" }
}
```

| Field | Required | Notes |
|---|---|---|
| `company_id` | **yes** | Must be a UUID, otherwise 400. Test company: `00000000-0000-4000-8000-000000000001` |
| `channel` | **yes** | Exactly one of `whatsapp` · `instagram` · `web_chat` · `dashboard` · `test`, otherwise 400 (the DB CHECK would reject anything else) |
| `message` / `message_text` | yes unless an attachment is sent | v1.1 name wins if both are present |
| `source` | no | `customer` (default) or `owner`. **`owner` only when `channel` is `dashboard` or `test`**, otherwise 400. Any other value → 400 |
| `request_id` | no | Generated (UUID v4) if missing. If sent it must be a UUID, otherwise 400 |
| `conversation_id` | no | Echoed back; `null` if missing. If sent it must be a UUID, otherwise 400 |
| `attachments[]` | no | `{type: image \| shared_post \| story_reaction, url}`. If missing and legacy `message_type` is `image` / `shared_post` / `story_reaction`, one attachment `{type, url: null}` is derived |
| `history[]` | no | `{role: customer \| agent \| owner, text}`. If missing and `context.last_store_message` exists, it becomes `[{role: "agent", text}]`. The **last 4** go into the prompt; the **whole** array is passed to the agent |
| `message_type` (legacy) | no | `text` · `image` · `shared_post` · `story_reply_text` · `story_reaction` · `audio` |
| `model` | no | **Only honoured when `channel = "test"`** (to compare models in the eval); ignored otherwise |

Validation failures return HTTP 400: `{"error":"invalid_request","details":[...]}`.

---

## 2. Router output (inside Main Agent)

```json
{
  "sub_intent": "price_inquiry",
  "intent": "customer_service",
  "confidence": 0.91,
  "discount_request": false,
  "reason": "Customer asks about the price",
  "source": "llm"
}
```

- `sub_intent`: one of Role 1's 19 labels (same names as `test_set_router_150`) **plus** `marketing_request` / `seo_request` (owner only, not in Role 1's data).
- `intent`: **not** chosen by the LLM — derived from `sub_intent` with the table below.
- `source`: `llm`, or `rule` for messages with no text (no LLM call). *(This `source` is who decided — not the contract's `source = customer | owner`.)*

## 3. `sub_intent` → `intent` mapping

| intent | sub_intents | Routed to | Share of the 150 |
|---|---|---|---|
| `customer_service` | price_inquiry, product_inquiry, product_specification, availability_inquiry, delivery_inquiry, store_information, product_images_request, cleaning_care_inquiry, payment_inquiry, media_share, context_dependent | CS Agent | 108 (72%) |
| `escalate` | complaint, customization_request, purchase_intent, order_inquiry, invoice_request | Owner | 21 (14%) |
| `other` | greeting, thanks_feedback, other | Fallback reply | 21 (14%) |
| `marketing` | marketing_request (owner, from dashboard) | Marketing Agent | 0 |
| `seo` | seo_request (owner, from dashboard) | SEO Agent | 0 |

Per contract v1.1, `marketing` and `seo` are only valid when `source = "owner"`.

## 4. Rules applied after the mapping (in order)

1. **Owner restriction (in code, not only in the prompt):** if `source = owner` and the LLM returns anything other than `marketing_request` / `seo_request` / `other` → `other`. `discount_request` is forced to `false` for the owner.
2. `discount_request = true` → escalate (`discount_request`), even if `sub_intent` is `price_inquiry`.
3. `confidence < threshold` → escalate (`low_confidence`). The threshold is **internal to the Router** and set per provider: `ROUTER_CONFIDENCE_THRESHOLD_ANTHROPIC` (default **0.5**) / `ROUTER_CONFIDENCE_THRESHOLD_GROQ` (default 0.6); the old `ROUTER_CONFIDENCE_THRESHOLD` is only a fallback. It is **not** the agents' limit: the `confidence < 0.6` → escalate rule of Contract v1.1 applies to the `confidence` in an **agent's output** and is unchanged. It does not affect `router.intent` (the eval's accuracy and escalation recall/precision); it only changes `final_intent`.
4. Message with no text: owner → `other`; customer: `story_reaction` → `context_dependent`; `image` / `shared_post` → `media_share`. Customer media goes to the CS Agent (needs vision or a clarifying question). *(Pending decision: whether photos go to the CS Agent or the owner until vision is added.)*
5. **Rule 9 (in "Build agent request"):** `marketing` / `seo` with `source != owner` → escalate (`source_not_owner`).

**Not escalated (policy answer exists in test_set_cs_50):** delivery outside Jordan (no), installments (no), returns (only for manufacturing defects), upholstery (no), mattresses (not sold), payment (cash / CliQ), warranty (4 years on rooms).

## 5. Escalation triggers (`mp.escalations.trigger`)

Internal trigger codes. Temporary — from the store's real messages, to be confirmed with the owner. (The Arabic `escalation_reason` an agent returns is defined in `docs/contracts.md`.)

| Trigger | Example |
|---|---|
| `discount_request` | negotiating / asking for a lower price (router flag) |
| `order_confirmation` | purchase_intent, order_inquiry, invoice_request |
| `complaint` | complaint (damage, wrong size, delay, privacy / removal request, no follow-up) |
| `custom_size` | customization_request (made-to-measure, copy from photo, modify) |
| `low_confidence` | Router confidence below threshold |
| `router_escalate` | Router chose `escalate` without a specific trigger |
| `source_not_owner` | marketing / seo request that did not come from the owner (Rule 9) |
| `agent_error` | Specialized agent failed, timed out (30 s) or returned an invalid output |
| `agent_escalated` | The agent itself returned `status = "escalated"` (if `discount_request` is true the trigger is `discount_request` instead) |

An agent answering with `confidence < 0.6` is logged with trigger `low_confidence`.
Status flow: `open` → `in_progress` → `resolved`. Full DDL: `database/main_agent/init.sql`. The `trigger` CHECK list must stay in sync with `TRIGGERS` in the "Build final response" node and with `database/main_agent/migrations/`.

## 6. Logging (`mp.agent_logs`, `mp.escalations`)

Order inside the workflow: `Build final response` → **`Respond (final)`** → `Log decision` → `Escalated?` → `Save escalation`.
The reply is sent **before** any DB write, so a slow or failing DB never delays or changes the customer's reply. Both Postgres nodes use the n8n credential `marketpilot_db`, `connectionTimeout = 5 s`, `onError = continueRegularOutput`. If a write fails the row is simply missing (check n8n Executions).

| Column (`agent_logs`) | Value |
|---|---|
| `request_id, company_id, conversation_id, channel, source, customer_id, message_text` | from the request (`message_text` = `''` when empty) |
| `sub_intent, discount_request, confidence, reason` | the Router's decision |
| `intent` | the **final** intent after the rules and Rule 9 |
| `routed_to` | derived from the final `intent`: `cs_agent` / `marketing_agent` / `seo_agent` / `owner` / `fallback` |
| `agent` | the agent that was **called** (NULL if none) — never the free text an agent returns |
| `agent_status` | the agent's `status`; `error` if the output was invalid / timed out; NULL if no agent ran |
| `escalated` | final result sent to the UI |
| `model, prompt_tokens, completion_tokens` | the Router's LLM call (rule route: NULL model, 0 tokens); `model` is the name the provider echoes back, whichever `LLM_PROVIDER` is active |
| `latency_ms` | **total** time from request to reply (the Router-only time is still returned to the eval as `latency_ms` on `channel = test`) |

`mp.escalations` row: `request_id, company_id, conversation_id, channel, customer_id, message_text, trigger, escalation_reason` (Arabic), `status = 'open'`.

**Known gaps:** requests rejected with 400 are not logged; a valid UUID `company_id` that does not exist in `mp.companies` fails the FK, so the reply is sent but nothing is logged (to be handled with a company lookup later).
