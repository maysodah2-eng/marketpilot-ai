"""Shared assertions for Marketing/SEO Contract v1.2 response tests."""


REQUIRED_AGENT_FIELDS = {
    "request_id", "agent", "status", "reply", "escalate",
    "escalation_reason", "confidence", "data", "sources",
}
ALLOWED_AGENT_STATUSES = {"success", "needs_info", "escalated", "error"}


def validate_agent_response(response):
    problems = []
    missing = REQUIRED_AGENT_FIELDS - set(response)
    if missing:
        problems.append(f"missing v1.2 fields: {sorted(missing)}")
    if response.get("status") not in ALLOWED_AGENT_STATUSES:
        problems.append(f"invalid v1.2 status: {response.get('status')}")
    if not isinstance(response.get("data"), dict):
        problems.append("data must be an object")
    if not isinstance(response.get("sources"), list):
        problems.append("sources must be a list")
    if response.get("status") == "error":
        err = response.get("data", {}).get("error")
        if not (isinstance(err, dict) and {"code", "message"} <= set(err)):
            problems.append("technical error must be in data.error")
        if "error" in response:
            problems.append("technical error must not appear at response root")
        if response.get("escalate") is not False:
            problems.append("technical errors must not request escalation")
    return problems


def agent_error(response):
    return response.get("data", {}).get("error", {})
