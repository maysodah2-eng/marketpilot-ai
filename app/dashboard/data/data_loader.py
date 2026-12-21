"""
DATA LOADER (نقطة الربط مع ملفات الفريق)
========================================
The ONLY place that reads or writes data. Pages never touch files directly.

Where data lives
----------------
data/projects/<project-id>.json   one JSON file per project / business
                                   (profile, items, performance, notes,
                                   agents, content). Saved automatically.
data/team/<project-id>/            OPTIONAL drop-folder for teammates' files.
                                   Supported file names (see data/team/README.md):
                                     agents_status.json        -> agents panel
                                     content_suggestions.json  -> content approval
                                     items.csv                 -> products / items
                                     performance.csv           -> dashboard numbers
                                   A file is picked up when it is newer than the
                                   last sync (on load, or with "Sync team files").

To plug in an API or database later, edit `load_project()` / `save_project()`
(or `sync_team_files()`) only — the pages will keep working.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path

import pandas as pd

import settings
from data import mock_data

# The pilot store (real data): the test company of database/main_agent/init.sql + the team's Instagram posts file.
PILOT = {"id": "lemon-furniture", "name": "LeMoN Furniture", "business_type": "Furniture store", "city": "Amman",
         "company_id": "00000000-0000-4000-8000-000000000001"}

DATA_DIR = Path(__file__).parent
PROJECTS_DIR = DATA_DIR / ("test_projects" if settings.test_mode() else "projects")  # the usability test uses a copy
TEAM_DIR = DATA_DIR / "team"
SETTINGS_FILE = PROJECTS_DIR / "_settings.json"

ITEM_COLUMNS = ["id", "name", "category", "price", "attribute", "availability"]
PERFORMANCE_COLUMNS = [
    "date", "channel", "views", "interactions", "reels_views", "posts_views",
    "stories_views", "followers_gained", "followers_lost", "total_followers",
]

# Other column names a teammate's file might use -> our names
COLUMN_ALIASES = {
    "product": "name", "product_name": "name", "item": "name", "title": "name",
    "type": "category", "price_jod": "price", "cost": "price",
    "material": "attribute", "size": "attribute", "details": "attribute",
    "stock": "availability", "status": "availability",
    "day": "date", "platform": "channel",
    "impressions": "views", "engagement": "interactions", "engagements": "interactions",
    "reels": "reels_views", "posts": "posts_views", "stories": "stories_views",
    "new_followers": "followers_gained", "unfollows": "followers_lost", "followers": "total_followers",
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # each write gets its own temp file, so two browser tabs saving at the same moment never clash
    tmp = path.with_name(f"{path.stem}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    for attempt in range(5):
        try:
            tmp.replace(path)  # replace in one step so a crash never leaves half a file
            return
        except PermissionError:  # Windows: the file is open for a moment in another tab / program
            if attempt == 4:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.1 * (attempt + 1))


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "project"


def next_id(rows: list[dict]) -> int:
    return max((int(r.get("id") or 0) for r in rows), default=0) + 1


def _project_path(project_id: str) -> Path:
    return PROJECTS_DIR / f"{project_id}.json"


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------
def seed_pilot_project() -> str:
    """Create the LeMoN Furniture pilot project if it is not there yet (no invented numbers: its performance comes
    from the team's posts file and its agents / owner inbox from the database, through agents_bridge.sync_project)."""
    for f in PROJECTS_DIR.glob("*.json"):
        if (_read_json(f, {}) or {}).get("profile", {}).get("company_id") == PILOT["company_id"]:
            return f.stem
    project = mock_data.build_empty_project(PILOT["id"], PILOT["name"], PILOT["business_type"], PILOT["city"])
    project["profile"].update(company_id=PILOT["company_id"],
                              channels=[{"channel": "Instagram", "handle": "", "primary": True}])
    project["meta"]["source"] = "pilot"
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    _write_json(_project_path(PILOT["id"]), project)
    if not get_active_project_id():
        set_active_project_id(PILOT["id"])
    return PILOT["id"]


def list_projects() -> list[dict]:
    """Short info about every saved project (newest first)."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    files = [f for f in PROJECTS_DIR.glob("*.json") if not f.name.startswith("_")]
    seed_pilot_project()  # the real pilot store is always available (it is only created once)
    if created := create_projects_from_database():
        set_active_project_id(created[0])
    files = [f for f in PROJECTS_DIR.glob("*.json") if not f.name.startswith("_")]
    result = []
    for f in files:
        data = _read_json(f, {}) or {}
        profile = data.get("profile", {})
        result.append({
            "id": f.stem,
            "name": profile.get("name", f.stem),
            "business_type": profile.get("business_type", ""),
            "city": profile.get("city", ""),
            "marketing_goal": profile.get("marketing_goal", ""),
            "paid_ads": bool(profile.get("paid_ads")),
            "ads_budget": profile.get("ads_budget"),
            "currency": profile.get("currency", ""),
            "source": data.get("meta", {}).get("source", ""),
            "updated_at": data.get("meta", {}).get("updated_at", ""),
        })
    return sorted(result, key=lambda p: p["updated_at"], reverse=True)


def ensure_schema(project: dict) -> dict:
    """Fill any missing keys with defaults, so older or hand-made files still work."""
    profile = project.get("profile", {})
    base = mock_data.build_empty_project(
        project.get("id", "project"), profile.get("name", "Untitled"),
        profile.get("business_type", mock_data.DEFAULT_BUSINESS_TYPE),
    )
    for key, value in base.items():
        project.setdefault(key, value)
    for key, value in base["profile"].items():
        project["profile"].setdefault(key, value)
    for key, value in base["meta"].items():
        project["meta"].setdefault(key, value)
    for section in ("items", "notes", "content"):
        for row in project[section]:
            if not row.get("id"):
                row["id"] = next_id(project[section])
    return project


def drop_unused_channels(project: dict) -> bool:
    """Remove Facebook / TikTok (not used by the team) from a project: its channel list, numbers and content cards.
    Returns True if something was removed."""
    unused = {c.lower() for c in mock_data.UNUSED_CHANNELS}
    keep = lambda row: str(row.get("channel", "")).lower() not in unused  # noqa: E731
    before = (len(project["profile"].get("channels", [])), len(project["performance"]), len(project["content"]))
    project["profile"]["channels"] = [c for c in project["profile"].get("channels", []) if keep(c)]
    project["performance"] = [r for r in project["performance"] if keep(r)]
    project["content"] = [c for c in project["content"] if keep(c)]
    # follower totals are kept per channel, so the remaining channels' numbers stay exactly as they were
    return before != (len(project["profile"]["channels"]), len(project["performance"]), len(project["content"]))


def load_project(project_id: str) -> dict:
    project = _read_json(_project_path(project_id))
    if project is None:
        raise FileNotFoundError(f"Project '{project_id}' not found")
    project["id"] = project_id
    project = ensure_schema(project)
    changed = sync_team_files(project)
    changed += _agents_bridge().sync_project(project)  # database via agents_bridge.py, by company_id
    if drop_unused_channels(project):
        changed = list(changed) + ["unused channels removed"]
    if changed:
        save_project(project)
    return project


def _agents_bridge():
    import agents_bridge  # lives next to app.py; imported here to avoid a circular import
    return agents_bridge


def create_projects_from_database() -> list[str]:
    """Make one dashboard project per company in the database's business_profile table (if not there yet).
    Does nothing while the database is not connected."""
    bridge = _agents_bridge()
    companies = bridge.list_companies()  # [] while the database is not connected
    if not companies:
        return []
    have = {(_read_json(f, {}) or {}).get("profile", {}).get("company_id") for f in PROJECTS_DIR.glob("*.json")}
    created = []
    for company in companies:
        if company["company_id"] in have:
            continue
        fields = bridge.project_from_company(company)
        pid, n = slugify(fields["name"]), 2  # (not create_project(): it calls list_projects() -> loop)
        while _project_path(pid).exists():
            pid, n = f"{slugify(fields['name'])}-{n}", n + 1
        project = mock_data.build_empty_project(pid, fields["name"], fields["business_type"], fields["city"], fields["country"])
        project["profile"].update(fields)
        project["meta"]["source"] = "database"
        _write_json(_project_path(pid), project)
        created.append(pid)
    return created


def save_project(project: dict) -> None:
    project["meta"]["updated_at"] = mock_data.now_iso()
    try:  # linked projects: the profile also goes to the database's business_profile (Role 5 table)
        _agents_bridge().push_profile(project)
    except Exception:  # noqa: BLE001 — the local save must always work
        pass
    _write_json(_project_path(project["id"]), project)


def create_project(name: str, business_type: str, city: str = "", country: str = "Jordan",
                   profile_extra: dict | None = None) -> str:
    """Make a new project file. `profile_extra` adds profile fields, e.g. the marketing goal and paid-ads choice."""
    existing = {p["id"] for p in list_projects()}
    pid, n = slugify(name), 2
    while pid in existing or _project_path(pid).exists():
        pid, n = f"{slugify(name)}-{n}", n + 1
    project = mock_data.build_empty_project(pid, name, business_type, city, country)
    project["profile"].update(profile_extra or {})
    _write_json(_project_path(pid), project)
    return pid


def delete_project(project_id: str) -> None:
    _project_path(project_id).unlink(missing_ok=True)


def import_project(raw: bytes) -> str:
    """Import a project JSON file (e.g. exported from another computer)."""
    project = json.loads(raw.decode("utf-8"))
    if "profile" not in project:
        raise ValueError("This JSON file has no 'profile' section — is it a MarketPilot project?")
    name = project["profile"].get("name", "Imported project")
    pid = project.get("id") or slugify(name)
    if _project_path(pid).exists():
        pid = f"{pid}-imported"
    project["id"] = pid
    project.setdefault("meta", {})["source"] = "import"
    _write_json(_project_path(pid), ensure_schema(project))
    return pid


def export_project(project: dict) -> bytes:
    return json.dumps(project, ensure_ascii=False, indent=2, default=str).encode("utf-8")


def get_setting(key: str, default=None):
    """App-wide settings saved in data/projects/_settings.json (active project, language...)."""
    return (_read_json(SETTINGS_FILE, {}) or {}).get(key, default)


def set_setting(key: str, value) -> None:
    settings = _read_json(SETTINGS_FILE, {}) or {}
    settings[key] = value
    _write_json(SETTINGS_FILE, settings)


def get_active_project_id() -> str | None:
    return get_setting("active_project")


def set_active_project_id(project_id: str) -> None:
    set_setting("active_project", project_id)


# ---------------------------------------------------------------------------
# Tables (CSV import) — tolerant of different column names
# ---------------------------------------------------------------------------
def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [re.sub(r"\s+", "_", str(c).strip().lower()) for c in df.columns]
    return df.rename(columns={c: COLUMN_ALIASES[c] for c in df.columns if c in COLUMN_ALIASES and COLUMN_ALIASES[c] not in df.columns})


def normalize_items(df: pd.DataFrame) -> list[dict]:
    df = _normalize_columns(df)
    if "name" not in df.columns:
        raise ValueError("The file needs a 'name' (or 'product') column.")
    for col in ITEM_COLUMNS:
        if col not in df.columns:
            df[col] = None
    df["price"] = pd.to_numeric(df["price"], errors="coerce").fillna(0)
    df["id"] = range(1, len(df) + 1)
    df = df[ITEM_COLUMNS].dropna(subset=["name"])
    return df.astype(object).where(df.notna(), None).to_dict("records")


def normalize_performance(df: pd.DataFrame, default_channel: str = "Instagram") -> list[dict]:
    df = _normalize_columns(df)
    if "date" not in df.columns:
        raise ValueError("The file needs a 'date' column.")
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.date.astype(str)
    if "channel" not in df.columns:
        df["channel"] = default_channel
    for col in PERFORMANCE_COLUMNS[2:]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int) if col in df.columns else 0
    if (df["views"] == 0).all():
        df["views"] = df["reels_views"] + df["posts_views"] + df["stories_views"]
    rows = df[PERFORMANCE_COLUMNS].to_dict("records")
    if (df["total_followers"] == 0).all():
        recompute_followers(rows)
    return rows


def recompute_followers(rows: list[dict]) -> None:
    """Re-calculate running follower totals per channel (in date order)."""
    rows.sort(key=lambda r: (r["channel"], r["date"]))
    last: dict[str, int] = {}
    for r in rows:
        if r["channel"] in last:
            r["total_followers"] = last[r["channel"]] + int(r["followers_gained"]) - int(r["followers_lost"])
        last[r["channel"]] = int(r["total_followers"])
    rows.sort(key=lambda r: (r["date"], r["channel"]))


# ---------------------------------------------------------------------------
# Team drop-folder
# ---------------------------------------------------------------------------
def team_folder(project_id: str) -> Path:
    return TEAM_DIR / project_id


def sync_team_files(project: dict, force: bool = False) -> list[str]:
    """Pull in teammates' files from data/team/<project-id>/ if they are new.

    Returns a list of what was updated (empty list = nothing changed).
    Content suggestions are MERGED by id, so your approvals are kept.
    """
    folder = team_folder(project["id"])
    if not folder.exists():
        return []
    synced = project["meta"].setdefault("team_synced", {})
    changes = []

    def is_new(path: Path) -> bool:
        return path.exists() and (force or path.stat().st_mtime > synced.get(path.name, 0))

    path = folder / "agents_status.json"
    if is_new(path):
        project["agents"] = _read_json(path, project["agents"])
        changes.append("agents")
    path = folder / "content_suggestions.json"
    if is_new(path):
        known = {c["id"] for c in project["content"]}
        for item in _read_json(path, []):
            item.setdefault("status", "Pending")
            item.setdefault("created_at", mock_data.now_iso())
            if item.get("id") not in known:
                item["id"] = item.get("id") or next_id(project["content"])
                project["content"].append(item)
        changes.append("content")
    path = folder / "items.csv"
    if is_new(path):
        project["items"] = normalize_items(pd.read_csv(path))
        changes.append("items")
    path = folder / "performance.csv"
    if is_new(path):
        project["performance"] = normalize_performance(pd.read_csv(path))
        changes.append("performance")

    for name in ("agents_status.json", "content_suggestions.json", "items.csv", "performance.csv"):
        if (folder / name).exists():
            synced[name] = (folder / name).stat().st_mtime
    if changes:
        project["meta"]["source"] = "team"
    return changes
