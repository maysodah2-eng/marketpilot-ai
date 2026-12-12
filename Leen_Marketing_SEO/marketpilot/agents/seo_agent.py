from marketpilot.contracts.common import make_response, make_error
from marketpilot.tools.data_loader import load_posts
from marketpilot.tools.keywords import research_keywords
from marketpilot.tools.presence import digital_presence_audit
from marketpilot.tools.competitors import compare_competitors, load_default_competitors, validate_competitors
from marketpilot.tools.arabic import normalize
from marketpilot.tools.search_console import (
    SearchConsoleError,
    SearchConsoleNotConfigured,
    SearchConsolePermissionError,
    SearchConsolePropertyNotFound,
    query_search_analytics,
)
from marketpilot.tools.website_seo import audit_profile_website
from marketpilot.profiles import ProfileNotFoundError, ProfileValidationError, load_profile
from marketpilot.profiles import resolve_data_path
from marketpilot.profiles.gsc import resolve_gsc_readiness
from marketpilot.agents.response_v12 import adapt_agent_response
from pathlib import Path

SUPPORTED_TASKS = {"keyword_research", "digital_presence_audit", "compare_competitors",
                   "search_console_performance", "website_seo"}
_CONFIDENCE_THRESHOLD = 0.6
_WEBSITE_FINDINGS = ("title", "meta_description", "canonical_url", "robots_meta",
                     "h1_headings", "x_robots_tag", "http_status")


def _ratio(passed, total):
    return round(passed / total, 4) if total else 0.0


def _keyword_evidence_score(data):
    rows = data.get("keywords", [])
    if not isinstance(rows, list) or not rows:
        return 0.0
    return _ratio(sum(isinstance(row, dict) and row.get("sample_confidence") == "usable"
                      for row in rows), len(rows))


def _presence_evidence_score(data):
    facts = data.get("facts")
    if not isinstance(facts, dict) or not facts:
        return 0.0
    documented = sum(
        isinstance(fact, dict)
        and isinstance(fact.get("verification_status"), str)
        and bool(fact.get("verification_status").strip())
        and isinstance(fact.get("source"), str)
        and bool(fact.get("source").strip())
        for fact in facts.values()
    )
    return _ratio(documented, len(facts))


def _competitor_evidence_score(data):
    competitors = data.get("competitors")
    if not isinstance(competitors, list) or not competitors:
        return 0.0
    evidence = []
    for row in competitors:
        provenance = row.get("field_provenance") if isinstance(row, dict) else None
        if isinstance(provenance, dict):
            evidence.extend(status for status in provenance.values() if isinstance(status, dict))
    if not evidence:
        return 0.0
    return _ratio(sum(item.get("status") == "verified" for item in evidence), len(evidence))


def _website_evidence_score(data):
    if (
        data.get("audit_status") == "not_applicable"
        and data.get("website_url") is None
        and data.get("website_url_status") == "verified"
        and data.get("owner_confirmation_required") is False
        and data.get("fetch_performed") is False
    ):
        return 1.0
    if data.get("audit_status") != "observed":
        return 0.0
    findings = data.get("findings")
    if not isinstance(findings, dict):
        return 0.0
    complete = sum(
        isinstance(findings.get(key), dict)
        and isinstance(findings[key].get("status"), str)
        and bool(findings[key].get("status"))
        and isinstance(findings[key].get("source_url"), str)
        and bool(findings[key].get("source_url"))
        for key in _WEBSITE_FINDINGS
    )
    return _ratio(complete, len(_WEBSITE_FINDINGS))


def _gsc_evidence_score(data):
    # Both actual Google-source verification and requested-page completion are
    # required evidence dimensions; injected/offline transports cannot pass the first.
    source_verified = data.get("source_verified_by_google") is True
    pagination_complete = data.get("pagination_complete") is True
    return round((int(source_verified) + int(pagination_complete)) / 2, 4)


def _confidence_score(legacy_response, response):
    """Use task-native evidence completeness; do not count warning strings."""
    if legacy_response.get("status") == "error":
        return 0.0  # Technical failures remain status=error and are routed by Main Agent.
    data = response.get("data") if isinstance(response.get("data"), dict) else {}
    task = legacy_response.get("task")
    if task == "keyword_research":
        return _keyword_evidence_score(data)
    if task == "digital_presence_audit":
        return _presence_evidence_score(data)
    if task == "compare_competitors":
        return _competitor_evidence_score(data)
    if task == "website_seo":
        return _website_evidence_score(data)
    if task == "search_console_performance":
        return _gsc_evidence_score(data)
    return 0.0


def _finalize_confidence(legacy_response, response):
    score = _confidence_score(legacy_response, response)
    response["confidence"] = score
    # Technical errors remain errors with agent escalation disabled; the Main
    # Agent owns technical-error routing. Quality escalation applies to results.
    if response.get("status") != "error" and score < _CONFIDENCE_THRESHOLD:
        notes = ""
        prior_reply = response.get("reply", "")
        if isinstance(prior_reply, str) and " ملاحظات: " in prior_reply:
            notes = " ملاحظات: " + prior_reply.split(" ملاحظات: ", 1)[1]
        response["status"] = "escalated"
        response["escalate"] = True
        response["reply"] = "تتطلب نتيجة SEO مراجعة مالك الشركة قبل اعتمادها أو اتخاذ إجراء بناءً عليها." + notes
        if not (isinstance(response.get("escalation_reason"), str)
                and response["escalation_reason"].strip()):
            response["escalation_reason"] = (
                "الأدلة أو مؤشرات جودة نتيجة SEO غير مكتملة؛ يرجى من مالك الشركة مراجعتها "
                "وتأكيد المعلومات اللازمة قبل الاعتماد."
            )
    return response


def _keyword_research(request, profile):
    params = request.get("params", {})
    path = params.get("posts_csv_path")
    if not path:
        return make_error(request, "MISSING_PARAM", "params.posts_csv_path is required")
    if not isinstance(path, str) or not path.strip():
        return make_error(request, "BAD_PARAM", "params.posts_csv_path must be a non-empty path string")
    expected_path = resolve_data_path(profile, "posts_csv", must_exist=False).resolve()
    try:
        selected_path = Path(path).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        return make_error(request, "BAD_PARAM", "params.posts_csv_path is not a valid local path")
    if selected_path != expected_path:
        return make_error(request, "BAD_PARAM", "posts_csv_path must match the selected company's configured posts dataset")
    top_n = params.get("top_n", 8)
    if isinstance(top_n, bool) or not isinstance(top_n, int) or not 1 <= top_n <= 30:
        return make_error(request, "BAD_PARAM", "params.top_n must be an integer between 1 and 30")
    df = load_posts(path)
    result = research_keywords(df, top_n=top_n, profile=profile)
    warnings = [
        "No search-volume data: keyword coverage counts observed mentions in supplied post captions and hashtags; it does not measure Google search demand.",
        "Hashtag counts are per post over the posts in the CSV; they can differ slightly from other reports.",
        "Coverage shows what captions and hashtags contain; it does not prove a keyword would bring customers.",
    ]
    return make_response(request, result, warnings=warnings, tools_used=["load_posts", "research_keywords"])


def _presence_audit(request, profile):
    context = request.get("context", {})
    questions = context.get("top_questions", [])
    context_company_id = context.get("company_id")
    if context_company_id is not None:
        try:
            from marketpilot.profiles import resolve_company_id
            context_company_id = resolve_company_id(context_company_id)
        except ProfileValidationError as exc:
            return make_error(request, "BAD_PARAM", f"context.company_id: {exc}")
        if context_company_id != profile.company_id:
            return make_error(request, "BAD_PARAM", "context.company_id must match params.company_id")
    elif questions and not profile.compatibility["allow_legacy_unscoped_context"]:
        return make_error(request, "BAD_PARAM", "context.company_id is required to use company-scoped top_questions")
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
    result = digital_presence_audit(location_question_count=count, profile=profile)
    warnings = ["Items marked unknown/needs_owner must be confirmed with the business owner before acting."]
    if questions and context_company_id is None:
        warnings.append(
            "Legacy LeMoN top_questions context has no company_id; it is assumed to belong to LeMoN. "
            "Confirm its source before using it."
        )
    if profile.compatibility["allow_legacy_unscoped_context"]:
        warnings.append("Facts marked 'analysis doc' were copied from the team's analysis and not recomputed.")
    return make_response(request, result, warnings=warnings, tools_used=["digital_presence_audit"])


def _competitors(request, profile):
    given = request.get("params", {}).get("competitors")
    if given is not None:
        try:
            validate_competitors(given)
        except ValueError as e:
            return make_error(request, "BAD_PARAM", str(e))
    competitors = given if given is not None else load_default_competitors(profile)
    result = compare_competitors(competitors, profile=profile)
    warnings = ["Competitor candidates and their fields are not treated as verified without a source and verification date.",
                "Directory review counts are retained for provenance but are not used to select or rank competitors."]
    if result["comparison_status"] == "needs_human":
        warnings.append("Competitor comparison is incomplete; confirm relevance with the owner and collect dated sources (see result.how_to_collect).")
        return make_response(request, result, warnings=warnings, status="needs_human", tools_used=["compare_competitors"])
    return make_response(request, result, warnings=warnings, tools_used=["compare_competitors"])


def _search_console_performance(request, profile):
    params = request.get("params", {})
    readiness = resolve_gsc_readiness(profile)
    if readiness["status"] != "configured":
        messages = {
            "not_configured": "Google Search Console is optional and is not configured for this company.",
            "needs_setup": "Google Search Console needs a verified property, company relationship, and company credential reference.",
        }
        response = make_error(request, "GOOGLE_SEARCH_CONSOLE_NOT_CONFIGURED",
                              messages.get(readiness["status"], "Google Search Console is not configured for this company."))
        response["error"]["setup_status"] = readiness["status"]
        response["error"]["access_status"] = "not_checked"
        return response
    site_property = readiness["site_property"]
    try:
        result = query_search_analytics(
            params.get("start_date"), params.get("end_date"),
            site_url=site_property, search_type=params.get("search_type", "web"),
            row_limit=params.get("row_limit", 1000), dimensions=params.get("dimensions"),
            filters=params.get("filters"), max_rows=params.get("max_rows", 5000),
            max_pages=params.get("max_pages", 10), profile=profile,
        )
    except SearchConsoleNotConfigured as exc:
        response = make_error(request, "GOOGLE_SEARCH_CONSOLE_NOT_CONFIGURED", str(exc))
        response["error"]["setup_status"] = "needs_setup"
        response["error"]["access_status"] = exc.access_status
        if exc.access_checked_at:
            response["error"]["access_checked_at"] = exc.access_checked_at
        return response
    except SearchConsolePropertyNotFound as exc:
        response = make_error(request, "GOOGLE_SEARCH_CONSOLE_PROPERTY_NOT_FOUND", str(exc))
        # Local setup may be complete even when Google no longer recognizes the property.
        response["error"]["setup_status"] = "configured"
        response["error"]["access_status"] = exc.access_status
        if exc.access_checked_at:
            response["error"]["access_checked_at"] = exc.access_checked_at
        return response
    except SearchConsolePermissionError as exc:
        response = make_error(request, "GOOGLE_SEARCH_CONSOLE_PERMISSION", str(exc))
        response["error"]["setup_status"] = "configured"
        response["error"]["access_status"] = exc.access_status
        if exc.access_checked_at:
            response["error"]["access_checked_at"] = exc.access_checked_at
        return response
    except SearchConsoleError as exc:
        response = make_error(request, "GOOGLE_SEARCH_CONSOLE_ERROR", str(exc))
        response["error"]["setup_status"] = "configured"
        response["error"]["access_status"] = exc.access_status
        if exc.access_checked_at:
            response["error"]["access_checked_at"] = exc.access_checked_at
        return response
    except ValueError as exc:
        response = make_error(request, "BAD_PARAM", str(exc))
        response["error"]["access_status"] = "not_checked"
        return response
    warnings = [
        "These rows are Google Search Console data and are separate from local post keyword coverage and FAQ counts.",
        result["completeness_note"],
    ]
    return make_response(request, result, warnings=warnings, tools_used=["query_search_analytics"])


def _website_seo(request, profile):
    """Fetch and analyze only the verified website URL from the selected profile."""
    result = audit_profile_website(profile)
    tools_used = ["resolve_profile_website"]
    if result.get("fetch_performed"):
        tools_used.extend(["fetch_homepage", "parse_homepage_html"])
    if result["owner_confirmation_required"]:
        return make_response(
            request, result,
            warnings=["Confirm the website URL and its ownership in the selected company profile before auditing."],
            tools_used=tools_used, status="needs_human",
        )
    if result["audit_status"] == "not_applicable":
        return make_response(
            request, result,
            warnings=["Website SEO is not applicable because the business owner confirmed that the business has no website."],
            tools_used=tools_used,
        )
    if result["audit_status"] != "observed":
        warning = "Website audit is incomplete; review the structured fetch status before retrying."
        if result["audit_status"] == "redirect_not_followed":
            warning = "The server returned a redirect. It was not followed for network safety; confirm the destination with the owner."
        return make_response(request, result, warnings=[warning], tools_used=tools_used, status="needs_human")
    return make_response(
        request, result,
        warnings=["Findings are observed HTTP/HTML signals only; they do not establish Google ranking or indexing."],
        tools_used=tools_used,
    )


def _handle_legacy(request):
    """Single entry point. Takes a request dict, returns a response dict. Never raises."""
    if not isinstance(request, dict):
        return make_error({}, "BAD_REQUEST", "the request must be a JSON object")
    if not isinstance(request.get("params", {}), dict) or not isinstance(request.get("context", {}), dict):
        response = make_error(request, "BAD_REQUEST", "'params' and 'context' must be JSON objects")
        if request.get("agent") == "seo" and request.get("task") == "search_console_performance":
            response["error"]["access_status"] = "not_checked"
        return response
    try:
        if request.get("agent") != "seo":
            return make_error(request, "WRONG_AGENT", f"this is the seo agent, got '{request.get('agent')}'")
        task = request.get("task")
        if task not in SUPPORTED_TASKS:
            return make_error(request, "UNSUPPORTED_TASK",
                              f"task '{task}' not supported. Supported: {sorted(SUPPORTED_TASKS)}")
        # Existing requests resolve to LeMoN. Explicit company IDs are validated
        # before any SEO task reads company-scoped data.
        try:
            profile = load_profile(request.get("params", {}).get("company_id"))
        except ProfileValidationError as exc:
            response = make_error(request, "BAD_PARAM", str(exc))
            if task == "search_console_performance":
                response["error"]["access_status"] = "not_checked"
            return response
        except ProfileNotFoundError as exc:
            response = make_error(request, "UNKNOWN_COMPANY", str(exc))
            if task == "search_console_performance":
                response["error"]["access_status"] = "not_checked"
            return response
        return {"keyword_research": _keyword_research, "digital_presence_audit": _presence_audit,
                "compare_competitors": _competitors,
                "search_console_performance": _search_console_performance,
                "website_seo": _website_seo}[task](request, profile)
    except FileNotFoundError as e:
        return make_error(request, "FILE_NOT_FOUND", str(e))
    except ValueError as e:
        return make_error(request, "BAD_DATA", str(e))
    except Exception as e:
        return make_error(request, "INTERNAL_ERROR", f"{type(e).__name__}: {e}")


def handle(request):
    """Agent entry point returning the v1.2 envelope."""
    legacy_response = _handle_legacy(request)
    response = adapt_agent_response(legacy_response, agent="seo")
    return _finalize_confidence(legacy_response, response)
