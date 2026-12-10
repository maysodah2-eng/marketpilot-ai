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

## Groq configuration

Caption generation uses Groq unless offline mock mode is selected. Set `GROQ_MODEL` to a model ID available to your Groq account. Enter the API key interactively so it is not saved in shell history, and do not put credentials in source files or commit them:

```sh
read -s GROQ_API_KEY
printf '\n'
export GROQ_API_KEY
export GROQ_MODEL="your-model-id"
```

The key is read from the process environment and is never printed by the setup instructions. To run caption tests or try the offline mock without credentials, use:

```sh
export MARKETPILOT_LLM=mock
```

Unset the key when it is no longer needed with `unset GROQ_API_KEY`. Requests that need Groq return a clear configuration error when `GROQ_API_KEY` or `GROQ_MODEL` is missing; they do not display the key.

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

To use another dataset for one request, provide `params.posts_csv_path` in the request. For captions, configure Groq or set `MARKETPILOT_LLM=mock`.

## Run the Flask server

Start the local API server from the project folder:

```sh
python -m marketpilot.server
```

The server listens on port 8000 by default. Set `PORT` to choose another port. For local use, access the health check at `http://127.0.0.1:8000/health`; submit agent requests as JSON `POST` requests to `http://127.0.0.1:8000/agent`. If `MARKETPILOT_API_KEY` is configured, include it in the `X-API-Key` request header; never include the key in a URL or request body.

## Run the test scripts

The test scripts use the real supplied datasets. Set their paths from the project folder, then run all six original scripts and the Phase 1 and Phase 2 focused suites:

```sh
export POSTS_CSV="$PWD/data/MarketPilot - LeMoN Data/05_Marketing/6a_posts_last_6_months.csv"
export MARKETPILOT_POSTS_CSV="$POSTS_CSV"
export FAQ_CSV="$PWD/extracted/MarketPilot - LeMoN Data/03_Customer_Messages/faq_full.csv"
export CS_SEED_SQL="$PWD/02_seed_policies_prices.sql"
export MARKETPILOT_LLM=mock

for test_file in \
  tests/test_stage1.py \
  tests/test_stage2.py \
  tests/test_stage3.py \
  tests/test_sync_cs.py \
  tests/test_v03.py \
  tests/test_stage4.py \
  tests/test_phase1_reliability.py \
  tests/test_phase2_seo_reliability.py \
  tests/test_phase3_reproducibility.py
do
  python "$test_file" || exit 1
done
```

`FAQ_CSV` and `CS_SEED_SQL` enable the existing data-parity checks in the test suite. These are test inputs only; MarketPilot does not add Customer Service runtime behavior.
