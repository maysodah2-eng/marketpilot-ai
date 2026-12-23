"""
CUSTOMER SERVICE DATA — what the Customer Service agent (Role 3) knows and did. READ ONLY.

Tables (database/cs_01, cs_02, cs_11, cs_15): products, price_rules, policies, faq_documents, cs_agent_turns.
Role 3 owns them (contract §10), so the dashboard never writes here.

Where they are read from, first match wins:
  1. the team's PostgreSQL (team_db.py), if these tables are in its `public` schema
     (for example DATABASE_URL pointing to the Supabase database)
  2. Supabase REST: SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY. The service key is needed because the tables have
     row-level security with no public policy: the anon key would only return empty lists.

Every query filters on company_id (contract §5 rule 2); channel = 'test' rows are never counted (§3).
Functions return None when the data is not connected, and [] when it is connected but empty.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import settings
import team_db

NOT_CONNECTED = "Not connected yet (SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY in .env)"
MISSING_TABLES = "Connected, but the customer service tables were not found (run database/cs_*.sql)"
AVAILABILITY = {"made_to_order": "Made to order", "in_stock": "In stock", "discontinued": "Out of stock"}

# table -> the SQL text that limits it to one company (faq_documents keeps company_id inside its metadata)
_PG_COMPANY = {"faq_documents": "metadata->>'company_id' = %s"}
_REST_COMPANY = {"faq_documents": "metadata->>company_id"}
_CACHE: dict[tuple, tuple[float, list | None]] = {}
_REFRESHING: set = set()  # cache keys being read again in the background


def source() -> str:
    """'postgres', 'supabase' or '' (not connected)."""
    if "price_rules" in team_db.status().get("cs_tables", ()):
        return "postgres"
    if settings.env("SUPABASE_URL") and settings.env("SUPABASE_SERVICE_ROLE_KEY"):
        return "supabase"
    return ""


def status(company_id: str | None) -> dict:
    """{"ok", "reason"} for the Project setup page."""
    if not source():
        return {"ok": False, "reason": NOT_CONNECTED}
    if company_id and price_rules(company_id) is None:
        return {"ok": False, "reason": MISSING_TABLES}
    return {"ok": True, "reason": "Connected"}


def _rest(table: str, company_id: str, columns: str, order: str, limit: int, since: str | None) -> list[dict] | None:
    key = settings.env("SUPABASE_SERVICE_ROLE_KEY")
    query = [("select", columns), (_REST_COMPANY.get(table, "company_id"), f"eq.{company_id}"),
             ("order", order.replace(" desc", ".desc")), ("limit", str(limit))]
    if since:
        query += [("channel", "neq.test"), ("created_at", f"gte.{since}")]
    url = f"{settings.env('SUPABASE_URL').rstrip('/')}/rest/v1/{table}?{urllib.parse.urlencode(query)}"
    req = urllib.request.Request(url, headers={"apikey": key, "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            rows = json.loads(r.read().decode("utf-8"))
        return rows if isinstance(rows, list) else None
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None


def _postgres(table: str, company_id: str, columns: str, order: str, limit: int, since: str | None) -> list[dict] | None:
    # table / columns / order are constants of this file, never user text
    where, params = _PG_COMPANY.get(table, "company_id = %s::uuid"), [company_id]
    if since:
        where += " AND channel <> 'test' AND created_at >= %s::timestamptz"
        params.append(since)
    return team_db._rows(f"SELECT {columns} FROM public.{table} WHERE {where} ORDER BY {order} LIMIT %s", (*params, limit))


def _read(table: str, company_id: str | None, columns: str = "*", order: str = "id", limit: int = 1000,
          days: int | None = None) -> list[dict] | None:
    src = source()
    if not src or not team_db.is_uuid(company_id):
        return None
    key = (src, table, company_id, columns, days)
    args = (src, table, str(company_id), columns, order, limit, days, key)
    if key in _CACHE:
        # older than 30 s: show the saved rows now and read them again in the background (no wait on a page change)
        if time.time() - _CACHE[key][0] >= 30 and key not in _REFRESHING:
            _REFRESHING.add(key)
            threading.Thread(target=_fetch, args=args, kwargs={"background": True}, daemon=True).start()
        return _CACHE[key][1]
    return _fetch(*args)


def _fetch(src, table, company_id, columns, order, limit, days, key, background: bool = False) -> list[dict] | None:
    try:
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat() if days else None
        rows = (_postgres if src == "postgres" else _rest)(table, company_id, columns, order, limit, since)
        _CACHE[key] = (time.time(), rows)
        return rows
    finally:
        if background:
            _REFRESHING.discard(key)


def price_rules(company_id: str | None) -> list[dict] | None:
    """The only source of prices the agent may tell a customer; it says a price only if owner_confirmed is true."""
    return _read("price_rules", company_id)


def policies(company_id: str | None) -> list[dict] | None:
    return _read("policies", company_id, order="key")


def faq_count(company_id: str | None) -> int | None:
    rows = _read("faq_documents", company_id, columns="id")
    return len(rows) if rows is not None else None


def products(company_id: str | None) -> list[dict] | None:
    """The catalog as dashboard item rows. The price is the confirmed 'starting from' price, chosen like the
    agent's own search_products(): the product's rule first, then its category's rule. No confirmed price = empty."""
    rows = _read("products", company_id)
    if rows is None:
        return None
    today = datetime.now(timezone.utc).date().isoformat()
    rules = [r for r in (price_rules(company_id) or []) if r.get("owner_confirmed") and r.get("price_min_jod") is not None
             and str(r.get("valid_to") or "9999")[:10] >= today]

    def price(p: dict) -> float | None:
        own = [r for r in rules if r.get("product_id") == p["id"]]
        shared = [r for r in rules if r.get("product_id") is None and r.get("category") == p.get("category")]
        shared.sort(key=lambda r: not (r.get("variant") and r["variant"] in p["name_ar"]))
        best = (own or shared or [None])[0]
        return float(best["price_min_jod"]) if best else None

    return [{"id": n, "name": p["name_ar"], "category": p.get("category") or "Other", "price": price(p),
             "attribute": p.get("material") or p.get("description_ar"), "availability": AVAILABILITY.get(p.get("availability")),
             "product_id": p["id"]}
            for n, p in enumerate((p for p in rows if p.get("active") is not False and p.get("name_ar")), 1)]


def turns(company_id: str | None, days: int = 7) -> list[dict] | None:
    """The agent's answers, newest first."""
    return _read("cs_agent_turns", company_id, order="created_at desc", days=days,
                 columns="created_at,channel,sub_intent,customer_text,reply,status,escalation_reason,confidence,guard,latency_ms")


def was_blocked(turn: dict) -> bool:
    """Did the price & timing guard stop this answer (an unconfirmed number or a delivery date)?"""
    guard = turn.get("guard")
    return isinstance(guard, dict) and bool(guard.get("blocked"))
