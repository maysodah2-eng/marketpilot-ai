"""
User accounts for the login / sign-up screen (local version).

* Accounts are saved in data/users.json.
* Passwords are NEVER saved as plain text: we keep a salted PBKDF2 hash.
* A demo account is created on first run so testers can log in quickly:
      email: demo@marketpilot.test     password: demo1234

Later (real deployment) you can replace this file with Google / Microsoft
sign-in through Streamlit's st.login() — see README.md.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from datetime import datetime
from pathlib import Path

USERS_FILE = Path(__file__).resolve().parent / "users.json"
DEMO_EMAIL, DEMO_PASSWORD, DEMO_NAME = "demo@marketpilot.test", "demo1234", "Demo User"
_ITERATIONS = 200_000
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS).hex()


def _load() -> dict:
    if not USERS_FILE.exists():
        return {}
    try:
        return json.loads(USERS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save(users: dict) -> None:
    tmp = USERS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(users, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, USERS_FILE)


def _public(user: dict) -> dict:
    return {"name": user["name"], "email": user["email"]}


def ensure_demo_user() -> None:
    users = _load()
    if DEMO_EMAIL not in users:
        salt = os.urandom(16)
        users[DEMO_EMAIL] = {"name": DEMO_NAME, "email": DEMO_EMAIL, "salt": salt.hex(),
                             "hash": _hash(DEMO_PASSWORD, salt), "created_at": datetime.now().isoformat(timespec="seconds")}
        _save(users)


def sign_up(name: str, email: str, password: str) -> tuple[dict | None, str]:
    """Create an account. Returns (user, "") or (None, error message in English)."""
    name, email = name.strip(), email.strip().lower()
    if not name:
        return None, "Please enter your name."
    if not _EMAIL_RE.match(email):
        return None, "Please enter a valid email address."
    if len(password) < 8:
        return None, "The password must be at least 8 characters."
    users = _load()
    if email in users:
        return None, "An account with this email already exists. Log in instead."
    salt = os.urandom(16)
    users[email] = {"name": name, "email": email, "salt": salt.hex(), "hash": _hash(password, salt),
                    "created_at": datetime.now().isoformat(timespec="seconds")}
    _save(users)
    return _public(users[email]), ""


def log_in(email: str, password: str) -> dict | None:
    """Returns the user if the email + password are correct, else None."""
    user = _load().get(email.strip().lower())
    if not user:
        _hash(password, b"timing-safety")  # same work as a real check
        return None
    if hmac.compare_digest(_hash(password, bytes.fromhex(user["salt"])), user["hash"]):
        return _public(user)
    return None


def get(email: str) -> dict | None:
    """The account's name + email (no password data), or None. Used to stay logged in after a refresh."""
    user = _load().get(str(email).strip().lower())
    return _public(user) if user else None
