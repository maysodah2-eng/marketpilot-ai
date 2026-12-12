# MarketPilot AI

MarketPilot AI is a local Python project containing Marketing and SEO agent tools. The supplied post dataset is stored in `data/MarketPilot - LeMoN Data/05_Marketing/`. Runtime defaults are resolved from the project folder, so the project does not depend on Google Colab paths.

## macOS setup

Open Terminal and move to the `MarketPilot_Full` folder:

```sh
cd /path/to/MarketPilot_Full
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The application uses the supplied `6a_posts_last_6_months.csv` by default. To select a different posts CSV, set `MARKETPILOT_POSTS_CSV` to its path before starting the CLI or server:

```sh
export MARKETPILOT_POSTS_CSV="/path/to/6a_posts_last_6_months.csv"
```

If the file is missing, MarketPilot reports the path it tried and explains how to provide a local path.

## Anthropic configuration

Caption generation uses Anthropic unless offline mock mode is selected. Create `.env` from the example only if it does not already exist; `cp -n` preserves an existing key file. Set `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` in `.env`. The example selects `claude-sonnet-5-5`:

```sh
cp -n .env.example .env
```

Git ignores `.env`. The application never prints the key, and environment variables already set in the shell take precedence over values in `.env`. To run caption tests or try the offline mock without credentials, use:

```sh
export MARKETPILOT_LLM=mock
```

Requests that need Anthropic return a clear configuration error when `ANTHROPIC_API_KEY` or `ANTHROPIC_MODEL` is missing; they do not display the key.

## Google Search Console (read-only)

SEO keyword coverage from the posts CSV and question counts from the FAQ remain separate from Google data. To query real Search Console performance, the Google Search Console API must be enabled in a Google Cloud project, and the signed-in Google account (or service account) must have read access to the exact Search Console property.

For local macOS use, install the Google Cloud CLI, complete Google's browser sign-in, then set up Application Default Credentials with the read-only Search Console scope:

```sh
gcloud auth application-default login --scopes=https://www.googleapis.com/auth/webmasters.readonly
```

Configure each business's exact property in its Company Profile under `search_console.site_property`, with `search_console.enabled: true` and evidence status `verified`. A Domain property uses `sc-domain:your-domain`; a URL-prefix property uses its full `https://.../` URL. The request's `site_url` and `GOOGLE_SEARCH_CONSOLE_SITE_URL` environment variable are ignored; Website URL is not used to infer a Search Console property. Each enabled profile must also set `search_console.credentials_ref` to `adc` (an explicit opt-in to the machine's Application Default Credentials identity) or `service-account-file:/absolute/path/to/an/external/key.json`. Service account files must remain outside this repository and be readable only by their owner. Profiles that intentionally use the same `credentials_ref` share that identity; credentials are never stored in a profile. Do not put credential JSON or tokens in `.env`, source files, or test output.

The legacy `compatibility.legacy_global_search_console` flag does not enable Search Console or select a property. `GOOGLE_APPLICATION_CREDENTIALS` is consulted only when that company's profile explicitly sets `credentials_ref: "adc"`. No company is automatically enabled during migration. LeMoN's current profile has no configured, verified Search Console property or credential reference, so the task returns a configuration error until owner-approved settings are recorded.

Query Search Analytics from the CLI (dates are required):

```sh
python -m marketpilot.cli <<'JSON'
{
  "agent": "seo",
  "task": "search_console_performance",
  "params": {
    "company_id": "company-id-with-verified-property",
    "start_date": "2026-10-01",
    "end_date": "2026-10-31",
    "search_type": "web",
    "row_limit": 1000
  }
}
JSON
```

The response identifies Google Search Console as its source and returns query, clicks, impressions, CTR and average position. It does not merge these rows with post keyword coverage or FAQ counts. Search Analytics may return only top rows within API limits; an empty result is not proof of zero demand. Without the property URL or Google authorization, the task returns a clear configuration or permission error rather than sample Google metrics.

## Competitor evidence

Competitor records are candidates until the owner confirms that they are relevant to LeMoN's market. For each field being compared, provide a `field_evidence` entry with the direct source URL, source type, `checked_at` date (`YYYY-MM-DD`), and an explicit `verified` value. Use the official Instagram profile for Instagram data, the official website for website status, and the Google Business Profile for Google presence, ratings, and review counts. Owner confirmations should be dated and recorded as `source_type: "owner_confirmation"`. Missing sources or dates remain unverified; LeMoN-side local market, Instagram, and Google data must also be available before the tool labels a channel comparison comparable. Directory review counts remain visible as directory data but are never used to rank competitor strength.

## Company profiles (Phases 1–2)

SEO requests accept an optional `params.company_id`. If omitted, the SEO Agent resolves the request to `lemon`, preserving existing requests. The first validated profile is stored at `marketpilot/data/businesses/lemon.json`; its dataset references are relative to the project folder. A valid ID without a profile returns `UNKNOWN_COMPANY`, and an invalid ID returns `BAD_PARAM`.

Profile values carry an evidence status (`verified`, `observed`, `estimated`, `unverified`, or `ai_suggestion`), a source when known, and a verification date only when one exists in the project data. Missing dates are left empty; missing website and social account details remain unknown. Company profiles now supply their own SEO keyword catalogs, Arabic variants, hashtags, long-tail templates, FAQ aggregates, presence checklist facts, and competitor records. Each referenced path is resolved from the project root, and a non-default business cannot inherit the LeMoN posts path or machine-wide Search Console property. Company-scoped FAQ context must include a matching `context.company_id`.

LeMoN retains compatibility for older requests and for its existing posts-path and Search Console settings. Marketing continues to receive the same LeMoN keyword allowlist. The `synthetic_cafe_test` profile and files under `tests/fixtures/businesses/` are fabricated test data only. Website SEO is implemented as a separate SEO capability. Google Search Console supports company-specific verified properties and credential references, subject to the required Google API and authorization setup.

## Run the CLI

From the project folder, send a JSON request on standard input. This example uses the local posts default:

```sh
python -m marketpilot.cli <<'JSON'
{
  "agent": "marketing",
  "task": "analyze_performance",
  "params": {}
}
JSON
```

To use another dataset for one request, provide `params.posts_csv_path` in the request. For captions, configure Anthropic or set `MARKETPILOT_LLM=mock`.

## Run the Flask server

Start the local API server from the project folder:

```sh
python -m marketpilot.server
```

The server listens on port 8000 by default. Set `PORT` to choose another port. For local use, access the health check at `http://127.0.0.1:8000/health`; submit agent requests as JSON `POST` requests to `http://127.0.0.1:8000/agent`. If `MARKETPILOT_API_KEY` is configured, include it in the `X-API-Key` request header; never include the key in a URL or request body.

## Main Agent integration (team contract v1.2)

`POST /agent` also accepts the Main Agent's request from `docs/contracts.md` section 1 (`company_id`, `intent`, `message`, ...) and answers in section 2 (`status`, `reply`, `confidence`, `data`, ...). Requests that already have a `task` keep working as before.

| Main Agent sends | Runs |
|---|---|
| `intent: "marketing"` | `marketing` / `write_captions` |
| `intent: "seo"` | `seo` / `keyword_research` |

The team `company_id` (UUID) is linked to a profile in `marketpilot/data/company_map.json` (override with `MARKETPILOT_COMPANY_MAP`). An unknown company or intent returns `status: "error"` with the details in `data.error`. Test: `python tests/test_contract_v12_input.py`.

## Run the test scripts

Run test scripts directly from the project root with the virtual environment activated.

Set offline mock mode before running tests:

```sh
export MARKETPILOT_LLM=mock
```

Run the focused test suites:

```sh
python tests/test_agent_confidence.py
python tests/test_phase3_1_website_seo.py
python tests/test_phase3_2_website_security.py
python tests/test_phase2_seo_reliability.py
python tests/test_search_console_integration.py
python tests/test_seo_capability_readiness.py
```

Other available test scripts:

- `test_business_profiles.py`
- `test_caption_approval_boundaries.py`
- `test_caption_quality_set.py`
- `test_contract_v12_agents.py`
- `test_marketing_company_isolation.py`
- `test_marketing_config_captions.py`
- `test_phase1_reliability.py`
- `test_phase2_1_isolation.py`
- `test_phase2_company_isolation.py`
- `test_phase3_reproducibility.py`
- `test_search_console_credentials.py`
- `test_search_console_expansion.py`
- `test_stage1.py`, `test_stage2.py`, `test_stage3.py`, `test_stage4.py`
- `test_v03.py`

Some tests use synthetic or mocked data. Passing them does not confirm live Anthropic or Google Search Console integration.