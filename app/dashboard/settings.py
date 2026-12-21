"""
Settings for the dashboard (API addresses, database login). Never hard-coded, never committed.

Where a value is looked up, first match wins:
  1. the computer's environment variables
  2. <repo>/.env                (the team's shared settings file, from .env.example)
  3. <repo>/n8n/main_agent/.env (Mays's Main Agent stack: POSTGRES_* and the n8n settings)
  4. <repo>/Leen_Marketing_SEO/.env (the Marketing & SEO package: ANTHROPIC_API_KEY, ANTHROPIC_MODEL)

These .env files are in .gitignore. Values are only read here; they are never shown in the app.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path


def repo_root() -> Path | None:
    here = Path(__file__).resolve().parent
    return next((p for p in (here, *here.parents) if (p / ".git").exists() or (p / ".env.example").exists()), None)


def _env_files() -> list[Path]:
    root = repo_root()
    return [root / ".env", root / "n8n" / "main_agent" / ".env", root / "Leen_Marketing_SEO" / ".env"] if root else []


@lru_cache(maxsize=8)
def _parse(path: str, mtime: float) -> dict[str, str]:  # mtime in the key: edits to the file are picked up
    values = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if sep:
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def env(name: str, default: str = "") -> str:
    if os.environ.get(name):
        return os.environ[name]
    for f in _env_files():
        if f.exists():
            value = _parse(str(f), f.stat().st_mtime).get(name)
            if value:
                return value
    return default


def test_mode() -> bool:
    """MARKETPILOT_TEST=1: the usability test (utils/usability.py). Works on a copy and never writes to the database."""
    return os.environ.get("MARKETPILOT_TEST") == "1"
