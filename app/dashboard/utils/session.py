"""
Stay logged in after a browser refresh (F5 or Ctrl+F5).

How it works:
* At log-in we make a random token and put it in a browser cookie (12 hours). The server keeps only a
  SHA-256 hash of it, with the email and the expiry time, in data/sessions.json (git-ignored).
* On a refresh Streamlit starts a new session: we read the cookie, find its hash, and log the user in again.
  The page itself survives through the address (/content_approval etc.), which st.navigation reads.
* No password, API key or user data is ever in the cookie, the address or localStorage: only the random token.
* Log out deletes the token on the server, clears session_state and deletes the cookie.
* The usability test (MARKETPILOT_TEST=1, port 8503) uses its own cookie name and its own file, so the two
  sites never share a log-in (cookies on localhost are shared between ports).
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

import settings
from data import users

HOURS = 12
_TEST = settings.test_mode()
COOKIE = "mp_test_session" if _TEST else "mp_session"
STORE = Path(__file__).resolve().parent.parent / "data" / ("test_sessions.json" if _TEST else "sessions.json")
_LOCK = threading.Lock()


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _load() -> dict:
    try:
        return json.loads(STORE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save(sessions: dict) -> None:
    now = time.time()
    sessions = {k: v for k, v in sessions.items() if v.get("expires", 0) > now}  # drop old ones
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(sessions, indent=1), encoding="utf-8")
    os.replace(tmp, STORE)


def start(user: dict) -> None:
    """Call right after a successful log-in or sign-up (instead of setting st.session_state.user)."""
    st.session_state.user = user
    token = secrets.token_urlsafe(32)
    try:
        with _LOCK:
            sessions = _load()
            sessions[_digest(token)] = {"email": user["email"], "expires": time.time() + HOURS * 3600}
            _save(sessions)
    except OSError:
        return  # could not save: the log-in still works, it just won't survive a refresh
    st.session_state._mp_token = token
    st.session_state._mp_cookie = ("set", token)


def restore() -> None:
    """At the start of every run: if not logged in yet, log in again from the browser's cookie."""
    if "user" in st.session_state:
        return
    token = st.context.cookies.get(COOKIE)
    if not token or len(token) > 100:
        return
    with _LOCK:
        sessions = _load()
        entry = sessions.get(_digest(token))
        if not entry or entry.get("expires", 0) < time.time():
            return
        user = users.get(entry["email"])
        if not user:  # the account was deleted
            sessions.pop(_digest(token), None)
            try:
                _save(sessions)
            except OSError:
                pass
            return
    st.session_state.user = user
    st.session_state._mp_token = token


def end() -> None:
    """Log out: forget the token on the server, clear this session, and delete the cookie."""
    token = st.session_state.get("_mp_token")
    if token:
        try:
            with _LOCK:
                sessions = _load()
                if sessions.pop(_digest(token), None) is not None:
                    _save(sessions)
        except OSError:
            pass
    st.session_state.clear()
    st.session_state._mp_cookie = ("clear", "")


def sync_cookie() -> None:
    """Write or delete the browser cookie when log-in / log-out asked for it (once)."""
    action = st.session_state.pop("_mp_cookie", None)
    if not action:
        return
    kind, token = action
    age = HOURS * 3600 if kind == "set" else 0
    js = f"""<script>
    const d = window.parent.document, secure = window.parent.location.protocol === "https:" ? "; Secure" : "";
    d.cookie = "{COOKIE}={token}; path=/; max-age={age}; SameSite=Strict" + secure;
    </script>"""
    with st.container(key="mp_session_host"):
        st.markdown("<style>.st-key-mp_session_host{position:absolute;width:0;height:0;overflow:hidden}</style>",
                    unsafe_allow_html=True)
        components.html(js, height=0)
