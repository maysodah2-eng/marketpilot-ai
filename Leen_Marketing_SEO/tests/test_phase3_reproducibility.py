"""Focused checks for local paths and actionable missing-dataset errors."""
import importlib
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marketpilot import config
from marketpilot.contracts.common import make_request
from marketpilot.tools.data_loader import load_posts
from marketpilot.agents.marketing_agent import handle
from marketpilot.agents import marketing_agent
from unittest.mock import patch


checks = []


def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL") + "  " + name)


project_root = Path(__file__).resolve().parents[1]
expected_csv = project_root / "data" / "MarketPilot - LeMoN Data" / "05_Marketing" / "6a_posts_last_6_months.csv"
check("default posts path is project-relative and contains no Colab path", "/content/" not in config.POSTS_CSV and Path(config.POSTS_CSV) == expected_csv)
check("supplied local posts dataset exists", expected_csv.is_file())
loaded = load_posts(str(expected_csv))
check("supplied local posts dataset loads with rows", not loaded.empty)

old_override = os.environ.get("MARKETPILOT_POSTS_CSV")
try:
    os.environ["MARKETPILOT_POSTS_CSV"] = "/tmp/custom-posts.csv"
    importlib.reload(config)
    check("environment variable overrides default posts path", config.POSTS_CSV == "/tmp/custom-posts.csv")
finally:
    if old_override is None:
        os.environ.pop("MARKETPILOT_POSTS_CSV", None)
    else:
        os.environ["MARKETPILOT_POSTS_CSV"] = old_override
    importlib.reload(config)

missing_path = str(project_root / "data" / "does-not-exist.csv")
with patch.object(marketing_agent, "resolve_data_path", return_value=Path(missing_path)):
    response = handle(make_request("marketing", "analyze_performance",
                                   params={"company_id": "lemon", "posts_csv_path": missing_path}))
message = response.get("data", {}).get("error", {}).get("message", "")
check("missing dataset error is clear without echoing a caller path",
      response.get("data", {}).get("error", {}).get("code") == "FILE_NOT_FOUND"
      and "selected company's Marketing dataset is missing" in message
      and missing_path not in message)

failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
