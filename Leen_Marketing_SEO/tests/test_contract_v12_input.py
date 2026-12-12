"""Main Agent requests in team contract v1.2 (section 1) get a v1.2 response (section 2). Run: python tests/test_contract_v12_input.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("MARKETPILOT_LLM", "mock")

from marketpilot.api import dispatch

LEMON = "00000000-0000-4000-8000-000000000001"
FIELDS = {"request_id", "agent", "status", "reply", "escalate", "escalation_reason", "confidence", "data", "sources"}
results = []


def check(label, condition):
    results.append(bool(condition))
    print(("PASS  " if condition else "FAIL  ") + label)


def req(**kw):
    base = {"request_id": "11111111-1111-4111-8111-111111111111", "company_id": LEMON,
            "conversation_id": None, "channel": "dashboard", "source": "owner",
            "intent": "marketing", "sub_intent": "marketing_request", "discount_request": False,
            "message": "جهزلي بوستات الأسبوع", "attachments": [], "history": []}
    base.update(kw)
    return base


for intent in ("marketing", "seo"):
    r = dispatch(req(intent=intent, sub_intent=f"{intent}_request"))
    check(f"{intent}: exactly the section 2 fields", set(r) == FIELDS)
    check(f"{intent}: request_id echoed", r["request_id"] == "11111111-1111-4111-8111-111111111111")
    check(f"{intent}: agent name", r["agent"] == intent)
    check(f"{intent}: valid status", r["status"] in ("success", "needs_info", "escalated", "error"))
    check(f"{intent}: confidence is a number 0-1",
          isinstance(r["confidence"], (int, float)) and 0 <= r["confidence"] <= 1)
    check(f"{intent}: escalation_reason only when escalated",
          (r["escalation_reason"] is not None) == (r["status"] == "escalated"))

r = dispatch(req(intent="marketing"))
check("marketing: data.posts is a list", isinstance(r["data"].get("posts"), list))

r = dispatch(req(company_id="99999999-9999-4999-8999-999999999999"))
check("unknown company: status error", r["status"] == "error")
check("unknown company: details in data.error", r["data"]["error"]["code"] == "UNKNOWN_COMPANY")
check("unknown company: section 2 fields", set(r) == FIELDS)
check("unknown company: no escalation_reason (Main Agent writes it)", r["escalation_reason"] is None)

r = dispatch(req(intent="customer_service"))
check("wrong intent: status error", r["status"] == "error" and r["data"]["error"]["code"] == "UNSUPPORTED_INTENT")

legacy = dispatch({"agent": "seo", "task": "keyword_research", "params": {"company_id": "lemon"}})
check("legacy format still works", legacy.get("agent") == "seo" and legacy.get("status") in ("success", "escalated"))

print(f"TOTAL: PASS={sum(results)}, FAIL={len(results) - sum(results)}")
sys.exit(0 if all(results) else 1)
