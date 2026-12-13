# Run the whole system on one machine (Main Agent v0.9)

Everything below runs locally. **Never commit a `.env` file or paste a real key into any file in the repo.**

## 0. What you need

- Docker Desktop (running)
- Python 3.11+ (for Leen's server and the dashboard)
- Your own keys: Anthropic API key, a Supabase project (the "Lemon" one), a Cohere API key

## 1. Start n8n + Postgres

```bash
cd n8n/main_agent
cp .env.example .env        # then edit .env: set POSTGRES_PASSWORD and ANTHROPIC_API_KEY
docker compose up -d
```

Open http://localhost:5678 and create the n8n owner account. The tables (schema `mp`) are created automatically on the **first** start of an empty database. For an existing database apply `database/main_agent/migrations/*.sql` instead. **Never run `docker compose down -v`** unless you want to wipe the database.

## 2. Create the n8n credentials

In n8n: Credentials → Create. The names must match exactly, because the workflows refer to them by name.

| Credential name | Type | Used by |
|---|---|---|
| `marketpilot_db` | Postgres: host `postgres`, port `5432`, database / user / password = the `POSTGRES_*` values in `.env` | Router logging (`mp.agent_logs`, `mp.escalations`) |
| `Anthropic` | Anthropic API | Customer Service agent |
| `Supabase Lemon` | Supabase API (project URL + service key) | Customer Service agent (products / prices) |
| `Cohere` | Cohere API | FAQ search tool (`n8n/tool_faq_ingest.json`) |

The Router itself reads `ANTHROPIC_API_KEY` from the n8n environment (`.env`), not from a credential.

## 3. Import and publish the workflows

In n8n: Workflows → Import from file. Import in this order:

1. `n8n/agent_cs.json` (Customer Service) and `n8n/tool_faq_ingest.json`
2. `n8n/main_agent/router_workflow.json` (the Router / Main Agent)

Open each imported workflow, check that every node has its credential selected, and **Publish** (activate) it. The agent workflow must be published for the Router to call it.

## 4. Set `AGENT_CS_WORKFLOW_ID`

1. Open the imported Customer Service workflow and copy its ID from the URL: `http://localhost:5678/workflow/<ID>`.
2. Put it in `n8n/main_agent/.env`: `AGENT_CS_WORKFLOW_ID=<ID>`.
3. Apply it: `docker compose up -d --force-recreate n8n` (this keeps the database).

`AGENT_MARKETING_WORKFLOW_ID` / `AGENT_SEO_WORKFLOW_ID` are no longer used by the Router (Marketing and SEO go over HTTP).

## 5. Run Leen's Marketing / SEO server

```bash
cd Leen_Marketing_SEO
python -m pip install -r requirements.txt
cp -n .env.example .env     # then edit .env: set ANTHROPIC_API_KEY and ANTHROPIC_MODEL
python -m marketpilot.server
```

It listens on port 8000. Check http://127.0.0.1:8000/health. n8n (inside Docker) reaches it at `http://host.docker.internal:8000` (the default of `AGENT_MARKETING_SEO_URL`).

## 6. Run the dashboard

```bash
cd app/dashboard
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Put `N8N_MAIN_AGENT_WEBHOOK=http://localhost:5678/webhook/main-agent` in the repo-root `.env` (copy of the root `.env.example`). Use the company with `company_id = 00000000-0000-4000-8000-000000000001` (LeMoN); other ids are not mapped by Leen's server yet.

## 7. Quick check (PowerShell)

```powershell
function Test-MA($msg, $source, $channel) {
  $body = @{ company_id="00000000-0000-4000-8000-000000000001"; channel=$channel; source=$source; message=$msg } | ConvertTo-Json
  Invoke-RestMethod -Uri "http://localhost:5678/webhook/main-agent" -Method Post -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body)) | ConvertTo-Json -Depth 5
}
Test-MA "قديش سعر غرفة النوم الستاندر؟" "customer" "web_chat"
```

You should get JSON with `reply`, `intent`, `escalated`, and `data`. Then check the logs: `docker compose exec postgres psql -U <POSTGRES_USER> -d <POSTGRES_DB> -c "select * from mp.agent_logs order by 1 desc limit 3;"`.

## Troubleshooting

- **Marketing / SEO always escalates:** Leen's server is not running, or `AGENT_MARKETING_SEO_URL` is wrong.
- **Customer Service always escalates:** `AGENT_CS_WORKFLOW_ID` is empty / wrong, or the workflow is not published.
- **`SELF_SIGNED_CERT_IN_CHAIN` (dev machines with HTTPS-scanning antivirus only):** set `NODE_EXTRA_CA_CERTS` as described in `.env.example`.
- Limits of the current version: see `docs/limitations.md`.
