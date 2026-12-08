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

The dashboard reads the team's files from `team_data/` at the repo root (git-ignored, never uploaded).
See `team_data/README_LOCAL.md` for where each file goes. Everything follows `docs/contracts.md`
and is filtered by `company_id`.

| Page | What comes from `team_data/` |
|---|---|
| 1. Project setup | **Team files** box: which files exist, link the project to a `company_id`, refresh |
| 2. Data input | Products (`02_Products/products.csv`), daily numbers (`06_Baseline/performance.csv`), owner answers |
| 3. Dashboard | Agent status from real outputs. If an agent is not linked: "Waiting for the agent function to be linked" |
| 4. Content approval | Agent outputs (`agent_outputs/<company_id>/*.json`) become cards. Decisions are written to `owner_decisions/<company_id>.json` for the Main Agent. **Ask an agent** sends a contract request |

A missing file shows "Not available in the current files" instead of invented numbers.

**For teammates: linking an agent**

```python
import agents_bridge

def my_agent(request: dict) -> dict:      # contract input (§1) -> contract output (§2)
    ...

agents_bridge.register_agent("marketing", my_agent)   # main | customer_service | marketing | seo
```

Or put `N8N_MAIN_AGENT_WEBHOOK` in `.env`, and requests go to the Main Agent webhook.
Ready-made calls: `ask_main_agent()`, `run_marketing()`, `run_customer_service()`, `run_seo()`,
`validate_response()` (checks a reply against the contract).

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
