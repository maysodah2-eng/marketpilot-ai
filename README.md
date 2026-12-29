# MarketPilot AI

A multi-agent AI system that handles customer service and digital marketing for a small business, with the shop owner approving every important decision.

**Course:** Selected Topics in Artificial Intelligence (2), 0135496
**Team:** Digital Minds (Group 6)
**Pilot business:** LeMoN Furniture, a furniture shop in Amman (real data, customer data kept off GitHub)
**Status:** final submission (31/12/2026), working end to end on one machine

---

## What is inside the MVP

| Part | What it does | Built with | Owner |
|---|---|---|---|
| **Main Agent** | Validates every message, classifies it with Claude (19 message types), applies fixed rules (discounts and low confidence go to the owner), routes it to one agent, checks the reply, and logs every decision | n8n, Claude Haiku, Postgres | Mays (Role 2, team lead) |
| **Customer Service Agent** | Answers customers from the shop's own prices, policies and FAQ; a price guard blocks any price that did not come from a tool | n8n, Claude Sonnet, Supabase, Cohere embeddings | Ahmad (Role 3) |
| **Marketing Agent** | Analyzes 89 Instagram posts, plans the week's posts and drafts captions; a safety guard checks every caption | Python (Flask API), Claude | Leen (Role 4) |
| **SEO Agent** | Finds keyword gaps between what customers ask and what the shop posts; checks digital presence | Python (Flask API) | Leen (Role 4) |
| **Owner Dashboard** | Project setup, data input, Instagram analytics, content approval (approve / edit / reject), chat with the Main Agent; works on mobile | Streamlit | AbedAlrhman (Role 5) |
| **Data and Evaluation** | Real LeMoN data, 150 labelled router messages, 50 approved customer service cases, evaluation workbook and error log | Supabase, Excel | Sadeen (Role 1) |

## How a request flows

```
Customer (web chat)  ─┐
                      ├─►  Main Agent (n8n)  ─►  Customer Service | Marketing | SEO
Shop owner (dashboard)┘    validate · classify · rules · route · check · log
                                   │
                                   └─►  Postgres: agent_logs, escalations (owner inbox)
```

Example: the owner writes "جهزلي بوستات الأسبوع" in the dashboard. The Main Agent routes it to the Marketing Agent, which plans 5 posts from real performance data and drafts captions. The posts come back as cards, and nothing is published until the owner approves.

## Results (Phase 4)

| Measure | Result |
|---|---|
| Router: correct route (all 150 labelled messages, final run) | **94.7%** (142/150) |
| Router: exact message type, 19 labels (final run) | 84.7% (127/150) |
| Router: messages that must reach the owner, caught (recall) | 85.7% (18 of 21) |
| Router: owner alerts that were right (precision) | 81.8% (18 of 22) |
| Router: average classification time | 1.2 s |
| Customer Service: price safety / contract format (automatic, 40 cases) | 100% / 100% |
| Customer Service: human review (1 to 5) | accuracy 3.6, relevance 4.4, completeness 3.7 |
| Customer Service: hallucination cases (human review) | 11 of 40, logged in the error log |
| Marketing: weekly plan | 5 posts, every caption checked by the guard |

The final router run used all 150 labelled messages once, with no prompt change (claude-haiku-5-5, 26 Dec). About 29 of them were used while developing the prompt, so the router figures may be slightly optimistic. Most wrong message types stay inside customer service, so the customer still reaches the right agent. Full details: `docs/limitations.md`.

## Run it locally

Step by step guide: [`docs/RUN_LOCAL.md`](docs/RUN_LOCAL.md). In short:

1. `n8n/main_agent`: copy `.env.example` to `.env`, add your own keys, then `docker compose up -d`, import and publish the workflows.
2. `Leen_Marketing_SEO`: `python -m marketpilot.server` (port 8000).
3. `app/dashboard`: `pip install -r requirements.txt`, then `python -m streamlit run app.py`.
4. In the dashboard, link the project to LeMoN's `company_id` from **Project setup → Team link**.

You need your own Anthropic key, plus Supabase and Cohere keys. **Never commit `.env` or any key.**

## Repository structure

```
marketpilot-ai/
├── n8n/
│   ├── main_agent/          # Main Agent workflow, router prompt, docker-compose
│   ├── agent_cs.json        # Customer Service Agent workflow
│   └── tool_faq_ingest.json # FAQ embedding ingestion
├── Leen_Marketing_SEO/      # Marketing and SEO agents (Python, Flask API, tests)
├── app/dashboard/           # Owner dashboard (Streamlit)
├── database/                # Supabase schema and seeds, Main Agent and dashboard tables
├── eval/                    # Evaluation scripts and plans (no real customer messages)
├── Data-Evaluation/         # Data and evaluation notes
└── docs/
    ├── contracts.md         # Team contract v1.3 (what each agent receives and returns)
    ├── router_internals.md  # Router labels, mapping and rules
    ├── limitations.md       # Current limitations and remaining tasks
    └── RUN_LOCAL.md         # How to run the whole system
```

## Current limitations

- Runs on one machine; no public URL yet, and the Main Agent webhook has no authentication.
- The product catalogue (45 products, 10 prices confirmed by the shop) was loaded on 28/12 after the customer service evaluation; v0.3 is not re-evaluated yet.
- Some long dashboard tasks call the Marketing and SEO server directly instead of through the Main Agent.
- Marketing replies can be long and partly in English; a caption on a specific topic is not supported yet.

Next steps: host the system, connect WhatsApp, and connect the store's real Instagram account for publishing.

## Team rules

- Follow the contract in [`docs/contracts.md`](docs/contracts.md); any change needs team approval.
- Work on `feature/<name>` branches and merge through pull requests.
- **Never commit:** API keys, `.env`, real customer messages, phone numbers or payment details.
