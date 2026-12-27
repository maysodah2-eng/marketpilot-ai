# MarketPilot AI — Marketing & SEO Components

## 1. Overview

MarketPilot AI is a Python-based project containing specialized Marketing and SEO agent components.

This folder contains the Marketing and SEO implementation, including agent logic, tools, business profiles, configuration, and tests.

The project uses local datasets and company-specific profiles. Runtime paths are resolved relative to the project directory rather than depending on Google Colab paths.

## 2. Project Structure

```text
Leen_Marketing_SEO/
├── data/
├── marketpilot/
│   ├── agents/
│   ├── tools/
│   ├── profiles/
│   └── data/
│       └── businesses/
├── tests/
├── .env.example
├── .gitignore
├── README.md
├── Results.json
└── requirements.txt
```

## 3. Local Setup

Run the following commands from this folder:

```sh
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The application uses the supplied `6a_posts_last_6_months.csv` dataset by default.

To select a different posts CSV file, set:

```sh
export MARKETPILOT_POSTS_CSV="/absolute/path/to/6a_posts_last_6_months.csv"
```

If the file is missing, the application reports the path it attempted to use and explains how to provide a local path.

## 4. Marketing Agent

The Marketing Agent provides the following capabilities:

- **Performance Analysis:** Analyzes available social media performance data.
- **Content Planning:** Generates content planning recommendations.
- **Caption Generation:** Creates marketing captions based on the supplied business context.

Marketing responses are formatted to provide concise Arabic summaries while retaining relevant warnings and approval requirements.

Caption generation includes validation rules to reduce unsupported claims and misleading product information.

For warranty-related captions, the validation supports warranty wording while checking that product warranty durations are not incorrectly assigned.

The confirmed LeMoN warranty information used in the project is:

- Bedrooms: 4 years.
- Sofas, dining products, and corner sofas: 3 years.

Generated marketing content may require owner review and approval before publication.

## 5. SEO Agent

The SEO Agent supports five main tasks:

1. `keyword_research`
2. `digital_presence_audit`
3. `compare_competitors`
4. `search_console_performance`
5. `website_seo`

The SEO implementation includes:

- Company-specific keyword catalogs and Arabic keyword variants.
- Hashtag and long-tail keyword suggestions.
- Social media platform recommendations.
- Digital presence checks.
- Competitor evidence validation.
- Google Search Console performance retrieval.
- Website SEO checks when a website is available.

### Social Platform Recommendations

The project includes multi-platform recommendations through `marketpilot/tools/social_platforms.py`.

For the LeMoN furniture business, the recommendations include:

- Instagram: High priority.
- Facebook: High priority.
- TikTok: Medium priority.
- Pinterest: Experimental.
- LinkedIn: Conditional, depending on B2B objectives.

These recommendations do not confirm that the business owns or has connected accounts on those platforms.

Keyword coverage derived from posts, captions, hashtags, and FAQ data is kept separate from actual Google search-volume data. Long-tail suggestions should be treated as recommendations, not verified search-demand measurements.

## 6. Company Profiles and Data Isolation

Company-specific information is managed through business profiles.

The first validated profile is:

```text
marketpilot/data/businesses/lemon.json
```

SEO requests accept an optional `params.company_id`.

If omitted, the SEO Agent resolves the request to `lemon` for backward compatibility.

Company profiles contain business information, evidence statuses, dataset references, keyword catalogs, FAQ context, social presence information, and competitor records.

Evidence statuses include:

- `verified`
- `observed`
- `estimated`
- `unverified`
- `ai_suggestion`

Missing information is not automatically treated as verified.

A valid company ID without a corresponding profile returns `UNKNOWN_COMPANY`. An invalid ID returns `BAD_PARAM`.

Company-scoped data is validated to prevent one business from unintentionally inheriting another business's data.

The `synthetic_cafe_test` profile and files under `tests/fixtures/businesses/` are fabricated test data and must not be treated as real business information.

## 7. Anthropic Configuration

Caption generation uses Anthropic unless offline mock mode is selected.

Create a local `.env` file from the example:

```sh
cp -n .env.example .env
```

Set the following variables in `.env`:

```env
ANTHROPIC_API_KEY=your_api_key
ANTHROPIC_MODEL=claude-sonnet-5-5
```

The `.env` file is ignored by Git and must never be committed.

Environment variables already defined in the shell take precedence over values loaded from `.env`.

To use offline mock mode:

```sh
export MARKETPILOT_LLM=mock
```

Requests that require Anthropic return a configuration error if the required credentials or model configuration are missing.

Never include API keys in source files, documentation, test output, or Git commits.

## 8. Google Search Console Configuration

Google Search Console integration is read-only.

To retrieve real Search Console performance data:

1. Enable the Google Search Console API in a Google Cloud project.
2. Authenticate using a Google account or service account with read access to the required property.
3. Configure the exact property in the relevant company profile.
4. Enable Search Console for that company.
5. Configure its credential reference.

For local macOS authentication using Application Default Credentials:

```sh
gcloud auth application-default login --scopes=https://www.googleapis.com/auth/webmasters.readonly
```

The company profile must configure:

```json
{
  "search_console": {
    "enabled": true,
    "site_property": "sc-domain:your-domain.com",
    "credentials_ref": "adc"
  }
}
```

A Domain property uses `sc-domain:your-domain.com`.

A URL-prefix property uses its full URL, such as `https://example.com/`.

The `credentials_ref` can use:

- `adc`: Explicitly uses the machine's Application Default Credentials identity.
- `service-account-file:/absolute/path/to/an/external/key.json`: Uses an external service account key file.

Service account key files must remain outside the repository and must not be committed.

The legacy `compatibility.legacy_global_search_console` setting does not automatically enable Search Console or select a property.

LeMoN currently has no configured and verified Search Console property or credential reference. Therefore, its Search Console task requires owner-approved configuration and Google authorization before real performance data can be retrieved.

### Search Console CLI Example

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

The response can include queries, clicks, impressions, CTR, and average position.

Search Console results are not merged with post keyword coverage or FAQ counts. An empty result does not necessarily mean there is no search demand.

## 9. Competitor Evidence

Competitor records are treated as candidates until their relevance to the business market is confirmed.

Each compared field should include a `field_evidence` entry containing:

- Direct source URL.
- Source type.
- Checked date in `YYYY-MM-DD` format.
- Explicit verification status.

Use official sources whenever possible:

- Official Instagram profile for Instagram information.
- Official website for website status.
- Google Business Profile for Google presence, ratings, and reviews.

Owner confirmations should be recorded with:

```json
{
  "source_type": "owner_confirmation"
}
```

Missing sources or dates remain unverified.

Directory review counts may be displayed as directory data, but they are not used to rank competitor strength.

## 10. Run the CLI

Run commands from the project folder with the virtual environment activated.

Example Marketing performance request:

```sh
python -m marketpilot.cli <<'JSON'
{
  "agent": "marketing",
  "task": "analyze_performance",
  "params": {}
}
JSON
```

To use another dataset for one request, provide `params.posts_csv_path` in the request.

For caption generation, configure Anthropic or enable mock mode.

## 11. Run the Flask Server

Start the local API server:

```sh
python -m marketpilot.server
```

The server listens on port `8000` by default.

The health endpoint is:

```text
http://127.0.0.1:8000/health
```

Agent requests are submitted as JSON POST requests to:

```text
http://127.0.0.1:8000/agent
```

To use a different port, set the `PORT` environment variable.

If `MARKETPILOT_API_KEY` is configured, include it in the `X-API-Key` request header. Never include the key in a URL or request body.

## 12. Main Agent Interface and Integration Boundary

The Marketing and SEO components expose structured interfaces designed to support communication through the project's defined API and contract.

The API supports structured requests and responses, including fields such as:

- `company_id`
- `intent`
- `message`
- `status`
- `reply`
- `confidence`
- `data`

Requests using the existing `agent` and `task` format remain supported.

The team contract is documented in `docs/contracts.md`.

The component-level interface is prepared for Main Agent integration. Application-level connection, full integrated-system execution, and the final end-to-end demonstration are separate integration and testing responsibilities.

## 13. Testing

Activate the virtual environment before running tests.

For tests that use offline mock mode:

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

Other available test scripts include:

```text
test_business_profiles.py
test_caption_approval_boundaries.py
test_caption_quality_set.py
test_contract_v12_agents.py
test_marketing_company_isolation.py
test_marketing_config_captions.py
test_phase1_reliability.py
test_phase2_1_isolation.py
test_phase2_company_isolation.py
test_phase3_reproducibility.py
test_search_console_credentials.py
test_search_console_expansion.py
test_stage1.py
test_stage2.py
test_stage3.py
test_stage4.py
test_v03.py
```

Tests may use synthetic or mocked data. Passing mocked tests does not confirm live Anthropic or Google Search Console integration.

## 14. Results and Validation Notes

`Results.json` contains a project execution snapshot. It represents the results recorded at the time of that run and may not include subsequent code changes.

A recorded successful task does not imply that every task succeeded.

Some tasks may return `escalated`, `error`, or require additional configuration, owner confirmation, or external authorization.

For example:

- Search Console requires a verified property and valid credentials.
- Competitor comparisons require sufficient verified evidence.
- Website SEO is not applicable when a business has no website.
- Generated captions may require owner approval.

Use the relevant test scripts to validate the current code rather than treating an older results snapshot as a new test run.

## 15. Security Notes

- Never commit `.env` files or API keys.
- Keep Google service account key files outside the repository.
- Do not include customer credentials or private business information in test output.
- Use synthetic fixtures only for testing.
- Verify business facts before presenting them as confirmed information.
