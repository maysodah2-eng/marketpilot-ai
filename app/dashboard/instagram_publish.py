"""Publishes an approved post on the store's Instagram, through Meta's official API.

The owner approves a suggestion on the Content approval page, adds a picture and presses "Publish on Instagram".
Nothing is published without those two steps, and only posts with the status Approved or Edited can be published.

  ready()         why publishing is not possible yet ("" when it is)
  upload_image()  puts the picture in Supabase Storage (public bucket "post-images"), so Instagram can fetch it
  publish()       container -> wait until FINISHED -> media_publish. Returns the post id and link.

Needs (README.md, "Publishing on Instagram"):
  INSTAGRAM_TOKEN            the same token as instagram.py, made WITH the permission instagram_business_content_publish
  SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY   for the picture
  INSTAGRAM_MAX_POSTS_PER_DAY  optional, default 2 (Meta allows 100 a day; the pilot keeps it small)

The token and the key are never shown, logged or put in an error message."""

from __future__ import annotations

import io
import time
import uuid
from datetime import datetime

import requests

import instagram
import settings
from data import data_loader
from data.mock_data import now_iso

BUCKET = "post-images"
MAX_CAPTION = 2200       # Instagram's limits
MAX_HASHTAGS = 30
WAIT_TRIES, WAIT_SECONDS = 12, 3   # up to ~36 s for Instagram to fetch the picture


class PublishError(Exception):
    """A message that is safe to show (it never holds the token or the key)."""


def _max_per_day() -> int:
    try:
        return max(1, int(settings.env("INSTAGRAM_MAX_POSTS_PER_DAY", "2")))
    except ValueError:
        return 2


def _storage() -> tuple[str, str]:
    return settings.env("SUPABASE_URL").rstrip("/"), settings.env("SUPABASE_SERVICE_ROLE_KEY")


def ready(cid: str | None) -> str:
    """Why the Publish button cannot work yet, in plain English ("" = ready)."""
    if settings.test_mode():
        return "Publishing is off in the usability test."
    if not instagram.connected(cid):
        return "Instagram is not connected for this store yet (INSTAGRAM_TOKEN in .env)."
    url, key = _storage()
    if not (url and key):
        return "Picture storage is not connected yet (SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in .env)."
    return ""


def check_caption(text: str) -> str:
    """A problem with the caption that Instagram would refuse ("" = fine)."""
    if not text.strip():
        return "The caption is empty."
    if len(text) > MAX_CAPTION:
        return f"The caption is too long ({len(text)} characters, Instagram allows {MAX_CAPTION})."
    if text.count("#") > MAX_HASHTAGS:
        return f"Too many hashtags ({text.count('#')}, Instagram allows {MAX_HASHTAGS})."
    return ""


def to_jpeg(data: bytes) -> bytes:
    """Instagram takes JPEG only, with a shape between 4:5 (tall) and 1.91:1 (wide). Crops the middle if needed."""
    from PIL import Image, ImageOps  # noqa: PLC0415 — Pillow comes with Streamlit

    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except Exception:  # noqa: BLE001
        raise PublishError("This file is not a picture that can be opened. Use a JPEG or PNG.") from None
    w, h = img.size
    if w / h < 4 / 5:                       # too tall
        nh = int(w * 5 / 4)
        img = img.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    elif w / h > 1.91:                      # too wide
        nw = int(h * 1.91)
        img = img.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    if img.width > 1440:
        img = img.resize((1440, round(img.height * 1440 / img.width)), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    return out.getvalue()


def upload_image(data: bytes, cid: str) -> str:
    """Saves the picture (as JPEG) in the public bucket and returns its public address."""
    url, key = _storage()
    path = f"{cid}/{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.jpg"
    try:
        r = requests.post(f"{url}/storage/v1/object/{BUCKET}/{path}", data=to_jpeg(data), timeout=60,
                          headers={"Authorization": f"Bearer {key}", "apikey": key,
                                   "Content-Type": "image/jpeg", "x-upsert": "false"})
    except requests.RequestException:
        raise PublishError("Could not reach the picture storage. Check the internet connection.") from None
    if r.status_code == 404 or "not found" in r.text.lower():
        raise PublishError(f'The storage bucket "{BUCKET}" is missing. Create it in Supabase (Storage) and make it Public.')
    if r.status_code not in (200, 201):
        raise PublishError("The picture storage did not accept the picture.")
    return f"{url}/storage/v1/object/public/{BUCKET}/{path}"


def _post(path: str, **params) -> dict:
    try:
        r = requests.post(f"{instagram.API}/{instagram.VERSION}/{path}", data=params, timeout=60)
    except requests.RequestException:  # its text can hold the token: never pass it on
        raise PublishError("Could not reach Instagram. Check the internet connection.") from None
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code == 200 and isinstance(data, dict) and "error" not in data:
        return data
    error = data.get("error") if isinstance(data, dict) else None
    error = error if isinstance(error, dict) else {}
    if error.get("code") == 190:
        raise PublishError("The Instagram token is wrong or expired. Create a new one.")
    if error.get("code") in (10, 200) or error.get("type") == "OAuthException" and "permission" in str(error.get("message", "")).lower():
        raise PublishError("The token cannot publish. Create a new token with the permission "
                           "instagram_business_content_publish and put it in .env.")
    if error.get("code") in (4, 9, 17, 32, 613):
        raise PublishError("Instagram's limit for now was reached. Try again later.")
    detail = str(error.get("error_user_msg") or error.get("message") or "")[:200]
    raise PublishError("Instagram did not accept the post." + (f" ({detail})" if detail else ""))


def _today_count(row: dict) -> int:
    today = datetime.now().date().isoformat()
    return sum(p.get("date") == today for p in row.get("published", []))


def publish(cid: str, image_url: str, caption: str) -> dict:
    """Publishes one picture post. Returns {"media_id", "permalink"}; raises PublishError with a safe message."""
    if problem := ready(cid) or check_caption(caption):
        raise PublishError(problem)
    with instagram._LOCK:  # noqa: SLF001 — same file and lock as the follower reader
        everything = data_loader._read_json(instagram.FILE, {}) or {}  # noqa: SLF001
        row = everything.setdefault(instagram.company_id(), {})
        if _today_count(row) >= _max_per_day():
            raise PublishError(f"Already {_max_per_day()} posts published today (the pilot's daily limit).")
        token = instagram._token(row)  # noqa: SLF001
        data_loader._write_json(instagram.FILE, everything)  # noqa: SLF001

    try:
        me = instagram._get(f"{instagram.VERSION}/me", fields="user_id,username", access_token=token)  # noqa: SLF001
    except instagram.InstagramError as err:
        raise PublishError(str(err)) from None
    ig_id = me.get("user_id") or me.get("id")
    if not ig_id:
        raise PublishError("Instagram did not say which account the token belongs to.")

    container = _post(f"{ig_id}/media", image_url=image_url, caption=caption, access_token=token).get("id")
    if not container:
        raise PublishError("Instagram did not prepare the post.")
    for _ in range(WAIT_TRIES):
        try:
            status = instagram._get(f"{instagram.VERSION}/{container}", fields="status_code",  # noqa: SLF001
                                    access_token=token).get("status_code")
        except instagram.InstagramError:
            status = None
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise PublishError("Instagram could not use the picture. Try another picture (JPEG, not too large).")
        time.sleep(WAIT_SECONDS)
    else:
        raise PublishError("Instagram is taking too long to prepare the post. Try again in a few minutes.")

    media_id = _post(f"{ig_id}/media_publish", creation_id=container, access_token=token).get("id")
    if not media_id:
        raise PublishError("Instagram did not confirm the post.")
    try:
        permalink = instagram._get(f"{instagram.VERSION}/{media_id}", fields="permalink",  # noqa: SLF001
                                   access_token=token).get("permalink", "")
    except instagram.InstagramError:
        permalink = ""

    with instagram._LOCK:  # noqa: SLF001
        everything = data_loader._read_json(instagram.FILE, {}) or {}  # noqa: SLF001
        row = everything.setdefault(instagram.company_id(), {})
        row.setdefault("published", []).append({"date": datetime.now().date().isoformat(), "at": now_iso(),
                                                "media_id": media_id, "permalink": permalink})
        data_loader._write_json(instagram.FILE, everything)  # noqa: SLF001
    return {"media_id": media_id, "permalink": permalink}
