from datetime import date, timedelta
import math
import os
import re
from pathlib import Path

from marketpilot.contracts.common import make_response, make_error
from marketpilot.tools.data_loader import load_posts
from marketpilot.tools.insights import analyze_insights
from marketpilot.tools.season import get_season_context
from marketpilot.tools.planner import build_content_plan, POST_FORMATS, TOPICS, WEEKDAY_AR
from marketpilot.tools.facts import CONFIRMED_PRICES, OWNER_GOALS
from marketpilot.tools.keywords import SEED_KEYWORDS
from marketpilot.tools.captions import write_caption, suggest_hashtags, opening_phrase
from marketpilot import llm as llm_module
from marketpilot.agents.response_v12 import adapt_agent_response
from marketpilot.profiles import (
    ProfileNotFoundError, ProfileValidationError, load_profile, resolve_data_path,
)

SUPPORTED_TASKS = {"analyze_performance", "plan_content", "write_captions"}
NON_LABEL_KEYS = ("n", "median_views", "median_eng_rate", "median_shares", "low_confidence")
_CONFIDENCE_SECTIONS = ("by_type", "by_type_without_viral", "by_time_slot", "by_weekday", "monthly_trend")
_CONFIDENCE_THRESHOLD = 0.6
_OWNER_CHECK_TOPICS = {"tailor_made", "black_friday"}


def _sample_adequacy_score(result):
    """Mean of per-section adequate-group shares using insights.py's existing flags.

    Each of the five analysis dimensions has equal weight regardless of its
    number of categories. An empty/missing dimension scores zero: it supplies
    no sample evidence for that part of the analysis.
    """
    section_scores = []
    for section in _CONFIDENCE_SECTIONS:
        rows = result.get(section)
        if not isinstance(rows, list) or not rows:
            section_scores.append(0.0)
            continue
        adequate = sum(isinstance(row, dict) and row.get("low_confidence") is False for row in rows)
        section_scores.append(adequate / len(rows))
    return round(sum(section_scores) / len(_CONFIDENCE_SECTIONS), 4)


def _caption_validation_score(items):
    if not isinstance(items, list):
        return 0.0
    eligible = [item for item in items if isinstance(item, dict)
                and item.get("needs_owner_check") is not True
                and item.get("topic_key") not in _OWNER_CHECK_TOPICS]
    if not eligible:
        return 0.0
    passed = sum(item.get("caption_status") == "drafted"
                 and isinstance(item.get("caption_draft"), str) and bool(item.get("caption_draft").strip())
                 and item.get("caption_issues") == []
                 for item in eligible)
    return round(passed / len(eligible), 4)


def _confidence_score(legacy_response):
    """Task-specific quality proxy from existing sample and safety evidence.

    Available dimensions are equally averaged: no labeled calibration set exists
    to justify unequal weights. Warnings themselves are not counted.
    """
    if legacy_response.get("status") == "error":
        return 0.0  # Technical errors are routed by status, not confidence.
    result = legacy_response.get("result")
    if not isinstance(result, dict):
        return 0.0
    task = legacy_response.get("task")
    if task == "analyze_performance":
        return _sample_adequacy_score(result)
    if task == "plan_content":
        return legacy_response.get("_confidence_sample_score", 0.0)
    if task == "write_captions":
        dimensions = [_caption_validation_score(result.get("items", []))]
        sample_score = legacy_response.get("_confidence_sample_score")
        if isinstance(sample_score, (int, float)) and not isinstance(sample_score, bool):
            dimensions.append(float(sample_score))
        return round(sum(dimensions) / len(dimensions), 4)
    return 0.0


def _requires_owner_review(legacy_response):
    if legacy_response.get("task") not in {"plan_content", "write_captions"}:
        return False
    result = legacy_response.get("result", {})
    if not isinstance(result, dict) or not isinstance(result.get("items", []), list):
        return False
    return any(
        isinstance(item, dict) and (
            item.get("needs_owner_check") is True
            or item.get("topic_key") in _OWNER_CHECK_TOPICS
            or (legacy_response.get("task") == "write_captions"
                and item.get("caption_status") == "rejected")
        )
        for item in result.get("items", [])
    )


def _finalize_confidence(legacy_response, response):
    score = _confidence_score(legacy_response)
    response["confidence"] = score
    # Preserve the existing rule that technical errors remain error/escalate=false;
    # Main Agent owns their routing. Quality-based escalation applies to results.
    if response.get("status") == "error":
        return response
    if score < _CONFIDENCE_THRESHOLD or _requires_owner_review(legacy_response):
        notes = ""
        prior_reply = response.get("reply", "")
        if isinstance(prior_reply, str) and " ملاحظات: " in prior_reply:
            notes = " ملاحظات: " + prior_reply.split(" ملاحظات: ", 1)[1]
        response["status"] = "escalated"
        response["escalate"] = True
        response["reply"] = "تتطلب هذه النتيجة مراجعة مالك الشركة قبل اعتمادها أو استخدامها." + notes
        if not (isinstance(response.get("escalation_reason"), str)
                and response["escalation_reason"].strip()):
            response["escalation_reason"] = (
                "مؤشرات موثوقية مخرجات التسويق أقل من الحد المطلوب أو تتطلب معلومة تأكيدًا؛ "
                "يرجى من مالك الشركة مراجعتها قبل اعتمادها."
            )
    return response


def _low_confidence_warnings(result):
    warnings = []
    for section in ["by_type", "by_type_without_viral", "by_time_slot", "by_weekday", "monthly_trend"]:
        for row in result[section]:
            if row["low_confidence"]:
                label = [v for k, v in row.items() if k not in NON_LABEL_KEYS][0]
                warnings.append(f"{section}: '{label}' has only {row['n']} posts (low confidence)")
    return warnings


def _resolve_company_posts_path(request, task):
    """Bind a Marketing request to the selected profile's posts dataset."""
    params = request.get("params", {})
    try:
        profile = load_profile(params.get("company_id"))
        configured_path = resolve_data_path(profile, "posts_csv", must_exist=False).resolve()
    except ProfileNotFoundError as exc:
        return None, make_error(request, "UNKNOWN_COMPANY", str(exc))
    except (ProfileValidationError, KeyError, OSError, RuntimeError) as exc:
        return None, make_error(request, "BAD_PARAM", f"Marketing company data configuration is invalid: {exc}")

    legacy_override = (
        profile.company_id == "lemon"
        and profile.compatibility.get("legacy_posts_path_override") is True
        and params.get("company_id") is None
        and bool(os.environ.get("MARKETPILOT_POSTS_CSV"))
    )
    supplied = params.get("posts_csv_path")
    if task == "write_captions" and params.get("plan") is not None and not supplied:
        return profile, None
    if supplied is None or supplied == "":
        # Preserve direct-agent behavior: dataset-backed tasks still report a
        # missing path unless the caller selected a company explicitly or the
        # dispatcher supplied its legacy default.
        if params.get("company_id") is None and not legacy_override:
            return None, make_error(request, "MISSING_PARAM", "params.posts_csv_path is required")
        supplied = os.environ.get("MARKETPILOT_POSTS_CSV") if legacy_override else None
        supplied = supplied or str(configured_path)
        params["posts_csv_path"] = supplied
    if not isinstance(supplied, str) or not supplied.strip():
        return None, make_error(request, "BAD_PARAM", "params.posts_csv_path must be a non-empty local path")
    try:
        selected_path = Path(supplied).expanduser().resolve()
        legacy_path = (
            Path(os.environ["MARKETPILOT_POSTS_CSV"]).expanduser().resolve()
            if legacy_override else None
        )
    except (OSError, RuntimeError, ValueError):
        return None, make_error(request, "BAD_PARAM", "params.posts_csv_path is not a valid local path")
    if selected_path != configured_path and selected_path != legacy_path:
        return None, make_error(
            request, "BAD_PARAM",
            "params.posts_csv_path must match the selected company's configured Marketing dataset",
        )
    if not selected_path.is_file():
        return None, make_error(request, "FILE_NOT_FOUND", "The selected company's Marketing dataset is missing")
    return profile, None


def _marketing_configuration_required(request, profile):
    """Keep legacy LeMoN content only for unscoped calls; hold unconfigured companies."""
    if profile.company_id == "lemon" and request.get("params", {}).get("company_id") is None:
        return None
    return make_response(
        request,
        {
            "company_id": profile.company_id,
            "setup_status": "needs_setup",
            "required_company_configuration": [
                "company-profile-owned Marketing goals, tone, and topic catalog",
                "verified claim data and an agent-approved company-specific caption safety policy",
            ],
        },
        warnings=["Marketing planning and captions are held until this company's own verified content configuration is available."],
        status="needs_human",
        tools_used=["load_business_profile"],
    )


def _analyze_performance(request):
    params = request.get("params", {})
    path = params.get("posts_csv_path")
    if not path:
        return make_error(request, "MISSING_PARAM", "params.posts_csv_path is required")
    if not isinstance(path, str):
        return make_error(request, "BAD_PARAM", "params.posts_csv_path must be a string")
    viral_n = params.get("viral_n", 5)
    if isinstance(viral_n, bool) or not isinstance(viral_n, int) or viral_n < 1:
        return make_error(request, "BAD_PARAM", "params.viral_n must be a positive integer")
    df = load_posts(path)
    result = analyze_insights(df, viral_n=viral_n)
    warnings = _low_confidence_warnings(result)
    warnings.append("Correlation, not causation: results describe what happened, not why.")
    return make_response(request, result, warnings=warnings, tools_used=["load_posts", "analyze_insights"])


def _next_monday(today):
    return today + timedelta(days=(7 - today.weekday()) % 7 or 7)


def _plan_content(request, marketing_config=None):
    params = request.get("params", {})
    context = request.get("context", {})
    path = params.get("posts_csv_path")
    if not path:
        return make_error(request, "MISSING_PARAM", "params.posts_csv_path is required")
    if not isinstance(path, str):
        return make_error(request, "BAD_PARAM", "params.posts_csv_path must be a string")
    try:
        if params.get("week_start") and not isinstance(params["week_start"], str):
            raise ValueError
        week_start = date.fromisoformat(params["week_start"]) if params.get("week_start") else _next_monday(date.today())
    except (TypeError, ValueError):
        return make_error(request, "BAD_PARAM", "params.week_start must look like 2026-11-30")
    n_posts = params.get("posts_per_week", 5)
    if isinstance(n_posts, bool) or not isinstance(n_posts, int) or not 1 <= n_posts <= 14:
        return make_error(request, "BAD_PARAM", "params.posts_per_week must be an integer between 1 and 14")
    top_questions = context.get("top_questions", [])
    valid_questions = isinstance(top_questions, list) and all(
        isinstance(q, dict) and isinstance(q.get("topic"), str) and q["topic"].strip()
        and ("count" not in q or (not isinstance(q["count"], bool)
             and isinstance(q["count"], (int, float)) and math.isfinite(q["count"]) and q["count"] >= 0))
        for q in top_questions
    )
    if not valid_questions:
        return make_error(request, "BAD_PARAM", "context.top_questions must be a list of {'topic': ..., 'count': ...}")

    df = load_posts(path)
    analysis = analyze_insights(df)
    season = get_season_context(week_start)
    plan = build_content_plan(analysis, week_start, n_posts, season, top_questions, config=marketing_config)

    warnings = _low_confidence_warnings(analysis)
    warnings.append("All items are drafts and need the shop owner's approval before publishing.")
    warnings.append("Season dates are approximate and not confirmed by the owner.")
    if not top_questions:
        warnings.append("No top_questions in context: topics come from seasons and evergreen content only.")
    if any(it["needs_owner_check"] for it in plan["items"]):
        warnings.append("Some items touch facts the owner has not confirmed (see needs_owner_check).")
    response = make_response(request, plan, warnings=warnings, requires_approval=True,
                             tools_used=["load_posts", "analyze_insights", "get_season_context", "build_content_plan"])
    response["_confidence_sample_score"] = _sample_adequacy_score(analysis)
    return response


def _canonicalize_plan(plan, marketing_config=None):
    """Accept only planner-shaped schedules and replace fact-bearing fields with trusted values."""
    if not isinstance(plan, dict) or not isinstance(plan.get("items"), list) or not 1 <= len(plan["items"]) <= 14:
        return None
    try:
        start, end = date.fromisoformat(plan["week_start"]), date.fromisoformat(plan["week_end"])
    except (KeyError, TypeError, ValueError):
        return None
    if end != start + timedelta(days=6):
        return None

    items = []
    for original in plan["items"]:
        if not isinstance(original, dict):
            return None
        topic_key = original.get("topic_key")
        topic = (marketing_config["topics"].get(topic_key) if marketing_config else TOPICS.get(topic_key)) if isinstance(topic_key, str) else None
        if topic is None:
            return None
        try:
            item_date = date.fromisoformat(original["date"])
        except (KeyError, TypeError, ValueError):
            return None
        if not start <= item_date <= end:
            return None
        post_format = original.get("format")
        weekdays = {int(k): v for k, v in marketing_config["weekday_labels"].items()} if marketing_config else WEEKDAY_AR
        formats_allowed = set(marketing_config["post_formats"]) if marketing_config else POST_FORMATS
        if original.get("weekday") != weekdays[item_date.weekday()] or not isinstance(post_format, str) or post_format not in formats_allowed:
            return None
        if not isinstance(original.get("time"), str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", original["time"]):
            return None

        trusted_prices = (marketing_config.get("topic_prices", {}).get(topic_key, []) if marketing_config else (CONFIRMED_PRICES if topic_key == "price_range" else []))
        # Reject tampering; then copy trusted values so downstream code never relies on caller objects.
        if original.get("topic") != topic["angle"] or original.get("confirmed_prices") != trusted_prices:
            return None
        if original.get("needs_owner_check") != topic["needs_owner_check"] or original.get("check_reason") != topic["check_reason"]:
            return None

        item = dict(original)
        item.update({"topic": topic["angle"], "confirmed_prices": [dict(p) for p in trusted_prices],
                     "needs_owner_check": topic["needs_owner_check"], "check_reason": topic["check_reason"],
                     "caption_draft": None, "status": "draft"})
        items.append(item)
    return {**plan, "week_start": start.isoformat(), "week_end": end.isoformat(), "items": items}


def _write_captions(request, llm, marketing_config=None):
    params, context = request.get("params", {}), request.get("context", {})
    seo_keywords = context.get("seo_keywords", [])
    if not isinstance(seo_keywords, list) or not all(isinstance(k, str) for k in seo_keywords):
        return make_error(request, "BAD_PARAM", "context.seo_keywords must be a list of strings")
    approved_keywords = set(marketing_config["seo_keywords"]) if marketing_config else {row[0] for row in SEED_KEYWORDS}
    if any(k not in approved_keywords for k in seo_keywords):
        return make_error(request, "BAD_PARAM", "context.seo_keywords must come from the SEO agent's curated keyword list")
    seo_keywords = list(dict.fromkeys(seo_keywords))
    if params.get("plan") is not None:
        plan, warnings = _canonicalize_plan(params["plan"], marketing_config=marketing_config), []
        if plan is None:
            return make_error(request, "BAD_PARAM", "params.plan must be an unchanged plan_content result with trusted topics and prices")
    else:
        planned = _plan_content(request, marketing_config=marketing_config)
        if planned["status"] != "ok":
            return planned
        plan, warnings = planned["result"], list(planned["warnings"])
    sample_score = planned.get("_confidence_sample_score") if params.get("plan") is None else None
    if llm is None:
        try:
            llm = llm_module.get_llm()
        except llm_module.LLMNotConfigured as e:
            return make_error(request, "LLM_NOT_CONFIGURED", str(e))
    rejected = 0
    style_index = 0
    previous_openings = []
    try:
        for item in plan["items"]:
            owner_held = item.get("needs_owner_check") is True or item.get("topic_key") in {"tailor_made", "black_friday"}
            if marketing_config:
                from marketpilot.tools.captions import write_caption_from_config
                r = write_caption_from_config(item, llm, marketing_config, seo_keywords,
                                              style_index=style_index, avoid_openings=previous_openings)
            else:
                r = write_caption(item, llm, OWNER_GOALS, seo_keywords,
                                  style_index=style_index, avoid_openings=previous_openings)
            if not owner_held:
                style_index += 1
            item["caption_draft"] = r["caption"]
            item["caption_status"] = "drafted" if r["caption"] else "rejected"
            item["caption_issues"] = r["issues"]
            if marketing_config:
                base_tags = list(marketing_config["hashtags"]["base_tags"])
                limit = marketing_config["hashtags"]["limit"]
                item["hashtags_suggested"] = list(dict.fromkeys(base_tags + ["#" + k.strip().replace(" ", "_") for k in seo_keywords if k.strip()]))[:limit]
            else:
                item["hashtags_suggested"] = suggest_hashtags(seo_keywords)
            item["status"] = "draft"
            rejected += 0 if r["caption"] else 1
            if r["caption"]:
                opening = opening_phrase(r["caption"])
                if opening:
                    previous_openings.append(opening)
    except llm_module.LLMError as e:
        return make_error(request, "LLM_ERROR", str(e))
    plan["llm"] = llm_module.describe(llm)
    warnings += ["Captions are AI drafts: the shop owner must approve every one before publishing.",
                 "Hashtags are suggestions only; there is no evidence yet that they raise reach."]
    if rejected:
        warnings.append(f"{rejected} caption(s) were rejected by the safety guard and left empty (see caption_issues).")
    status = "needs_human" if rejected == len(plan["items"]) else "ok"
    response = make_response(request, plan, warnings=warnings, requires_approval=True, status=status,
                             tools_used=["plan_content", "write_caption", "check_caption"])
    if sample_score is not None:
        response["_confidence_sample_score"] = sample_score
    return response


def _handle_legacy(request, llm=None):
    """Single entry point. Takes a request dict, returns a response dict. Never raises."""
    if not isinstance(request, dict):
        return make_error({}, "BAD_REQUEST", "the request must be a JSON object")
    if not isinstance(request.get("params", {}), dict) or not isinstance(request.get("context", {}), dict):
        return make_error(request, "BAD_REQUEST", "'params' and 'context' must be JSON objects")
    try:
        if request.get("agent") != "marketing":
            return make_error(request, "WRONG_AGENT", f"this is the marketing agent, got '{request.get('agent')}'")
        task = request.get("task")
        if task not in SUPPORTED_TASKS:
            return make_error(request, "UNSUPPORTED_TASK",
                              f"task '{task}' not supported. Supported: {sorted(SUPPORTED_TASKS)}")
        # Resolve a private request copy so the caller's params are not mutated.
        request = dict(request)
        request["params"] = dict(request.get("params", {}))
        request["context"] = dict(request.get("context", {}))
        profile, path_error = _resolve_company_posts_path(request, task)
        if path_error is not None:
            return path_error
        if task in {"plan_content", "write_captions"}:
            # Preserve the original unscoped LeMoN contract for existing callers
            # and previously generated plans. Explicit company_id requests always
            # use the selected company's isolated Marketing configuration.
            if request.get("params", {}).get("company_id") is not None:
                from marketpilot.agents.marketing_config import (
                    load_marketing_config, MarketingConfigError, MarketingConfigNotFound,
                )
                try:
                    marketing_config = load_marketing_config(profile.company_id)
                except MarketingConfigNotFound as exc:
                    return make_response(request, {"company_id": profile.company_id, "setup_status": "needs_setup"},
                                         warnings=[str(exc)], status="needs_human", tools_used=["load_marketing_config"])
                except MarketingConfigError as exc:
                    return make_error(request, "BAD_MARKETING_CONFIG", str(exc))
            else:
                marketing_config = None
            if task == "plan_content":
                return _plan_content(request, marketing_config=marketing_config)
            return _write_captions(request, llm, marketing_config=marketing_config)
        return _analyze_performance(request)
    except FileNotFoundError as e:
        return make_error(request, "FILE_NOT_FOUND", str(e))
    except ValueError as e:
        return make_error(request, "BAD_DATA", str(e))
    except Exception as e:
        return make_error(request, "INTERNAL_ERROR", f"{type(e).__name__}: {e}")


def handle(request, llm=None):
    """Agent entry point returning the v1.2 envelope."""
    legacy_response = _handle_legacy(request, llm=llm)
    response = adapt_agent_response(legacy_response, agent="marketing")
    return _finalize_confidence(legacy_response, response)
