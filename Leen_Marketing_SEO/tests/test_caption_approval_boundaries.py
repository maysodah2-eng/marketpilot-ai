"""Regression checks for Marketing caption owner-approval and claim boundaries."""
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marketpilot.agents.marketing_agent import handle
from marketpilot.contracts.common import make_request
from marketpilot.tools.captions import check_caption
from marketpilot.tools.facts import CONFIRMED_PRICES
from marketpilot.tools.planner import TOPICS, WEEKDAY_AR


checks = []


def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL") + "  " + name)


WEEK_START = date(2027, 1, 4)


def plan_for(topic_key):
    topic = TOPICS[topic_key]
    return {
        "week_start": WEEK_START.isoformat(),
        "week_end": "2027-01-10",
        "items": [{
            "date": WEEK_START.isoformat(),
            "weekday": WEEKDAY_AR[WEEK_START.weekday()],
            "time": "19:00",
            "format": "Image",
            "topic_key": topic_key,
            "topic": topic["angle"],
            "confirmed_prices": CONFIRMED_PRICES if topic_key == "price_range" else [],
            "needs_owner_check": topic["needs_owner_check"],
            "check_reason": topic["check_reason"],
            "caption_draft": None,
            "status": "draft",
        }],
    }


price_plan = plan_for("price_range")
owner_check_reason = TOPICS["price_range"]["check_reason"]
llm_calls = {"count": 0}


def must_not_run(system, user):
    llm_calls["count"] += 1
    return "الخزانة الستاندر 450 دينار، راسلينا على الخاص."


price_response = handle(make_request("marketing", "write_captions", params={"plan": price_plan}), llm=must_not_run)
price_item = price_response.get("result", {}).get("items", [{}])[0]
price_reason = " ".join(price_item.get("caption_issues", []))
check("owner-check price item is rejected before calling the LLM", llm_calls["count"] == 0 and price_item.get("caption_draft") is None)
check("price refusal returns the owner check reason", price_item.get("check_reason") == owner_check_reason and owner_check_reason in price_reason)


blocked_plan = plan_for("tailor_made")
blocked_calls = {"count": 0}


def blocked_topic_llm(system, user):
    blocked_calls["count"] += 1
    return "غرفة بتتفصل حسب الطلب، راسلينا على الخاص."


blocked_response = handle(make_request("marketing", "write_captions", params={"plan": blocked_plan}), llm=blocked_topic_llm)
blocked_item = blocked_response.get("result", {}).get("items", [{}])[0]
check("tailor_made topic remains blocked before the LLM", blocked_calls["count"] == 0 and blocked_item.get("caption_draft") is None)


new_year_item = plan_for("new_year")["items"][0]
claim_examples = [
    "غرفتك الجديدة بتتفصل على ذوقك ومقاسك، راسلينا على الخاص.",
    "غرفة بتتفصل حسب الطلب، راسلينا على الخاص.",
    "غرف مصممة حسب مقاسك، راسلينا على الخاص.",
    "الأثاث حسب الطلب، راسلينا على الخاص.",
    "خزانة مصنوعة حسب المقاس، راسلينا على الخاص.",
    "غرفة على قياسك، راسلينا على الخاص.",
    "Furniture made to measure, message us for details.",
]
for phrase in claim_examples:
    issues = check_caption(phrase, new_year_item, strict_facts=True)
    check(f"custom-tailoring claim is rejected under new_year: {phrase}", "contains an unconfirmed custom-tailoring claim" in issues)


new_year_calls = {"count": 0}


def unconfirmed_claim_llm(system, user):
    new_year_calls["count"] += 1
    return claim_examples[0]


claim_response = handle(make_request("marketing", "write_captions", params={"plan": plan_for("new_year")}), llm=unconfirmed_claim_llm)
claim_item = claim_response.get("result", {}).get("items", [{}])[0]
check("new_year plan cannot bypass custom-tailoring claim guard", claim_item.get("caption_draft") is None and claim_item.get("caption_status") == "rejected")
check("rejected new_year claim includes a clear issue", "contains an unconfirmed custom-tailoring claim" in " ".join(claim_item.get("caption_issues", [])))


safe_caption = "غرفتك الجديدة بتستاهل لمسة حلوة، راسلينا على الخاص وبنساعدك."
check("ordinary new_year caption remains allowed", check_caption(safe_caption, new_year_item, strict_facts=True) == [])

failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
