"""Competitor comparison. Names come from a directory search and the owner has not confirmed them,
so every field that nobody collected yet stays None and the agent asks a human instead of guessing."""
import json, os
from numbers import Integral, Real

from marketpilot.tools.arabic import normalize
from marketpilot.tools.presence import KNOWN_FACTS

REQUIRED_FIELDS = ["instagram", "has_website", "google_rating", "google_reviews"]
LEMON = {
    "name": "LeMoN",
    "has_website": KNOWN_FACTS["has_website"]["value"],
    "has_google_business_profile": None,
    "google_business_profile_verified": KNOWN_FACTS["google_business_profile"]["verified"],
    "google_business_profile_source": KNOWN_FACTS["google_business_profile"]["source"],
}


def validate_competitors(competitors):
    """Validate supplied/default records without filling unknown fields."""
    if not isinstance(competitors, list) or not competitors:
        raise ValueError("competitors must be a non-empty list")
    seen = set()
    string_fields = ("area", "segment", "instagram", "directory_source", "selected_by", "source")
    for index, c in enumerate(competitors):
        label = f"competitors[{index}]"
        if not isinstance(c, dict):
            raise ValueError(f"{label} must be an object")
        name = c.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{label}.name must be a non-empty string")
        key = normalize(name.strip())
        if key in seen:
            raise ValueError(f"duplicate competitor name: {name.strip()}")
        seen.add(key)
        for field in string_fields:
            value = c.get(field)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{label}.{field} must be a string or None")
        for field in ("has_website", "confirmed_by_owner"):
            value = c.get(field)
            if value is not None and not isinstance(value, bool):
                raise ValueError(f"{label}.{field} must be a boolean or None")
        for field in ("directory_reviews", "google_reviews"):
            value = c.get(field)
            if value is not None and (isinstance(value, bool) or not isinstance(value, Integral) or value < 0):
                raise ValueError(f"{label}.{field} must be a non-negative integer or None")
        rating = c.get("google_rating")
        if rating is not None and (isinstance(rating, bool) or not isinstance(rating, Real)
                                   or not 0 <= rating <= 5):
            raise ValueError(f"{label}.google_rating must be between 0 and 5 or None")
        field_sources = c.get("field_sources")
        if field_sources is not None and (not isinstance(field_sources, dict)
                or not all(isinstance(k, str) and isinstance(v, str) for k, v in field_sources.items())):
            raise ValueError(f"{label}.field_sources must map strings to strings")
    return competitors


def load_default_competitors():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "competitors.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def compare_competitors(competitors):
    validate_competitors(competitors)
    rows, missing, gaps = [], [], []
    for c in competitors:
        gone = [f for f in REQUIRED_FIELDS if c.get(f) is None]
        if gone:
            missing.append({"name": c["name"], "missing_fields": gone})
        verification = c.get("confirmed_by_owner")
        row = {k: c.get(k) for k in ["name", "area", "segment", "directory_reviews", "instagram", "has_website",
                                      "google_rating", "google_reviews", "confirmed_by_owner", "directory_source",
                                      "selected_by", "source", "field_sources"]}
        row["selection_rationale"] = c.get("selected_by")
        row["verification_status"] = ("owner_confirmed" if verification is True else
                                       "not_owner_confirmed" if verification is False else "unknown")
        rows.append(row)
        if c.get("has_website") is True:
            gaps.append(f"{c['name']} has a website; LeMoN has none")
        if isinstance(c.get("google_reviews"), (int, float)) and c["google_reviews"] > 0:
            if LEMON["google_business_profile_verified"] and LEMON["has_google_business_profile"] is False:
                gaps.append(f"{c['name']} has {int(c['google_reviews'])} Google reviews; LeMoN has no Google profile")
            else:
                gaps.append(f"{c['name']} has {int(c['google_reviews'])} Google reviews; verify LeMoN's profile before comparing")
    return {"lemon": LEMON, "competitors": rows, "missing": missing, "gaps": gaps,
            "how_to_collect": ["Open each competitor's Instagram and write the follower count and posting rhythm",
                               "Search the name on Google Maps and write the rating and review count",
                               "Check whether a website exists and note its main pages",
                               "Ask the owner to confirm these are her real competitors"]}
