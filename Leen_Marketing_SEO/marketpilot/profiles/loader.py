"""Safe company-id resolution and loading for business profiles."""

import json
from pathlib import Path
import re

from marketpilot.profiles.schema import BusinessProfile, ProfileValidationError, validate_profile


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROFILES_DIR = PROJECT_ROOT / "marketpilot" / "data" / "businesses"
DEFAULT_COMPANY_ID = "lemon"
_COMPANY_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

# Preserve the pilot's existing locations while making every other profile use
# a company-owned ``businesses/<company_id>/`` directory.
_LEGACY_COMPANY_DATA_PATHS = {
    "lemon": {
        "posts_csv": "data/MarketPilot - LeMoN Data/05_Marketing/6a_posts_last_6_months.csv",
        "faq_topic_counts": "marketpilot/data/top_questions_real.json",
        "competitors_json": "marketpilot/data/competitors.json",
    }
}


class ProfileNotFoundError(LookupError):
    """The requested, valid company identifier has no profile file."""


class ProfileDataNotFoundError(FileNotFoundError):
    """A profile references a local data source that is not present."""


def resolve_company_id(company_id=None):
    """Resolve an omitted company ID to LeMoN and reject unsafe identifiers."""
    if company_id is None:
        return DEFAULT_COMPANY_ID
    if not isinstance(company_id, str):
        raise ProfileValidationError("company_id must be a string")
    candidate = company_id.strip()
    if not _COMPANY_ID_RE.fullmatch(candidate):
        raise ProfileValidationError("company_id must contain lowercase letters, numbers, hyphens, or underscores")
    return candidate


def load_profile(company_id=None) -> BusinessProfile:
    """Load and validate a company profile by ID; omitted IDs resolve to LeMoN."""
    resolved = resolve_company_id(company_id)
    path = PROFILES_DIR / f"{resolved}.json"
    if path.is_symlink() or not path.resolve().is_relative_to(PROFILES_DIR.resolve()):
        raise ProfileValidationError("business profile path must stay within the configured profile directory")
    if not path.is_file():
        raise ProfileNotFoundError(f"No business profile is configured for company_id '{resolved}'.")
    try:
        with path.open(encoding="utf-8") as source:
            raw = json.load(source)
    except (OSError, json.JSONDecodeError) as exc:
        raise ProfileValidationError(f"Business profile '{resolved}' could not be read as valid JSON.") from exc
    profile = validate_profile(raw)
    if profile.company_id != resolved:
        raise ProfileValidationError("profile company_id does not match its file name")
    # Validate every configured source at profile load time, not only the one
    # a particular SEO task happens to consume.
    for source_name in profile.data_sources:
        resolve_data_path(profile, source_name, must_exist=False)
    return profile


def resolve_data_path(profile: BusinessProfile, source_name: str, must_exist=True) -> Path:
    """Resolve a profile data reference inside this project without path traversal."""
    if source_name not in profile.data_sources:
        raise ProfileValidationError(f"unknown data source '{source_name}' for company_id '{profile.company_id}'")
    relative = Path(profile.data_sources[source_name]["path"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ProfileValidationError(f"data source '{source_name}' must stay within the project")
    path_text = relative.as_posix()
    legacy_path = _LEGACY_COMPANY_DATA_PATHS.get(profile.company_id, {}).get(source_name)
    company_scoped = any(
        relative.parts[index] == "businesses" and relative.parts[index + 1] == profile.company_id
        for index in range(len(relative.parts) - 1)
    )
    if path_text != legacy_path and not company_scoped:
        raise ProfileValidationError(
            f"data source '{source_name}' must be stored under a businesses/{profile.company_id}/ directory"
        )

    candidate = PROJECT_ROOT / relative
    # Reject symlinks in any path component so an apparently company-owned
    # location cannot redirect to another company's data.
    cursor = PROJECT_ROOT
    for part in relative.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ProfileValidationError(f"data source '{source_name}' must not use symlinks")
    resolved = candidate.resolve()
    if not resolved.is_relative_to(PROJECT_ROOT.resolve()):
        raise ProfileValidationError(f"data source '{source_name}' resolves outside the project")
    if must_exist and not resolved.is_file():
        raise ProfileDataNotFoundError(f"Configured data source '{source_name}' for '{profile.company_id}' is missing.")
    return resolved
