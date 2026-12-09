"""
AGENTS BRIDGE (جسر الوكلاء) — the ONE place where the dashboard talks to the team's system.
=========================================================================================
A clean interface over the official sources defined in the repo:

  * Database: Supabase (PostgreSQL), see database/README.md and docs/contracts.md.
              Read through Supabase's REST API with SUPABASE_URL + a key from .env.
              Every query is filtered by company_id (contract §5 rule 2).
  * Agents:   the Main Agent n8n webhook (N8N_MAIN_AGENT_WEBHOOK in .env), or a
              Python function a teammate registers with register_agent().
  * Format:   request / response JSON exactly as docs/contracts.md §1-§2.

Nothing here creates data files. If the database or an agent is not connected yet,
every function returns None / an empty list / a contract "error" response, and the
pages show "Waiting for the project data to be linked from the database".

When database/schema.sql is added, only the TABLES / COLUMNS maps below may need
updating; the pages will keep working.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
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

# Table names from docs/contracts.md §6 (update here once database/schema.sql exists)
TABLES = {
    "company": "business_profile",
    "products": "products",
    "faqs": "faqs",
    "escalations": "escalations",
    "agent_logs": "agent_logs",
}

AGENT_LABELS = {"main": "Main Agent", "marketing": "Marketing Agent",
                "customer_service": "Customer Service Agent", "seo": "SEO / Reputation Agent"}
AGENT_ROLES = {"main": "Coordinates the other agents", "marketing": "Creates posts, reels and stories",
               "customer_service": "Drafts replies to messages", "seo": "Handles reviews and search visibility"}
CHANNEL_LABELS = {"instagram": "Instagram", "whatsapp": "WhatsApp", "web_chat": "Website", "dashboard": "Other",
                  "facebook": "Facebook", "tiktok": "TikTok", "google": "Google Business", "snapchat": "Snapchat"}

# Messages shown in the UI (translated by utils/i18n.py)
WAITING_DB = "Waiting for the project data to be linked from the database"
WAITING_AGENT = "Waiting for the agent function to be linked"
NOT_AVAILABLE = "Not available in the database yet"

JORDAN_TZ = timezone(timedelta(hours=3))
_AGENTS: dict[str, Callable[[dict], dict]] = {}


def now_iso() -> str:
    return datetime.now(JORDAN_TZ).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Settings (.env at the repo root; never committed)
# ---------------------------------------------------------------------------
def _repo_root() -> Path | None:
    here = Path(__file__).resolve().parent
    return next((p for p in (here, *here.parents) if (p / ".git").exists() or (p / ".env.example").exists()), None)


def _env(name: str) -> str:
    """Read a setting from the environment, else from the repo's .env file."""
    if os.environ.get(name):
        return os.environ[name]
    root = _repo_root()
    env_file = root / ".env" if root else None
    if env_file and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == name and not line.lstrip().startswith("#"):
                return value.strip().strip('"').strip("'")
    return ""


def connection_status() -> dict:
    """What is connected — for the Project setup page."""
    root = _repo_root()
    return {
        "schema": bool(root and (root / "database" / "schema.sql").exists()),
        "database": bool(_env("SUPABASE_URL") and _db_key()),
        "main_agent": bool(_env("N8N_MAIN_AGENT_WEBHOOK")) or "main" in _AGENTS,
        "agents": {k: is_linked(k) for k in AGENT_KEYS},
    }


# ---------------------------------------------------------------------------
# Database (Supabase REST, read-only) — returns None when not connected
# ---------------------------------------------------------------------------
def _db_key() -> str:
    return _env("SUPABASE_SERVICE_ROLE_KEY") or _env("SUPABASE_ANON_KEY")


_CACHE: dict[str, tuple[float, list | None]] = {}


def _select(table: str, company_id: str | None = None, order: str | None = None, ttl: int = 60) -> list[dict] | None:
    """SELECT * FROM table WHERE company_id = ...  (None = no database / error)."""
    url, key = _env("SUPABASE_URL"), _db_key()
    if not url or not key:
        return None
    query = {"select": "*"}
    if company_id:
        query["company_id"] = f"eq.{company_id}"
    if order:
        query["order"] = order
    full = f"{url.rstrip('/')}/rest/v1/{table}?{urllib.parse.urlencode(query)}"
    if full in _CACHE and time.time() - _CACHE[full][0] < ttl:
        return _CACHE[full][1]
    req = urllib.request.Request(full, headers={"apikey": key, "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            rows = json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        rows = None
    _CACHE[full] = (time.time(), rows)
    return rows


def _num(value, default=0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def list_companies() -> list[dict]:
    return [c for c in (_select(TABLES["company"]) or []) if c.get("company_id")]


def get_company(company_id: str) -> dict | None:
    rows = _select(TABLES["company"], company_id)
    return rows[0] if rows else None


def project_from_company(company: dict) -> dict:
    """Dashboard profile fields from a business_profile row."""
    channels = company.get("channels") or ["web_chat"]
    return {"name": company.get("name") or company.get("business_name") or "Company",
            "business_type": company.get("business_type") or "Services / Other",
            "city": company.get("city") or "", "country": company.get("country") or "Jordan",
            "currency": "JOD", "company_id": company["company_id"], "tone": company.get("tone") or "",
            "description": company.get("description") or "",
            "channels": [{"channel": CHANNEL_LABELS.get(c, c), "handle": "", "primary": i == 0} for i, c in enumerate(channels)]}


def load_products(company_id: str) -> list[dict] | None:
    """Products as dashboard item rows ('starting from' price = price_min, contract §6)."""
    rows = _select(TABLES["products"], company_id)
    if rows is None:
        return None
    return [{"id": i, "name": r.get("name"), "category": r.get("category") or "Other",
             "price": _num(r.get("price_min")), "attribute": r.get("material") or r.get("description"),
             "availability": r.get("availability") or "In stock",
             "price_max": _num(r.get("price_max")) or None, "product_id": r.get("product_id")}
            for i, r in enumerate(rows, 1) if r.get("name")]


def load_faqs(company_id: str) -> list[dict] | None:
    return _select(TABLES["faqs"], company_id)


def load_escalations(company_id: str) -> list[dict] | None:
    return _select(TABLES["escalations"], company_id, order="created_at.desc")


def load_agent_logs(company_id: str) -> list[dict] | None:
    return _select(TABLES["agent_logs"], company_id, order="created_at.asc")


def load_performance(company_id: str) -> list[dict] | None:
    """Daily channel numbers: not part of the contract / database yet."""
    return None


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
# Agents
# ---------------------------------------------------------------------------
def register_agent(agent: str, fn: Callable[[dict], dict]) -> None:
    """Link a teammate's agent function: fn(contract_input) -> contract_output."""
    if agent not in AGENT_KEYS:
        raise ValueError(f"agent must be one of {AGENT_KEYS}")
    _AGENTS[agent] = fn


def is_linked(agent: str) -> bool:
    # The Main Agent webhook routes to every agent (contract: only the Main Agent talks to the others)
    return agent in _AGENTS or bool(_env("N8N_MAIN_AGENT_WEBHOOK"))


def _post_webhook(payload: dict) -> dict:
    req = urllib.request.Request(_env("N8N_MAIN_AGENT_WEBHOOK"), method="POST",
                                 data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def run_agent(agent: str, request: dict) -> dict:
    """Send a contract input and always get a contract output back (never raises)."""
    try:
        if agent in _AGENTS:
            resp = _AGENTS[agent](request)
        elif _env("N8N_MAIN_AGENT_WEBHOOK"):
            resp = _post_webhook(request)  # the Main Agent routes by `intent`
        else:
            return _error_response(request, agent, WAITING_AGENT)
    except Exception as err:  # noqa: BLE001 — any failure becomes a contract error (§5 rule 7)
        return _error_response(request, agent, f"{type(err).__name__}: {err}")
    problems = validate_response(resp)
    if problems:
        return _error_response(request, agent, "Invalid contract output: " + "; ".join(problems))
    if _num(resp.get("confidence")) < CONFIDENCE_ESCALATE_BELOW and resp["status"] == "success":
        resp.update(escalate=True, escalation_reason=resp.get("escalation_reason") or "Low confidence")
    resp.setdefault("created_at", now_iso())
    return resp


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


def send_owner_decision(company_id: str, item: dict) -> bool:
    """Tell the Main Agent what the owner decided (it publishes / sends, never the dashboard).
    Returns False when the Main Agent is not connected yet (the decision stays saved in the app)."""
    if not item.get("source_ref") or not is_linked("main"):
        return False
    decision = {"type": "owner_decision", "request_id": item["source_ref"].split("#")[0],
                "decision": item["status"].lower(), "final_text": item["text"], "channel": item.get("channel")}
    resp = ask_main_agent(company_id, item["text"], intent="escalate", attachments=[decision])
    return resp["status"] != "error"


# ---------------------------------------------------------------------------
# Contract outputs / database rows  ->  dashboard rows
# ---------------------------------------------------------------------------
def output_to_suggestions(resp: dict) -> list[dict]:
    """Turn one contract output into content-approval cards (without ids)."""
    if resp.get("status") == "error" or resp.get("agent") not in AGENT_LABELS:
        return []
    ref = resp["request_id"]
    base = {"agent": AGENT_LABELS[resp["agent"]], "status": "Pending", "created_at": resp.get("created_at") or now_iso(),
            "confidence": resp.get("confidence"), "sources": resp.get("sources", []),
            "escalation_reason": resp.get("escalation_reason") if resp.get("escalate") else None}
    data = resp.get("data") or {}
    if resp["agent"] == "marketing" and data.get("posts"):
        return [base | {"source_ref": f"{ref}#{n}", "type": "Post",
                        "channel": CHANNEL_LABELS.get(str(p.get("platform", "")).lower(), "Instagram"),
                        "text": f"{p.get('caption', '')}\n{' '.join(p.get('hashtags') or [])}".strip(),
                        "suggested_time": p.get("suggested_time")} for n, p in enumerate(data["posts"])]
    if resp["agent"] == "seo" and (data.get("keywords") or data.get("descriptions")):
        text = "\n".join([*data.get("descriptions", []), " ".join(f"#{k}" for k in data.get("keywords", []))]).strip()
        return [base | {"source_ref": ref, "type": "Other", "channel": "Google Business", "text": text}]
    if resp.get("reply"):
        return [base | {"source_ref": ref, "type": "Reply" if resp["agent"] == "customer_service" else "Other",
                        "channel": "Other", "text": resp["reply"]}]
    return []


def agent_status(company_id: str | None) -> list[dict]:
    """One row per agent, from agent_logs when the database is connected (no invented numbers)."""
    logs = (load_agent_logs(company_id) if company_id else None) or []
    rows = []
    for key in AGENT_KEYS:
        mine = [g for g in logs if g.get("agent") in (key, f"agent_{key}")]
        last = mine[-1] if mine else None
        if last and last.get("status") == "error":
            status, task = "Error", last.get("escalation_reason") or "Error"
        elif is_linked(key):
            status, task = ("Running" if last else "Idle"), (last.get("status") if last else "—")
        elif last:  # it has run (e.g. inside n8n), but is not linked from this computer
            status, task = "Idle", last.get("status") or "—"
        else:
            status, task = "Offline", WAITING_AGENT
        rows.append({"agent": AGENT_LABELS[key], "key": key, "role": AGENT_ROLES[key], "status": status,
                     "last_run": last.get("created_at") if last else None, "last_task": task, "tasks_done": len(mine)})
    return rows


def sync_project(project: dict) -> list[str]:
    """Refresh a dashboard project from the database for its company_id.

    Sets project['meta']['bridge'] to one of:
      "demo"       project not linked to a company_id (local demo / manual project)
      "waiting_db" linked, but the database is not connected yet
      "ok"         data read from the database
    and project['meta']['missing'] to what the database does not provide yet.
    Data typed in the app is only replaced when the database data itself changes.
    """
    meta, cid = project["meta"], project["profile"].get("company_id")
    if not cid:
        meta["bridge"], meta["missing"] = "demo", []
        return []
    changes, missing = [], []
    agents = agent_status(cid)
    if agents != project["agents"]:
        project["agents"] = agents
        changes.append("agents")
    if not connection_status()["database"]:
        meta["bridge"], meta["missing"] = "waiting_db", ["items", "performance"]
        return changes
    seen = meta.setdefault("db_seen", {})
    for key, rows in (("items", load_products(cid)), ("performance", load_performance(cid))):
        if rows is None:
            missing.append(key)
            continue
        fingerprint = hashlib.sha1(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()
        if seen.get(key) != fingerprint:
            project[key], seen[key] = rows, fingerprint
            changes.append(key)
    known = {c.get("source_ref") for c in project["content"]}
    next_id = max((int(c.get("id") or 0) for c in project["content"]), default=0) + 1
    for esc in load_escalations(cid) or []:
        resp = esc.get("response") if isinstance(esc.get("response"), dict) else None
        for card in output_to_suggestions(resp) if resp else []:
            if card["source_ref"] not in known:
                project["content"].append(card | {"id": next_id})
                known.add(card["source_ref"])
                next_id += 1
                changes.append("content") if "content" not in changes else None
    meta["bridge"], meta["missing"] = "ok", missing
    return changes


def add_response_to_project(project: dict, resp: dict) -> int:
    """Add a fresh contract output (e.g. from 'Ask an agent') as Pending cards. Returns how many."""
    next_id = max((int(c.get("id") or 0) for c in project["content"]), default=0) + 1
    cards = output_to_suggestions(resp)
    for n, card in enumerate(cards):
        project["content"].append(card | {"id": next_id + n})
    return len(cards)
