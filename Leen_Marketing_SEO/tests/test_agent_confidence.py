"""Synthetic-only confidence scoring tests for Marketing and SEO v1.2 agents."""
import sys
import types
from pathlib import Path
from unittest.mock import patch


def stub(name, **attributes):
    module = types.ModuleType(name)
    module.__dict__.update(attributes)
    sys.modules[name] = module
    return module


def fail_if_called(*_args, **_kwargs):
    raise AssertionError("Synthetic confidence test attempted a data or network operation")


# Bypass package __init__, which normally auto-loads the user's .env file.
app_package = types.ModuleType("marketpilot")
app_package.__path__ = [str(Path(__file__).resolve().parents[1] / "marketpilot")]
sys.modules["marketpilot"] = app_package

# Replace data-bearing and external modules before importing either agent.
# The test must not load project profiles, facts, CSV/FAQ files, .env, or APIs.
stub("marketpilot.tools.data_loader", load_posts=fail_if_called)
stub("marketpilot.tools.insights", analyze_insights=fail_if_called)
stub("marketpilot.tools.season", get_season_context=fail_if_called)
stub("marketpilot.tools.facts", CONFIRMED_PRICES=[], OWNER_GOALS=[], USES_PAID_ADS=False)
stub("marketpilot.tools.keywords", SEED_KEYWORDS=[], research_keywords=fail_if_called)
stub("marketpilot.tools.planner", build_content_plan=fail_if_called,
     POST_FORMATS=set(), TOPICS={}, WEEKDAY_AR={})
stub("marketpilot.tools.captions", write_caption=fail_if_called,
     suggest_hashtags=fail_if_called, opening_phrase=fail_if_called)
stub("marketpilot.llm", LLMNotConfigured=type("LLMNotConfigured", (Exception,), {}),
     LLMError=type("LLMError", (Exception,), {}), get_llm=fail_if_called, describe=fail_if_called)
stub("marketpilot.tools.presence", digital_presence_audit=fail_if_called)
stub("marketpilot.tools.competitors", compare_competitors=fail_if_called,
     load_default_competitors=fail_if_called, validate_competitors=fail_if_called)
stub("marketpilot.tools.arabic", normalize=lambda value: value)
error_type = type("SearchConsoleError", (Exception,), {})
stub("marketpilot.tools.search_console", SearchConsoleError=error_type,
     SearchConsoleNotConfigured=type("SearchConsoleNotConfigured", (error_type,), {}),
     SearchConsolePermissionError=type("SearchConsolePermissionError", (error_type,), {}),
     SearchConsolePropertyNotFound=type("SearchConsolePropertyNotFound", (error_type,), {}),
     query_search_analytics=fail_if_called)
stub("marketpilot.tools.website_seo", audit_profile_website=fail_if_called)
profile_error = type("ProfileError", (Exception,), {})
profiles = stub("marketpilot.profiles", ProfileNotFoundError=type("ProfileNotFoundError", (profile_error,), {}),
                ProfileValidationError=type("ProfileValidationError", (profile_error,), {}),
                load_profile=fail_if_called, resolve_data_path=fail_if_called)
profiles.__path__ = []
stub("marketpilot.profiles.gsc", resolve_gsc_readiness=fail_if_called)

from marketpilot.agents import marketing_agent, seo_agent
from marketpilot.contracts.common import make_request
observed_responses = []


def check(label, condition):
    print(("PASS" if condition else "FAIL") + ": " + label)
    assert condition, label


def groups_with(adequate, total):
    return {section: [{"low_confidence": i >= adequate} for i in range(total)]
            for section in marketing_agent._CONFIDENCE_SECTIONS}


def marketing_response(task, result, warnings=None, status="ok", **extra):
    legacy = {"request_id": "synthetic-m", "agent": "marketing", "task": task,
              "status": status, "result": result, "warnings": warnings or [], **extra}
    with patch.object(marketing_agent, "_handle_legacy", return_value=legacy):
        response = marketing_agent.handle(make_request("marketing", task, request_id="synthetic-m"))
    observed_responses.append(("marketing", response))
    return response


def seo_response(task, data, warnings=None, status="ok"):
    legacy = {"request_id": "synthetic-s", "agent": "seo", "task": task,
              "status": status, "result": data, "warnings": warnings or []}
    with patch.object(seo_agent, "_handle_legacy", return_value=legacy):
        response = seo_agent.handle(make_request("seo", task, request_id="synthetic-s"))
    observed_responses.append(("seo", response))
    return response


def numeric(response):
    return isinstance(response.get("confidence"), (int, float)) \
        and not isinstance(response.get("confidence"), bool) \
        and 0 <= response["confidence"] <= 1


print("Synthetic-only: all data, profile, LLM, and network dependencies are stubbed.")

# Marketing performance: adequacy is derived from the existing low_confidence flags.
high = marketing_response("analyze_performance", {"summary": {}, **groups_with(5, 5)})
check("Marketing high-quality analysis scores 1.0 and does not escalate",
      numeric(high) and high["confidence"] == 1.0 and high["status"] == "success" and not high["escalate"])
low = marketing_response("analyze_performance", {"summary": {}, **groups_with(2, 5)})
check("Marketing inadequate samples score below 0.6 and escalate in Arabic",
      numeric(low) and low["confidence"] == 0.4 and low["status"] == "escalated"
      and low["escalate"] and "مالك الشركة" in low["escalation_reason"])
check("Marketing low-confidence escalation reply requests owner review, not completion",
      "مراجعة مالك الشركة" in low["reply"] and "اكتمل" not in low["reply"])
warning_only = marketing_response("analyze_performance", {"summary": {}, **groups_with(5, 5)},
                                  warnings=["caveat"] * 20)
check("Marketing warning count alone does not lower confidence",
      warning_only["confidence"] == high["confidence"] and warning_only["status"] == "success")
low_with_warning = marketing_response("analyze_performance", {"summary": {}, **groups_with(2, 5)},
                                      warnings=["low sample warning"])
check("Marketing low-sample warning is reflected through sample flags, not counted as text",
      low_with_warning["confidence"] == low["confidence"] and low_with_warning["status"] == "escalated")
boundary = marketing_response("analyze_performance", {"summary": {}, **groups_with(3, 5)})
check("Marketing score exactly 0.6 does not escalate due to confidence alone",
      boundary["confidence"] == 0.6 and boundary["status"] == "success" and not boundary["escalate"])
unequal_groups = {
    "by_type": [{"low_confidence": i >= 8} for i in range(10)],
    "by_type_without_viral": [{"low_confidence": False}],
    "by_time_slot": [{"low_confidence": False}],
    "by_weekday": [{"low_confidence": False}],
    "monthly_trend": [{"low_confidence": False}],
}
unequal = marketing_response("analyze_performance", {"summary": {}, **unequal_groups})
check("Marketing gives each section equal weight despite different group counts",
      unequal["confidence"] == 0.96 and unequal["status"] == "success")
empty_sections = {
    "by_type": [{"low_confidence": False} for _ in range(100)],
    "by_type_without_viral": [{"low_confidence": False}],
    "by_time_slot": [{"low_confidence": False}],
    "by_weekday": [],
    "monthly_trend": [],
}
empty = marketing_response("analyze_performance", {"summary": {}, **empty_sections})
check("Marketing treats empty sections as zero-evidence dimensions with equal weight",
      empty["confidence"] == 0.6 and empty["status"] == "success" and not empty["escalate"])
plan = marketing_response("plan_content", {"items": [{"topic_key": "synthetic_topic"}]},
                          _confidence_sample_score=0.8)
check("Marketing content plan carries its underlying analysis adequacy score",
      plan["confidence"] == 0.8 and plan["status"] == "success")

# Caption safety is a separate gate and cannot be overridden by a strong score.
caption_result = {"items": [
    {"topic_key": "safe_topic", "caption_status": "drafted", "caption_draft": "safe", "caption_issues": []},
    {"topic_key": "tailor_made", "needs_owner_check": True, "caption_status": "rejected",
     "caption_draft": None, "caption_issues": ["owner confirmation required"]},
]}
held_caption = marketing_response("write_captions", caption_result, _confidence_sample_score=1.0)
check("Marketing owner-held content escalates even when eligible caption checks score highly",
      numeric(held_caption) and held_caption["confidence"] == 1.0
      and held_caption["status"] == "escalated" and held_caption["escalate"]
      and "مالك الشركة" in held_caption["escalation_reason"]
      and "مراجعة مالك الشركة" in held_caption["reply"])
caption_failure = marketing_response("write_captions", {"items": [
    {"topic_key": "safe_topic", "caption_status": "drafted", "caption_draft": "safe", "caption_issues": []},
    {"topic_key": "safe_topic", "caption_status": "rejected", "caption_draft": None,
     "caption_issues": ["unsupported claim"]},
]})
check("Marketing caption validation failures lower score and escalate",
      caption_failure["confidence"] == 0.5 and caption_failure["status"] == "escalated"
      and caption_failure["escalate"])

# SEO keyword evidence uses the existing sample_confidence field, not warning count.
seo_high = seo_response("keyword_research", {"keywords": [{"sample_confidence": "usable"}] * 5})
check("SEO usable keyword samples score 1.0 and do not escalate",
      numeric(seo_high) and seo_high["confidence"] == 1.0
      and seo_high["status"] == "success" and not seo_high["escalate"])
seo_low = seo_response("keyword_research", {"keywords": [
    {"sample_confidence": "usable"} for _ in range(2)
] + [{"sample_confidence": "low"} for _ in range(3)]})
check("SEO low sample evidence scores 0.4 and escalates in Arabic",
      numeric(seo_low) and seo_low["confidence"] == 0.4 and seo_low["status"] == "escalated"
      and seo_low["escalate"] and "مالك الشركة" in seo_low["escalation_reason"])
check("SEO low-confidence escalation reply requests owner review, not completion",
      "مراجعة مالك الشركة" in seo_low["reply"] and "اكتمل" not in seo_low["reply"])
seo_warning_only = seo_response("keyword_research", {"keywords": [{"sample_confidence": "usable"}] * 5},
                               warnings=["scope caveat"] * 20)
check("SEO warning count alone does not lower confidence",
      seo_warning_only["confidence"] == seo_high["confidence"]
      and seo_warning_only["status"] == "success")
seo_low_with_warning = seo_response("keyword_research", {"keywords": [
    {"sample_confidence": "usable"} for _ in range(2)
] + [{"sample_confidence": "low"} for _ in range(3)]}, warnings=["small sample caveat"])
check("SEO low sample warning is reflected through sample-confidence fields",
      seo_low_with_warning["confidence"] == seo_low["confidence"]
      and seo_low_with_warning["status"] == "escalated")
seo_boundary = seo_response("keyword_research", {"keywords": [
    {"sample_confidence": "usable"} for _ in range(3)
] + [{"sample_confidence": "low"} for _ in range(2)]})
check("SEO score exactly 0.6 does not escalate due to confidence alone",
      seo_boundary["confidence"] == 0.6 and seo_boundary["status"] == "success"
      and not seo_boundary["escalate"])

# Evidence provenance and task completeness are scored from existing structured fields.
presence = seo_response("digital_presence_audit", {"facts": {
    "one": {"source": "synthetic", "verification_status": "verified"},
    "two": {"source": "synthetic", "verification_status": "unverified"},
}})
check("SEO presence audit accepts documented verified/unverified evidence at 1.0",
      presence["confidence"] == 1.0 and presence["status"] == "success")
missing_source = seo_response("digital_presence_audit", {"facts": {
    "one": {"source": "synthetic", "verification_status": "verified"},
    "two": {"source": None, "verification_status": "unverified"},
}})
check("SEO missing evidence source lowers confidence and escalates",
      missing_source["confidence"] == 0.5 and missing_source["status"] == "escalated"
      and missing_source["escalate"])

verified_competitor = {"field_provenance": {"instagram": {"status": "verified"},
                                           "website": {"status": "verified"}}}
weak_competitor = {"field_provenance": {"instagram": {"status": "verified"},
                                        "website": {"status": "unverified_or_missing_source_date"}}}
competitors = seo_response("compare_competitors", {"competitors": [verified_competitor, weak_competitor]})
check("SEO competitor provenance ratio reflects the share of verified fields",
      competitors["confidence"] == 0.75 and competitors["status"] == "success"
      and not competitors["escalate"])
weak_competitors = seo_response("compare_competitors", {"competitors": [weak_competitor]})
check("SEO competitor evidence below 0.6 escalates",
      weak_competitors["confidence"] == 0.5 and weak_competitors["status"] == "escalated"
      and weak_competitors["escalate"])

website = seo_response("website_seo", {"audit_status": "owner_confirmation_required", "findings": {}})
check("SEO website without verified audit evidence scores 0 and escalates",
      numeric(website) and website["confidence"] == 0.0 and website["status"] == "escalated")
complete_website_findings = {key: {"status": "observed", "source_url": "https://synthetic.invalid"}
                             for key in seo_agent._WEBSITE_FINDINGS}
website_ok = seo_response("website_seo", {"audit_status": "observed",
                                           "findings": complete_website_findings})
check("SEO completed synthetic website audit scores 1 without a live request",
      website_ok["confidence"] == 1.0 and website_ok["status"] == "success")

offline_gsc = seo_response("search_console_performance", {
    "source_verified_by_google": False, "pagination_complete": True,
})
check("SEO fake/unverified GSC source cannot score above 0.5 or avoid escalation",
      offline_gsc["confidence"] == 0.5 and offline_gsc["status"] == "escalated")
synthetic_gsc_shape = seo_response("search_console_performance", {
    "source_verified_by_google": True, "pagination_complete": True,
})
check("SEO confidence formula scores complete synthetic GSC evidence without claiming live verification",
      synthetic_gsc_shape["confidence"] == 1.0 and synthetic_gsc_shape["status"] == "success")

# Technical errors have a numeric no-result score but retain the established error routing.
technical_error = seo_response("keyword_research", {}, status="error")
check("Technical errors use numeric zero but remain status=error and agent escalation=false",
      technical_error["confidence"] == 0.0 and technical_error["status"] == "error"
      and technical_error["escalate"] is False)
marketing_error = marketing_response("analyze_performance", {}, status="error")
check("Marketing technical errors also return numeric confidence without agent escalation",
      numeric(marketing_error) and marketing_error["confidence"] == 0.0
      and marketing_error["status"] == "error" and marketing_error["escalate"] is False)

required_fields = {"request_id", "agent", "status", "reply", "escalate",
                   "escalation_reason", "confidence", "data", "sources"}
check("All synthetic Marketing/SEO responses retain v1.2 fields and numeric confidence",
      all(set(response) == required_fields and numeric(response)
          for _, response in observed_responses))
check("Every non-error confidence below 0.6 escalates with an Arabic owner reason",
      all(response["status"] == "error" or response["confidence"] >= 0.6
          or (response["status"] == "escalated" and response["escalate"] is True
              and isinstance(response["escalation_reason"], str)
              and "مالك الشركة" in response["escalation_reason"])
          for _, response in observed_responses))

print("SUMMARY: confidence scoring tests completed; all fixtures are synthetic and offline.")
