"""Competitor comparison. Names come from a directory search and the owner has not confirmed them,
so every field that nobody collected yet stays None and the agent asks a human instead of guessing."""
import json, os
from numbers import Integral, Real
from datetime import date

from marketpilot.tools.arabic import normalize
from marketpilot.profiles import load_profile, resolve_data_path

REQUIRED_FIELDS = ["instagram", "has_website", "has_google_business_profile", "google_rating", "google_reviews"]
COMPARED_FIELDS = ("area", "segment", *REQUIRED_FIELDS)
PROVENANCE_FIELDS = (*COMPARED_FIELDS, "directory_reviews")
EVIDENCE_TYPES = {"official_website", "official_social_profile", "google_business_profile",
                  "government_registry", "reliable_directory", "owner_confirmation", "other"}
FIELD_EVIDENCE_TYPES = {
    "area": {"reliable_directory", "owner_confirmation"},
    "segment": {"reliable_directory", "owner_confirmation"},
    "instagram": {"official_social_profile", "owner_confirmation"},
    "has_website": {"official_website", "owner_confirmation"},
    "google_rating": {"google_business_profile", "owner_confirmation"},
    "google_reviews": {"google_business_profile", "owner_confirmation"},
    "has_google_business_profile": {"google_business_profile", "owner_confirmation"},
    "directory_reviews": {"reliable_directory", "owner_confirmation"},
}
def validate_competitors(competitors):
    """Validate supplied/default records without filling unknown fields."""
    if not isinstance(competitors, list) or not competitors:
        raise ValueError("competitors must be a non-empty list")
    seen = set()
    string_fields = ("area", "segment", "instagram", "directory_source", "selected_by", "source", "source_checked_at")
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
        checked_record_date = c.get("source_checked_at")
        if checked_record_date is not None:
            try:
                if date.fromisoformat(checked_record_date).isoformat() != checked_record_date:
                    raise ValueError
            except ValueError as exc:
                raise ValueError(f"{label}.source_checked_at must be YYYY-MM-DD") from exc
        for field in ("has_website", "has_google_business_profile", "confirmed_by_owner"):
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
        field_verified_at = c.get("field_verified_at")
        if field_verified_at is not None:
            if not isinstance(field_verified_at, dict):
                raise ValueError(f"{label}.field_verified_at must map fields to ISO dates")
            for field, checked_at in field_verified_at.items():
                if not isinstance(field, str) or not isinstance(checked_at, str):
                    raise ValueError(f"{label}.field_verified_at values must be ISO date strings")
                try:
                    if date.fromisoformat(checked_at).isoformat() != checked_at:
                        raise ValueError
                except ValueError as exc:
                    raise ValueError(f"{label}.field_verified_at[{field!r}] must be YYYY-MM-DD") from exc
        evidence = c.get("field_evidence")
        if evidence is not None:
            if not isinstance(evidence, dict):
                raise ValueError(f"{label}.field_evidence must be an object keyed by field")
            for field, item in evidence.items():
                if field not in PROVENANCE_FIELDS or not isinstance(item, dict):
                    raise ValueError(f"{label}.field_evidence entries must use supported fields and object values")
                if not isinstance(item.get("source"), str) or not item["source"].strip():
                    raise ValueError(f"{label}.field_evidence[{field!r}].source must be a non-empty string")
                if item.get("source_type") not in EVIDENCE_TYPES:
                    raise ValueError(f"{label}.field_evidence[{field!r}].source_type is not supported")
                if item["source_type"] != "owner_confirmation" and not item["source"].strip().startswith("https://"):
                    raise ValueError(f"{label}.field_evidence[{field!r}].source must be an https URL unless owner-confirmed")
                if item.get("verified") is True and item["source_type"] not in FIELD_EVIDENCE_TYPES[field]:
                    raise ValueError(f"{label}.field_evidence[{field!r}] source_type cannot verify this field")
                checked_at = item.get("checked_at")
                if not isinstance(checked_at, str):
                    raise ValueError(f"{label}.field_evidence[{field!r}].checked_at must be an ISO date")
                try:
                    if date.fromisoformat(checked_at).isoformat() != checked_at:
                        raise ValueError
                except ValueError as exc:
                    raise ValueError(f"{label}.field_evidence[{field!r}].checked_at must be YYYY-MM-DD") from exc
                if not isinstance(item.get("verified"), bool):
                    raise ValueError(f"{label}.field_evidence[{field!r}].verified must be a boolean")
    return competitors


def load_default_competitors(profile=None):
    profile = load_profile() if profile is None else profile
    source_name = profile.competitors.value["data_source"]
    path = resolve_data_path(profile, source_name)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _segment_relevance(segment, profile=None):
    profile = load_profile() if profile is None else profile
    if not isinstance(segment, str) or not segment.strip():
        return {"status": "unknown", "matched_confirmed_categories": []}
    tokens = set(normalize(segment).replace("_", " ").split())
    matches = sorted(tokens & {normalize(term) for term in profile.seo["competitor_relevance_terms"]})
    terms_status = profile.seo["competitor_relevance_terms_evidence"]["status"]
    matched_status = ("matches_confirmed_product_category" if terms_status == "verified"
                      else "matches_unverified_profile_category_terms")
    no_match_status = ("no_confirmed_category_match" if terms_status == "verified"
                       else "no_match_in_unverified_profile_category_terms")
    return {"status": matched_status if matches else no_match_status,
            "matched_confirmed_categories": matches}


def _company_comparison_facts(profile):
    def item(key):
        return profile.facts.get(key)

    website = item("has_website")
    gpb = item("google_business_profile")
    instagram = profile.instagram_account
    rating, reviews = item("google_rating"), item("google_reviews")
    return {
        "name": profile.business_name.value,
        "has_website": website.value if website else None,
        "has_website_verified": bool(website and website.status == "verified"),
        "has_website_status": website.status if website else "not_provided",
        "has_website_source": website.source if website else None,
        "has_website_verified_at": website.verified_at if website else None,
        "has_google_business_profile": gpb.value if gpb and gpb.status == "verified" else None,
        "google_business_profile_verified": bool(gpb and gpb.status == "verified"),
        "google_business_profile_status": gpb.status if gpb else "not_provided",
        "google_business_profile_source": gpb.source if gpb else None,
        "google_business_profile_verified_at": gpb.verified_at if gpb else None,
        "instagram": instagram.value,
        "instagram_status": instagram.status,
        "instagram_source": instagram.source,
        "instagram_verified_at": instagram.verified_at,
        "google_rating": rating.value if rating else None,
        "google_rating_verified": bool(rating and rating.status == "verified"),
        "google_rating_status": rating.status if rating else "not_provided",
        "google_rating_verified_at": rating.verified_at if rating else None,
        "google_reviews": reviews.value if reviews else None,
        "google_reviews_verified": bool(reviews and reviews.status == "verified"),
        "google_reviews_status": reviews.status if reviews else "not_provided",
        "google_reviews_verified_at": reviews.verified_at if reviews else None,
    }


def compare_competitors(competitors, profile=None):
    profile = load_profile() if profile is None else profile
    validate_competitors(competitors)
    company = _company_comparison_facts(profile)
    market_confirmed = profile.target_market.status == "verified" and bool(profile.target_market.value)
    rows, missing, gaps = [], [], []
    for c in competitors:
        gone = [f for f in REQUIRED_FIELDS if c.get(f) is None]
        if gone:
            missing.append({"name": c["name"], "missing_fields": gone})
        verification = c.get("confirmed_by_owner")
        evidence = c.get("field_evidence", {})
        legacy_sources = c.get("field_sources", {})
        legacy_dates = c.get("field_verified_at", {})
        provenance = {}
        for field in PROVENANCE_FIELDS:
            record = evidence.get(field, {})
            source = record.get("source") or legacy_sources.get(field)
            if field == "directory_reviews" and not source:
                source = c.get("directory_source")
            checked_at = record.get("checked_at") or legacy_dates.get(field)
            source_type = record.get("source_type")
            verified = record.get("verified") is True
            provenance[field] = {"source": source, "checked_at": checked_at,
                                 "source_type": source_type,
                                 "status": "verified" if verified and source and checked_at else
                                           "source_and_date_recorded_unverified" if source and checked_at else
                                           "unverified_or_missing_source_date"}
        unverified_fields = [field for field in COMPARED_FIELDS if provenance[field]["status"] != "verified"]
        if verification is True and not gone and not unverified_fields:
            selection_status = "eligible_for_comparison" if _segment_relevance(c.get("segment"), profile)["status"] == "matches_confirmed_product_category" and market_confirmed else "pending_market_relevance_confirmation"
        elif verification is not True:
            selection_status = "pending_owner_confirmation"
        else:
            selection_status = "pending_verified_data"
        row = {k: c.get(k) for k in ["name", "area", "segment", "directory_reviews", "instagram", "has_website",
                                      "has_google_business_profile", "google_rating", "google_reviews", "confirmed_by_owner", "directory_source",
                                      "selected_by", "source", "field_sources"]}
        row["selection_rationale"] = "Candidate supplied from a source record; no competitor strength ranking was inferred."
        row["historical_selection_rationale"] = c.get("selected_by")
        row["verification_status"] = ("owner_confirmed" if verification is True else
                                       "not_owner_confirmed" if verification is False else "unknown")
        row["field_provenance"] = provenance
        row["unverified_required_fields"] = unverified_fields
        row["selection_status"] = selection_status
        company_dimensions = {
            "instagram": {"value": company["instagram"] if company["instagram_status"] == "verified" else None,
                          "status": company["instagram_status"], "source": company["instagram_source"],
                          "checked_at": company["instagram_verified_at"]},
            "has_website": {"value": company["has_website"] if company["has_website_verified"] else None,
                            "status": company["has_website_status"],
                            "source": company["has_website_source"], "checked_at": company["has_website_verified_at"]},
            "has_google_business_profile": {"value": company["has_google_business_profile"],
                                             "status": company["google_business_profile_status"],
                                             "source": company["google_business_profile_source"],
                                             "checked_at": company["google_business_profile_verified_at"]},
            "google_rating": {"value": company["google_rating"] if company["google_rating_verified"] else None,
                              "status": company["google_rating_status"],
                              "source": profile.facts["google_rating"].source if "google_rating" in profile.facts else None,
                              "checked_at": company["google_rating_verified_at"]},
            "google_reviews": {"value": company["google_reviews"] if company["google_reviews_verified"] else None,
                               "status": company["google_reviews_status"],
                               "source": profile.facts["google_reviews"].source if "google_reviews" in profile.facts else None,
                               "checked_at": company["google_reviews_verified_at"]},
        }
        row["channel_comparisons"] = {}
        for field in ("instagram", "has_website", "has_google_business_profile", "google_rating", "google_reviews"):
            company_value = company_dimensions[field]
            candidate_provenance = provenance[field]
            row["channel_comparisons"][field] = {
                "candidate": {"value": c.get(field), **candidate_provenance},
                "company": dict(company_value),
                "comparable": candidate_provenance["status"] == "verified" and company_value["status"] == "verified",
                "comparison_status": "comparable" if candidate_provenance["status"] == "verified" and company_value["status"] == "verified" else "needs_verified_data",
            }
            legacy_alias = profile.compatibility["legacy_competitor_output_alias"]
            if legacy_alias:
                row["channel_comparisons"][field][legacy_alias] = dict(company_value)
        row["relevance_assessment"] = {
            "supplied_segment": c.get("segment"),
            "supplied_area": c.get("area"),
            "product_segment": _segment_relevance(c.get("segment"), profile),
            "local_market": "verified" if market_confirmed else "unknown_until_company_market_is_owner_confirmed",
        }
        if profile.compatibility["legacy_local_market_label"]:
            row["relevance_assessment"]["local_market"] = profile.compatibility["legacy_local_market_label"]
        rows.append(row)
        if selection_status == "eligible_for_comparison" and c.get("has_website") is True and provenance["has_website"]["status"] == "verified":
            if company["has_website_verified"] and company["has_website"] is False:
                gaps.append(f"{c['name']} has a website; {company['name']} was verified not to have one")
            elif not company["has_website_verified"]:
                gaps.append(f"{c['name']} has a website; verify {company['name']}'s website status before comparing")
        if selection_status == "eligible_for_comparison" and isinstance(c.get("google_reviews"), (int, float)) and c["google_reviews"] > 0 and provenance["google_reviews"]["status"] == "verified":
            if company["google_business_profile_verified"] and company["has_google_business_profile"] is False:
                gaps.append(f"{c['name']} has {int(c['google_reviews'])} Google reviews; {company['name']} has no Google profile")
            else:
                gaps.append(f"{c['name']} has {int(c['google_reviews'])} Google reviews; verify {company['name']}'s profile before comparing")
    incomplete_comparison = any(
        row["selection_status"] != "eligible_for_comparison"
        or any(not item["comparable"] for item in row["channel_comparisons"].values())
        for row in rows
    )
    result = {"company": company, "competitors": rows, "missing": missing, "gaps": gaps,
            "selection_method": f"Require owner confirmation, a match to a {company['name']}-configured product or service category, a verified company target market, and verified date-stamped sources for competitor locality, Instagram, website, Google Business Profile presence, rating and review fields before comparison. Directory review counts are not used to select or rank competitors.",
            "comparison_status": "needs_human" if incomplete_comparison else "evidence_ready",
            "how_to_collect": ["Open each competitor's Instagram and write the follower count and posting rhythm",
                               "Search the name on Google Maps and write the rating and review count",
                               "Check whether a website exists and note its main pages",
                               "Record the source URL and verification date separately for every field",
                               f"Ask the owner to confirm these are {company['name']}'s real competitors"]}
    legacy_alias = profile.compatibility["legacy_competitor_output_alias"]
    if legacy_alias:
        result[legacy_alias] = company
    return result
