# Router evaluation (Main Agent)

`eval_router.py` sends labeled messages to the Router webhook and reports sub_intent accuracy (19 labels), intent accuracy (5 routes), escalation recall / precision, tokens and latency.

## The test sets are NOT in this repo
The labeled messages (`test_set_router_150.csv`, `router_dev_30.csv`, `router_test_120.csv`) are real customer messages. They stay on Drive (see `.gitignore`: `*.csv`, `data/`).
To run the eval, download them from Drive into a local `eval/main_agent/data/` folder (ignored by git).

`sample_router.csv` has 5 **made-up** messages, only to check that the script and the Router work end to end.

## Run
```bash
# n8n must be running with the Router workflow published (see docs/HANDOFF_ROLE5.md)
python eval/main_agent/eval_router.py eval/main_agent/sample_router.csv
python eval/main_agent/eval_router.py eval/main_agent/data/router_dev_30.csv      # tune the prompt on this only
python eval/main_agent/eval_router.py eval/main_agent/data/router_test_120.csv    # once, for the final number
```
Options: `--provider anthropic|groq` (default sleep 2 s / 8 s), `--sleep`, `--limit`, `--model`, `--no-context`.
Reports and result CSVs are written next to the script (git-ignored here; commit a summary by hand if needed).
Python standard library only.
