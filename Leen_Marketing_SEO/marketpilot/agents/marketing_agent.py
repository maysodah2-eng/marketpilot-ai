from datetime import date, timedelta
import math
import re

from marketpilot.contracts.common import make_response, make_error
from marketpilot.tools.data_loader import load_posts
from marketpilot.tools.insights import analyze_insights
from marketpilot.tools.season import get_season_context
from marketpilot.tools.planner import build_content_plan, POST_FORMATS, TOPICS, WEEKDAY_AR
from marketpilot.tools.facts import CONFIRMED_PRICES, OWNER_GOALS
from marketpilot.tools.keywords import SEED_KEYWORDS
from marketpilot.tools.captions import write_caption, suggest_hashtags
from marketpilot import llm as llm_module

SUPPORTED_TASKS = {"analyze_performance", "plan_content", "write_captions"}
NON_LABEL_KEYS = ("n", "median_views", "median_eng_rate", "median_shares", "low_confidence")


def _low_confidence_warnings(result):
    warnings = []
    for section in ["by_type", "by_type_without_viral", "by_time_slot", "by_weekday", "monthly_trend"]:
        for row in result[section]:
            if row["low_confidence"]:
                label = [v for k, v in row.items() if k not in NON_LABEL_KEYS][0]
                warnings.append(f"{section}: '{label}' has only {row['n']} posts (low confidence)")
    return warnings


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


def _plan_content(request):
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
    plan = build_content_plan(analysis, week_start, n_posts, season, top_questions)

    warnings = _low_confidence_warnings(analysis)
    warnings.append("All items are drafts and need the shop owner's approval before publishing.")
    warnings.append("Season dates are approximate and not confirmed by the owner.")
    if not top_questions:
        warnings.append("No top_questions in context: topics come from seasons and evergreen content only.")
    if any(it["needs_owner_check"] for it in plan["items"]):
        warnings.append("Some items touch facts the owner has not confirmed (see needs_owner_check).")
    return make_response(request, plan, warnings=warnings, requires_approval=True,
                         tools_used=["load_posts", "analyze_insights", "get_season_context", "build_content_plan"])


def _canonicalize_plan(plan):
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
        topic = TOPICS.get(topic_key) if isinstance(topic_key, str) else None
        if topic is None:
            return None
        try:
            item_date = date.fromisoformat(original["date"])
        except (KeyError, TypeError, ValueError):
            return None
        if not start <= item_date <= end:
            return None
        post_format = original.get("format")
        if original.get("weekday") != WEEKDAY_AR[item_date.weekday()] or not isinstance(post_format, str) or post_format not in POST_FORMATS:
            return None
        if not isinstance(original.get("time"), str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", original["time"]):
            return None

        trusted_prices = CONFIRMED_PRICES if topic_key == "price_range" else []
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


def _write_captions(request, llm):
    params, context = request.get("params", {}), request.get("context", {})
    seo_keywords = context.get("seo_keywords", [])
    if not isinstance(seo_keywords, list) or not all(isinstance(k, str) for k in seo_keywords):
        return make_error(request, "BAD_PARAM", "context.seo_keywords must be a list of strings")
    approved_keywords = {row[0] for row in SEED_KEYWORDS}
    if any(k not in approved_keywords for k in seo_keywords):
        return make_error(request, "BAD_PARAM", "context.seo_keywords must come from the SEO agent's curated keyword list")
    seo_keywords = list(dict.fromkeys(seo_keywords))
    if params.get("plan") is not None:
        plan, warnings = _canonicalize_plan(params["plan"]), []
        if plan is None:
            return make_error(request, "BAD_PARAM", "params.plan must be an unchanged plan_content result with trusted topics and prices")
    else:
        planned = _plan_content(request)
        if planned["status"] != "ok":
            return planned
        plan, warnings = planned["result"], list(planned["warnings"])
    if llm is None:
        try:
            llm = llm_module.get_llm()
        except llm_module.LLMNotConfigured as e:
            return make_error(request, "LLM_NOT_CONFIGURED", str(e))
    rejected = 0
    try:
        for item in plan["items"]:
            r = write_caption(item, llm, OWNER_GOALS, seo_keywords)
            item["caption_draft"] = r["caption"]
            item["caption_status"] = "drafted" if r["caption"] else "rejected"
            item["caption_issues"] = r["issues"]
            item["hashtags_suggested"] = suggest_hashtags(seo_keywords)
            item["status"] = "draft"
            rejected += 0 if r["caption"] else 1
    except llm_module.LLMError as e:
        return make_error(request, "LLM_ERROR", str(e))
    plan["llm"] = llm_module.describe(llm)
    warnings += ["Captions are AI drafts: the shop owner must approve every one before publishing.",
                 "Hashtags are suggestions only; there is no evidence yet that they raise reach."]
    if rejected:
        warnings.append(f"{rejected} caption(s) were rejected by the safety guard and left empty (see caption_issues).")
    status = "needs_human" if rejected == len(plan["items"]) else "ok"
    return make_response(request, plan, warnings=warnings, requires_approval=True, status=status,
                         tools_used=["plan_content", "write_caption", "check_caption"])


def handle(request, llm=None):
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
        if task == "write_captions":
            return _write_captions(request, llm)
        return {"analyze_performance": _analyze_performance, "plan_content": _plan_content}[task](request)
    except FileNotFoundError as e:
        return make_error(request, "FILE_NOT_FOUND", str(e))
    except ValueError as e:
        return make_error(request, "BAD_DATA", str(e))
    except Exception as e:
        return make_error(request, "INTERNAL_ERROR", f"{type(e).__name__}: {e}")
