"""Shared input/output contract for every MarketPilot agent (DRAFT v0.1)."""
import uuid

CONTRACT_VERSION = "0.1"
ALLOWED_STATUS = {"ok", "error", "needs_human"}


def make_request(agent, task, params=None, context=None, request_id=None):
    return {
        "request_id": request_id or uuid.uuid4().hex[:8],
        "agent": agent,
        "task": task,
        "params": params or {},
        "context": context or {},
    }


def make_response(request, result, warnings=None, tools_used=None,
                  requires_approval=False, status="ok"):
    return {
        "request_id": request.get("request_id"),
        "agent": request.get("agent"),
        "task": request.get("task"),
        "status": status,
        "result": result,
        "warnings": warnings or [],
        "requires_approval": requires_approval,
        "meta": {"tools_used": tools_used or [], "contract_version": CONTRACT_VERSION},
    }


def make_error(request, code, message):
    return {
        "request_id": request.get("request_id"),
        "agent": request.get("agent"),
        "task": request.get("task"),
        "status": "error",
        "error": {"code": code, "message": message},
        "warnings": [],
        "requires_approval": False,
        "meta": {"tools_used": [], "contract_version": CONTRACT_VERSION},
    }


def validate_response(resp):
    """Return a list of problems. Empty list = valid."""
    problems = []
    for key in ["request_id", "agent", "task", "status", "warnings",
                "requires_approval", "meta"]:
        if key not in resp:
            problems.append(f"missing key: {key}")
    if resp.get("status") not in ALLOWED_STATUS:
        problems.append(f"bad status: {resp.get('status')}")
    if resp.get("status") in ("ok", "needs_human") and not isinstance(resp.get("result"), dict):
        problems.append("status ok/needs_human requires a dict 'result'")
    if resp.get("status") == "error":
        err = resp.get("error", {})
        if not (isinstance(err, dict) and "code" in err and "message" in err):
            problems.append("status error requires error.code and error.message")
    if not isinstance(resp.get("warnings", []), list):
        problems.append("warnings must be a list")
    if not isinstance(resp.get("requires_approval", False), bool):
        problems.append("requires_approval must be a bool")
    return problems
