# MarketPilot AI

A multi-agent AI platform that manages digital marketing and customer service for small businesses across multiple platforms, with the business owner in control of every important decision.

**Course:** Applied AI Studio (Selected Topics in AI 1)
**Team:** Digital Minds (Group 6)
**Pilot business:** a furniture store in Jordan (real data, anonymized)

---

## What it does

| Agent | Role |
|---|---|
| **Main Agent** | Understands each request, routes it to the right agent, validates the result, and escalates to the owner when needed (Human-in-the-Loop) |
| **Customer Service Agent** | Answers customers from the catalog and FAQ, gives "starting from" price ranges, collects order details, and escalates hard cases |
| **Marketing Agent** | Plans content and drafts posts adapted to each platform |
| **SEO Agent** | Suggests keywords and descriptions, and recommends the best platforms for each business (SEO Personalization) |

## Example workflow

1. A customer asks on the web chat: "How much is the sofa?"
2. The Main Agent detects the request is unclear and asks for the model and size.
3. The request is routed to the Customer Service Agent.
4. The agent searches the catalog and replies with a "starting from" price.
5. The Main Agent checks the reply is grounded in the store's data.
6. Final prices and complaints go to the owner's dashboard: **Approve / Edit / Reject**.
7. Every step is logged in `agent_logs`.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Streamlit (owner dashboard), HTML / CSS / JS (customer web chat) |
| Agents & workflows | n8n |
| LLM | Anthropic (one model for all agents) |
| Database | Supabase (PostgreSQL) |

## Repository structure

```
marketpilot-ai/
├── n8n/
│   ├── agents/      # exported agent workflows (agent_<name>.json)
│   └── tools/       # exported tool workflows (tool_<name>.json)
├── database/        # schema, migrations, sample (fake) seed data
├── app/
│   ├── dashboard/   # owner dashboard (Streamlit)
│   └── web_chat/    # customer chat widget (HTML/CSS/JS)
├── eval/            # evaluation scripts and results (no real customer messages)
├── docs/            # agent contract, reports, limitations
├── .env.example     # required environment variables (no real keys)
└── README.md
```

## Getting started

1. Clone the repo and create your branch:
   ```bash
   git clone <repo-url>
   cd marketpilot-ai
   git checkout -b feature/<your-name>
   ```
2. Copy `.env.example` to `.env` and fill in your own keys. Never commit `.env`.
3. Import the workflows from `n8n/` into your n8n instance.
4. Run the database schema from `database/` in Supabase.
5. Run the dashboard:
   ```bash
   cd app/dashboard
   pip install -r requirements.txt
   streamlit run app.py
   ```

## Team rules

- Follow the agent contract in [`docs/contracts.md`](docs/contracts.md). Any change needs team approval.
- Work on `feature/<name>` branches and merge through Pull Requests.
- Write clear commit messages (e.g. `add routing to main agent`).
- **Never commit:** API keys, `.env`, real customer messages, phone numbers, or payment details.
- Export n8n workflows to `n8n/` after every important change.

## Team roles

| # | Role |
|---|---|
| 1 | Data & Evaluation Lead |
| 2 | Main Agent & Integration |
| 3 | Customer Service Agent |
| 4 | Marketing & SEO Agents |
| 5 | App, Dashboard & Deploy |

## Status

See [`docs/limitations.md`](docs/limitations.md) for current limitations and remaining tasks.
