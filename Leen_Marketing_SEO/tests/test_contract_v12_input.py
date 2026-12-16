"""Main Agent requests in team contract v1.2 (section 1) get a v1.2 response (section 2). Run: python tests/test_contract_v12_input.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("MARKETPILOT_LLM", "mock")

from marketpilot.api import dispatch
from marketpilot.contract_v12_input import POSTING_TIMES_NOTE

LEMON = "00000000-0000-4000-8000-000000000001"
FIELDS = {"request_id", "agent", "status", "reply", "escalate", "escalation_reason", "confidence", "data", "sources"}
results = []


def check(label, condition):
    results.append(bool(condition))
    print(("PASS  " if condition else "FAIL  ") + label)


def req(**kw):
    base = {"request_id": "11111111-1111-4111-8111-111111111111", "company_id": LEMON,
            "conversation_id": None, "channel": "dashboard", "source": "owner",
            "intent": "marketing", "sub_intent": "marketing_request", "discount_request": False,
            "message": "جهزلي بوستات الأسبوع", "attachments": [], "history": []}
    base.update(kw)
    return base


for intent in ("marketing", "seo"):
    r = dispatch(req(intent=intent, sub_intent=f"{intent}_request"))
    check(f"{intent}: exactly the section 2 fields", set(r) == FIELDS)
    check(f"{intent}: request_id echoed", r["request_id"] == "11111111-1111-4111-8111-111111111111")
    check(f"{intent}: agent name", r["agent"] == intent)
    check(f"{intent}: valid status", r["status"] in ("success", "needs_info", "escalated", "error"))
    check(f"{intent}: confidence is a number 0-1",
          isinstance(r["confidence"], (int, float)) and 0 <= r["confidence"] <= 1)
    check(f"{intent}: escalation_reason only when escalated",
          (r["escalation_reason"] is not None) == (r["status"] == "escalated"))

r = dispatch(req(intent="marketing"))
check("marketing: data.posts is a list", isinstance(r["data"].get("posts"), list))

r = dispatch(req(company_id="99999999-9999-4999-8999-999999999999"))
check("unknown company: status error", r["status"] == "error")
check("unknown company: details in data.error", r["data"]["error"]["code"] == "UNKNOWN_COMPANY")
check("unknown company: section 2 fields", set(r) == FIELDS)
check("unknown company: no escalation_reason (Main Agent writes it)", r["escalation_reason"] is None)

r = dispatch(req(intent="customer_service"))
check("wrong intent: status error", r["status"] == "error" and r["data"]["error"]["code"] == "UNSUPPORTED_INTENT")

legacy = dispatch({"agent": "seo", "task": "keyword_research", "params": {"company_id": "lemon"}})
check("legacy format still works", legacy.get("agent") == "seo" and legacy.get("status") in ("success", "escalated"))

# ---- Task routing: sub_intent first, then Arabic keywords on the message, else the default ----
from marketpilot.contract_v12_input import select_task


def pick(agent, message, sub_intent=None):
    sub_intent = sub_intent or f"{agent}_request"
    task, params, note = select_task(agent, sub_intent, message)
    return task, params, note


# Marketing
check("mkt default: weekly plan keeps write_captions", pick("marketing", "جهزلي بوستات الأسبوع")[:2] == ("write_captions", {}))
check("mkt default: empty message", pick("marketing", "")[:2] == ("write_captions", {}))
check("mkt default: None message", pick("marketing", None)[:2] == ("write_captions", {}))
check("mkt caption keeps default (no posts_per_week)", pick("marketing", "اكتبلي كابشن لعرض غرف السفرة")[:2] == ("write_captions", {}))
check("mkt caption (english) keeps default", pick("marketing", "write a caption for the dining set")[:2] == ("write_captions", {}))
check("mkt posting time -> analyze_performance", pick("marketing", "شو أفضل وقت للنشر؟")[0] == "analyze_performance")
check("mkt posting times (أوقات النشر) + note", pick("marketing", "بدي أوقات النشر المناسبة")[0::2] == ("analyze_performance", POSTING_TIMES_NOTE))
check("mkt posting time with tashkeel", pick("marketing", "مَتى أنشر البوستات؟")[0] == "analyze_performance")
check("mkt posting time beats caption word", pick("marketing", "أفضل وقت لنشر الكابشن")[0] == "analyze_performance")
check("mkt performance keyword", pick("marketing", "كيف كان أداء البوستات؟")[:2] == ("analyze_performance", {"viral_n": 5}))
check("mkt viral keyword", pick("marketing", "أي بوست كان فيرال؟")[:2] == ("analyze_performance", {"viral_n": 5}))
check("mkt analysis keyword", pick("marketing", "حللي لي المنشورات")[0] == "analyze_performance")
check("mkt performance has no reply note", pick("marketing", "كيف كان أداء البوستات؟")[2] is None)
check("mkt '3 بوستات' -> posts_per_week=3", pick("marketing", "جهزلي 3 بوستات")[:2] == ("write_captions", {"posts_per_week": 3}))
check("mkt Arabic-Indic digits ٤", pick("marketing", "بدي ٤ منشورات")[:2] == ("write_captions", {"posts_per_week": 4}))
check("mkt count clamped to max 14", pick("marketing", "بدي 50 بوست")[1] == {"posts_per_week": 14})
check("mkt count clamped to min 1", pick("marketing", "بدي 0 بوست")[1] == {"posts_per_week": 1})
check("mkt sub_intent naming a task wins over keywords",
      pick("marketing", "جهزلي 3 بوستات", sub_intent="analyze_performance")[:2] == ("analyze_performance", {}))
check("mkt unknown sub_intent falls back to keywords", pick("marketing", "أداء البوستات", sub_intent="whatever")[0] == "analyze_performance")
check("mkt a seo task name is not accepted for marketing", pick("marketing", "hello", sub_intent="website_seo")[0] == "write_captions")

# SEO
check("seo default keeps keyword_research", pick("seo", "بدي تحسين السيو")[:2] == ("keyword_research", {}))
check("seo keywords phrase", pick("seo", "اعطيني كلمات مفتاحية")[:2] == ("keyword_research", {}))
check("seo top_n from '10 كلمات'", pick("seo", "بدي 10 كلمات مفتاحية")[:2] == ("keyword_research", {"top_n": 10}))
check("seo top_n clamped to 30", pick("seo", "بدي 100 كلمات مفتاحية")[1] == {"top_n": 30})
check("seo top_n 'top 5 keywords'", pick("seo", "top 5 keywords")[1] == {"top_n": 5})
check("seo website -> website_seo", pick("seo", "افحصلي الموقع الإلكتروني")[:2] == ("website_seo", {}))
check("seo website (english)", pick("seo", "check my website seo")[0] == "website_seo")
check("seo 'موقع المحل' (location) is NOT website_seo", pick("seo", "وين موقع المحل على الخريطة")[0] == "keyword_research")
check("seo presence -> digital_presence_audit", pick("seo", "راجعلي الحضور الرقمي")[:2] == ("digital_presence_audit", {}))
check("seo google maps -> digital_presence_audit", pick("seo", "وضع المحل على جوجل ماب")[0] == "digital_presence_audit")
check("seo sub_intent naming a task wins", pick("seo", "كلمات", sub_intent="website_seo")[0] == "website_seo")
check("seo competitors is not routed (skipped)", pick("seo", "قارنلي مع المنافسين")[0] == "keyword_research")
check("seo search console is not routed (skipped)", pick("seo", "أداء Search Console")[0] == "keyword_research")

# End to end through dispatch with the real company UUID (mock LLM)
r = dispatch(req(intent="marketing", message="شو أفضل وقت للنشر؟"))
check("e2e posting time: success, section 2 fields", r["status"] == "success" and set(r) == FIELDS)
check("e2e posting time: data has by_time_slot and by_weekday", "by_time_slot" in r["data"] and "by_weekday" in r["data"])
check("e2e posting time: reply says times come from the performance analysis", r["reply"].startswith(POSTING_TIMES_NOTE))
r = dispatch(req(intent="marketing", message="اكتبلي كابشن لعرض غرف السفرة"))
check("e2e caption: still the captions result (data.posts list)", r["status"] != "error" and isinstance(r["data"].get("posts"), list))
r = dispatch(req(intent="marketing", message="جهزلي 3 بوستات"))
# write_captions may hold owner-review posts back (status escalated), so only an upper bound is stable here
check("e2e '3 بوستات': no error, at most 3 posts", r["status"] != "error" and len(r["data"].get("posts", [])) <= 3)

# What the adapter actually hands to dispatch (deterministic, no agent run)
from marketpilot.contract_v12_input import handle_contract_request
seen = []
handle_contract_request(req(intent="marketing", message="جهزلي 3 بوستات"), lambda i: (seen.append(i), {"data": {}, "status": "success", "reply": ""})[1])
check("adapter passes task=write_captions, posts_per_week=3, company profile id",
      seen[0]["task"] == "write_captions" and seen[0]["params"] == {"company_id": "lemon", "posts_per_week": 3})
handle_contract_request(req(intent="marketing", message="اكتبلي كابشن لعرض غرف السفرة"), lambda i: (seen.append(i), {"data": {}, "status": "success", "reply": ""})[1])
check("adapter: caption request sends the unchanged default params", seen[1]["task"] == "write_captions" and seen[1]["params"] == {"company_id": "lemon"})
r = dispatch(req(intent="marketing", message="كيف كان أداء البوستات؟"))
check("e2e performance: data has viral", r["status"] == "success" and "viral" in r["data"])
r = dispatch(req(intent="seo", sub_intent="seo_request", message="بدي 5 كلمات مفتاحية"))
check("e2e keywords top_n=5: success", r["status"] in ("success", "escalated") and set(r) == FIELDS)
r = dispatch(req(intent="seo", sub_intent="seo_request", message="افحصلي الموقع الإلكتروني"))
check("e2e website_seo: success, no error", r["status"] == "success" and "error" not in r["data"])
print("      website_seo status:", r["status"], "| audit_status:", r["data"].get("audit_status"))
r = dispatch(req(intent="seo", sub_intent="seo_request", message="راجعلي الحضور الرقمي"))
check("e2e digital_presence_audit: success, no error", r["status"] == "success" and "error" not in r["data"])
print("      digital_presence_audit status:", r["status"])

print(f"TOTAL: PASS={sum(results)}, FAIL={len(results) - sum(results)}")
sys.exit(0 if all(results) else 1)
