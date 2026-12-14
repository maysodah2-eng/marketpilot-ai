"""Reads the follower count from Instagram once a day, through Meta's official API (read only).

One-time setup (README.md, "Followers from Instagram"): the page owner creates an access token, then it goes in <repo>/.env
  INSTAGRAM_TOKEN=...          lasts 60 days; this file renews it by itself while the app is used
  INSTAGRAM_COMPANY_ID=...     optional: which company the token belongs to (default: the pilot, LeMoN)

Saved in data/projects/_instagram.json (this computer only, in .gitignore). The token is never shown or logged."""

from __future__ import annotations

import hashlib
import threading
import time
from datetime import datetime, timedelta

import requests

import settings
from data import data_loader
from data.mock_data import now_iso

API = "https://graph.instagram.com"
VERSION = "v27.0"
FILE = data_loader.PROJECTS_DIR / "_instagram.json"
RENEW_DAYS = 7           # renew the 60-day token every week
CHECK_EVERY = 60 * 60    # seconds: look once an hour if today's number is still missing
_LOCK = threading.Lock()


class InstagramError(Exception):
    """A message that is safe to show (it never holds the token)."""


def company_id() -> str:
    """The only company the token is used for, so a page's numbers never appear under another company."""
    return (settings.env("INSTAGRAM_COMPANY_ID") or data_loader.PILOT["company_id"]).lower()


def connected(cid: str | None) -> bool:
    return bool(cid and str(cid).lower() == company_id() and settings.env("INSTAGRAM_TOKEN"))


def saved(cid: str | None) -> dict:
    """What was read so far: {"log": [{"date", "total"}], "username", "checked_at", "error"}."""
    if not cid or str(cid).lower() != company_id():
        return {}
    return (data_loader._read_json(FILE, {}) or {}).get(company_id(), {})  # noqa: SLF001


def _get(path: str, **params) -> dict:
    try:
        r = requests.get(f"{API}/{path}", params=params, timeout=20)
    except requests.RequestException:  # its text holds the address with the token: never pass it on
        raise InstagramError("Could not reach Instagram. Check the internet connection.") from None
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code != 200 or not isinstance(data, dict) or "error" in data:
        error = data.get("error") if isinstance(data, dict) else None
        if isinstance(error, dict) and error.get("code") == 190:
            raise InstagramError("The Instagram token is wrong or expired. Create a new one.")
        raise InstagramError("Instagram did not accept the request. The app tries again in an hour.")
    return data


def _token(row: dict) -> str:
    """The token to use: the renewed copy, unless a new one was pasted in .env."""
    pasted = settings.env("INSTAGRAM_TOKEN")
    mark = hashlib.sha256(pasted.encode()).hexdigest()[:16]
    if row.get("token_from") != mark:
        row.update(token=pasted, token_from=mark, renewed=now_iso())
    return row["token"]


def _renew(row: dict) -> None:
    if datetime.now() - datetime.fromisoformat(row["renewed"]).replace(tzinfo=None) < timedelta(days=RENEW_DAYS):
        return
    try:
        new = _get("refresh_access_token", grant_type="ig_refresh_token", access_token=row["token"])
    except InstagramError:  # the present token may still work; tried again on the next reading
        return
    if new.get("access_token"):
        row.update(token=new["access_token"], renewed=now_iso())


def read(cid: str | None, force: bool = False) -> dict:
    """Read today's follower count (once a day, unless `force`). Returns saved(); a problem is in its "error"."""
    if not connected(cid):
        return saved(cid)
    with _LOCK:
        everything = data_loader._read_json(FILE, {}) or {}  # noqa: SLF001
        row = everything.setdefault(company_id(), {})
        today = datetime.now().date().isoformat()
        log = row.setdefault("log", [])
        if not force and any(r["date"] == today for r in log):
            return row
        token = _token(row)
        try:
            me = _get(f"{VERSION}/me", fields="username,followers_count", access_token=token)
            if not isinstance(me.get("followers_count"), int):
                raise InstagramError("Instagram answered without a follower count. The account must be a business or creator account.")
            row["log"] = [r for r in log if r["date"] != today] + [{"date": today, "total": me["followers_count"]}]
            row.update(username=me.get("username", ""), error="")
            _renew(row)
        except InstagramError as err:
            row["error"] = str(err)
        row["checked_at"] = now_iso()
        data_loader._write_json(FILE, everything)  # noqa: SLF001
        return row


def start_daily_reader() -> threading.Thread:
    """Runs beside the app, so the number is read every day even when nobody opens the Dashboard (app.py starts it once)."""
    def loop() -> None:
        while True:
            try:
                read(company_id())
            except Exception:  # noqa: BLE001 — e.g. the file is busy: try again in an hour, never stop the app
                pass
            time.sleep(CHECK_EVERY)

    thread = threading.Thread(target=loop, name="instagram-followers", daemon=True)
    thread.start()
    return thread
