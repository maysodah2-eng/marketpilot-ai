"""
AGENTS BRIDGE (جسر الوكلاء) — the ONE place where the dashboard talks to the team's system.
=========================================================================================
A clean interface over the official sources defined in the repo:

  * Database: the team's PostgreSQL, schema `mp` (team_db.py): companies, agent_logs, escalations (Role 2)
              + business_profile, conversations, messages (Role 5). See docs/HANDOFF_ROLE5.md §4.
              Supabase REST (SUPABASE_URL + key) is still read when it is set and Postgres is not.
              Every query is filtered by company_id (contract §5 rule 2).
  * Agents:   - Marketing + SEO: the team's package in Leen_Marketing_SEO/ (marketpilot.api.dispatch),
                called in-process, or over HTTP if MARKETPILOT_AGENTS_URL points to its Flask server.
                It answers in contract v1.2 (§2). The team's company_id is linked to one of its business
                profiles in Leen_Marketing_SEO/marketpilot/data/company_map.json; a company that is not in
                that file gets an error, never another company's data.
              - Customer Service (Role 3): n8n/agent_cs.json. Customers reach it through the Main Agent;
                ask_cs_agent() calls its own webhook only to try it (channel test). What it knows
                (prices, policies, FAQ) and its answers are read by cs_data.py.
              - Main Agent (Mays): the n8n webhook POST /webhook/main-agent (N8N_MAIN_AGENT_WEBHOOK, default
                http://localhost:5678/webhook/main-agent). It answers in contract §9 (reply, escalated, agent,
                intent, sub_intent); send_to_main_agent() checks that shape.
              - Any agent: a Python function a teammate registers with register_agent().
  * Real data in the repo: Leen_Marketing_SEO/data/.../05_Marketing/6a_posts_last_6_months.csv
              (Instagram posts) -> dashboard numbers. Override with MARKETPILOT_POSTS_CSV.
  * Format:   request / response JSON exactly as docs/contracts.md §1-§2.
  * Strategy: the project's marketing goal + paid ads / organic choice (set on Project setup) are sent to the
              agents in `context` (strategy_context()). Contract §5: business facts come from the business
              profile, never hard-coded in an agent.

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
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from contextlib import contextmanager
from typing import Callable

import cs_data
import settings
import team_db

# ---------------------------------------------------------------------------
# Contract constants (docs/contracts.md §6)
# ---------------------------------------------------------------------------
CHANNELS = ["whatsapp", "instagram", "web_chat", "dashboard", "test"]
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
NOT_AVAILABLE = "Not available in the data yet"
NO_TEAM_PROFILE = "The Marketing & SEO agents have no profile for this company yet (company_map.json)"

JORDAN_TZ = timezone(timedelta(hours=3))
_AGENTS: dict[str, Callable[[dict], dict]] = {}


def now_iso() -> str:
    return datetime.now(JORDAN_TZ).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Settings (.env at the repo root; never committed)
# ---------------------------------------------------------------------------
def _repo_root() -> Path | None:
    return settings.repo_root()


def _env(name: str) -> str:
    """A setting from the environment, else <repo>/.env, else n8n/main_agent/.env (settings.py)."""
    return settings.env(name)


def connection_status(company_id: str | None = None) -> dict:
    """What is connected — for the Project setup page."""
    root = _repo_root()
    return {
        "schema": bool(root and (root / "database" / "schema.sql").exists()),
        "database": team_db.ok() or bool(_env("SUPABASE_URL") and _db_key()),
        "database_info": team_db.status(),
        "main_agent": main_agent_reachable() or "main" in _AGENTS,
        "main_agent_url": main_agent_url(),
        "team_agents": team_agents_location(),
        "team_agents_error": _TEAM_ERROR["text"],
        "team_profile": team_profile_id(company_id) or "",
        "posts_csv": str(posts_csv_path(company_id) or ""),
        "llm": bool(_env("ANTHROPIC_API_KEY")),
        "cs_data": cs_data.status(company_id),
        "cs_agent_url": cs_agent_url(),
        "team_server": team_server_reachable(),
        "team_server_url": team_server_url(),
        "agent_workflows": {k: bool(_env(name)) for k, name in AGENT_WORKFLOW_VARS.items()},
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
    if team_db.ok():
        return team_db.list_companies() or []
    return [c for c in (_select(TABLES["company"]) or []) if c.get("company_id")]


def get_company(company_id: str) -> dict | None:
    if team_db.ok():
        return team_db.get_company(company_id)
    rows = _select(TABLES["company"], company_id)
    return rows[0] if rows else None


def project_from_company(company: dict) -> dict:
    """Dashboard profile fields from a business_profile row."""
    channels = company.get("channels") or ["web_chat"]
    if channels and isinstance(channels[0], dict):  # mp.business_profile keeps the dashboard's own channel rows
        channels = [c.get("channel") for c in channels if c.get("channel")]
    return {"name": company.get("name") or company.get("business_name") or "Company",
            "business_type": company.get("business_type") or "Services / Other",
            "city": company.get("city") or "", "country": company.get("country") or "Jordan",
            "currency": "JOD", "company_id": company["company_id"], "tone": company.get("tone") or "",
            "marketing_goal": company.get("marketing_goal") or "", "paid_ads": bool(company.get("paid_ads")),
            "ads_budget": company.get("ads_budget"),
            "description": company.get("description") or "",
            "channels": [{"channel": CHANNEL_LABELS.get(c, c), "handle": "", "primary": i == 0} for i, c in enumerate(channels)]}


def load_products(company_id: str) -> list[dict] | None:
    """The catalog (Role 3's `products` + `price_rules`) as dashboard item rows. None = not connected."""
    return cs_data.products(company_id)


def load_faqs(company_id: str) -> list[dict] | None:
    return _select(TABLES["faqs"], company_id)


def load_escalations(company_id: str, statuses: tuple = ("open", "in_progress")) -> list[dict] | None:
    """Cases the Main Agent handed to the owner (mp.escalations, newest first, no test traffic)."""
    if team_db.ok():
        return team_db.escalations(company_id, statuses)
    return _select(TABLES["escalations"], company_id, order="created_at.desc")


def load_agent_logs(company_id: str, limit: int = 50) -> list[dict] | None:
    """The Main Agent's last decisions (mp.agent_logs, newest first, no test traffic)."""
    if team_db.ok():
        return team_db.recent_decisions(company_id, limit)
    return _select(TABLES["agent_logs"], company_id, order="created_at.desc")


def load_performance(company_id: str) -> list[dict] | None:
    """Daily channel numbers: not in the contract / database yet, so the company's own posts CSV is used."""
    return load_posts_performance(company_id)


# ---------------------------------------------------------------------------
# Team agents package: Leen_Marketing_SEO/ (Marketing + SEO), contract v1.2
# ---------------------------------------------------------------------------
TEAM_PACKAGE_DIR = "Leen_Marketing_SEO"
# task -> (agent, label shown in the app)   (from marketpilot.api.CAPABILITIES)
TEAM_TASKS = {
    "write_captions": ("marketing", "Weekly content plan with captions"),
    "plan_content": ("marketing", "Weekly content plan (topics only)"),
    "analyze_performance": ("marketing", "What worked in past posts"),
    "keyword_research": ("seo", "Keyword research"),
    "digital_presence_audit": ("seo", "Digital presence check"),
    "compare_competitors": ("seo", "Compare competitors"),
    "website_seo": ("seo", "Website check"),
    "search_console_performance": ("seo", "Google Search results (last 28 days)"),
}
_PASS_TO_TEAM_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL")  # never MARKETPILOT_LLM (mock = fake text)
DEFAULT_LLM_MODEL = "claude-sonnet-5-5"  # the model in Leen_Marketing_SEO/README.md and n8n/agent_cs.json
_TEAM_ERROR = {"text": ""}  # why the package could not be loaded (shown on Project setup)


def _team_dir() -> Path | None:
    root = _repo_root()
    folder = Path(_env("MARKETPILOT_AGENTS_DIR")) if _env("MARKETPILOT_AGENTS_DIR") else (root / TEAM_PACKAGE_DIR if root else None)
    return folder if folder and (folder / "marketpilot" / "api.py").exists() else None


def _team_api():
    """Import marketpilot.api from the team folder (None if the folder is missing or cannot be loaded)."""
    folder = _team_dir()
    if folder is None:
        return None
    if str(folder) not in sys.path:
        sys.path.append(str(folder))
    try:
        from marketpilot import api  # noqa: PLC0415
        _TEAM_ERROR["text"] = ""
        return api
    except ModuleNotFoundError as err:
        _TEAM_ERROR["text"] = f"pip install -r Leen_Marketing_SEO/requirements.txt ({err.name})"
    except Exception as err:  # noqa: BLE001 — a broken package must not break the dashboard
        _TEAM_ERROR["text"] = f"{type(err).__name__}: {err}"
    return None


def _prepare_team_env() -> None:
    """The package reads its AI key from the process environment. Its .env.example also turns on MARKETPILOT_LLM=mock
    (canned captions): that is removed before every call, so the dashboard never shows made-up text."""
    for name in _PASS_TO_TEAM_ENV:
        if not os.environ.get(name) and _env(name):
            os.environ[name] = _env(name)
    if not os.environ.get("ANTHROPIC_MODEL"):
        os.environ["ANTHROPIC_MODEL"] = DEFAULT_LLM_MODEL
    os.environ.pop("MARKETPILOT_LLM", None)


def team_profile_id(company_id: str | None) -> str | None:
    """The package's business profile for a company_id ("lemon"), from its company_map.json. None = not linked.
    It must always be sent: the package uses LeMoN's data when no company is given."""
    if not company_id or _team_api() is None:
        return None
    from marketpilot.contract_v12_input import _company_map  # noqa: PLC0415
    return _company_map().get(str(company_id).lower())


def team_agents_location() -> str:
    if _env("MARKETPILOT_AGENTS_URL"):
        return _env("MARKETPILOT_AGENTS_URL")
    folder = _team_dir()
    return str(folder) if folder and _team_api() else ""


def _team_dispatch(task_request: dict) -> dict:
    url = _env("MARKETPILOT_AGENTS_URL")
    if url:
        headers = {"Content-Type": "application/json"}
        if _env("MARKETPILOT_API_KEY"):
            headers["X-API-Key"] = _env("MARKETPILOT_API_KEY")
        req = urllib.request.Request(f"{url.rstrip('/')}/agent", method="POST", headers=headers,
                                     data=json.dumps(task_request, ensure_ascii=False).encode("utf-8"))
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8"))
    api = _team_api()
    if api is None:
        raise RuntimeError(WAITING_AGENT)
    _prepare_team_env()
    with _owner_strategy(task_request.get("context") or {}):
        return api.dispatch(task_request)


def _team_to_contract(request: dict, agent: str, task: str, resp: dict) -> dict:
    """The package's v1.2 answer (§2) + what the dashboard's cards need: the task name, the agent's notes, and one
    entry per plan item (the package lists in data.posts only captions that need no owner check)."""
    if problems := validate_response(resp):
        return _error_response(request, agent, "Invalid contract output: " + "; ".join(problems))
    if resp["status"] == "error":
        err = (resp.get("data") or {}).get("error") or "ERROR"
        return _error_response(request, agent, f"{err.get('code', 'ERROR')}: {err.get('message', '')}"
                               if isinstance(err, dict) else str(err))
    result = resp.get("data") or {}
    notes = str(resp.get("reply") or "").partition(" ملاحظات: ")[2].strip()
    data = {"task": task, "warnings": [notes] if notes else [], "result": result}
    if agent == "marketing" and isinstance(result.get("items"), list):  # §4 Marketing: posts
        data["posts"] = [{"platform": "instagram", "caption": it.get("caption_draft") or "", "topic": it.get("topic"),
                          "format": it.get("format"), "hashtags": it.get("hashtags_suggested") or [],
                          "suggested_time": f"{it.get('date')}T{it.get('time')}:00+03:00",
                          "check_reason": it.get("check_reason") if it.get("needs_owner_check") else None}
                         for it in result["items"]]
        reply = f"{len(data['posts'])} posts · {result.get('week_start')} → {result.get('week_end')}"
    elif task == "keyword_research" and isinstance(result.get("keywords"), list):  # §4 SEO: keywords
        held = {h.get("keyword") for h in result.get("held_gaps") or []}  # the agent holds these until the owner confirms
        gaps = [k["keyword"] for k in result["keywords"] if k.get("coverage") == "gap" and k["keyword"] not in held]
        data.update(keywords=[k["keyword"] for k in result["keywords"]], gaps=gaps, platforms=[], descriptions=[])
        reply = f"{len(data['keywords'])} keywords · {len(gaps)} not used in posts yet"
    else:
        reply = TEAM_TASKS.get(task, (agent, task))[1]
    return resp | {"request_id": request["request_id"], "reply": reply, "data": data}


# ---------------------------------------------------------------------------
# Marketing strategy of a project -> agent context
# ---------------------------------------------------------------------------
# The goal words the team's caption writer understands ("sales", "followers"); others are given in Arabic.
_GOAL_FOR_AGENTS = {"followers": "followers", "sales": "sales",
                    "reviews": "زيادة التقييمات والمراجعات", "awareness": "بناء الوعي بالعلامة التجارية"}


def strategy_context(profile: dict) -> dict:
    """The project's marketing strategy as agent context ({} if no goal was chosen: the agents keep their defaults).

    {"marketing_goal": "reviews", "owner_goals": [...], "paid_ads": True, "ads_budget_monthly": 300, "currency": "JOD"}
    """
    goal = (profile or {}).get("marketing_goal") or ""
    if not goal:
        return {}
    paid = bool(profile.get("paid_ads"))
    budget = profile.get("ads_budget")
    funding = (f"الخطة تعتمد على إعلانات ممولة (ميزانية شهرية تقريبية {float(budget):,.0f} {profile.get('currency', '')})"
               if paid and budget else "الخطة تعتمد على إعلانات ممولة" if paid else "محتوى عضوي فقط بدون إعلانات ممولة")
    return {"marketing_goal": goal, "owner_goals": [_GOAL_FOR_AGENTS.get(goal, goal), funding],
            "paid_ads": paid, "ads_budget_monthly": float(budget) if paid and budget else None,
            "currency": profile.get("currency", "")}


_STRATEGY_LOCK = threading.Lock()


@contextmanager
def _owner_strategy(context: dict):
    """Run the in-process team package with this project's goals / paid-ads choice.

    The package keeps them per company in marketing_profiles/<company>.json ("goals", "uses_paid_ads") and does not
    read them from `context` yet, so the loaded configuration gets the owner's choice for the length of one call
    (their files are never changed)."""
    if not context.get("owner_goals"):
        yield
        return
    from marketpilot.agents import marketing_config  # noqa: PLC0415
    with _STRATEGY_LOCK:
        original = marketing_config.load_marketing_config

        def with_owner_choice(*args, **kwargs):
            return original(*args, **kwargs) | {"goals": list(context["owner_goals"]),
                                                "uses_paid_ads": bool(context.get("paid_ads"))}

        marketing_config.load_marketing_config = with_owner_choice
        try:
            yield
        finally:
            marketing_config.load_marketing_config = original


def call_team_task(company_id: str, task: str, params: dict | None = None, context: dict | None = None,
                   message: str = "") -> dict:
    """Run one task of the team's Marketing/SEO package and return a contract v1.2 output."""
    agent = TEAM_TASKS[task][0]
    request = new_request(company_id, message or task, intent=agent)
    if not is_linked(agent):
        return _error_response(request, agent, WAITING_AGENT)
    profile_id = team_profile_id(company_id)
    if not profile_id:
        return _error_response(request, agent, NO_TEAM_PROFILE)
    params = dict(params or {}) | {"company_id": profile_id}
    if task == "search_console_performance":  # Google publishes these numbers with a delay of about 3 days
        today = datetime.now(JORDAN_TZ).date()
        params.setdefault("start_date", (today - timedelta(days=30)).isoformat())
        params.setdefault("end_date", (today - timedelta(days=3)).isoformat())
    task_request = {"request_id": request["request_id"], "agent": agent, "task": task, "params": params, "context": context or {}}
    try:
        resp = _team_to_contract(request, agent, task, _team_dispatch(task_request))
    except Exception as err:  # noqa: BLE001
        resp = _error_response(request, agent, f"{type(err).__name__}: {err}")
    resp.setdefault("created_at", now_iso())
    return resp


def posts_csv_path(company_id: str | None) -> Path | None:
    """The posts file named in the company's own profile. Another company never gets LeMoN's file."""
    profile_id = team_profile_id(company_id)
    if not profile_id:
        return None
    from marketpilot.profiles import load_profile, resolve_data_path  # noqa: PLC0415
    try:
        path = Path(resolve_data_path(load_profile(profile_id), "posts_csv", must_exist=False))
    except (ValueError, LookupError, OSError):
        return None
    return path if path.is_file() else None


def load_posts_performance(company_id: str | None) -> list[dict] | None:
    """Daily Instagram numbers from the company's posts CSV (None if there is no file for it).
    Views by post type; interactions = likes + comments + saves + shares. Followers are not in this file."""
    path = posts_csv_path(company_id)
    if path is None:
        return None
    try:
        from marketpilot.tools.data_loader import load_posts  # noqa: PLC0415 — the team's own validated reader
        df = load_posts(str(path))
    except Exception:  # noqa: BLE001
        return None
    kind = {"Reel": "reels_views", "Story": "stories_views"}
    rows: dict[str, dict] = {}
    for _, post in df.iterrows():
        day = str(post["date"])[:10]
        row = rows.setdefault(day, {"date": day, "channel": "Instagram", "views": 0, "interactions": 0, "reels_views": 0,
                                    "posts_views": 0, "stories_views": 0, "followers_gained": 0, "followers_lost": 0,
                                    "total_followers": 0, "posts": 0})
        row["views"] += int(post["views"])
        row[kind.get(str(post["type"]), "posts_views")] += int(post["views"])
        row["interactions"] += int(post["likes"] + post["comments"] + post["saves"] + post["shares"])
        row["posts"] += 1
    return [rows[d] for d in sorted(rows)]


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
    if resp.get("confidence") is not None and not 0 <= _num(resp.get("confidence"), -1) <= 1:
        errors.append("confidence must be between 0 and 1 (or null when the agent does not report it)")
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
    if agent in _AGENTS:
        return True
    if agent in ("marketing", "seo") and team_agents_location():
        return True
    # The Main Agent webhook routes to every agent (contract: only the Main Agent talks to the others)
    return main_agent_reachable()


DEFAULT_MAIN_AGENT_URL = "http://localhost:5678/webhook/main-agent"  # docs/HANDOFF_ROLE5.md §3
CS_NOT_ACTIVE = "n8n is running, but the agent_cs workflow is not active yet (HTTP 404)"
UI_REPLY_FIELDS = ("request_id", "conversation_id", "reply", "escalated", "escalation_reason", "agent", "intent", "sub_intent")
_REACH: dict = {"at": 0.0, "url": "", "ok": False}
# n8n/main_agent/.env: which workflow the Router runs for each agent (a stub or the real one)
# Since Main Agent v0.8 only Customer Service is an n8n workflow; Marketing and SEO are called on Leen's server (below).
AGENT_WORKFLOW_VARS = {"customer_service": "AGENT_CS_WORKFLOW_ID"}
DEFAULT_TEAM_SERVER = "http://localhost:8000"  # docs/RUN_LOCAL.md §5
_SERVER_OK: dict = {"at": 0.0, "url": "", "ok": False}


def team_server_url() -> str:
    """Leen's Marketing/SEO server, the one the Main Agent calls. n8n's name for this computer -> localhost."""
    url = _env("AGENT_MARKETING_SEO_URL") or DEFAULT_TEAM_SERVER
    return url.replace("host.docker.internal", "localhost").rstrip("/")


def team_server_reachable() -> bool:
    url = team_server_url()
    if _SERVER_OK["url"] != url or time.time() - _SERVER_OK["at"] > 15:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=2) as r:
                ok = r.status == 200
        except Exception:  # noqa: BLE001 — not started yet
            ok = False
        _SERVER_OK.update(at=time.time(), url=url, ok=ok)
    return _SERVER_OK["ok"]


def main_agent_url() -> str:
    if url := _env("N8N_MAIN_AGENT_WEBHOOK"):
        return url
    if base := _env("N8N_BASE_URL"):
        return base.rstrip("/") + "/webhook/main-agent"
    return DEFAULT_MAIN_AGENT_URL


def cs_agent_url() -> str:
    """The Customer Service agent's own webhook (n8n/agent_cs.json), on the same n8n as the Main Agent."""
    return _env("N8N_CS_AGENT_WEBHOOK") or urllib.parse.urljoin(main_agent_url(), "/webhook/lemon-cs")


def main_agent_reachable() -> bool:
    """Is n8n listening at the webhook's address? (a quick socket check, cached 10 s; sends no message)"""
    import socket
    url = main_agent_url()
    if _REACH["url"] == url and time.time() - _REACH["at"] < 10:
        return _REACH["ok"]
    parts = urllib.parse.urlparse(url)
    try:
        with socket.create_connection((parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)), timeout=1.5):
            reachable = True
    except OSError:
        reachable = False
    _REACH.update(at=time.time(), url=url, ok=reachable)
    return reachable


def _post_webhook(payload: dict, url: str = "") -> dict:
    req = urllib.request.Request(url or main_agent_url(), method="POST",
                                 data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def validate_ui_reply(resp: dict) -> list[str]:
    """Problems with a Main Agent reply (contract §9). Empty list = OK."""
    if not isinstance(resp, dict):
        return ["response is not a JSON object"]
    errors = [f"missing field: {k}" for k in UI_REPLY_FIELDS if k not in resp]
    if resp.get("intent") not in INTENTS:
        errors.append(f"unknown intent: {resp.get('intent')}")
    if resp.get("agent") not in (None, "customer_service", "marketing", "seo"):
        errors.append(f"unknown agent: {resp.get('agent')}")
    if resp.get("escalated") and not resp.get("escalation_reason"):
        errors.append("escalated=true needs escalation_reason")
    return errors


def send_to_main_agent(company_id: str, message: str, channel: str = "dashboard", source: str = "owner",
                       conversation_id: str | None = None, history: list | None = None,
                       attachments: list | None = None) -> dict:
    """POST /webhook/main-agent with the request of HANDOFF_ROLE5.md §3. Never raises.
    Returns the contract §9 reply + "ok" (bool), "stub" (the agent is still a stub) and "error" (text) when it failed."""
    if source == "owner" and channel not in ("dashboard", "test"):
        return {"ok": False, "error": "source=owner is only allowed from the dashboard (contract §5 rule 11)"}
    payload = {"request_id": str(uuid.uuid4()), "company_id": company_id, "channel": channel, "source": source,
               "message": message, "attachments": attachments or [], "history": history or []}
    if conversation_id:
        payload["conversation_id"] = conversation_id
    try:
        resp = _post_webhook(payload)
    except urllib.error.HTTPError as err:
        try:
            details = json.loads(err.read().decode("utf-8")).get("details") or []
        except Exception:  # noqa: BLE001
            details = []
        if err.code == 404:  # n8n answers 404 when the webhook's workflow is not imported/active
            return {"ok": False, "error": "n8n is running, but the Main Agent workflow is not active yet (HTTP 404)"}
        return {"ok": False, "error": f"HTTP {err.code}" + (": " + "; ".join(map(str, details)) if details else "")}
    except Exception as err:  # noqa: BLE001 — n8n off, timeout, bad JSON
        return {"ok": False, "error": "The Main Agent did not answer (is n8n running and the workflow active?)"}
    if isinstance(resp, list) and len(resp) == 1:  # some n8n "respond" nodes wrap the object in a list
        resp = resp[0]
    problems = validate_ui_reply(resp)
    if problems:
        return {"ok": False, "error": "Invalid Main Agent reply: " + "; ".join(problems)}
    return resp | {"ok": True, "stub": str(resp.get("reply") or "").lstrip().startswith("[STUB]")}


def reply_result(request: dict, reply: dict) -> dict | None:
    """The agent's `data` in a Main Agent reply (contract v1.3 §9) -> what the result cards understand.
    From the chat, Leen's agents answer with captions (marketing) or keywords (SEO). None = nothing to show."""
    data, agent = reply.get("data") or {}, reply.get("agent")
    if agent == "marketing" and isinstance(data.get("items"), list):
        task = "write_captions"
    elif agent == "seo" and isinstance(data.get("keywords"), list) and data["keywords"] \
            and all(isinstance(k, dict) and k.get("keyword") for k in data["keywords"]):
        task = "keyword_research"
    elif agent == "marketing" and data.get("posts"):  # only the plain §4 shape
        return {"request_id": reply["request_id"], "agent": agent, "status": "success", "reply": reply["reply"],
                "confidence": None, "sources": [], "escalate": bool(reply.get("escalated")),
                "escalation_reason": reply.get("escalation_reason"), "data": data}
    else:
        return None
    output = {"request_id": reply["request_id"], "agent": agent, "status": "escalated" if reply.get("escalated") else "success",
              "reply": reply["reply"], "confidence": None, "sources": [], "data": data,
              "escalate": bool(reply.get("escalated")), "escalation_reason": reply.get("escalation_reason")}
    result = _team_to_contract({"request_id": reply["request_id"]} | request, agent, task, output)
    return (result | {"confidence": None}) if result["status"] != "error" else None  # §9 has no confidence: not invented


def short_reply(reply: dict) -> str:
    """Leen's replies end with long technical notes (docs/limitations.md): the chat shows the text before them."""
    return str(reply.get("reply") or "").partition(" ملاحظات: ")[0].strip()


def price_text(data: dict | None) -> str:
    """Customer Service `data.price_range` as "900 - 1200 JOD" ("" when the agent gave no price)."""
    price = (data or {}).get("price_range") or {}
    numbers = [f"{float(v):g}" for v in dict.fromkeys([price.get("min"), price.get("max")])
               if isinstance(v, (int, float)) and not isinstance(v, bool)] if isinstance(price, dict) else []
    return f"{' - '.join(numbers)} JOD" if numbers else ""


def _ui_reply_to_output(request: dict, reply: dict, agent: str) -> dict:
    """Contract §9 (what the webhook returns) -> contract §2 (what the dashboard's cards understand)."""
    if not reply.get("ok"):
        return _error_response(request, agent, reply.get("error") or "Error")
    return {"request_id": reply.get("request_id") or request["request_id"], "agent": reply.get("agent") or "main",
            "status": "escalated" if reply.get("escalated") else "success", "reply": reply.get("reply") or "",
            "escalate": bool(reply.get("escalated")), "escalation_reason": reply.get("escalation_reason"),
            "confidence": None, "data": {"intent": reply.get("intent"), "sub_intent": reply.get("sub_intent"),
                                          "stub": reply.get("stub", False)}, "sources": []}


def run_agent(agent: str, request: dict) -> dict:
    """Send a contract input and always get a contract output back (never raises)."""
    try:
        if agent in _AGENTS:
            resp = _AGENTS[agent](request)
        elif main_agent_reachable():  # the Main Agent decides the agent itself (its Router), §9 reply
            reply = send_to_main_agent(request["company_id"], request["message"], request["channel"], request["source"],
                                       request.get("conversation_id"), request.get("history"), request.get("attachments"))
            resp = _ui_reply_to_output(request, reply, agent)
            if resp["status"] == "error":
                return resp
        else:
            return _error_response(request, agent, WAITING_AGENT)
    except Exception as err:  # noqa: BLE001 — any failure becomes a contract error (§5 rule 7)
        return _error_response(request, agent, f"{type(err).__name__}: {err}")
    problems = validate_response(resp)
    if problems:
        return _error_response(request, agent, "Invalid contract output: " + "; ".join(problems))
    if resp.get("confidence") is not None and _num(resp["confidence"]) < CONFIDENCE_ESCALATE_BELOW and resp["status"] == "success":
        resp.update(escalate=True, escalation_reason=resp.get("escalation_reason") or "Low confidence")
    resp.setdefault("created_at", now_iso())
    return resp


def ask_main_agent(company_id: str, message: str, intent: str = "other", **kw) -> dict:
    return run_agent("main", new_request(company_id, message, intent, **kw))


def run_marketing(company_id: str, brief: str = "", task: str = "write_captions", params: dict | None = None,
                  context: dict | None = None, **kw) -> dict:
    """A registered function gets the contract input; otherwise the team package runs `task`."""
    if "marketing" in _AGENTS or not team_agents_location():
        return run_agent("marketing", new_request(company_id, brief, "marketing", **kw))
    return call_team_task(company_id, task, params, context, brief)


def run_customer_service(company_id: str, message: str, channel: str = "web_chat",
                         conversation_id: str | None = None, history: list | None = None) -> dict:
    return run_agent("customer_service", new_request(company_id, message, "customer_service", channel=channel,
                                                     source="customer", conversation_id=conversation_id, history=history))


def ask_cs_agent(company_id: str, message: str, conversation_id: str | None = None, history: list | None = None) -> dict:
    """Try the Customer Service agent by itself, without the Router. Only as a test (channel test): real customers go
    through the Main Agent. Returns the same keys as send_to_main_agent() + confidence and sources. Never raises."""
    request = new_request(company_id, message, "customer_service", channel="test", source="customer",
                          conversation_id=conversation_id, history=history)
    try:
        resp = _post_webhook(request, cs_agent_url())
    except urllib.error.HTTPError as err:
        return {"ok": False, "error": CS_NOT_ACTIVE if err.code == 404 else f"HTTP {err.code}"}
    except Exception:  # noqa: BLE001 — n8n off, timeout, bad JSON
        return {"ok": False, "error": "The Customer Service agent did not answer"}
    if isinstance(resp, list) and len(resp) == 1:
        resp = resp[0]
    if problems := validate_response(resp):
        return {"ok": False, "error": "Invalid contract output: " + "; ".join(problems)}
    if resp["status"] == "error":
        return {"ok": False, "error": str((resp.get("data") or {}).get("error") or "Error")}
    return {"ok": True, "stub": str(resp.get("reply") or "").lstrip().startswith("[STUB]"), "request_id": resp["request_id"],
            "conversation_id": conversation_id, "reply": resp["reply"], "escalated": bool(resp["escalate"]),
            "escalation_reason": resp.get("escalation_reason"), "agent": "customer_service", "intent": "customer_service",
            "sub_intent": None, "confidence": resp.get("confidence"), "sources": resp.get("sources") or [],
            "data": resp.get("data") or {}}


def run_seo(company_id: str, brief: str = "", task: str = "keyword_research", params: dict | None = None,
            context: dict | None = None, **kw) -> dict:
    if "seo" in _AGENTS or not team_agents_location():
        return run_agent("seo", new_request(company_id, brief, "seo", **kw))
    return call_team_task(company_id, task, params, context, brief)


AGENT_FUNCTIONS = {"main": ask_main_agent, "marketing": run_marketing,
                   "customer_service": run_customer_service, "seo": run_seo}


def send_owner_decision(company_id: str, item: dict) -> bool:
    """Approved / edited / rejected content. Contract v1.2 has no endpoint for this yet (only the Main Agent may
    publish, §5 rule 6), so nothing is sent: the decision stays in the project. Sending it to /webhook/main-agent
    would be routed as a new owner message, so we do not. Returns False until the team adds the endpoint."""
    return False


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
        fmt = {"reel": "Reel", "story": "Story"}
        return [base | {"source_ref": f"{ref}#{n}", "type": fmt.get(str(p.get("format", "")).lower(), "Post"),
                        "channel": CHANNEL_LABELS.get(str(p.get("platform", "")).lower(), "Instagram"),
                        # topics-only plan: no caption yet -> the card shows the topic to approve
                        "text": (f"{p.get('caption')}\n{' '.join(p.get('hashtags') or [])}".strip() if p.get("caption")
                                 else f"[{p.get('format', '')}] {p.get('topic', '')}").strip(),
                        "suggested_time": p.get("suggested_time"),
                        "escalation_reason": p.get("check_reason") or base["escalation_reason"]}
                for n, p in enumerate(data["posts"])]
    if resp["agent"] == "seo" and (data.get("keywords") or data.get("descriptions")):
        words = data.get("gaps") or data.get("keywords", [])
        text = "\n".join([*data.get("descriptions", []), " · ".join(words)]).strip()
        return [base | {"source_ref": ref, "type": "Other", "channel": "Google Business", "text": text}]
    if data.get("task"):  # team analysis tasks (performance, presence, competitors) are information, not content
        return []
    if resp.get("reply"):
        return [base | {"source_ref": ref, "type": "Reply" if resp["agent"] == "customer_service" else "Other",
                        "channel": "Other", "text": resp["reply"]}]
    return []


def agent_status(company_id: str | None) -> list[dict]:
    """One row per agent, from mp.agent_logs when the database is connected (no invented numbers)."""
    activity = {r["agent"]: r for r in ((team_db.agent_activity(company_id) if company_id else None) or [])}
    decisions = (team_db.recent_decisions(company_id, 1) if company_id else None) or []
    stats = (team_db.intent_stats(company_id, 3650) if company_id else None) or []
    rows = []
    for key in AGENT_KEYS:
        if key == "main":
            last = {"created_at": decisions[0]["created_at"], "agent_status": "success"} if decisions else None
            runs = int(sum(r["total"] for r in stats))
        else:
            last = activity.get(key)
            runs = int(last["runs"]) if last else 0
        if last and last.get("agent_status") == "error":
            status, task = "Error", "Error"
        elif is_linked(key):
            status, task = ("Running" if last else "Idle"), (last.get("sub_intent") or "—") if last else "—"
        elif last:  # it ran inside n8n, but n8n is not reachable from this computer now
            status, task = "Idle", last.get("sub_intent") or "—"
        else:
            status, task = "Offline", WAITING_AGENT
        rows.append({"agent": AGENT_LABELS[key], "key": key, "role": AGENT_ROLES[key], "status": status,
                     "last_run": last.get("created_at") if last else None, "last_task": task, "tasks_done": runs})
    return rows


def sync_project(project: dict) -> list[str]:
    """Refresh a dashboard project from the database for its company_id.

    Sets project['meta']['bridge'] to one of:
      "demo"       project not linked to a company_id (local demo / manual project)
      "waiting_db" linked, but the database is not connected yet (numbers can still come from the posts CSV)
      "ok"         data read from the database
    and project['meta']['missing'] to what is not available yet (items / performance / followers).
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
    seen = meta.setdefault("db_seen", {})
    db = team_db.ok() or bool(_env("SUPABASE_URL") and _db_key())
    performance = load_performance(cid)
    if performance is None and _team_api() and not team_profile_id(cid) and seen.pop("performance", None):
        project["performance"] = []  # numbers read earlier from a file that does not belong to this company
        changes.append("performance")
    # an empty catalog counts as missing, so it never wipes the products typed in the app
    products = load_products(cid)
    meta["catalog_empty"] = products == []  # connected, but no products added there yet
    for key, rows in (("items", products or None), ("performance", performance)):
        if rows is None:
            missing.append(key)
            continue
        fingerprint = hashlib.sha1(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()
        if seen.get(key) != fingerprint:
            project[key], seen[key] = rows, fingerprint
            changes.append(key)
    # (open escalations are shown as the owner's inbox on Content approval, read live from mp.escalations)
    if project["performance"] and not any(r.get("total_followers") for r in project["performance"]):
        missing.append("followers")  # the posts file has no follower numbers
    meta["bridge"], meta["missing"] = ("ok" if db else "waiting_db"), missing
    meta["performance_source"] = "posts_csv" if "performance" not in missing else None
    return changes


def push_profile(project: dict) -> bool:
    """Copy the project's profile (name, type, city, channels, tone, marketing goal, paid ads...) to mp.business_profile,
    where the agents read the business facts (contract §5 rule 3). Only when it changed. False = not sent."""
    profile, cid = project["profile"], project["profile"].get("company_id")
    if not (cid and team_db.is_uuid(cid) and team_db.has("business_profile")):
        return False
    fields = {k: profile.get(k) for k in ("name", "business_type", "description", "city", "country", "tone", "channels",
                                          "open_days", "open_time", "close_time", "marketing_goal", "paid_ads", "ads_budget")}
    fingerprint = hashlib.sha1(json.dumps(fields, sort_keys=True, default=str).encode()).hexdigest()
    if project["meta"].get("profile_pushed") == fingerprint:
        return True
    if team_db.save_business_profile(cid, fields):
        project["meta"]["profile_pushed"] = fingerprint
        return True
    return False


def register_project(project: dict) -> str | None:
    """Give a local project its own company_id in the database (mp.companies + mp.business_profile)."""
    if not team_db.ok():
        return None
    cid = project["profile"].get("company_id")
    if not team_db.is_uuid(cid):
        cid = str(uuid.uuid4())
    if not team_db.ensure_company(cid, project["profile"].get("name") or "Company"):
        return None
    project["profile"]["company_id"] = cid
    project["meta"].pop("profile_pushed", None)
    push_profile(project)
    return cid


def add_response_to_project(project: dict, resp: dict) -> int:
    """Add a fresh contract output (e.g. from 'Ask an agent') as Pending cards. Returns how many."""
    next_id = max((int(c.get("id") or 0) for c in project["content"]), default=0) + 1
    cards = output_to_suggestions(resp)
    for n, card in enumerate(cards):
        project["content"].append(card | {"id": next_id + n})
    return len(cards)
