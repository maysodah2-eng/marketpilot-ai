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
                           "requires_approval": True, "needs": "GROQ_API_KEY and GROQ_MODEL (or MARKETPILOT_LLM=mock)"},
    },
    "seo": {
        "keyword_research": {"params": {"posts_csv_path": "optional if the server has a default", "top_n": "int 1-30, default 8"},
                             "context": {}, "requires_approval": False},
        "digital_presence_audit": {"params": {}, "context": {"top_questions": "uses topic 'location' or 'store_information'"},
                                   "requires_approval": False},
        "compare_competitors": {"params": {"competitors": "optional list of objects with at least a 'name'"}, "context": {},
                                "requires_approval": False},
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
        default = default_posts_csv()
        if default:
            request["params"]["posts_csv_path"] = default
    return module.handle(request)


def capabilities():
    return {"contract_version": CONTRACT_VERSION, "agents": CAPABILITIES}
