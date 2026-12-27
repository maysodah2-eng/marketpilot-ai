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
`docs/contracts.md` v1.3 (request §1, response §2, chat reply §9 with `data`) and is filtered by `company_id`.
Link a project in **Project setup → Team connections** (enter its `company_id`).

| Source in the repo | Used for | Status today |
|---|---|---|
| PostgreSQL, schema `mp` (`team_db.py`) | Companies, profile, Main Agent log, owner inbox, chat history | Connected (Docker, `n8n/main_agent`) |
| `Leen_Marketing_SEO/` (Marketing + SEO agents) | **Ask an agent**: plan, captions, keywords, presence, competitors, website check, Google Search results | Connected (in-process; or set `MARKETPILOT_AGENTS_URL` to its Flask server) |
| The company's posts CSV (named in its profile in that package) | Dashboard numbers | Connected. Followers are not in this file: they come from Instagram once a day, or typed by hand (next section) |
| `n8n/agent_cs.json` + `database/cs_*.sql` (`cs_data.py`, read only) | Prices & policies tab, Customer Service card, products | Needs `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` (or the tables in the same Postgres) |
| `N8N_MAIN_AGENT_WEBHOOK` / `N8N_CS_AGENT_WEBHOOK` (optional) | Chat. Defaults: `localhost:5678/webhook/main-agent` and `/webhook/lemon-cs` | Needs the workflows imported and active in n8n |
| Leen's server, port 8000 (`cd Leen_Marketing_SEO`, `python -m marketpilot.server`) | The Main Agent calls it for marketing and SEO chat messages | Start it by hand (`docs/RUN_LOCAL.md` §5) |
| `ANTHROPIC_API_KEY` (optional `ANTHROPIC_MODEL`) | Captions, and all the agents inside n8n | Without it captions show `LLM_NOT_CONFIGURED` |

The package answers in contract v1.2. A `company_id` is linked to one of its profiles in
`Leen_Marketing_SEO/marketpilot/data/company_map.json`. A company that is not there gets an error, never LeMoN's data.
The app never uses `MARKETPILOT_LLM=mock`, so no fake captions are shown.

For teammates: `agents_bridge.register_agent("customer_service", my_fn)` links any agent function
(contract input -> contract output). Ready-made calls: `call_team_task()`, `run_marketing()`, `run_seo()`,
`run_customer_service()`, `ask_main_agent()`, `validate_response()`.

## Followers from Instagram (`instagram.py`)

The app reads the follower count once a day through Meta's official API (read only). It needs one thing: an access
token from the page owner. Until then the Dashboard says "not connected" and a number can be typed by hand.

1. The Instagram page must be a **business** or **creator** account.
2. Open [developers.facebook.com](https://developers.facebook.com/apps) and create an app that uses **Instagram**.
3. In the app, open **Instagram → API setup with Instagram login**, add the page's account and press **Generate token**. The page owner must log in there.
4. Paste the token in the file `.env` in the project's main folder, after `INSTAGRAM_TOKEN=`.
5. Come back here and press **Read now** on the Dashboard.

Never send the token to anyone and never upload it to GitHub.

The token lasts 60 days and is renewed every week while the app runs. The daily reading also needs the app to be running.
Numbers are kept in `data/projects/_instagram.json` (in `.gitignore`). The token is used for one company only:
the pilot, or the one in `INSTAGRAM_COMPANY_ID`.

## Publishing on Instagram (`instagram_publish.py`)

The agents suggest posts; **the owner decides, the system prepares and publishes**. On an approved Instagram **Post** card:

1. The owner adds a real photo of the product.
2. The system **improves the picture** (gentle light, contrast, color and sharpness; tall photos cut to 4:5). The product is
   never changed, so customers see what they will really get. Original and result are shown side by side; it can be turned off.
3. **Write a caption that fits the picture**: Claude looks at the photo and the approved suggestion and writes a caption in
   Jordanian Arabic (2–4 lines, a call to action, 6–10 specific local hashtags). It never adds prices, discounts, delivery
   or warranty that were not in the approved suggestion; if any appear, the page warns the owner. The owner can edit it.
4. The owner ticks the confirmation and presses **Publish now**.

Under the hood: the JPEG goes to the public Supabase bucket `post-images`, then Instagram's official API:
`POST /<ig-id>/media` → wait until `status_code = FINISHED` → `POST /<ig-id>/media_publish`. The card then shows
"Published on Instagram" with a link; the post id, link, caption and time are saved on the item.
Reels, stories and carousels are not published automatically (the card says so).

One-time setup:
1. **Token with publishing permission.** Same app as "Followers from Instagram", but the token must include
   `instagram_business_content_publish` (Instagram → API setup with Instagram login → Permissions → Add, then
   **Generate token** again). Paste it after `INSTAGRAM_TOKEN=` in `.env`. Try on a test account first.
   **New Meta apps** only show "API setup with Unified login". Then add the permissions `instagram_basic` and
   `instagram_content_publish`, generate the token there, and put it in `.env` as `INSTAGRAM_PUBLISH_TOKEN=` with the
   account's ID as `INSTAGRAM_ACCOUNT_ID=`. Publishing then uses graph.facebook.com; the follower reader is unchanged.
2. **Picture storage.** Nothing to do by hand: with `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` set, the first
   publish creates the public bucket `post-images` (JPEG only, up to 8 MB). To make it yourself instead:
   Supabase → Storage → New bucket `post-images` → **Public**.
3. `ANTHROPIC_API_KEY` in `.env` for the caption (optional `CAPTION_MODEL`, default: `ANTHROPIC_MODEL`).
4. Optional: `INSTAGRAM_MAX_POSTS_PER_DAY=2` (the pilot's own daily limit; Meta allows 100 a day).

Safety: only Approved/Edited Post cards show it; nothing is published without the owner's confirmation; a published post
can no longer be rejected or undone; publishing is off in the usability test (`MARKETPILOT_TEST=1`); the token and keys
are never shown or logged.

## Usability test with 5 people (SUS)

```powershell
$env:MARKETPILOT_TEST="1"; python -m streamlit run app.py --server.port 8503
```

Open http://localhost:8503, log in with the demo account, and press **Start**. The tester gets 6 tasks (shown in the
sidebar, with a timer), then the 10 SUS questions. **Results (for the team)** shows the average score and a CSV download.

* It works on a copy of the pilot project (`data/test_projects/`), fresh for every tester. Real data is not changed
  and nothing is written to the database. "Ask an agent" is real, so it uses the `ANTHROPIC_API_KEY`.
* One tester at a time. Answers are kept in `data/usability_results.json` (not in GitHub): numbers only, no names.
* Score: odd questions `answer - 1`, even questions `5 - answer`, sum x 2.5 = 0 to 100. The usual average is 68.
* The Arabic questions are the team's own translation of the standard SUS (John Brooke, 1996).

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
