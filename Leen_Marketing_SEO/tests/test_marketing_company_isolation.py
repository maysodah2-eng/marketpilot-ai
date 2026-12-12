"""Marketing company binding tests using the repository's synthetic fixture."""
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from marketpilot.agents import marketing_agent
from marketpilot import api
from marketpilot.contracts.common import make_request
from marketpilot.profiles import load_profile, resolve_data_path
from contract_v12_test_utils import agent_error


checks = []


def check(label, condition):
    checks.append((label, bool(condition)))
    print(("PASS" if condition else "FAIL") + ": " + label)


lemon = load_profile("lemon")
lemon_posts = resolve_data_path(lemon, "posts_csv")
resolved_lemon, lemon_error = marketing_agent._resolve_company_posts_path(
    make_request("marketing", "analyze_performance", params={"posts_csv_path": str(lemon_posts)}),
    "analyze_performance",
)
check("legacy request without company_id resolves the LeMoN profile path",
      lemon_error is None and resolved_lemon.company_id == "lemon")

synthetic = load_profile("synthetic_cafe_test")
synthetic_posts = resolve_data_path(synthetic, "posts_csv")
synthetic_request = make_request("marketing", "analyze_performance", params={
    "company_id": "synthetic_cafe_test", "posts_csv_path": str(synthetic_posts),
})
synthetic_response = marketing_agent.handle(synthetic_request)
check("second company analyzes only its own synthetic posts fixture",
      synthetic_response["data"].get("summary", {}).get("posts") == 2
      and synthetic_response["confidence"] < 0.6
      and synthetic_response["status"] == "escalated")

foreign_path_response = marketing_agent.handle(make_request(
    "marketing", "analyze_performance", params={
        "company_id": "synthetic_cafe_test", "posts_csv_path": str(lemon_posts),
    }))
check("synthetic company rejects the LeMoN posts path before loading it",
      agent_error(foreign_path_response).get("code") == "BAD_PARAM")

with patch.object(api, "default_posts_csv", return_value=str(lemon_posts)):
    dispatched_synthetic = api.dispatch(make_request(
        "marketing", "analyze_performance", params={"company_id": "synthetic_cafe_test"}))
check("shared dispatch currently supplies its global LeMoN default and Marketing safely rejects it",
      agent_error(dispatched_synthetic).get("code") == "BAD_PARAM")

missing_profile_response = marketing_agent.handle(make_request(
    "marketing", "analyze_performance", params={
        "company_id": "unknown_marketing_company", "posts_csv_path": str(synthetic_posts),
    }))
check("unknown company is rejected instead of falling back to LeMoN",
      agent_error(missing_profile_response).get("code") == "UNKNOWN_COMPANY")

default_without_path = marketing_agent.handle(make_request("marketing", "analyze_performance"))
check("legacy direct request without a dataset still reports the required input",
      agent_error(default_without_path).get("code") == "MISSING_PARAM")

with patch.object(marketing_agent, "load_profile", return_value=lemon), patch.object(
    marketing_agent, "resolve_data_path", return_value=ROOT / "missing-marketing-fixture.csv"
):
    missing_dataset = marketing_agent.handle(make_request("marketing", "analyze_performance", params={
        "company_id": "lemon", "posts_csv_path": str(ROOT / "missing-marketing-fixture.csv"),
    }))
check("missing profile dataset returns a clear file error",
      agent_error(missing_dataset).get("code") == "FILE_NOT_FOUND")

llm_calls = []
held_plan = {"week_start": "2026-12-14", "week_end": "2026-12-20", "items": []}
held_response = marketing_agent.handle(make_request(
    "marketing", "write_captions", params={"company_id": "synthetic_cafe_test", "plan": held_plan}),
    llm=lambda system, user: llm_calls.append(user) or "not allowed",
)
check("unconfigured company content is held and cannot reach the LLM",
      held_response["status"] == "escalated"
      and held_response["data"].get("setup_status") == "needs_setup"
      and not llm_calls
      and "LeMoN" not in str(held_response))

explicit_lemon_calls = []
explicit_lemon_response = marketing_agent.handle(make_request(
    "marketing", "plan_content", params={"company_id": "lemon",
                                          "posts_csv_path": str(lemon_posts),
                                          "posts_per_week": 1}),
    llm=lambda system, user: explicit_lemon_calls.append(user) or "must not be called",
)
from marketpilot.agents.marketing_config import load_marketing_config
lemon_marketing_config = load_marketing_config("lemon")
check("explicit LeMoN selection uses its company-scoped Marketing configuration",
      explicit_lemon_response["status"] == "success"
      and len(explicit_lemon_response["data"].get("items", [])) == 1
      and explicit_lemon_response["data"]["items"][0]["topic"]
          == lemon_marketing_config["topics"][explicit_lemon_response["data"]["items"][0]["topic_key"]]["angle"]
      and not explicit_lemon_calls)

failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
