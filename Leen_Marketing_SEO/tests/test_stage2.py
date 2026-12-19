import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from marketpilot.contracts.common import make_request
from contract_v12_test_utils import validate_agent_response as validate_response, agent_error
from marketpilot.agents.marketing_agent import handle
from marketpilot.tools.season import get_season_context

try:
    from marketpilot.config import POSTS_CSV as _CFG
except ImportError:
    _CFG = "data/6a_posts_last_6_months.csv"
CSV = os.environ.get("POSTS_CSV", _CFG)

def check(name, cond):
    print(("PASS  " if cond else "FAIL  ") + name)
    assert cond, name

# ---- season tool ----
s = get_season_context("2026-11-30")
check("season: black_friday active on 2026-11-30", [x["key"] for x in s["active"]] == ["black_friday"])
check("season: new_year upcoming", "new_year" in [x["key"] for x in s["upcoming"]])
check("season: marked as not confirmed by owner", s["confirmed_by_owner"] is False)
check("season: nothing active on 2026-10-10", get_season_context("2026-10-10")["active"] == [])

# ---- plan_content ----
SAMPLE_QUESTIONS = [  # sample only: the Customer Service agent will supply the real ones
    {"topic": "price", "count": 120}, {"topic": "installments", "count": 40},
    {"topic": "delivery_abroad", "count": 52}, {"topic": "warranty", "count": 15},
    {"topic": "delivery_time", "count": 30}, {"topic": "availability", "count": 25},
]
req = make_request("marketing", "plan_content",
                   params={"posts_csv_path": CSV, "week_start": "2026-11-30", "posts_per_week": 5},
                   context={"top_questions": SAMPLE_QUESTIONS})
resp = handle(req)
check("plan: response follows the contract", validate_response(resp) == [])
check("plan: owner-held topics trigger v1.2 escalation", resp["status"] == "escalated"
      and resp["escalate"] is True
      and (resp["confidence"] < 0.6 or any(item["needs_owner_check"] for item in resp["data"]["items"])))
check("plan: JSON-serializable", bool(json.dumps(resp, ensure_ascii=False)))
check("plan: approval requirement remains explicit in contract data",
      resp["data"].get("approval_required") is True)
plan = resp["data"]
items = plan["items"]
check("plan: 5 items", len(items) == 5)
check("plan: every item is a draft", all(i["status"] == "draft" for i in items))
check("plan: dates inside the week", all(plan["week_start"] <= i["date"] <= plan["week_end"] for i in items))
check("plan: format mix is 3 Carousel, 1 Image, 1 Reel", plan["strategy"]["format_mix"] == {"Carousel": 3, "Image": 1, "Reel": 1})
check("plan: format mix adds up to 5", sum(plan["strategy"]["format_mix"].values()) == 5)
check("plan: suggested hour is 21:00", all(i["time"] == "21:00" for i in items))
check("plan: low-confidence Thursday is not used", all(i["weekday"] != "الخميس" for i in items))
check("plan: no duplicate topics", len({i["topic_key"] for i in items}) == 5)
check("plan: black friday is the first-priority topic", "black_friday" in {i["topic_key"] for i in items})
check("plan: black friday item is flagged for owner check",
      all(i["needs_owner_check"] for i in items if i["topic_key"] == "black_friday"))
blocked_keys = {b["question_topic"] for b in plan["blocked_topics"]}
check("plan: installments / delivery_time / availability are blocked", blocked_keys == {"installments", "delivery_time", "availability"})
check("plan: blocked topics never appear as content", not any("install" in i["topic_key"] for i in items))
check("plan: every item has evidence", all(len(i["evidence"]) >= 3 for i in items))
check("plan: captions are not generated yet", all(i["caption_draft"] is None for i in items))
check("plan: deterministic (same input, same plan)", handle(req)["data"]["items"] == items)

# ---- parameters and errors ----
check("plan: posts_per_week=7 gives 7 items",
      len(handle(make_request("marketing", "plan_content", params={"posts_csv_path": CSV, "week_start": "2026-11-30", "posts_per_week": 7}))["data"]["items"]) == 7)
no_ctx = handle(make_request("marketing", "plan_content", params={"posts_csv_path": CSV, "week_start": "2026-11-30"}))
check("plan: works without context and escalates when evidence or owner approval is insufficient",
      no_ctx["status"] == ("escalated" if no_ctx["confidence"] < 0.6
                            or any(item["needs_owner_check"] for item in no_ctx["data"]["items"])
                            else "success")
      and any("No top_questions in context" in warning for warning in no_ctx["data"].get("warnings", [])))
for name, bad in [
    ("bad date", make_request("marketing", "plan_content", params={"posts_csv_path": CSV, "week_start": "30-11-2026"})),
    ("posts_per_week = 0", make_request("marketing", "plan_content", params={"posts_csv_path": CSV, "posts_per_week": 0})),
    ("bad context", make_request("marketing", "plan_content", params={"posts_csv_path": CSV}, context={"top_questions": "price"})),
    ("missing path", make_request("marketing", "plan_content")),
]:
    e = handle(bad)
    check(f"error '{name}' -> valid error", e["status"] == "error" and validate_response(e) == [] and agent_error(e).get("code"))

# ---- stage 1 still works ----
old = handle(make_request("marketing", "analyze_performance", params={"posts_csv_path": CSV}))
check("stage 1 task still works", old["status"] == "success" and old["data"]["summary"]["posts"] == 89)

print("\nAll Stage 2 tests passed")
