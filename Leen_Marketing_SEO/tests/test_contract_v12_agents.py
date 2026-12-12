"""Offline regression checks for the Marketing and SEO v1.2 response envelopes."""

from marketpilot.agents import marketing_agent, seo_agent
from marketpilot.contracts.common import make_request
from marketpilot.profiles import load_profile, resolve_data_path
from unittest.mock import patch


REQUIRED = {
    "request_id", "agent", "status", "reply", "escalate",
    "escalation_reason", "confidence", "data", "sources",
}


def check(label, ok):
    print(("PASS" if ok else "FAIL") + ": " + label)
    if not ok:
        raise AssertionError(label)


def valid_shape(response, expected_agent, expected_status):
    reason = response.get("escalation_reason")
    reason_valid = (
        isinstance(reason, str) and bool(reason.strip())
        if expected_status == "escalated" else reason is None
    )
    return (set(response) == REQUIRED
            and response["agent"] == expected_agent
            and response["status"] == expected_status
            and isinstance(response["reply"], str)
            and isinstance(response["escalate"], bool)
            and reason_valid
            and isinstance(response["data"], dict)
            and isinstance(response["sources"], list))


# Successful Marketing performance analysis; local functions are replaced so
# no business CSV, LLM, or network connection is needed.
old_load, old_analyze = marketing_agent.load_posts, marketing_agent.analyze_insights
old_warnings = marketing_agent._low_confidence_warnings
try:
    marketing_agent.load_posts = lambda _path: object()
    marketing_agent.analyze_insights = lambda _df, viral_n=5: {
        "summary": {"posts": 2}, "viral_n": viral_n,
        **{section: [{"low_confidence": False, "n": 10}]
           for section in marketing_agent._CONFIDENCE_SECTIONS},
    }
    marketing_agent._low_confidence_warnings = lambda _result: []
    test_profile = load_profile("synthetic_cafe_test")
    request = make_request("marketing", "analyze_performance",
                           params={"company_id": test_profile.company_id,
                                   "posts_csv_path": str(resolve_data_path(test_profile, "posts_csv"))},
                           request_id="v12-marketing-ok")
    result = marketing_agent.handle(request)
finally:
    marketing_agent.load_posts, marketing_agent.analyze_insights = old_load, old_analyze
    marketing_agent._low_confidence_warnings = old_warnings
check("Marketing success has required v1.2 envelope and preserves request_id",
      valid_shape(result, "marketing", "success") and result["request_id"] == "v12-marketing-ok")
check("Marketing confidence is a numeric 0..1 score derived from adequate sample groups",
      isinstance(result["confidence"], (int, float)) and 0 <= result["confidence"] <= 1
      and result["confidence"] == 1.0)
check("Marketing preserves analysis results inside data and supplies posts list",
      result["data"]["summary"]["posts"] == 2 and result["data"]["posts"] == [])
check("Marketing public envelope excludes legacy result/warnings/approval/meta/task fields",
      not ({"result", "warnings", "requires_approval", "meta", "task"} & set(result)))
marketing_response = result

# Post projection retains the original plan details while exposing the required
# platform/caption/hashtags/suggested_time fields.
from marketpilot.agents.response_v12 import adapt_agent_response
marketing_plan = adapt_agent_response({
    "request_id": "v12-posts", "agent": "marketing", "task": "write_captions",
    "status": "ok", "result": {"items": [{"date": "2026-12-20", "time": "18:30",
        "caption_draft": "مسودة", "caption_status": "drafted", "hashtags_suggested": ["#أثاث"], "topic_key": "sample"}]},
    "warnings": [], "requires_approval": True,
}, agent="marketing")
post = marketing_plan["data"]["posts"][0]
check("Marketing posts expose required fields and retain original plan data",
      set(("platform", "caption", "hashtags", "suggested_time")) <= set(post)
      and post["platform"] == "instagram" and post["caption"] == "مسودة"
      and post["hashtags"] == ["#أثاث"] and post["suggested_time"] == "2026-12-20 18:30"
      and marketing_plan["data"]["items"][0]["topic_key"] == "sample")
with_held_item = adapt_agent_response({
    "request_id": "v12-post-holds", "agent": "marketing", "task": "write_captions",
    "status": "needs_human", "result": {"items": [
        {"caption_draft": None, "caption_status": "rejected", "needs_owner_check": True},
        {"caption_draft": "مسودة صالحة", "caption_status": "drafted", "needs_owner_check": False},
    ]},
}, agent="marketing")
check("Marketing posts expose only eligible drafted captions and keep held details in items",
      [post["caption"] for post in with_held_item["data"]["posts"]] == ["مسودة صالحة"]
      and len(with_held_item["data"]["items"]) == 2)

marketing_legacy_escalation = {
    "request_id": "v12-marketing-escalated", "agent": "marketing", "task": "write_captions",
    "status": "needs_human", "result": {"items": [
        {"caption_status": "rejected"}, {"caption_status": "rejected"},
    ]},
}
with patch.object(marketing_agent, "_handle_legacy", return_value=marketing_legacy_escalation):
    marketing_escalation = marketing_agent.handle(make_request(
        "marketing", "write_captions", request_id="v12-marketing-escalated"))
check("Marketing human-review state supplies a non-empty Arabic owner escalation reason",
      valid_shape(marketing_escalation, "marketing", "escalated")
      and marketing_escalation["escalate"] is True
      and "مالك الشركة" in marketing_escalation["escalation_reason"]
      and any("\u0600" <= char <= "\u06ff" for char in marketing_escalation["escalation_reason"]))

# SEO success with a deterministic local function response and no network.
old_load_profile = seo_agent.load_profile
old_handler = seo_agent._keyword_research
try:
    class Profile:
        company_id = "offline_company"
    seo_agent.load_profile = lambda _company_id=None: Profile()
    seo_agent._keyword_research = lambda _request, _profile: {
        "request_id": "v12-seo-ok", "agent": "seo", "task": "keyword_research",
        "status": "ok", "result": {"keywords": [{"keyword": "قهوة", "sample_confidence": "usable"}], "gaps": ["قهوة"]},
        "warnings": [], "requires_approval": False,
        "meta": {"tools_used": [], "contract_version": "test"},
    }
    request = make_request("seo", "keyword_research", params={"company_id": "offline_company"},
                           request_id="v12-seo-ok")
    result = seo_agent.handle(request)
finally:
    seo_agent.load_profile = old_load_profile
    seo_agent._keyword_research = old_handler
check("SEO success has required v1.2 envelope and preserves request_id",
      valid_shape(result, "seo", "success") and result["request_id"] == "v12-seo-ok")
check("SEO keyword results stay in data and populate stable collection slots",
      result["data"]["keywords"] == [{"keyword": "قهوة", "sample_confidence": "usable"}]
      and result["data"]["platforms"] == [] and result["data"]["descriptions"] == [])
check("SEO confidence is a numeric 0..1 score derived from usable keyword evidence",
      isinstance(result["confidence"], (int, float)) and 0 <= result["confidence"] <= 1
      and result["confidence"] == 1.0)

# Technical errors must be nested in data.error, never escalated by the agent.
marketing_error = marketing_agent.handle(make_request("marketing", "analyze_performance", request_id="v12-m-error"))
seo_error = seo_agent.handle(make_request("seo", "keyword_research", request_id="v12-s-error"))
for name, response, agent in (("Marketing", marketing_error, "marketing"), ("SEO", seo_error, "seo")):
    check(f"{name} technical error is nested under data.error only",
          valid_shape(response, agent, "error") and isinstance(response["data"].get("error"), dict)
          and "error" not in response and "code" in response["data"]["error"]
          and response["escalate"] is False)

# Presence output uses the audit checklist as the platforms collection without
# removing the original checklist, facts, or summary.
seo_legacy_escalation = {
    "request_id": "v12-presence", "agent": "seo", "task": "compare_competitors",
    "status": "needs_human",
    "result": {"checklist": [{"id": "instagram", "status": "unknown"}], "facts": {"x": 1},
               "summary": {"items": 1}, "comparison_status": "needs_human"}, "warnings": [],
}
with patch.object(seo_agent, "_handle_legacy", return_value=seo_legacy_escalation):
    presence_response = seo_agent.handle(make_request(
        "seo", "compare_competitors", request_id="v12-presence"))
check("SEO owner-review result maps needs_human to escalated, not customer needs_info",
      presence_response["status"] == "escalated"
      and presence_response["data"]["platforms"] == presence_response["data"]["checklist"]
      and presence_response["data"]["facts"] == {"x": 1}
      and presence_response["data"]["keywords"] == []
      and presence_response["data"]["descriptions"] == []
      and presence_response["escalate"] is True
      and isinstance(presence_response["escalation_reason"], str)
      and "مالك الشركة" in presence_response["escalation_reason"]
      and any("\u0600" <= char <= "\u06ff" for char in presence_response["escalation_reason"]))


# Main Agent behavior simulation only. This is not an integration test and
# does not invoke production orchestration code.
import math


def simulate_main_agent(response):
    confidence = response.get("confidence")
    valid_confidence = (
        isinstance(confidence, (int, float))
        and not isinstance(confidence, bool)
        and math.isfinite(confidence)
        and 0 <= confidence <= 1
    )
    if not valid_confidence:
        return {"accepted": False, "wrong_output": True, "escalate": True}
    return {
        "accepted": True,
        "wrong_output": False,
        "escalate": confidence < 0.6 or response.get("escalate") is True,
    }


for name, response in (("Marketing", marketing_response), ("SEO", result)):
    for confidence, expected in (
        (None, {"accepted": False, "wrong_output": True, "escalate": True}),
        (0.8, {"accepted": True, "wrong_output": False, "escalate": False}),
        (0.4, {"accepted": True, "wrong_output": False, "escalate": True}),
    ):
        simulated_input = dict(response, confidence=confidence)
        simulated = simulate_main_agent(simulated_input)
        check(f"{name} Main Agent simulation confidence={confidence}: {simulated}",
              simulated == expected)
