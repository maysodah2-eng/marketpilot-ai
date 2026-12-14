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
import re
from pathlib import Path

from marketpilot.agents.response_v12 import adapt_agent_response
from marketpilot.contracts.common import make_error

# Default task per intent (the Router only says marketing / seo, not which task).
DEFAULT_TASK = {"marketing": "write_captions", "seo": "keyword_research"}

# Tasks the adapter may pick. A sub_intent that is exactly one of these names selects it directly.
# (Today the Router only sends marketing_request / seo_request, so keywords on the message do the work.)
ALLOWED_TASKS = {
    "marketing": {"write_captions", "analyze_performance"},
    "seo": {"keyword_research", "website_seo", "digital_presence_audit"},
}

# Shown before the reply when posting times were asked: they come from the performance analysis.
POSTING_TIMES_NOTE = "ملاحظة: أوقات النشر المقترحة مأخوذة من تحليل أداء المنشورات السابقة (حسب الفترة واليوم)."

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_DIACRITICS = re.compile("[\u0610-\u061A\u064B-\u065F\u0670\u0640]")
_ALEF = re.compile("[أإآٱ]")

# Marketing keywords (matched on the normalized message: no tashkeel, alef/ya/ta-marbuta unified).
_TIME_RE = re.compile(r"(اوقات|وقت|توقيت|ساعه|ساعات)\s*(ال)?(نشر|بوست|منشور|ننشر|انشر)|افضل\s*(وقت|ساعه|يوم)|متي\s*(انشر|ننشر|انزل)|best\s*time|posting\s*time")
_CAPTION_RE = re.compile(r"كابشن|كبشن|caption|عنوان\s*(ل)?(ل)?بوست")
_PERF_RE = re.compile(r"اداء|فيرال|viral|performance|الاكثر\s*تفاعل|اكثر\s*(بوست|منشور)|افضل\s*(بوست|منشور)|انجح|تحليل|حلل|analy")
_POSTS_COUNT_RE = re.compile(r"(\d{1,3})\s*(بوست|منشور|posts?)")
# SEO keywords.
_WEBSITE_RE = re.compile(r"موقع\s*(ال)?الكتروني|الموقع\s*الالكتروني|website|web\s*site|ويب\s*سايت|ويبسايت")
_PRESENCE_RE = re.compile(r"الحضور|حضور|جوجل\s*ماب|خرائط|google\s*maps?|google\s*business|presence|audit|تدقيق")
_KEYWORDS_COUNT_RE = re.compile(r"(\d{1,3})\s*(كلمه|كلمات|كيورد|keywords?)|top\s*(\d{1,3})")


def _normalize(text):
    """Lowercase, Arabic-Indic digits to ASCII, strip tashkeel/tatweel, unify alef / ya / ta marbuta."""
    t = str(text or "").translate(_AR_DIGITS).lower()
    t = _DIACRITICS.sub("", t)
    t = _ALEF.sub("ا", t)
    return t.replace("ى", "ي").replace("ة", "ه")


def _clamp(value, low, high):
    return max(low, min(high, int(value)))


def select_task(agent, sub_intent, message):
    """Pick (task, extra_params, reply_note) for a v1.2 request.

    Order: 1) sub_intent that names an allowed task, 2) keywords on the message, 3) the default task.
    """
    if sub_intent in ALLOWED_TASKS[agent]:
        return sub_intent, {}, None
    m = _normalize(message)

    if agent == "marketing":
        if _TIME_RE.search(m):
            return "analyze_performance", {"viral_n": 5}, POSTING_TIMES_NOTE
        if _CAPTION_RE.search(m):
            # A single caption on a given topic is not supported yet (docs/limitations.md): keep the default.
            return DEFAULT_TASK[agent], {}, None
        if _PERF_RE.search(m):
            return "analyze_performance", {"viral_n": 5}, None
        count = _POSTS_COUNT_RE.search(m)
        if count:
            return "write_captions", {"posts_per_week": _clamp(count.group(1), 1, 14)}, None
    else:
        if _WEBSITE_RE.search(m):
            return "website_seo", {}, None
        if _PRESENCE_RE.search(m):
            return "digital_presence_audit", {}, None
        count = _KEYWORDS_COUNT_RE.search(m)
        if count:
            return "keyword_research", {"top_n": _clamp(count.group(1) or count.group(3), 1, 30)}, None
    return DEFAULT_TASK[agent], {}, None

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

    task, extra_params, reply_note = select_task(agent, request.get("sub_intent"), request.get("message"))
    internal = {
        "request_id": request.get("request_id"),
        "agent": agent,
        "task": task,
        "params": {"company_id": profile_id, **extra_params},
        "context": {"owner_message": request.get("message") or "",
                    "channel": request.get("channel"),
                    "conversation_id": request.get("conversation_id")},
    }
    response = dispatch(internal)

    # Errors raised before the agent ran come back in the legacy shape: convert them too.
    if isinstance(response, dict) and "data" not in response:
        response = adapt_agent_response(response, agent=agent)
    # Only the reply text gets a prefix; the response format is untouched.
    if reply_note and response.get("status") == "success" and isinstance(response.get("reply"), str):
        response["reply"] = f"{reply_note}\n{response['reply']}"
    # Always echo the Main Agent's request_id and the agent name (contract section 2).
    response["request_id"] = request.get("request_id")
    response["agent"] = agent
    return response
