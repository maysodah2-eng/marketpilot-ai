"""One entry point for every agent. Use it from Python, from the HTTP server, or from the command line.

    from marketpilot.api import dispatch
    response = dispatch({"agent": "marketing", "task": "plan_content", "params": {...}, "context": {...}})
"""
import os, uuid

from marketpilot.agents import marketing_agent, seo_agent
from marketpilot.contracts.common import make_error, CONTRACT_VERSION

AGENTS = {"marketing": marketing_agent, "seo": seo_agent}

CAPABILITIES = {
    "marketing": {
        "analyze_performance": {"params": {"posts_csv_path": "optional if the server has a default", "viral_n": "int, default 5"},
                                "context": {}, "requires_approval": False},
        "plan_content": {"params": {"posts_csv_path": "optional if the server has a default", "week_start": "YYYY-MM-DD, default next Monday",
                                    "posts_per_week": "int 1-14, default 5"},
                         "context": {"top_questions": "[{topic, count}] from Customer Service (optional)"}, "requires_approval": True},
        "write_captions": {"params": {"plan": "optional: the result of plan_content; otherwise the plan_content params are used",
                                      "week_start": "as plan_content", "posts_per_week": "as plan_content"},
                           "context": {"top_questions": "optional", "seo_keywords": "optional list of Arabic keywords from the SEO agent"},
                           "requires_approval": True, "needs": "ANTHROPIC_API_KEY and ANTHROPIC_MODEL (or MARKETPILOT_LLM=mock)"},
    },
    "seo": {
        "keyword_research": {"params": {"company_id": "optional; defaults to lemon", "posts_csv_path": "optional if the server has a default", "top_n": "int 1-30, default 8"},
                             "context": {}, "requires_approval": False},
        "digital_presence_audit": {"params": {"company_id": "optional; defaults to lemon"}, "context": {"top_questions": "uses topic 'location' or 'store_information'; include matching context.company_id for company-scoped context"},
                                   "requires_approval": False},
        "compare_competitors": {"params": {"company_id": "optional; defaults to lemon", "competitors": "optional list of objects with at least a 'name'"}, "context": {},
                                "requires_approval": False},
        "search_console_performance": {"params": {"company_id": "optional; defaults to lemon", "start_date": "required YYYY-MM-DD", "end_date": "required YYYY-MM-DD",
                                                   "search_type": "web by default", "dimensions": "optional list from query, page, country, device, date; defaults to [query]",
                                                   "filters": "optional list of filter groups; AND supported generally; OR supported only for exact country/device values",
                                                   "row_limit": "int 1-25000 per request, default 1000", "max_rows": "int 1-50000 total, default 5000",
                                                   "max_pages": "int 1-50, default 10"},
                                        "context": {}, "requires_approval": False,
                                        "description": "Independent of Website SEO: uses only this company's enabled, verified search_console.site_property from its Company Profile after a dated company-property relationship and a fresh Google account-access check; website_url is not required. The credentials_ref must be explicitly bound to the selected company_id. Request-supplied site_url and credential references are ignored. Results may be grouped by query, page, country, device, and date. Google Search Analytics currently supports AND filter groups; OR is limited to exact country/device value lists. Pagination is bounded by max_rows and max_pages.",
                                        "needs": "Search Console API enabled, read access to this company's verified property, and its configured credentials_ref with webmasters.readonly scope"},
        "website_seo": {"params": {"company_id": "optional; defaults to lemon; website URL comes from this company's profile"},
                        "context": {}, "requires_approval": False,
                        "description": "Independent of Google Search Console: Fetches the homepage and analyzes HTML signals only when the selected Company Profile has a verified website URL; otherwise reports not_configured or needs_setup without fetching."},
    },
}

_NEEDS_POSTS = {("marketing", "analyze_performance"), ("marketing", "plan_content"), ("marketing", "write_captions"), ("seo", "keyword_research")}


def default_posts_csv():
    """Server-side default: env var MARKETPILOT_POSTS_CSV, else marketpilot/config.py."""
    path = os.environ.get("MARKETPILOT_POSTS_CSV")
    if path:
        return path
    try:
        from marketpilot.config import POSTS_CSV
        return POSTS_CSV
    except ImportError:
        return None


def dispatch(request):
    """Route a request to the right agent. Never raises; always returns a response dict."""
    if not isinstance(request, dict):
        return make_error({}, "BAD_REQUEST", "the request must be a JSON object")
    # Team contract v1.2 request from the Main Agent (section 1): convert, run, answer in v1.2 (section 2)
    from marketpilot.contract_v12_input import is_contract_request, handle_contract_request
    if is_contract_request(request):
        return handle_contract_request(request, dispatch)
    request = dict(request)
    request.setdefault("request_id", uuid.uuid4().hex[:8])
    if not isinstance(request.get("params", {}), dict) or not isinstance(request.get("context", {}), dict):
        return make_error(request, "BAD_REQUEST", "'params' and 'context' must be JSON objects")
    request["params"] = dict(request.get("params", {}))
    request["context"] = dict(request.get("context", {}))
    module = AGENTS.get(request.get("agent"))
    if module is None:
        return make_error(request, "UNKNOWN_AGENT", f"unknown agent '{request.get('agent')}'. Available: {sorted(AGENTS)}")
    if (request["agent"], request.get("task")) in _NEEDS_POSTS and not request["params"].get("posts_csv_path"):
        if request["agent"] == "seo":
            # SEO defaults are scoped to the selected profile. LeMoN keeps its
            # historical environment override; other companies never inherit it.
            try:
                from marketpilot.profiles import load_profile, resolve_data_path
                profile = load_profile(request["params"].get("company_id"))
                default = (default_posts_csv() if profile.compatibility["legacy_posts_path_override"] else
                           str(resolve_data_path(profile, "posts_csv", must_exist=False)))
            except (ValueError, LookupError, KeyError):
                # Let the SEO agent return its normal invalid/missing-company error.
                default = None
        else:
            default = default_posts_csv()
        if default:
            request["params"]["posts_csv_path"] = default
    return module.handle(request)


def capabilities():
    return {"contract_version": CONTRACT_VERSION, "agents": CAPABILITIES}
