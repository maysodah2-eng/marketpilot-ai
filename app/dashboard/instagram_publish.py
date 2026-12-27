"""Publishes an approved post on the store's Instagram, through Meta's official API.

The owner approves a suggestion on the Content approval page, adds a picture and presses "Publish on Instagram".
Nothing is published without those two steps, and only posts with the status Approved or Edited can be published.

  ready()         why publishing is not possible yet ("" when it is)
  prepare()       JPEG in Instagram's shape (4:5 for tall photos), with a light automatic touch-up if asked
  write_caption() Claude looks at the picture + the agent's suggestion and writes a caption (the owner can edit it)
  caption_warnings()  prices, discounts or promises that were not in the approved suggestion: the owner must check
  upload_image()  puts the picture in Supabase Storage (public bucket "post-images"), so Instagram can fetch it
  publish()       container -> wait until FINISHED -> media_publish. Returns the post id and link.

Needs (README.md, "Publishing on Instagram"):
  INSTAGRAM_TOKEN            the same token as instagram.py, made WITH the permission instagram_business_content_publish
    or, for new Meta apps (Instagram API with Unified Login):
  INSTAGRAM_PUBLISH_TOKEN + INSTAGRAM_ACCOUNT_ID   token from "API setup with Unified login" (permissions
                             instagram_basic + instagram_content_publish) and the Instagram account ID
  SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY   for the picture
  INSTAGRAM_MAX_POSTS_PER_DAY  optional, default 2 (Meta allows 100 a day; the pilot keeps it small)

The token and the key are never shown, logged or put in an error message."""

from __future__ import annotations

import io
import re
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


NOT_SET_UP = "Automatic publishing is not set up yet."
FB_API = "https://graph.facebook.com"   # Instagram API with Unified Login (new Meta apps)


def _unified() -> tuple[str, str]:
    """(token, Instagram account ID) when publishing uses a Unified Login token, else ("", "").
    Unified Login: calls go to graph.facebook.com with the Instagram account ID; /me does not give it."""
    token, ig_id = settings.env("INSTAGRAM_PUBLISH_TOKEN"), settings.env("INSTAGRAM_ACCOUNT_ID")
    return (token, ig_id) if token and ig_id else ("", "")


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
    # Owner-facing: no setting names here (the setup steps are in README.md, "Publishing on Instagram").
    if settings.test_mode():
        return NOT_SET_UP
    if not cid or str(cid).lower() != instagram.company_id():
        return NOT_SET_UP
    if not (_unified()[0] or instagram.connected(cid)):
        return NOT_SET_UP
    url, key = _storage()
    if not (url and key):
        return NOT_SET_UP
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


def prepare(data: bytes, improve: bool = True) -> bytes:
    """Instagram takes JPEG only, with a shape between 4:5 (tall) and 1.91:1 (wide). Tall photos are cut to 4:5, the
    shape that fills the most of the feed. `improve`: light, honest touch-up only (contrast, light, color, sharpness).
    The product itself is never changed, so customers see what they will really get."""
    from PIL import Image, ImageEnhance, ImageOps, ImageStat  # noqa: PLC0415 — Pillow comes with Streamlit

    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except Exception:  # noqa: BLE001
        raise PublishError("This file is not a picture that can be opened. Use a JPEG or PNG.") from None
    w, h = img.size
    if w / h < 1:                           # tall or slightly tall: 4:5
        nh = min(h, int(w * 5 / 4))
        img = img.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    elif w / h > 1.91:                      # too wide
        nw = int(h * 1.91)
        img = img.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    if img.width > 1440:
        img = img.resize((1440, round(img.height * 1440 / img.width)), Image.LANCZOS)
    if improve:
        img = Image.blend(img, ImageOps.autocontrast(img, cutoff=1), 0.4)  # gentle: never crushes dark areas to black
        light = ImageStat.Stat(img.convert("L")).mean[0]
        if light < 115:                     # dark showroom photo: up to +25 % light
            img = ImageEnhance.Brightness(img).enhance(min(1.25, 125 / max(light, 1)))
        img = ImageEnhance.Color(img).enhance(1.08)
        img = ImageEnhance.Sharpness(img).enhance(1.3)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    return out.getvalue()


to_jpeg = prepare  # older name


_CAPTION_SYSTEM = """You write Instagram captions for {store}, a {kind} in {city}, {country}.
Write in natural Jordanian Arabic, warm and simple, like a real local shop. Look at the photo and describe only what is
really visible in it (pieces, colors, materials, style). Use the suggested text below as the idea, but fit it to the photo.

Rules:
- 2 to 4 short lines, then one clear call to action (visit the showroom in {city}, or message us on WhatsApp/DM).
- Then 6 to 10 hashtags on the last line: specific and local (for example the product type, the room, the city),
  never generic ones like #fyp #explore #love.
- Prices, discounts, offers, delivery, warranty or dates: ONLY if they are written in the suggested text. Never invent them.
- No claims you cannot see or know (no "best in Jordan", no material that is not clear in the photo).
- At most 2 emojis.
Return only the caption text, nothing else."""


def write_caption(picture_jpeg: bytes, suggestion: str, profile: dict) -> str:
    """Claude looks at the picture and the agent's approved suggestion and writes a caption. Raises PublishError."""
    import base64  # noqa: PLC0415

    import agents_bridge  # noqa: PLC0415 — same key/model handling as the rest of the dashboard
    agents_bridge._prepare_team_env()  # noqa: SLF001
    key = agents_bridge.os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        raise PublishError("Writing captions is not set up yet. You can write the caption yourself.")
    model = settings.env("CAPTION_MODEL") or agents_bridge.os.environ.get("ANTHROPIC_MODEL") or "claude-haiku-5-5"
    system = _CAPTION_SYSTEM.format(store=profile.get("name") or "the store", kind=profile.get("business_type") or "shop",
                                    city=profile.get("city") or "Amman", country=profile.get("country") or "Jordan")
    body = {"model": model, "max_tokens": 2000, "thinking": {"type": "between_tools"}, "system": system,
            "messages": [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                             "data": base64.b64encode(picture_jpeg).decode()}},
                {"type": "text", "text": f"Suggested text (approved by the owner):\n{suggestion}"}]}]}
    try:
        r = requests.post("https://api.anthropic.com/v1/messages", json=body, timeout=90,
                          headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    except requests.RequestException:
        raise PublishError("Could not reach the AI service. Check the internet connection.") from None
    if r.status_code != 200:
        raise PublishError("The AI service did not write a caption. Try again, or write it yourself.")
    text = "\n".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text").strip()
    if not text:
        raise PublishError("The AI service did not write a caption. Try again, or write it yourself.")
    return text


_RISKY = re.compile(r"(\d[\d,.]*\s*(دينار|د\.?أ|JOD|JD|%|٪))|خصم|عرض|تخفيض|مجان|توصيل|كفالة|ضمان|discount|free|offer", re.I)


def caption_warnings(caption: str, suggestion: str) -> list[str]:
    """Prices, discounts or promises in the caption that are not in the owner-approved suggestion."""
    found = {m.group(0).strip() for m in _RISKY.finditer(caption)}
    new = sorted(f for f in found if f not in suggestion)
    return new


def _create_bucket(url: str, key: str) -> bool:
    """Creates the public bucket the first time (the service key is allowed to). True if it exists now."""
    try:
        r = requests.post(f"{url}/storage/v1/bucket", timeout=30,
                          headers={"Authorization": f"Bearer {key}", "apikey": key},
                          json={"id": BUCKET, "name": BUCKET, "public": True,
                                "allowed_mime_types": ["image/jpeg"], "file_size_limit": 8 * 1024 * 1024})
    except requests.RequestException:
        return False
    return r.status_code in (200, 201) or "already exists" in r.text.lower()


def upload_image(jpeg: bytes, cid: str) -> str:
    """Saves the picture (already JPEG, from prepare()) in the public bucket and returns its public address.
    If the bucket "post-images" does not exist yet, it is created once (public, JPEG only, up to 8 MB)."""
    url, key = _storage()
    path = f"{cid}/{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.jpg"

    def send():
        return requests.post(f"{url}/storage/v1/object/{BUCKET}/{path}", data=jpeg, timeout=60,
                             headers={"Authorization": f"Bearer {key}", "apikey": key,
                                      "Content-Type": "image/jpeg", "x-upsert": "false"})

    try:
        r = send()
        if (r.status_code in (400, 404) and "not found" in r.text.lower()) and _create_bucket(url, key):
            r = send()
    except requests.RequestException:
        raise PublishError("Could not reach the picture storage. Check the internet connection.") from None
    if r.status_code == 404 or "not found" in r.text.lower():
        raise PublishError("The picture storage is not ready yet. Ask the team to finish the publishing setup.")
    if r.status_code not in (200, 201):
        raise PublishError("The picture storage did not accept the picture.")
    return f"{url}/storage/v1/object/public/{BUCKET}/{path}"


def _get(host: str, path: str, **params) -> dict:
    """GET on either Instagram host; errors become safe messages (never the token)."""
    try:
        r = requests.get(f"{host}/{instagram.VERSION}/{path}", params=params, timeout=30)
    except requests.RequestException:
        raise PublishError("Could not reach Instagram. Check the internet connection.") from None
    return _check(r)


def _post(path: str, host: str = instagram.API, **params) -> dict:
    try:
        r = requests.post(f"{host}/{instagram.VERSION}/{path}", data=params, timeout=60)
    except requests.RequestException:  # its text can hold the token: never pass it on
        raise PublishError("Could not reach Instagram. Check the internet connection.") from None
    return _check(r)


def _check(r) -> dict:
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code == 200 and isinstance(data, dict) and "error" not in data:
        return data
    error = data.get("error") if isinstance(data, dict) else None
    error = error if isinstance(error, dict) else {}
    if error.get("code") == 190:
        raise PublishError("The connection to Instagram has expired. Ask the team to renew it.")
    if error.get("code") in (10, 200) or error.get("type") == "OAuthException" and "permission" in str(error.get("message", "")).lower():
        raise PublishError("Instagram has not given permission to publish yet. Ask the team to renew the connection.")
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
        u_token, u_id = _unified()
        token = u_token or instagram._token(row)  # noqa: SLF001
        data_loader._write_json(instagram.FILE, everything)  # noqa: SLF001

    if u_token:   # Unified Login: graph.facebook.com + the Instagram account ID from .env
        host, ig_id = FB_API, u_id
    else:         # Instagram Login: graph.instagram.com, the account comes from /me
        host = instagram.API
        ig_id = _get(host, "me", fields="user_id,username", access_token=token)
        ig_id = ig_id.get("user_id") or ig_id.get("id")
    if not ig_id:
        raise PublishError("Instagram did not say which account the token belongs to.")

    container = _post(f"{ig_id}/media", host, image_url=image_url, caption=caption, access_token=token).get("id")
    if not container:
        raise PublishError("Instagram did not prepare the post.")
    for _ in range(WAIT_TRIES):
        try:
            status = _get(host, container, fields="status_code", access_token=token).get("status_code")
        except PublishError:
            status = None
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise PublishError("Instagram could not use the picture. Try another picture (JPEG, not too large).")
        time.sleep(WAIT_SECONDS)
    else:
        raise PublishError("Instagram is taking too long to prepare the post. Try again in a few minutes.")

    media_id = _post(f"{ig_id}/media_publish", host, creation_id=container, access_token=token).get("id")
    if not media_id:
        raise PublishError("Instagram did not confirm the post.")
    try:
        permalink = _get(host, media_id, fields="permalink", access_token=token).get("permalink", "")
    except PublishError:
        permalink = ""

    with instagram._LOCK:  # noqa: SLF001
        everything = data_loader._read_json(instagram.FILE, {}) or {}  # noqa: SLF001
        row = everything.setdefault(instagram.company_id(), {})
        row.setdefault("published", []).append({"date": datetime.now().date().isoformat(), "at": now_iso(),
                                                "media_id": media_id, "permalink": permalink})
        data_loader._write_json(instagram.FILE, everything)  # noqa: SLF001
    return {"media_id": media_id, "permalink": permalink}
