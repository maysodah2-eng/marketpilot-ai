from marketpilot.contracts.common import make_response, make_error
from marketpilot.tools.data_loader import load_posts
from marketpilot.tools.keywords import research_keywords
from marketpilot.tools.presence import digital_presence_audit
from marketpilot.tools.competitors import compare_competitors, load_default_competitors, validate_competitors
from marketpilot.tools.arabic import normalize

SUPPORTED_TASKS = {"keyword_research", "digital_presence_audit", "compare_competitors"}


def _keyword_research(request):
    params = request.get("params", {})
    path = params.get("posts_csv_path")
    if not path:
        return make_error(request, "MISSING_PARAM", "params.posts_csv_path is required")
    top_n = params.get("top_n", 8)
    if isinstance(top_n, bool) or not isinstance(top_n, int) or not 1 <= top_n <= 30:
        return make_error(request, "BAD_PARAM", "params.top_n must be an integer between 1 and 30")
    df = load_posts(path)
    result = research_keywords(df, top_n=top_n)
    warnings = [
        "No search-volume data: keyword coverage counts observed mentions in supplied post captions and hashtags; it does not measure Google search demand.",
        "Hashtag counts are per post over the posts in the CSV; they can differ slightly from other reports.",
        "Coverage shows what captions and hashtags contain; it does not prove a keyword would bring customers.",
    ]
    return make_response(request, result, warnings=warnings, tools_used=["load_posts", "research_keywords"])


def _presence_audit(request):
    context = request.get("context", {})
    questions = context.get("top_questions", [])
    if not isinstance(questions, list):
        return make_error(request, "BAD_PARAM", "context.top_questions must be a list of {'topic': ..., 'count': ...}")
    count, seen = None, set()
    for index, q in enumerate(questions):
        if not isinstance(q, dict) or not isinstance(q.get("topic"), str) or not q["topic"].strip():
            return make_error(request, "BAD_PARAM", f"context.top_questions[{index}].topic must be a non-empty string")
        q_count = q.get("count")
        if isinstance(q_count, bool) or not isinstance(q_count, int) or q_count < 0:
            return make_error(request, "BAD_PARAM", f"context.top_questions[{index}].count must be a non-negative integer")
        topic = normalize(q["topic"].strip())
        canonical = "location" if topic in ("location", "store_information") else topic
        if canonical in seen:
            return make_error(request, "BAD_PARAM", f"context.top_questions contains duplicate topic '{q['topic']}'")
        seen.add(canonical)
        if canonical == "location":
            count = q_count
    result = digital_presence_audit(location_question_count=count)
    warnings = ["Items marked unknown/needs_owner must be confirmed with the shop owner before acting.",
                "Facts marked 'analysis doc' were copied from the team's analysis and not recomputed."]
    return make_response(request, result, warnings=warnings, tools_used=["digital_presence_audit"])


def _competitors(request):
    given = request.get("params", {}).get("competitors")
    if given is not None:
        try:
            validate_competitors(given)
        except ValueError as e:
            return make_error(request, "BAD_PARAM", str(e))
    competitors = given if given is not None else load_default_competitors()
    result = compare_competitors(competitors)
    warnings = ["Competitor names come from a directory search and are not confirmed by the owner.",
                "Directory review counts are a weak proxy for size, not proof of who the biggest competitors are."]
    if result["missing"]:
        warnings.append("Some competitor fields are missing; a human must collect them (see result.how_to_collect).")
        return make_response(request, result, warnings=warnings, status="needs_human", tools_used=["compare_competitors"])
    return make_response(request, result, warnings=warnings, tools_used=["compare_competitors"])


def handle(request):
    """Single entry point. Takes a request dict, returns a response dict. Never raises."""
    if not isinstance(request, dict):
        return make_error({}, "BAD_REQUEST", "the request must be a JSON object")
    if not isinstance(request.get("params", {}), dict) or not isinstance(request.get("context", {}), dict):
        return make_error(request, "BAD_REQUEST", "'params' and 'context' must be JSON objects")
    try:
        if request.get("agent") != "seo":
            return make_error(request, "WRONG_AGENT", f"this is the seo agent, got '{request.get('agent')}'")
        task = request.get("task")
        if task not in SUPPORTED_TASKS:
            return make_error(request, "UNSUPPORTED_TASK",
                              f"task '{task}' not supported. Supported: {sorted(SUPPORTED_TASKS)}")
        return {"keyword_research": _keyword_research, "digital_presence_audit": _presence_audit,
                "compare_competitors": _competitors}[task](request)
    except FileNotFoundError as e:
        return make_error(request, "FILE_NOT_FOUND", str(e))
    except ValueError as e:
        return make_error(request, "BAD_DATA", str(e))
    except Exception as e:
        return make_error(request, "INTERNAL_ERROR", f"{type(e).__name__}: {e}")
