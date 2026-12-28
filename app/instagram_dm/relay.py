"""
Instagram DM relay: Instagram messages -> Main Agent (n8n) -> reply on Instagram.

Why a relay and not an n8n webhook: only this small server is opened to the internet (through a
Cloudflare tunnel). n8n stays on localhost, and this server accepts nothing but Meta's signed webhooks.

Flow
  1. Meta calls GET  /instagram/webhook once to verify it (hub.verify_token must match).
  2. Meta calls POST /instagram/webhook for each new message. The body must carry a valid
     X-Hub-Signature-256 (HMAC-SHA256 with the Meta app secret); anything else gets 403.
  3. The relay answers 200 at once, then in the background:
     sends the text to the Main Agent (channel "instagram", source "customer", contract v1.3)
     -> sends the Main Agent's reply back to the same person on Instagram.
     If the Main Agent fails, the customer gets a short holding message; the Main Agent has
     already handed the case to the owner (contract rule 7), so nobody is left without a person.

Settings (environment, else <repo>/.env, read by app/dashboard/settings.py; never printed)
  IG_DM_ENABLED            must be 1, otherwise the relay starts but sends nothing (kill switch)
  IG_DM_VERIFY_TOKEN       any long random text; the same text goes in the Meta webhook settings
  IG_APP_SECRET            Meta app secret (App settings -> Basic); used only to check signatures
  INSTAGRAM_DM_TOKEN       token with the messages permission (falls back to INSTAGRAM_PUBLISH_TOKEN)
  INSTAGRAM_ACCOUNT_ID     the Instagram professional account ID (the one that receives the DMs)
  IG_DM_GRAPH_HOST         default graph.facebook.com (Unified Login); graph.instagram.com for Instagram Login
  IG_DM_API_VERSION        default v25.0
  IG_DM_COMPANY_ID         default LeMoN (00000000-0000-4000-8000-000000000001)
  IG_DM_ALLOWED_SENDERS    optional comma-separated Instagram-scoped IDs; if set, only they get replies
  IG_DM_MAX_PER_HOUR       optional, replies per person per hour (default 20)
  N8N_MAIN_AGENT_WEBHOOK   default http://localhost:5678/webhook/main-agent
  IG_DM_PORT               default 8600

Logs never contain message texts or full IDs: only a short hash of the sender, the intent, and whether
the case went to the owner.

Run:   python app/instagram_dm/relay.py
Tunnel (second window): cloudflared tunnel --url http://localhost:8600
"""

from __future__ import annotations

import hashlib
import hmac
import json
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import OrderedDict, defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
import settings  # noqa: E402  (app/dashboard/settings.py: env vars, then the .env files)

PATH = "/instagram/webhook"
LEMON_ID = "00000000-0000-4000-8000-000000000001"
NAMESPACE = uuid.UUID("6f1c2a52-0d7e-4a39-9a51-3d1f0b6f8e11")  # fixed: same person -> same conversation_id
HOLDING_REPLY = "أهلين فيك! استلمنا رسالتك، والموظفة رح ترد عليك بأقرب وقت 🌿"
MAX_BODY = 512 * 1024


def env(key: str, default: str = "") -> str:
    return settings.env(key, default) or default


def log(event: str, **fields) -> None:
    stamp = time.strftime("%H:%M:%S")
    extra = " ".join(f"{k}={v}" for k, v in fields.items())
    print(f"[{stamp}] {event} {extra}".rstrip(), flush=True)


def short(sender_id: str) -> str:
    return hashlib.sha256(sender_id.encode()).hexdigest()[:8]


class State:
    """In memory only: history of the last turns per person, seen message IDs, reply counts."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.history: dict[str, deque] = defaultdict(lambda: deque(maxlen=10))
        self.seen: OrderedDict[str, None] = OrderedDict()
        self.sent: dict[str, deque] = defaultdict(deque)

    def first_time(self, mid: str) -> bool:
        with self.lock:
            if mid in self.seen:
                return False
            self.seen[mid] = None
            while len(self.seen) > 2000:
                self.seen.popitem(last=False)
            return True

    def allow_reply(self, sender: str, per_hour: int) -> bool:
        now = time.time()
        with self.lock:
            q = self.sent[sender]
            while q and now - q[0] > 3600:
                q.popleft()
            if len(q) >= per_hour:
                return False
            q.append(now)
            return True


STATE = State()


def valid_signature(body: bytes, header: str | None, secret: str) -> bool:
    if not header or not header.startswith("sha256=") or not secret:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.split("=", 1)[1])


def post_json(url: str, payload: dict, headers: dict | None = None, timeout: float = 35) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8") or "{}")
    return data[0] if isinstance(data, list) and len(data) == 1 else data


def ask_main_agent(sender: str, text: str, attachments: list) -> dict:
    history = list(STATE.history[sender])
    payload = {
        "request_id": str(uuid.uuid4()),
        "company_id": env("IG_DM_COMPANY_ID", LEMON_ID),
        "conversation_id": str(uuid.uuid5(NAMESPACE, "instagram:" + sender)),
        "channel": "instagram",
        "source": "customer",
        "message": text,
        "attachments": attachments,
        "history": history,
    }
    return post_json(env("N8N_MAIN_AGENT_WEBHOOK", "http://localhost:5678/webhook/main-agent"), payload)


def clip_utf8(text: str, limit: int = 1000) -> str:
    data = text.encode("utf-8")
    if len(data) <= limit:
        return text
    return data[: limit - 3].decode("utf-8", errors="ignore").rstrip() + "..."


def send_instagram(recipient: str, text: str) -> None:
    token = env("INSTAGRAM_DM_TOKEN") or env("INSTAGRAM_PUBLISH_TOKEN")
    ig_id = env("INSTAGRAM_ACCOUNT_ID")
    host = env("IG_DM_GRAPH_HOST", "graph.facebook.com")
    version = env("IG_DM_API_VERSION", "v25.0")
    url = f"https://{host}/{version}/{ig_id}/messages"
    post_json(url, {"recipient": {"id": recipient}, "message": {"text": clip_utf8(text)}},
              headers={"Authorization": f"Bearer {token}"}, timeout=20)


def handle_message(sender: str, text: str, attachments: list) -> None:
    who = short(sender)
    started = time.time()
    try:
        reply = ask_main_agent(sender, text, attachments)
        answer = str(reply.get("reply") or "").partition(" ملاحظات: ")[0].strip() or HOLDING_REPLY
        log("agent", sender=who, intent=reply.get("sub_intent") or reply.get("intent"),
            agent=reply.get("agent"), to_owner=bool(reply.get("escalated")), ms=int((time.time() - started) * 1000))
    except Exception as err:  # noqa: BLE001  n8n off, timeout, bad JSON
        answer = HOLDING_REPLY
        log("agent_error", sender=who, error=type(err).__name__)
    try:
        send_instagram(sender, answer)
        log("sent", sender=who)
    except urllib.error.HTTPError as err:
        try:
            detail = json.loads(err.read().decode("utf-8")).get("error", {})
            msg = f"{detail.get('code')}/{detail.get('error_subcode')}: {detail.get('message', '')[:120]}"
        except Exception:  # noqa: BLE001
            msg = ""
        log("send_error", sender=who, http=err.code, meta=msg)
        return
    except Exception as err:  # noqa: BLE001
        log("send_error", sender=who, error=type(err).__name__)
        return
    with STATE.lock:
        STATE.history[sender].append({"role": "customer", "text": text})
        STATE.history[sender].append({"role": "agent", "text": answer})


def events(payload: dict):
    """(sender, text, attachments) for each new customer message in a webhook body."""
    own = env("INSTAGRAM_ACCOUNT_ID")
    for entry in payload.get("entry") or []:
        for item in entry.get("messaging") or []:
            msg = item.get("message") or {}
            sender = str((item.get("sender") or {}).get("id") or "")
            if not msg or msg.get("is_echo") or msg.get("is_deleted") or not sender or sender in (own, str(entry.get("id"))):
                continue
            if not STATE.first_time(str(msg.get("mid") or f"{sender}:{item.get('timestamp')}")):
                continue
            attachments = [{"type": a.get("type"), "url": (a.get("payload") or {}).get("url")}
                           for a in msg.get("attachments") or [] if a.get("type")]
            text = str(msg.get("text") or "").strip()
            if text or attachments:
                yield sender, text, attachments


def process(payload: dict) -> None:
    allowed = {s.strip() for s in env("IG_DM_ALLOWED_SENDERS").split(",") if s.strip()}
    per_hour = max(1, int(env("IG_DM_MAX_PER_HOUR", "20") or 20))
    for sender, text, attachments in events(payload):
        who = short(sender)
        if env("IG_DM_ENABLED") != "1":
            log("skipped_disabled", sender=who)
            continue
        if allowed and sender not in allowed:
            log("skipped_not_allowed", sender=who, igsid_for_allowlist=sender)
            continue
        if not STATE.allow_reply(sender, per_hour):
            log("skipped_rate_limit", sender=who)
            continue
        handle_message(sender, text, attachments)


class Handler(BaseHTTPRequestHandler):
    server_version = "MarketPilotRelay"

    def _send(self, code: int, body: str = "", ctype: str = "text/plain") -> None:
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args) -> None:  # no default access log (it would print query strings)
        return

    def do_GET(self) -> None:  # noqa: N802
        url = urlparse(self.path)
        if url.path == "/health":
            return self._send(200, "ok")
        if url.path != PATH:
            return self._send(404)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        token = env("IG_DM_VERIFY_TOKEN")
        if q.get("hub.mode") == "subscribe" and token and hmac.compare_digest(q.get("hub.verify_token", ""), token):
            log("verified")
            return self._send(200, q.get("hub.challenge", ""))
        log("verify_refused")
        return self._send(403)

    def do_POST(self) -> None:  # noqa: N802
        if urlparse(self.path).path != PATH:
            return self._send(404)
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self._send(413 if length > MAX_BODY else 400)
        body = self.rfile.read(length)
        if not valid_signature(body, self.headers.get("X-Hub-Signature-256"), env("IG_APP_SECRET")):
            log("signature_refused")
            return self._send(403)
        try:
            payload = json.loads(body.decode("utf-8"))
        except ValueError:
            return self._send(400)
        self._send(200, "EVENT_RECEIVED")  # Meta wants a quick 200; the work happens after
        threading.Thread(target=process, args=(payload,), daemon=True).start()


def check_settings() -> list[str]:
    missing = [k for k in ("IG_DM_VERIFY_TOKEN", "IG_APP_SECRET", "INSTAGRAM_ACCOUNT_ID") if not env(k)]
    if not (env("INSTAGRAM_DM_TOKEN") or env("INSTAGRAM_PUBLISH_TOKEN")):
        missing.append("INSTAGRAM_DM_TOKEN")
    return missing


def main() -> None:
    missing = check_settings()
    if missing:
        print("Missing settings in .env: " + ", ".join(missing))
        sys.exit(1)
    port = int(env("IG_DM_PORT", "8600"))
    state = "ON" if env("IG_DM_ENABLED") == "1" else "OFF (IG_DM_ENABLED is not 1: messages are received but not answered)"
    allow = "only the allowed senders" if env("IG_DM_ALLOWED_SENDERS") else "everyone who can reach the account"
    print(f"Instagram DM relay on http://localhost:{port}{PATH}  replies: {state}; answers {allow}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
