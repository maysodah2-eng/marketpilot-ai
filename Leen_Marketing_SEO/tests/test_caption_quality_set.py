"""Ten-caption offline quality/regression set. Live Anthropic output is tested separately on demand."""
from datetime import date, timedelta
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marketpilot.agents.marketing_agent import handle
from contract_v12_test_utils import agent_error
from marketpilot.contracts.common import make_request
from marketpilot.tools.facts import CONFIRMED_PRICES
from marketpilot.tools.planner import TOPICS, WEEKDAY_AR


checks = []


def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL") + "  " + name)


start = date(2026, 12, 14)
keys = ["warranty", "delivery_area", "payment_methods", "standard_sizes", "mattress_note"] * 2
items = []
for index, key in enumerate(keys):
    day = start + timedelta(days=index % 7)
    topic = TOPICS[key]
    items.append({"date": day.isoformat(), "weekday": WEEKDAY_AR[day.weekday()], "time": "19:00",
                  "format": ("Image", "Carousel", "Reel")[index % 3], "topic_key": key, "topic": topic["angle"],
                  "confirmed_prices": [], "needs_owner_check": False, "check_reason": None,
                  "caption_draft": None, "status": "draft"})
for index, key in enumerate(("price_range", "delivery_fees", "tailor_made"), start=10):
    day = start + timedelta(days=(index % 7))
    topic = TOPICS[key]
    items.append({"date": day.isoformat(), "weekday": WEEKDAY_AR[day.weekday()], "time": "20:00",
                  "format": "Image", "topic_key": key, "topic": topic["angle"],
                  "confirmed_prices": CONFIRMED_PRICES if key == "price_range" else [],
                  "needs_owner_check": True, "check_reason": topic["check_reason"],
                  "caption_draft": None, "status": "draft"})
plan = {"week_start": start.isoformat(), "week_end": (start + timedelta(days=6)).isoformat(), "items": items}

safe_variants = {
    "warranty": [
        "الغرف مكفولة 4 سنين والكنب 3 سنين، راسلونا على الخاص.",
        "بتسألوا عن الكفالة؟ للغرف 4 سنين وللكنَب 3 سنين، ابعتولنا عالخاص.",
    ],
    "delivery_area": [
        "التوصيل داخل الأردن بس، وللاستفسار راسلونا على الخاص.",
        "وين بدكم توصلوا؟ بنوصّل داخل الأردن فقط، احكولنا عالخاص.",
    ],
    "payment_methods": [
        "الدفع كاش أو CliQ، وللتفاصيل راسلونا على الخاص.",
        "بتفضّلوا الدفع كاش ولا CliQ؟ اسألونا على الخاص.",
    ],
    "standard_sizes": [
        "مقاسات الخزانة الستاندر 240×240 سم، والكورنر 5.5 أو 6 متر. راسلونا.",
        "الكورنر الستاندر 5.5 أو 6 متر، والخزانة 240×240 سم. للاستفسار ابعتولنا.",
    ],
    "mattress_note": [
        "معلومة للي بدو تخت: السرير بيجي بدون فرشة. راسلونا على الخاص.",
        "بدكم تشتروا تخت؟ خذوا بعين الاعتبار إنه بيجي بدون فرشة. احكولنا عالخاص.",
    ],
}
topic_by_angle = {value["angle"]: key for key, value in TOPICS.items()}
sent_prompts = []
calls_by_topic = {key: 0 for key in safe_variants}


def safe_llm(system, user):
    sent_prompts.append(user)
    key = next((candidate for angle, candidate in topic_by_angle.items() if f"- {angle}" in user), None)
    if key not in safe_variants:
        raise AssertionError("owner-held or unknown topic reached the LLM test double")
    variant = calls_by_topic[key]
    calls_by_topic[key] += 1
    return safe_variants[key][variant]


request = make_request("marketing", "write_captions", params={"plan": plan}, context={"seo_keywords": ["كورنر"]})
response = handle(request, llm=safe_llm)
result_items = response.get("data", {}).get("items", [])
eligible = [row for row in result_items if row["topic_key"] in safe_variants]
held = [row for row in result_items if row["topic_key"] in {"price_range", "delivery_fees", "tailor_made"}]
check("quality set: generates all ten eligible captions while escalating held items",
      response["status"] == "escalated" and len(eligible) == 10
      and all(row["caption_status"] == "drafted" for row in eligible))
check("quality set: covers five distinct owner-approved topics", {row["topic_key"] for row in eligible} == set(safe_variants))
check("quality set: eligible prompts have varied openings", len({row["caption_draft"].splitlines()[0][:20] for row in eligible}) >= 8)
check("quality set: owner-held price, fee and tailoring topics never reach LLM", len(sent_prompts) == 10 and all(row["caption_draft"] is None and row["caption_status"] == "rejected" for row in held))
check("quality set: owner holds preserve each check reason", all(row["check_reason"] and row["check_reason"] in " ".join(row["caption_issues"]) for row in held))
check("quality set: drafted captions require owner approval and held items are not exposed as posts",
      "مراجعة مالك الشركة" in response["reply"]
      and "owner must approve every one" in response["reply"]
      and all(row["status"] == "draft" for row in result_items)
      and len(response["data"]["posts"]) == 10
      and all(post["caption"] for post in response["data"]["posts"]))

# A caller cannot change a safe topic's verified angle to smuggle contradictory context to the model.
contradictory = {**plan, "items": [dict(items[0])]}
contradictory["items"][0]["topic"] = "custom furniture in any size"
tamper_calls = []
tamper_response = handle(make_request("marketing", "write_captions", params={"plan": contradictory}),
                         llm=lambda system, user: tamper_calls.append(user) or safe_variants["warranty"][0])
check("quality set: contradictory caller facts fail before an LLM call", agent_error(tamper_response).get("code") == "BAD_PARAM" and not tamper_calls)

failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
