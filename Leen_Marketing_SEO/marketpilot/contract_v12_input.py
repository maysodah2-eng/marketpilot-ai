"""Accept the team's Agent Contract v1.2 input (section 1) and route it to these agents.

The Main Agent (n8n) sends:
    {request_id, company_id (UUID), conversation_id, channel, source, intent, sub_intent,
     discount_request, message, attachments, history}

This module converts that request to the internal format of this package
({agent, task, params, context}), runs it, and returns a contract v1.2 response
(section 2). The legacy format still works: requests that already have "task"
are not touched.
"""
import json
import os
from pathlib import Path

from marketpilot.agents.response_v12 import adapt_agent_response
from marketpilot.contracts.common import make_error

# Default task per intent (the Router only says marketing / seo, not which task).
DEFAULT_TASK = {"marketing": "write_captions", "seo": "keyword_research"}

_MAP_FILE = Path(__file__).resolve().parent / "data" / "company_map.json"


def is_contract_request(request):
    """True for a v1.2 Main Agent request (has intent/message, no internal task)."""
    return isinstance(request, dict) and "task" not in request and ("intent" in request or "message" in request)


def _company_map():
    """Team company_id (UUID) -> profile id in marketpilot/data/businesses/.
    Override the file path with MARKETPILOT_COMPANY_MAP."""
    path = Path(os.environ.get("MARKETPILOT_COMPANY_MAP") or _MAP_FILE)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {str(k).lower(): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _error(request, agent, code, message):
    legacy = make_error({"request_id": request.get("request_id"), "agent": agent}, code, message)
    return adapt_agent_response(legacy, agent=agent or "marketing")


def handle_contract_request(request, dispatch):
    """Convert a v1.2 request, run it through `dispatch`, return a v1.2 response."""
    intent = request.get("intent")
    agent = intent if intent in DEFAULT_TASK else None
    if agent is None:
        return _error(request, None, "UNSUPPORTED_INTENT",
                      f"this service handles intent 'marketing' or 'seo', got '{intent}'")

    company_uuid = str(request.get("company_id") or "").lower()
    profile_id = _company_map().get(company_uuid)
    if not profile_id:
        return _error(request, agent, "UNKNOWN_COMPANY",
                      f"company_id '{company_uuid}' is not linked to a business profile (data/company_map.json)")

    internal = {
        "request_id": request.get("request_id"),
        "agent": agent,
        "task": DEFAULT_TASK[agent],
        "params": {"company_id": profile_id},
        "context": {"owner_message": request.get("message") or "",
                    "channel": request.get("channel"),
                    "conversation_id": request.get("conversation_id")},
    }
    response = dispatch(internal)

    # Errors raised before the agent ran come back in the legacy shape: convert them too.
    if isinstance(response, dict) and "data" not in response:
        response = adapt_agent_response(response, agent=agent)
    # Always echo the Main Agent's request_id and the agent name (contract section 2).
    response["request_id"] = request.get("request_id")
    response["agent"] = agent
    return response
