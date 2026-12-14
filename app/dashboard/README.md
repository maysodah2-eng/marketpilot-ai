# MarketPilot AI — Streamlit App (Part 5: App, Dashboard & Deploy)

A reusable marketing dashboard for **any small business**: furniture store,
café, fashion shop, salon and more. The furniture store in Amman is the first
test project, and a café demo shows how the app adapts to a different business.

## Run it

```powershell
cd marketpilot-ai/app/dashboard
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The app opens at http://localhost:8501. Stop it with `Ctrl + C`.
When you save a `.py` file, the app reloads by itself (`runOnSave` is on).

## Log in

The app opens on a **Log in / Sign up** screen.

* Demo account for testing: `demo@marketpilot.test` / `demo1234`
* New accounts are saved in `data/users.json` (passwords are stored as salted hashes, never as plain text).
* Refreshing the browser page logs you out (the login lives in the browser session).
* For a real deployment you can switch to Google / Microsoft sign-in with Streamlit's `st.login()`;
  it needs a client ID and secret in `.streamlit/secrets.toml`.

## The sections

The menu has only the 4 sections. Extra options are folded inside expandable sections ("More details", "Manage projects", ...).

| Page | On the screen | Folded away (expanders) |
|---|---|---|
| 1. Project setup | One form: name, business type, city, channels → **Save** | Description, country, currency, working hours · channel accounts · catalog words · manage projects |
| 2. Data input | Tabs: items (search, add, edit table), daily numbers, notes | Saved numbers table · import / export files |
| 3. Dashboard (opens first) | Period + channel filter, 4 key numbers, 2 charts, agent status | More charts and the raw numbers |
| 4. Content approval | Status tabs with counts, one card per suggestion: Approve / Edit / Reject / Undo | Search & filters · edit in a table · add a suggestion manually |

Every save shows a short confirmation message and is written to `data/projects/<id>.json`.

## Files

| File | Purpose |
|---|---|
| `app.py` | Entry point: theme, logo, sidebar menu and project switcher |
| `app_pages/*.py` | One file per page |
| `data/mock_data.py` | **All demo data and business templates** (add a new business type here) |
| `data/data_loader.py` | **The only file that reads/writes data**: JSON projects, CSV import, team drop-folder |
| `utils/state.py` | Keeps the active project in memory; `save()` writes it to JSON |
| `app_pages/login.py` | Log in / Sign up screen |
| `data/users.py` | User accounts (sign up, log in, password hashing, demo account) |
| `utils/art.py` | Illustrations drawn as SVG code (login picture, page headers, empty states) |
| `utils/i18n.py` | **Arabic / English**: the `t()` function, the language switch, and the Arabic dictionary (`AR`) |
| `utils/ui.py` | Shared design pieces: CSS (+ right-to-left rules for Arabic), page headers, KPI tiles, badges |
| `utils/charts.py` | Chart styles (Altair) |
| `utils/metrics.py` | KPI calculations (period totals, % change, engagement rate) |
| `.streamlit/config.toml` | Colors and theme. Change `primaryColor` to re-brand the app |
| `assets/` | Logo and icon |
| `data/projects/*.json` | One saved file per project (created automatically) |
| `data/team/README.md` | File formats your teammates should send |

## Team data and agents (`agents_bridge.py`)

`agents_bridge.py` is the only file that talks to the team's system. Everything it returns follows
`docs/contracts.md` v1.2 (request §1, response §2) and is filtered by `company_id`.
Link a project in **Project setup → Team connections** (enter its `company_id`).

| Source in the repo | Used for | Status today |
|---|---|---|
| PostgreSQL, schema `mp` (`team_db.py`) | Companies, profile, Main Agent log, owner inbox, chat history | Connected (Docker, `n8n/main_agent`) |
| `Leen_Marketing_SEO/` (Marketing + SEO agents) | **Ask an agent**: plan, captions, keywords, presence, competitors, website check, Google Search results | Connected (in-process; or set `MARKETPILOT_AGENTS_URL` to its Flask server) |
| The company's posts CSV (named in its profile in that package) | Dashboard numbers | Connected. Followers are not in this file, so they show "Not available" |
| `n8n/agent_cs.json` + `database/cs_*.sql` (`cs_data.py`, read only) | Prices & policies tab, Customer Service card, products | Needs `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` (or the tables in the same Postgres) |
| `N8N_MAIN_AGENT_WEBHOOK` / `N8N_CS_AGENT_WEBHOOK` (optional) | Chat. Defaults: `localhost:5678/webhook/main-agent` and `/webhook/lemon-cs` | Needs the workflows imported and active in n8n |
| `ANTHROPIC_API_KEY` (optional `ANTHROPIC_MODEL`) | Captions, and all the agents inside n8n | Without it captions show `LLM_NOT_CONFIGURED` |

The package answers in contract v1.2. A `company_id` is linked to one of its profiles in
`Leen_Marketing_SEO/marketpilot/data/company_map.json`. A company that is not there gets an error, never LeMoN's data.
The app never uses `MARKETPILOT_LLM=mock`, so no fake captions are shown.

For teammates: `agents_bridge.register_agent("customer_service", my_fn)` links any agent function
(contract input -> contract output). Ready-made calls: `call_team_task()`, `run_marketing()`, `run_seo()`,
`run_customer_service()`, `ask_main_agent()`, `validate_response()`.

## Connecting teammates' data (simple drop-folder)

1. **Easiest:** put their files in `data/team/<project-id>/`
   (`agents_status.json`, `content_suggestions.json`, `items.csv`, `performance.csv`).
   The app picks them up automatically, or when you press **Sync team files**.
   The formats are described in `data/team/README.md`.
2. **One-off CSV:** use Data input → Import / export → Import a CSV file.
   Column names like `product`, `price_jod` and `material` are recognised automatically.
3. **API or database later:** edit `load_project()` / `save_project()` in `data/data_loader.py`.

## Start over with the demo data

Go to Project setup → Projects → **Restore the demo projects**, or delete the
`data/projects` folder and restart the app.
