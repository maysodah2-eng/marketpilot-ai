"""Validated, evidence-aware schema for company configuration."""

from dataclasses import dataclass
from datetime import date
import re
from typing import Any, Mapping, Optional
from urllib.parse import urlparse


PROFILE_SCHEMA_VERSION = 1
EVIDENCE_STATUSES = {"verified", "observed", "estimated", "unverified", "ai_suggestion"}
_COMPANY_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_PROFILE_FIELDS = (
    "business_name", "industry", "business_description", "products_services",
    "country", "target_market", "language", "instagram_account", "website_url",
    "competitors",
)
_EVIDENCE_KEYS = {"value", "status", "source", "verified_at", "note"}


class ProfileValidationError(ValueError):
    """Raised when a business profile does not match the supported schema."""


@dataclass(frozen=True)
class EvidenceValue:
    """A value together with its provenance and verification state."""

    value: Any
    status: str
    source: Optional[str] = None
    verified_at: Optional[str] = None
    note: Optional[str] = None


@dataclass(frozen=True)
class BusinessProfile:
    schema_version: int
    company_id: str
    business_name: EvidenceValue
    industry: EvidenceValue
    business_description: EvidenceValue
    products_services: EvidenceValue
    country: EvidenceValue
    target_market: EvidenceValue
    language: EvidenceValue
    instagram_account: EvidenceValue
    website_url: EvidenceValue
    competitors: EvidenceValue
    facts: Mapping[str, EvidenceValue]
    data_sources: Mapping[str, Mapping[str, Any]]
    seo: Mapping[str, Any]
    presence_audit: Mapping[str, Any]
    compatibility: Mapping[str, Any]
    search_console: Mapping[str, Any]


def _evidence(value: Any, field: str) -> EvidenceValue:
    if not isinstance(value, dict):
        raise ProfileValidationError(f"{field} must be an evidence object")
    unknown = set(value) - _EVIDENCE_KEYS
    if unknown:
        raise ProfileValidationError(f"{field} contains unsupported evidence keys")
    status = value.get("status")
    if not isinstance(status, str) or status not in EVIDENCE_STATUSES:
        raise ProfileValidationError(f"{field}.status must be one of {sorted(EVIDENCE_STATUSES)}")
    source = value.get("source")
    if source is not None and (not isinstance(source, str) or not source.strip()):
        raise ProfileValidationError(f"{field}.source must be a non-empty string or None")
    if status in {"verified", "observed", "estimated", "ai_suggestion"} and source is None:
        raise ProfileValidationError(f"{field}.source is required for {status} values")
    verified_at = value.get("verified_at")
    if verified_at is not None:
        if not isinstance(verified_at, str):
            raise ProfileValidationError(f"{field}.verified_at must be an ISO date or None")
        try:
            if date.fromisoformat(verified_at).isoformat() != verified_at:
                raise ValueError
        except ValueError as exc:
            raise ProfileValidationError(f"{field}.verified_at must be YYYY-MM-DD") from exc
    note = value.get("note")
    if note is not None and (not isinstance(note, str) or not note.strip()):
        raise ProfileValidationError(f"{field}.note must be a non-empty string or None")
    return EvidenceValue(value.get("value"), status, source, verified_at, note)


def validate_profile(raw: Any) -> BusinessProfile:
    """Validate raw JSON-compatible profile data and return a typed profile."""
    if not isinstance(raw, dict):
        raise ProfileValidationError("profile must be an object")
    if isinstance(raw.get("schema_version"), bool) or raw.get("schema_version") != PROFILE_SCHEMA_VERSION:
        raise ProfileValidationError(f"schema_version must be {PROFILE_SCHEMA_VERSION}")
    company_id = raw.get("company_id")
    if not isinstance(company_id, str) or not _COMPANY_ID_RE.fullmatch(company_id):
        raise ProfileValidationError("company_id must contain lowercase letters, numbers, hyphens, or underscores")

    evidence = {}
    for field in _PROFILE_FIELDS:
        if field not in raw:
            raise ProfileValidationError(f"missing profile field: {field}")
        evidence[field] = _evidence(raw[field], field)
    if not isinstance(evidence["business_name"].value, str) or not evidence["business_name"].value.strip():
        raise ProfileValidationError("business_name.value must be a non-empty string")
    for field in ("industry", "business_description", "country", "target_market", "language", "instagram_account", "website_url"):
        field_value = evidence[field].value
        if field_value is not None and (not isinstance(field_value, str) or not field_value.strip()):
            raise ProfileValidationError(f"{field}.value must be a non-empty string or None")
    website_url = evidence["website_url"].value
    if website_url is not None:
        parsed = urlparse(website_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ProfileValidationError("website_url.value must be an http(s) URL or None")
    if evidence["products_services"].value is not None and not isinstance(evidence["products_services"].value, list):
        raise ProfileValidationError("products_services.value must be a list or None")
    if evidence["products_services"].value is not None:
        for index, item in enumerate(evidence["products_services"].value):
            if not isinstance(item, dict) or not any(
                isinstance(item.get(key), str) and item[key].strip() for key in ("category", "name")
            ):
                raise ProfileValidationError(f"products_services.value[{index}] must identify a product or service")
    competitors_value = evidence["competitors"].value
    if competitors_value is not None and not isinstance(competitors_value, (list, dict)):
        raise ProfileValidationError("competitors.value must be a list, object, or None")

    raw_facts = raw.get("facts", {})
    if not isinstance(raw_facts, dict) or not all(isinstance(k, str) and k.strip() for k in raw_facts):
        raise ProfileValidationError("facts must map non-empty names to evidence objects")
    facts = {key: _evidence(value, f"facts.{key}") for key, value in raw_facts.items()}

    raw_sources = raw.get("data_sources")
    if not isinstance(raw_sources, dict) or not raw_sources:
        raise ProfileValidationError("data_sources must be a non-empty object")
    data_sources = {}
    for name, entry in raw_sources.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(entry, dict):
            raise ProfileValidationError("each data_sources entry must have a name and object value")
        path = entry.get("path")
        if not isinstance(path, str) or not path.strip():
            raise ProfileValidationError(f"data_sources.{name}.path must be a non-empty relative path")
        if path.startswith(("/", "\\")) or ".." in path.replace("\\", "/").split("/"):
            raise ProfileValidationError(f"data_sources.{name}.path must stay within the project")
        if not isinstance(entry.get("status"), str) or entry["status"] not in EVIDENCE_STATUSES:
            raise ProfileValidationError(f"data_sources.{name}.status is not a supported evidence status")
        source = entry.get("source")
        if not isinstance(source, str) or not source.strip():
            raise ProfileValidationError(f"data_sources.{name}.source must be a non-empty string")
        data_sources[name] = dict(entry)

    if isinstance(competitors_value, dict):
        source_key = competitors_value.get("data_source")
        if source_key not in data_sources:
            raise ProfileValidationError("competitors.value.data_source must name a configured data source")

    seo = raw.get("seo")
    if not isinstance(seo, dict):
        raise ProfileValidationError("seo must be an object")
    keywords = seo.get("keywords")
    if not isinstance(keywords, list) or not keywords:
        raise ProfileValidationError("seo.keywords must be a non-empty list")
    seen_keywords = set()
    for index, item in enumerate(keywords):
        label = f"seo.keywords[{index}]"
        if not isinstance(item, dict):
            raise ProfileValidationError(f"{label} must be an object")
        phrase = item.get("keyword")
        if not isinstance(phrase, str) or not phrase.strip() or phrase in seen_keywords:
            raise ProfileValidationError(f"{label}.keyword must be a unique non-empty string")
        seen_keywords.add(phrase)
        for key in ("type", "intent", "source"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise ProfileValidationError(f"{label}.{key} must be a non-empty string")
        variants = item.get("variants")
        if not isinstance(variants, list) or not variants or not all(isinstance(v, str) and v.strip() for v in variants):
            raise ProfileValidationError(f"{label}.variants must be a non-empty list of strings")
        recommendation_status = item.get("recommendation_status")
        if not isinstance(recommendation_status, str) or recommendation_status not in {"approved", "needs_owner", "unverified"}:
            raise ProfileValidationError(f"{label}.recommendation_status is not supported")
        reason = item.get("recommendation_reason")
        if recommendation_status == "approved" and reason is not None:
            raise ProfileValidationError(f"{label}.approved recommendation must not have a hold reason")
        if recommendation_status != "approved" and (not isinstance(reason, str) or not reason.strip()):
            raise ProfileValidationError(f"{label}.recommendation_reason is required for held suggestions")
        faq_topics = item.get("faq_topics", [])
        if not isinstance(faq_topics, list) or not all(isinstance(topic, str) and topic.strip() for topic in faq_topics):
            raise ProfileValidationError(f"{label}.faq_topics must be a list of strings")
    for key in ("local_hashtags", "generic_hashtags", "long_tail_categories", "competitor_relevance_terms"):
        values = seo.get(key)
        if not isinstance(values, list) or not all(isinstance(item, str) and item.strip() for item in values):
            raise ProfileValidationError(f"seo.{key} must be a list of non-empty strings")
    relevance_evidence = seo.get("competitor_relevance_terms_evidence")
    if (not isinstance(relevance_evidence, dict)
            or not isinstance(relevance_evidence.get("status"), str)
            or relevance_evidence.get("status") not in EVIDENCE_STATUSES):
        raise ProfileValidationError("seo.competitor_relevance_terms_evidence must include an evidence status")
    if not isinstance(relevance_evidence.get("source"), str) or not relevance_evidence["source"].strip():
        raise ProfileValidationError("seo.competitor_relevance_terms_evidence.source is required")
    if relevance_evidence.get("verified_at") is not None:
        try:
            checked_at = relevance_evidence["verified_at"]
            if not isinstance(checked_at, str) or date.fromisoformat(checked_at).isoformat() != checked_at:
                raise ValueError
        except ValueError as exc:
            raise ProfileValidationError("seo.competitor_relevance_terms_evidence.verified_at must be YYYY-MM-DD") from exc
    templates = seo.get("long_tail_templates")
    if not isinstance(templates, list) or not templates:
        raise ProfileValidationError("seo.long_tail_templates must be a non-empty list")
    for index, item in enumerate(templates):
        if not isinstance(item, dict) or not isinstance(item.get("kind"), str) or not item["kind"].strip():
            raise ProfileValidationError(f"seo.long_tail_templates[{index}] must have a kind")
        if not isinstance(item.get("template"), str) or "{category}" not in item["template"]:
            raise ProfileValidationError(f"seo.long_tail_templates[{index}].template must include {{category}}")
        if item.get("hold_reason") is not None and not isinstance(item["hold_reason"], str):
            raise ProfileValidationError(f"seo.long_tail_templates[{index}].hold_reason must be a string or None")

    presence_audit = raw.get("presence_audit")
    if not isinstance(presence_audit, dict):
        raise ProfileValidationError("presence_audit must be an object")
    items = presence_audit.get("checklist")
    if not isinstance(items, list) or not items:
        raise ProfileValidationError("presence_audit.checklist must be a non-empty list")
    presence_ids = set()
    for index, item in enumerate(items):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
            raise ProfileValidationError(f"presence_audit.checklist[{index}] must have an id")
        if item["id"] in presence_ids:
            raise ProfileValidationError(f"presence_audit.checklist[{index}].id must be unique")
        presence_ids.add(item["id"])
        if not isinstance(item.get("priority"), int) or isinstance(item.get("priority"), bool) or item["priority"] < 1:
            raise ProfileValidationError(f"presence_audit.checklist[{index}].priority must be a positive integer")
        condition = item.get("condition", "static")
        if not isinstance(condition, str) or condition not in {"static", "boolean_presence", "verified_fact", "owner_confirmation"}:
            raise ProfileValidationError(f"presence_audit.checklist[{index}].condition is not supported")
        if condition != "static" and not isinstance(item.get("fact_key"), str):
            raise ProfileValidationError(f"presence_audit.checklist[{index}].fact_key is required for dynamic conditions")
        if "fact_key" in item and (not isinstance(item["fact_key"], str) or item["fact_key"] not in raw_facts):
            raise ProfileValidationError(f"presence_audit.checklist[{index}].fact_key must name a configured fact")
        if "source_fact" in item and (not isinstance(item["source_fact"], str) or item["source_fact"] not in raw_facts):
            raise ProfileValidationError(f"presence_audit.checklist[{index}].source_fact must name a configured fact")
        variants = item.get("variants", {})
        if not isinstance(variants, dict):
            raise ProfileValidationError(f"presence_audit.checklist[{index}].variants must be an object")
        if condition == "boolean_presence" and not {"verified_true", "verified_false", "unverified"}.issubset(variants):
            raise ProfileValidationError(f"presence_audit.checklist[{index}] must define all boolean presence states")
        possible_states = list(variants.values()) or [item]
        for state in possible_states:
            status = state.get("status") if isinstance(state, dict) else None
            if not isinstance(status, str) or status not in {"ready", "missing", "unknown", "needs_owner"}:
                raise ProfileValidationError(f"presence_audit.checklist[{index}] has an unsupported checklist status")
            if not isinstance(state.get("owner_input_needed"), bool):
                raise ProfileValidationError(f"presence_audit.checklist[{index}].owner_input_needed must be a boolean")
            if not (isinstance(state.get("title"), str) or isinstance(item.get("title"), str)
                    or isinstance(item.get("title_template"), str)):
                raise ProfileValidationError(f"presence_audit.checklist[{index}] must provide a title or title_template")
            if not (isinstance(state.get("why"), str) or isinstance(item.get("why"), str)
                    or isinstance(item.get("why_template"), str)):
                raise ProfileValidationError(f"presence_audit.checklist[{index}] must provide a why or why_template")

    compatibility = raw.get("compatibility")
    if not isinstance(compatibility, dict):
        raise ProfileValidationError("compatibility must be an object")
    for key in ("legacy_posts_path_override", "allow_legacy_unscoped_context", "legacy_global_search_console"):
        if not isinstance(compatibility.get(key), bool):
            raise ProfileValidationError(f"compatibility.{key} must be a boolean")
    for key in ("legacy_competitor_output_alias", "legacy_local_market_label"):
        value = compatibility.get(key)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ProfileValidationError(f"compatibility.{key} must be a non-empty string or None")

    search_console = raw.get("search_console")
    if not isinstance(search_console, dict) or not isinstance(search_console.get("enabled"), bool):
        raise ProfileValidationError("search_console.enabled must be a boolean")
    if "site_property" not in search_console:
        raise ProfileValidationError("search_console.site_property is required")
    search_console_property = _evidence(search_console["site_property"], "search_console.site_property")
    credentials_ref = search_console.get("credentials_ref")
    if credentials_ref is not None and (not isinstance(credentials_ref, str) or not credentials_ref.strip()):
        raise ProfileValidationError("search_console.credentials_ref must be a non-empty reference or None")
    credentials_owner_company_id = search_console.get("credentials_owner_company_id")
    if credentials_owner_company_id is not None and (
        not isinstance(credentials_owner_company_id, str)
        or credentials_owner_company_id != company_id
    ):
        raise ProfileValidationError(
            "search_console.credentials_owner_company_id must match profile.company_id"
        )
    if credentials_ref is not None and credentials_owner_company_id != company_id:
        raise ProfileValidationError(
            "a Search Console credential reference must be explicitly bound to its company_id"
        )
    if credentials_ref is not None and not isinstance(credentials_ref, str):
        raise ProfileValidationError("search_console.credentials_ref must be a non-empty reference or None")
    relationship_raw = search_console.get("company_property_relationship")
    if relationship_raw is not None:
        relationship = _evidence(relationship_raw, "search_console.company_property_relationship")
        if relationship.status not in {"verified", "unverified"}:
            raise ProfileValidationError(
                "search_console.company_property_relationship.status must be verified or unverified"
            )
        relationship_value = relationship.value
        if not isinstance(relationship_value, dict) or set(relationship_value) != {"company_id", "site_property"}:
            raise ProfileValidationError(
                "search_console.company_property_relationship.value must bind company_id and site_property"
            )
        if relationship_value["company_id"] != company_id:
            raise ProfileValidationError(
                "search_console.company_property_relationship.company_id must match profile.company_id"
            )
        if (not isinstance(relationship_value["site_property"], str)
                or not relationship_value["site_property"].strip()
                or relationship_value["site_property"] != search_console_property.value):
            raise ProfileValidationError(
                "search_console.company_property_relationship.site_property must match the profile property"
            )
        if relationship.status == "verified" and relationship.verified_at is None:
            raise ProfileValidationError(
                "verified search_console.company_property_relationship requires verified_at"
            )
        if relationship.status == "verified" and search_console_property.status != "verified":
            raise ProfileValidationError(
                "a verified company-property relationship requires a verified Search Console property"
            )
        search_console["company_property_relationship"] = relationship
    search_console = dict(search_console)
    search_console["site_property"] = search_console_property

    return BusinessProfile(
        schema_version=PROFILE_SCHEMA_VERSION,
        company_id=company_id,
        **evidence,
        facts=facts,
        data_sources=data_sources,
        seo=seo,
        presence_audit=presence_audit,
        compatibility=compatibility,
        search_console=search_console,
    )
