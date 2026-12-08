"""
AGENTS BRIDGE (جسر الوكلاء) — connects the dashboard to team_data/ and the team's agents.
=======================================================================================
Follows docs/contracts.md (Agent Contract v1):
  * every request/response is the contract JSON (request_id, company_id, ...)
  * everything is filtered by company_id
  * the dashboard never publishes or sends anything itself; it only records the
    owner's decision (owner_decisions/) for the Main Agent to act on.

Where team_data/ is
-------------------
1. the folder in the MARKETPILOT_TEAM_DATA environment variable, or
2. the first `team_data/` folder found next to this file or above it
   (e.g. marketpilot-ai/team_data/ at the repo root).  It is git-ignored.

For teammates: how to plug in an agent
--------------------------------------
    import agents_bridge
    def my_marketing_agent(request: dict) -> dict:   # contract input -> contract output
        ...
    agents_bridge.register_agent("marketing", my_marketing_agent)

or set N8N_MAIN_AGENT_WEBHOOK in .env: requests then go to the Main Agent webhook.
Until an agent is linked, its functions answer with status "error" and the
reason "Waiting for the agent function to be linked" (no fake answers).
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

# ---------------------------------------------------------------------------
# Contract constants (docs/contracts.md §6)
# ---------------------------------------------------------------------------
CHANNELS = ["whatsapp", "instagram", "web_chat", "dashboard"]
SOURCES = ["customer", "owner"]
INTENTS = ["customer_service", "marketing", "seo", "escalate", "other"]
AGENT_KEYS = ["main", "customer_service", "marketing", "seo"]
STATUSES = ["success", "needs_info", "escalated", "error"]
CONFIDENCE_ESCALATE_BELOW = 0.6

# contract agent key -> name used on the dashboard (badges, avatars, translations)
AGENT_LABELS = {
    "main": "Main Agent",
    "marketing": "Marketing Agent",
    "customer_service": "Customer Service Agent",
    "seo": "SEO / Reputation Agent",
}
AGENT_ROLES = {
    "main": "Coordinates the other agents",
    "marketing": "Creates posts, reels and stories",
    "customer_service": "Drafts replies to messages",
    "seo": "Handles reviews and search visibility",
}
# contract channel / platform -> dashboard channel name
CHANNEL_LABELS = {"instagram": "Instagram", "whatsapp": "WhatsApp", "web_chat": "Website", "dashboard": "Other",
                  "facebook": "Facebook", "tiktok": "TikTok", "google": "Google Business", "snapchat": "Snapchat"}

WAITING = "Waiting for the agent function to be linked"
NOT_AVAILABLE = "Not available in the current files"
JORDAN_TZ = timezone(timedelta(hours=3))

_AGENTS: dict[str, Callable[[dict], dict]] = {}


def now_iso() -> str:
    return datetime.now(JORDAN_TZ).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Finding and reading team_data/
# ---------------------------------------------------------------------------
def team_data_dir() -> Path | None:
    env = os.environ.get("MARKETPILOT_TEAM_DATA")
    if env and Path(env).is_dir():
        return Path(env)
    here = Path(__file__).resolve().parent
    for folder in (here, *here.parents):
        if (folder / "team_data").is_dir():
            return folder / "team_data"
    return None


def _read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)


def _read_csv(path: Path, company_id: str) -> list[dict] | None:
    """Rows of a CSV for one company (None = file missing). Rows without company_id are kept."""
    if not path.exists():
        return None
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f) if r.get("company_id") in (None, "", company_id)]


def _num(value, default=0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def status_report() -> dict:
    """What exists in team_data/ (for the Project setup page)."""
    root = team_data_dir()
    if root is None:
        return {"found": False, "path": None, "files": {}}
    files = {
        "company_profiles.json": (root / "company_profiles.json").exists(),
        "02_Products/products.csv": (root / "02_Products" / "products.csv").exists(),
        "03_Customer_Messages/": any((root / "03_Customer_Messages").glob("*.json")),
        "06_Baseline/performance.csv": (root / "06_Baseline" / "performance.csv").exists(),
        "07_Owner_Answers/owner_answers.json": (root / "07_Owner_Answers" / "owner_answers.json").exists(),
        "agent_outputs/": any((root / "agent_outputs").rglob("*.json")),
    }
    return {"found": True, "path": str(root), "files": files}


def list_companies() -> list[dict]:
    root = team_data_dir()
    data = _read_json(root / "company_profiles.json", []) if root else []
    return [c for c in (data if isinstance(data, list) else [data]) if c.get("company_id")]


def get_company(company_id: str) -> dict | None:
    return next((c for c in list_companies() if c["company_id"] == company_id), None)


def load_products(company_id: str) -> list[dict] | None:
    """Products as dashboard item rows (price = the 'starting from' price_min)."""
    root = team_data_dir()
    rows = _read_csv(root / "02_Products" / "products.csv", company_id) if root else None
    if rows is None:
        return None
    return [{"id": i, "name": r.get("name"), "category": r.get("category") or "Other",
             "price": _num(r.get("price_min") or r.get("price")),
             "attribute": r.get("material") or r.get("attribute"),
             "availability": r.get("availability") or "In stock",
             "price_max": _num(r.get("price_max")) or None, "product_id": r.get("product_id")}
            for i, r in enumerate(rows, 1) if r.get("name")]


def load_performance(company_id: str) -> list[dict] | None:
    root = team_data_dir()
    rows = _read_csv(root / "06_Baseline" / "performance.csv", company_id) if root else None
    if rows is None:
        return None
    out = []
    for r in rows:
        reels, posts, stories = (int(_num(r.get(k))) for k in ("reels_views", "posts_views", "stories_views"))
        out.append({"date": r.get("date", "")[:10], "channel": CHANNEL_LABELS.get(str(r.get("channel", "")).lower(), r.get("channel") or "Instagram"),
                    "views": int(_num(r.get("views"))) or reels + posts + stories, "interactions": int(_num(r.get("interactions"))),
                    "reels_views": reels, "posts_views": posts, "stories_views": stories,
                    "followers_gained": int(_num(r.get("followers_gained"))), "followers_lost": int(_num(r.get("followers_lost"))),
                    "total_followers": int(_num(r.get("total_followers")))})
    return out


def load_owner_answers(company_id: str) -> list[dict] | None:
    root = team_data_dir()
    data = _read_json(root / "07_Owner_Answers" / "owner_answers.json") if root else None
    if data is None:
        return None
    return [a for a in data if a.get("company_id") in (None, company_id)]


def count_customer_messages(company_id: str) -> int | None:
    """Only a COUNT — customer messages are private and are never shown or copied."""
    root = team_data_dir()
    folder = root / "03_Customer_Messages" if root else None
    if not folder or not folder.is_dir():
        return None
    total = 0
    for f in folder.glob("*.json"):
        data = _read_json(f, [])
        total += sum(1 for m in (data if isinstance(data, list) else [data]) if m.get("company_id") in (None, company_id))
    return total


# ---------------------------------------------------------------------------
# Contract: build requests, check responses
# ---------------------------------------------------------------------------
def new_request(company_id: str, message: str, intent: str = "other", channel: str = "dashboard",
                source: str = "owner", conversation_id: str | None = None, history: list | None = None,
                attachments: list | None = None) -> dict:
    """A contract input (§1) with a new request_id."""
    return {"request_id": str(uuid.uuid4()), "company_id": company_id,
            "conversation_id": conversation_id or str(uuid.uuid4()), "channel": channel, "source": source,
            "intent": intent, "message": message, "attachments": attachments or [], "history": history or []}


def validate_response(resp: dict) -> list[str]:
    """Problems with a contract output (§2, §3). Empty list = OK."""
    if not isinstance(resp, dict):
        return ["response is not a JSON object"]
    errors = [f"missing field: {k}" for k in ("request_id", "agent", "status", "reply", "escalate", "confidence", "data", "sources")
              if k not in resp]
    if resp.get("agent") not in AGENT_KEYS:
        errors.append(f"unknown agent: {resp.get('agent')}")
    if resp.get("status") not in STATUSES:
        errors.append(f"unknown status: {resp.get('status')}")
    if resp.get("escalate") and not resp.get("escalation_reason"):
        errors.append("escalate=true needs escalation_reason")
    if not 0 <= _num(resp.get("confidence"), -1) <= 1:
        errors.append("confidence must be between 0 and 1")
    return errors


def _error_response(request: dict, agent: str, reason: str) -> dict:
    return {"request_id": request["request_id"], "agent": agent, "status": "error", "reply": "",
            "escalate": False, "escalation_reason": reason, "confidence": 0.0, "data": {}, "sources": []}


# ---------------------------------------------------------------------------
# Agents: register a function, call it, save its output
# ---------------------------------------------------------------------------
def register_agent(agent: str, fn: Callable[[dict], dict]) -> None:
    """Link a teammate's agent function: fn(contract_input) -> contract_output."""
    if agent not in AGENT_KEYS:
        raise ValueError(f"agent must be one of {AGENT_KEYS}")
    _AGENTS[agent] = fn


def is_linked(agent: str) -> bool:
    return agent in _AGENTS or (agent == "main" and bool(os.environ.get("N8N_MAIN_AGENT_WEBHOOK")))


def _call_webhook(url: str, request: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(request, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def run_agent(agent: str, request: dict) -> dict:
    """Send a contract input to one agent and return its contract output (always contract-shaped)."""
    try:
        if agent in _AGENTS:
            resp = _AGENTS[agent](request)
        elif agent == "main" and os.environ.get("N8N_MAIN_AGENT_WEBHOOK"):
            resp = _call_webhook(os.environ["N8N_MAIN_AGENT_WEBHOOK"], request)
        else:
            return _error_response(request, agent, WAITING)  # not saved: nothing really ran
    except Exception as err:  # noqa: BLE001 — any failure becomes a contract error (§5 rule 7)
        resp = _error_response(request, agent, f"{type(err).__name__}: {err}")
    problems = validate_response(resp)
    if problems:
        resp = _error_response(request, agent, "Invalid contract output: " + "; ".join(problems))
    if resp.get("confidence", 0) < CONFIDENCE_ESCALATE_BELOW and resp["status"] == "success":
        resp.update(escalate=True, escalation_reason=resp.get("escalation_reason") or "Low confidence")
    save_output(request["company_id"], resp)
    return resp


# Ready-made functions for each agent (the dashboard and teammates can call these)
def ask_main_agent(company_id: str, message: str, intent: str = "other", **kw) -> dict:
    return run_agent("main", new_request(company_id, message, intent, **kw))


def run_marketing(company_id: str, brief: str, **kw) -> dict:
    return run_agent("marketing", new_request(company_id, brief, "marketing", **kw))


def run_customer_service(company_id: str, message: str, channel: str = "web_chat",
                         conversation_id: str | None = None, history: list | None = None) -> dict:
    return run_agent("customer_service", new_request(company_id, message, "customer_service", channel=channel,
                                                     source="customer", conversation_id=conversation_id, history=history))


def run_seo(company_id: str, brief: str, **kw) -> dict:
    return run_agent("seo", new_request(company_id, brief, "seo", **kw))


AGENT_FUNCTIONS = {"main": ask_main_agent, "marketing": run_marketing,
                   "customer_service": run_customer_service, "seo": run_seo}


# ---------------------------------------------------------------------------
# Agent outputs  ->  dashboard (content approval + agent status)
# ---------------------------------------------------------------------------
def _outputs_dir(company_id: str) -> Path | None:
    root = team_data_dir()
    return root / "agent_outputs" / company_id if root else None


def save_output(company_id: str, resp: dict) -> None:
    folder = _outputs_dir(company_id)
    if folder is not None:
        resp.setdefault("created_at", now_iso())
        _write_json(folder / f"{resp['request_id']}.json", resp)


def load_outputs(company_id: str) -> list[dict]:
    folder = _outputs_dir(company_id)
    if not folder or not folder.is_dir():
        return []
    outs = [o for o in (_read_json(f) for f in folder.glob("*.json")) if isinstance(o, dict) and not validate_response(o)]
    return sorted(outs, key=lambda o: str(o.get("created_at", "")))


def output_to_suggestions(resp: dict) -> list[dict]:
    """Turn one contract output into content-approval cards (without ids)."""
    if resp["status"] == "error":
        return []
    agent, ref = AGENT_LABELS[resp["agent"]], resp["request_id"]
    base = {"agent": agent, "status": "Pending", "created_at": resp.get("created_at") or now_iso(),
            "confidence": resp.get("confidence"), "escalation_reason": resp.get("escalation_reason") if resp.get("escalate") else None,
            "sources": resp.get("sources", [])}
    data = resp.get("data") or {}
    cards = []
    if resp["agent"] == "marketing" and data.get("posts"):
        for n, post in enumerate(data["posts"]):
            tags = " ".join(post.get("hashtags") or [])
            cards.append(base | {"source_ref": f"{ref}#{n}", "type": "Post",
                                 "channel": CHANNEL_LABELS.get(str(post.get("platform", "")).lower(), "Instagram"),
                                 "text": f"{post.get('caption', '')}\n{tags}".strip(),
                                 "suggested_time": post.get("suggested_time")})
    elif resp["agent"] == "seo" and (data.get("keywords") or data.get("descriptions")):
        parts = [*data.get("descriptions", []), " ".join(f"#{k}" for k in data.get("keywords", []))]
        cards.append(base | {"source_ref": ref, "type": "Other", "channel": "Google Business",
                             "text": "\n".join(p for p in parts if p)})
    elif resp.get("reply"):
        cards.append(base | {"source_ref": ref, "type": "Reply" if resp["agent"] == "customer_service" else "Other",
                             "channel": "Other", "text": resp["reply"]})
    return cards


def agent_status(company_id: str) -> list[dict]:
    """One row per agent for the dashboard, from real outputs (no fake numbers)."""
    outs = load_outputs(company_id)
    rows = []
    for key in AGENT_KEYS:
        mine = [o for o in outs if o["agent"] == key]
        last = mine[-1] if mine else None
        if last and last["status"] == "error":
            status, task = "Error", last.get("escalation_reason") or "Error"
        elif is_linked(key):
            status, task = ("Running" if last else "Idle"), (f"{last['status']}" if last else "—")
        elif last:  # outputs exist (e.g. written by n8n into agent_outputs/) but no live link here
            status, task = "Idle", last["status"]
        else:
            status, task = "Offline", WAITING
        rows.append({"agent": AGENT_LABELS[key], "key": key, "role": AGENT_ROLES[key], "status": status,
                     "last_run": last.get("created_at") if last else None, "last_task": task, "tasks_done": len(mine)})
    return rows


# ---------------------------------------------------------------------------
# Owner decisions  ->  team_data/owner_decisions/<company_id>.json (read by the Main Agent)
# ---------------------------------------------------------------------------
def record_decision(company_id: str, item: dict) -> None:
    root = team_data_dir()
    if root is None or not item.get("source_ref"):
        return
    path = root / "owner_decisions" / f"{company_id}.json"
    decisions = [d for d in _read_json(path, []) if d.get("source_ref") != item["source_ref"]]
    decisions.append({"company_id": company_id, "request_id": item["source_ref"].split("#")[0],
                      "source_ref": item["source_ref"], "decision": item["status"].lower(),
                      "final_text": item["text"], "channel": item.get("channel"), "decided_at": now_iso()})
    _write_json(path, decisions)


# ---------------------------------------------------------------------------
# One call that refreshes a dashboard project from team_data/
# ---------------------------------------------------------------------------
def project_from_company(company: dict) -> dict:
    """Profile fields for a dashboard project built from a business_profile."""
    return {"name": company.get("name", "Company"), "business_type": company.get("business_type", "Services / Other"),
            "city": company.get("city", ""), "country": company.get("country", "Jordan"),
            "currency": company.get("currency", "JOD"), "company_id": company["company_id"],
            "description": company.get("description", ""), "tone": company.get("tone", ""),
            "channels": [{"channel": CHANNEL_LABELS.get(c, c), "handle": company.get("handle", "") if i == 0 else "",
                          "primary": i == 0} for i, c in enumerate(company.get("channels") or ["instagram"])]}


def sync_project(project: dict) -> list[str]:
    """Pull products, numbers, agent status and new agent outputs for the project's company_id.

    Returns what changed. Owner approvals already made are never overwritten.
    Missing files are recorded in project['meta']['team_missing'] so pages can say
    "Not available in the current files" instead of showing invented numbers.
    """
    cid = project["profile"].get("company_id")
    if not cid or team_data_dir() is None:
        return []
    changes, missing = [], []
    seen = project["meta"].setdefault("team_data_seen", {})  # fingerprint of each file last pulled in
    for key, rows in (("items", load_products(cid)), ("performance", load_performance(cid))):
        if rows is None:
            missing.append(key)
            continue
        fingerprint = hashlib.sha1(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()
        if seen.get(key) != fingerprint:  # only when the TEAM FILE changed, so edits made in the app are kept
            project[key] = rows
            seen[key] = fingerprint
            changes.append(key)
    agents = agent_status(cid)
    if agents != project["agents"]:
        project["agents"] = agents
        changes.append("agents")
    known = {c.get("source_ref") for c in project["content"]}
    next_id = max((int(c.get("id") or 0) for c in project["content"]), default=0) + 1
    for resp in load_outputs(cid):
        for card in output_to_suggestions(resp):
            if card["source_ref"] not in known:
                project["content"].append(card | {"id": next_id})
                known.add(card["source_ref"])
                next_id += 1
                if "content" not in changes:
                    changes.append("content")
    meta = project["meta"]
    meta["team_missing"], meta["source"] = missing, "team_data"
    meta["sample"] = bool((get_company(cid) or {}).get("sample"))
    meta["customer_messages"] = count_customer_messages(cid)
    return changes
