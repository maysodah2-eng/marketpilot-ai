"""
TEAM DATABASE — the team's PostgreSQL (schema `mp`), read and written directly by the dashboard.

Today the database is the Postgres that runs with the Main Agent in Docker (n8n/main_agent/docker-compose.yml,
tables from database/main_agent/init.sql + database/dashboard/001_role5_tables.sql). See docs/HANDOFF_ROLE5.md §4.

Login (settings.py): DATABASE_URL, or POSTGRES_HOST (default localhost) / POSTGRES_PORT (5432) /
POSTGRES_USER / POSTGRES_PASSWORD / POSTGRES_DB — the same values as n8n/main_agent/.env.

Rules kept from docs/contracts.md:
  * every query filters on company_id (§5 rule 2)
  * channel = 'test' rows are evaluation traffic and are never shown (§3)
  * agent_logs / escalations belong to Role 2: the dashboard only reads them and updates an escalation's
    status / owner_note (the update in HANDOFF_ROLE5.md §4)
  * business_profile / conversations / messages belong to Role 5 (this dashboard) (§10)

Every function returns None (or False) when the database is not reachable, so the pages can say so.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path

import settings

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pip install "psycopg[binary]"
    psycopg = None

ROLE5_SQL = "database/dashboard/001_role5_tables.sql"
_STATUS: dict = {"at": 0.0, "value": None}
_CHECKING = threading.Lock()  # one background check at a time


# ---------------------------------------------------------------------------
# Connection
# ---------------------------------------------------------------------------
def _dsn() -> str:
    if url := settings.env("DATABASE_URL"):
        return url
    user, password, db = settings.env("POSTGRES_USER"), settings.env("POSTGRES_PASSWORD"), settings.env("POSTGRES_DB")
    if not (user and password and db):
        return ""
    return psycopg.conninfo.make_conninfo(host=settings.env("POSTGRES_HOST", "localhost"),
                                          port=settings.env("POSTGRES_PORT", "5432"),
                                          user=user, password=password, dbname=db) if psycopg else ""


def _connect():
    return psycopg.connect(_dsn(), connect_timeout=2, autocommit=True, row_factory=dict_row)


def status(refresh: bool = False) -> dict:
    """{"ok": bool, "reason": short English text (translated in the app), "tables": {...}}. Cached 15 s.

    When the saved answer is older than 15 s it is still returned at once, and the database is checked again
    in the background. With the database off a check waits for its time-out (about 4 s), so a check here
    would hold up every page change. Only the very first check and status(refresh=True) wait for the answer.
    """
    if not refresh and _STATUS["value"]:
        if time.time() - _STATUS["at"] >= 15 and _CHECKING.acquire(blocking=False):
            threading.Thread(target=_check_in_background, daemon=True, name="team_db-status").start()
        return _STATUS["value"]
    return _check()


def _check_in_background() -> None:
    try:
        _check()
    finally:
        _CHECKING.release()


def _check() -> dict:
    if psycopg is None:
        value = {"ok": False, "reason": "Python driver missing (pip install \"psycopg[binary]\")", "tables": {}}
    elif not _dsn():
        value = {"ok": False, "reason": "No database login in .env (POSTGRES_USER / POSTGRES_PASSWORD / POSTGRES_DB)", "tables": {}}
    else:
        try:
            with _connect() as conn:
                rows = conn.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'mp'").fetchall()
                # Role 3's customer service tables, when they live in this database too (read by cs_data.py)
                cs = conn.execute("SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' "
                                  "AND column_name = 'company_id'").fetchall()
            names = {r["table_name"] for r in rows}
            tables = {t: t in names for t in ("companies", "agent_logs", "escalations", "business_profile", "conversations", "messages")}
            value = {"ok": tables["companies"], "tables": tables, "cs_tables": {r["table_name"] for r in cs},
                     "reason": "Connected" if tables["companies"] else "Connected, but the mp tables are missing (init.sql)"}
        except Exception as err:  # noqa: BLE001
            value = {"ok": False, "reason": "Cannot reach the database (is Docker running?)", "tables": {}, "error": type(err).__name__}
    _STATUS.update(at=time.time(), value=value)
    return value


def ok() -> bool:
    return status()["ok"]


def has(table: str) -> bool:
    return bool(status()["tables"].get(table))


def _rows(sql: str, params: tuple = ()) -> list[dict] | None:
    if not ok():
        return None
    try:
        with _connect() as conn:
            return [_clean(r) for r in conn.execute(sql, params).fetchall()]
    except Exception as err:  # noqa: BLE001 — never break a page because of the database
        if isinstance(err, psycopg.OperationalError):  # the database just went away: say so now, not after 15 s
            _STATUS.update(at=time.time(), value={"ok": False, "reason": "Cannot reach the database (is Docker running?)",
                                                  "tables": {}, "error": type(err).__name__})
        return None


def _run(sql: str, params: tuple = ()) -> int | None:
    """INSERT / UPDATE. Returns how many rows changed (None = failed)."""
    if settings.test_mode() or not ok():  # the usability test only reads
        return None
    try:
        with _connect() as conn:
            return conn.execute(sql, params).rowcount
    except Exception:  # noqa: BLE001
        return None


def _clean(row: dict) -> dict:
    """UUIDs -> text, times -> ISO text, numbers -> float: plain JSON-friendly values for the pages."""
    out = {}
    for k, v in row.items():
        if isinstance(v, uuid.UUID):
            v = str(v)
        elif hasattr(v, "isoformat"):
            v = v.isoformat()
        elif v.__class__.__name__ == "Decimal":
            v = float(v)
        out[k] = v
    return out


def is_uuid(value: str | None) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------------------
# Companies + business profile (Role 5)
# ---------------------------------------------------------------------------
def list_companies() -> list[dict] | None:
    if has("business_profile"):
        return _rows("SELECT c.company_id, c.name, c.owner_contact, bp.business_type, bp.description, bp.city, bp.country, "
                     "bp.tone, bp.channels, bp.marketing_goal, bp.paid_ads, bp.ads_budget "
                     "FROM mp.companies c LEFT JOIN mp.business_profile bp USING (company_id) ORDER BY c.created_at")
    return _rows("SELECT company_id, name, owner_contact FROM mp.companies ORDER BY created_at")


def get_company(company_id: str) -> dict | None:
    if not is_uuid(company_id):
        return None
    rows = [c for c in (list_companies() or []) if c["company_id"] == str(company_id)]
    return rows[0] if rows else None


def ensure_company(company_id: str, name: str) -> bool:
    """Register the company in mp.companies (the Main Agent only logs for companies listed there)."""
    if not is_uuid(company_id):
        return False
    return _run("INSERT INTO mp.companies (company_id, name) VALUES (%s::uuid, %s) ON CONFLICT (company_id) DO NOTHING",
                (company_id, name)) is not None


def save_business_profile(company_id: str, profile: dict) -> bool:
    """Write the project's profile to mp.business_profile (the agents read the business facts from here)."""
    if not (has("business_profile") and ensure_company(company_id, profile.get("name") or "Company")):
        return False
    budget = profile.get("ads_budget")
    return _run(
        "INSERT INTO mp.business_profile (company_id, name, business_type, description, city, country, currency, tone, channels, "
        "open_days, open_time, close_time, marketing_goal, paid_ads, ads_budget, updated_at) "
        "VALUES (%s::uuid, %s, %s, %s, %s, %s, 'JOD', %s, %s::jsonb, %s::jsonb, %s, %s, %s, %s, %s, now()) "
        "ON CONFLICT (company_id) DO UPDATE SET name = EXCLUDED.name, business_type = EXCLUDED.business_type, "
        "description = EXCLUDED.description, city = EXCLUDED.city, country = EXCLUDED.country, tone = EXCLUDED.tone, "
        "channels = EXCLUDED.channels, open_days = EXCLUDED.open_days, open_time = EXCLUDED.open_time, "
        "close_time = EXCLUDED.close_time, marketing_goal = EXCLUDED.marketing_goal, paid_ads = EXCLUDED.paid_ads, "
        "ads_budget = EXCLUDED.ads_budget, updated_at = now()",
        (company_id, profile.get("name") or "Company", profile.get("business_type"), profile.get("description"),
         profile.get("city"), profile.get("country") or "Jordan", profile.get("tone"),
         json.dumps(profile.get("channels") or [], ensure_ascii=False), json.dumps(profile.get("open_days") or []),
         profile.get("open_time"), profile.get("close_time"), profile.get("marketing_goal") or None,
         bool(profile.get("paid_ads")), float(budget) if budget else None)) is not None


def create_role5_tables() -> tuple[bool, str]:
    """Run database/dashboard/001_role5_tables.sql (CREATE ... IF NOT EXISTS: safe, deletes nothing)."""
    root = settings.repo_root()
    path = root / ROLE5_SQL if root else None
    if not (path and path.exists()):
        return False, "SQL file not found"
    if not ok():
        return False, status()["reason"]
    try:
        with _connect() as conn:
            conn.execute(Path(path).read_text(encoding="utf-8"))
    except Exception as err:  # noqa: BLE001
        return False, f"{type(err).__name__}: {err}"
    status(refresh=True)
    return True, "ok"


# ---------------------------------------------------------------------------
# Main Agent activity (Role 2's tables, read-only) — the 3 queries from HANDOFF_ROLE5.md §4
# ---------------------------------------------------------------------------
def recent_decisions(company_id: str, limit: int = 50) -> list[dict] | None:
    if not (is_uuid(company_id) and has("agent_logs")):
        return None
    return _rows("SELECT created_at, channel, source, message_text, sub_intent, intent, routed_to, confidence, agent, "
                 "agent_status, escalated, latency_ms FROM mp.agent_logs "
                 "WHERE company_id = %s::uuid AND channel <> 'test' ORDER BY created_at DESC LIMIT %s", (company_id, limit))


def intent_stats(company_id: str, days: int = 7) -> list[dict] | None:
    if not (is_uuid(company_id) and has("agent_logs")):
        return None
    return _rows("SELECT intent, COUNT(*) AS total, COUNT(*) FILTER (WHERE escalated) AS escalated, "
                 "ROUND(AVG(latency_ms)) AS avg_latency_ms FROM mp.agent_logs "
                 "WHERE company_id = %s::uuid AND channel <> 'test' AND created_at >= now() - make_interval(days => %s) "
                 "GROUP BY intent ORDER BY total DESC", (company_id, days))


def agent_activity(company_id: str) -> list[dict] | None:
    """Per agent: how many times it ran, its last run and last status (for the agents card)."""
    if not (is_uuid(company_id) and has("agent_logs")):
        return None
    return _rows("SELECT DISTINCT ON (agent) agent, agent_status, created_at, sub_intent, "
                 "COUNT(*) OVER (PARTITION BY agent) AS runs FROM mp.agent_logs "
                 "WHERE company_id = %s::uuid AND channel <> 'test' AND agent IS NOT NULL "
                 "ORDER BY agent, created_at DESC", (company_id,))


def escalations(company_id: str, statuses: tuple = ("open", "in_progress")) -> list[dict] | None:
    if not (is_uuid(company_id) and has("escalations")):
        return None
    return _rows("SELECT escalation_id, created_at, channel, customer_id, message_text, trigger, escalation_reason, status, "
                 "owner_note, resolved_at FROM mp.escalations "
                 "WHERE company_id = %s::uuid AND channel <> 'test' AND status = ANY(%s) ORDER BY created_at DESC",
                 (company_id, list(statuses)))


def update_escalation(company_id: str, escalation_id: int, status: str, note: str = "") -> bool:
    if status not in ("open", "in_progress", "resolved") or not is_uuid(company_id):
        return False
    changed = _run("UPDATE mp.escalations SET status = %s, owner_note = NULLIF(%s, ''), "
                   "resolved_at = CASE WHEN %s = 'resolved' THEN now() ELSE NULL END "
                   "WHERE escalation_id = %s AND company_id = %s::uuid",
                   (status, note, status, int(escalation_id), company_id))
    return bool(changed)


# ---------------------------------------------------------------------------
# Conversations + messages (Role 5): the Router keeps no memory, so the dashboard keeps the chat
# ---------------------------------------------------------------------------
def start_conversation(company_id: str, channel: str, source: str) -> str | None:
    if settings.test_mode() or not (is_uuid(company_id) and has("conversations")):
        return None
    rows = _rows("INSERT INTO mp.conversations (company_id, channel, source) VALUES (%s::uuid, %s, %s) RETURNING conversation_id",
                 (company_id, channel, source))
    return rows[0]["conversation_id"] if rows else None


def add_message(company_id: str, conversation_id: str, role: str, text: str, reply: dict | None = None) -> bool:
    if not (is_uuid(company_id) and is_uuid(conversation_id) and has("messages")):
        return False
    reply = reply or {}
    done = _run("INSERT INTO mp.messages (conversation_id, company_id, role, text, request_id, agent, intent, sub_intent, escalated) "
                "VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s)",
                (conversation_id, company_id, role, text, reply.get("request_id") if is_uuid(reply.get("request_id")) else None,
                 reply.get("agent"), reply.get("intent"), reply.get("sub_intent"), bool(reply.get("escalated"))))
    _run("UPDATE mp.conversations SET last_message_at = now() WHERE conversation_id = %s::uuid AND company_id = %s::uuid",
         (conversation_id, company_id))
    return bool(done)


def messages(company_id: str, conversation_id: str, limit: int = 30) -> list[dict] | None:
    if not (is_uuid(company_id) and is_uuid(conversation_id) and has("messages")):
        return None
    rows = _rows("SELECT role, text, agent, intent, sub_intent, escalated, created_at FROM mp.messages "
                 "WHERE company_id = %s::uuid AND conversation_id = %s::uuid ORDER BY created_at DESC, message_id DESC LIMIT %s",
                 (company_id, conversation_id, limit))
    return list(reversed(rows)) if rows is not None else None
