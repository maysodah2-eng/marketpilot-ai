import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from marketpilot.contracts.common import make_request
from contract_v12_test_utils import validate_agent_response as validate_response, agent_error
from marketpilot.agents.marketing_agent import handle

try:
    from marketpilot.config import POSTS_CSV as _CFG
except ImportError:
    _CFG = "data/6a_posts_last_6_months.csv"
CSV = os.environ.get("POSTS_CSV", _CFG)

def check(name, cond):
    print(("PASS  " if cond else "FAIL  ") + name)
    assert cond, name

req = make_request("marketing", "analyze_performance", params={"posts_csv_path": CSV})
resp = handle(req)
check("response follows the contract", validate_response(resp) == [])
check("status is success", resp["status"] == "success")
check("result is JSON-serializable", bool(json.dumps(resp, ensure_ascii=False)))
r = resp["data"]
check("89 posts", r["summary"]["posts"] == 89)
check("Carousel median views = 117981", [x for x in r["by_type"] if x["type"] == "Carousel"][0]["median_views"] == 117981.0)
check("Reel median views = 36348", [x for x in r["by_type"] if x["type"] == "Reel"][0]["median_views"] == 36348.0)
check("request_id is echoed back", resp["request_id"] == req["request_id"])
check("analysis caveat remains in reply", "لا تثبت السبب" in resp["reply"] and any("Correlation, not causation" in warning for warning in resp["data"].get("warnings", [])))

resp10 = handle(make_request("marketing", "analyze_performance", params={"posts_csv_path": CSV, "viral_n": 10}))
check("viral_n=10 gives 39.9%", resp10["data"]["viral"]["share_of_total_views_pct"] == 39.9)

for name, bad in [
    ("missing path", make_request("marketing", "analyze_performance")),
    ("wrong file", make_request("marketing", "analyze_performance", params={"posts_csv_path": "nope.csv"})),
    ("unknown task", make_request("marketing", "write_poem")),
    ("wrong agent", make_request("seo", "analyze_performance")),
]:
    e = handle(bad)
    check(f"error case '{name}' -> valid error", e["status"] == "error" and validate_response(e) == [] and agent_error(e).get("code"))

print("\nAll Stage 1 tests passed")
