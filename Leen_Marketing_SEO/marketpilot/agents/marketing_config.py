"""Company-bound Marketing configuration loader and validator.

These files belong to Marketing and are resolved only by the validated company
identifier. They deliberately do not extend the shared Business Profile schema.
"""

from copy import deepcopy
import json
from pathlib import Path

from marketpilot.profiles import resolve_company_id


CONFIG_SCHEMA_VERSION = 1
CONFIG_DIR = Path(__file__).resolve().parents[1] / "marketing_profiles"
_TOP_LEVEL_KEYS = {
    "schema_version", "company_id", "test_only", "business_name", "language",
    "tone", "system_prompt", "goals", "uses_paid_ads", "prices", "topics",
    "topic_prices", "topic_order", "evergreen_keys", "question_map",
    "intent_aliases", "success_metrics", "seasons", "weekday_labels",
    "post_formats", "hashtags", "seo_keywords", "caption_validation",
}


class MarketingConfigError(ValueError):
    """A company's Marketing configuration is malformed or unsafe."""


class MarketingConfigNotFound(LookupError):
    """No production Marketing configuration exists for the selected company."""


def _nonempty_string(value, field):
    if not isinstance(value, str) or not value.strip():
        raise MarketingConfigError(f"{field} must be a non-empty string")


def _string_list(value, field, allow_empty=False):
    if (not isinstance(value, list)
            or (not allow_empty and not value)
            or not all(isinstance(item, str) and item.strip() for item in value)):
        raise MarketingConfigError(f"{field} must be a list of non-empty strings")


def validate_marketing_config(raw, expected_company_id):
    if not isinstance(raw, dict):
        raise MarketingConfigError("Marketing configuration must be an object")
    if set(raw) != _TOP_LEVEL_KEYS:
        missing, extra = _TOP_LEVEL_KEYS - set(raw), set(raw) - _TOP_LEVEL_KEYS
        raise MarketingConfigError(
            f"Marketing configuration fields are invalid (missing={sorted(missing)}, extra={sorted(extra)})")
    if raw.get("schema_version") != CONFIG_SCHEMA_VERSION:
        raise MarketingConfigError(f"schema_version must be {CONFIG_SCHEMA_VERSION}")
    if raw.get("company_id") != expected_company_id:
        raise MarketingConfigError("Marketing configuration company_id does not match the selected company")
    if not isinstance(raw.get("test_only"), bool):
        raise MarketingConfigError("test_only must be a boolean")
    for field in ("business_name", "language", "tone", "system_prompt"):
        _nonempty_string(raw.get(field), field)
    _string_list(raw.get("goals"), "goals", allow_empty=True)
    if not isinstance(raw.get("uses_paid_ads"), bool):
        raise MarketingConfigError("uses_paid_ads must be a boolean")

    prices = raw.get("prices")
    if not isinstance(prices, list):
        raise MarketingConfigError("prices must be a list")
    price_fields = {"category", "variant", "size", "price_type", "min_jod", "max_jod"}
    for index, price in enumerate(prices):
        if not isinstance(price, dict) or set(price) != price_fields:
            raise MarketingConfigError(f"prices[{index}] has an unsupported shape")
        _nonempty_string(price["category"], f"prices[{index}].category")
        _nonempty_string(price["variant"], f"prices[{index}].variant")
        if price["size"] is not None and not isinstance(price["size"], str):
            raise MarketingConfigError(f"prices[{index}].size must be text or null")
        if price["price_type"] not in {"fixed", "range", "depends"}:
            raise MarketingConfigError(f"prices[{index}].price_type is invalid")
        for bound in ("min_jod", "max_jod"):
            number = price[bound]
            if number is not None and (isinstance(number, bool) or not isinstance(number, (int, float)) or number < 0):
                raise MarketingConfigError(f"prices[{index}].{bound} must be a non-negative number or null")

    topics = raw.get("topics")
    if not isinstance(topics, dict) or not topics:
        raise MarketingConfigError("topics must be a non-empty object")
    for key, topic in topics.items():
        _nonempty_string(key, "topic key")
        if not isinstance(topic, dict) or set(topic) != {
                "angle", "needs_owner_check", "check_reason", "source", "required_terms"}:
            raise MarketingConfigError(f"topics.{key} has an unsupported shape")
        _nonempty_string(topic["angle"], f"topics.{key}.angle")
        _nonempty_string(topic["source"], f"topics.{key}.source")
        if not isinstance(topic["needs_owner_check"], bool):
            raise MarketingConfigError(f"topics.{key}.needs_owner_check must be a boolean")
        if topic["needs_owner_check"]:
            _nonempty_string(topic["check_reason"], f"topics.{key}.check_reason")
        elif topic["check_reason"] is not None:
            _nonempty_string(topic["check_reason"], f"topics.{key}.check_reason")
        _string_list(topic["required_terms"], f"topics.{key}.required_terms", allow_empty=True)

    topic_prices = raw.get("topic_prices")
    if not isinstance(topic_prices, dict) or set(topic_prices) - set(topics):
        raise MarketingConfigError("topic_prices must map configured topics to price lists")
    for key, values in topic_prices.items():
        if not isinstance(values, list) or any(price not in prices for price in values):
            raise MarketingConfigError(f"topic_prices.{key} must reference configured prices")

    _string_list(raw.get("topic_order"), "topic_order")
    _string_list(raw.get("evergreen_keys"), "evergreen_keys", allow_empty=True)
    for field in ("topic_order", "evergreen_keys"):
        if set(raw[field]) - set(topics):
            raise MarketingConfigError(f"{field} references an unknown topic")
    question_map = raw.get("question_map")
    if not isinstance(question_map, dict):
        raise MarketingConfigError("question_map must be an object")
    for key, item in question_map.items():
        _nonempty_string(key, "question_map key")
        if not isinstance(item, dict) or set(item) != {"topic_key", "blocked_reason"}:
            raise MarketingConfigError(f"question_map.{key} has an unsupported shape")
        topic_key = item["topic_key"]
        if topic_key is not None and topic_key not in topics:
            raise MarketingConfigError(f"question_map.{key}.topic_key is not configured")
        if topic_key is None:
            _nonempty_string(item["blocked_reason"], f"question_map.{key}.blocked_reason")
        elif item["blocked_reason"] is not None:
            raise MarketingConfigError(f"question_map.{key}.blocked_reason must be null for an enabled topic")
    aliases = raw.get("intent_aliases")
    if not isinstance(aliases, dict) or any(not isinstance(k, str) or not k.strip()
                                            or v not in question_map for k, v in aliases.items()):
        raise MarketingConfigError("intent_aliases must map intents to configured question topics")

    if not isinstance(raw.get("success_metrics"), list):
        raise MarketingConfigError("success_metrics must be a list")
    if not isinstance(raw.get("seasons"), list):
        raise MarketingConfigError("seasons must be a list")
    for index, season in enumerate(raw["seasons"]):
        if not isinstance(season, dict) or set(season) != {"key", "label", "start", "end", "content_hint"}:
            raise MarketingConfigError(f"seasons[{index}] has an unsupported shape")
        if season["key"] not in topics:
            raise MarketingConfigError(f"seasons[{index}].key is not a configured topic")
        for field in ("label", "start", "end", "content_hint"):
            _nonempty_string(season[field], f"seasons[{index}].{field}")
    weekdays = raw.get("weekday_labels")
    if not isinstance(weekdays, dict) or set(weekdays) != {str(i) for i in range(7)}:
        raise MarketingConfigError("weekday_labels must define keys 0 through 6")
    _string_list([weekdays[str(i)] for i in range(7)], "weekday_labels")
    _string_list(raw.get("post_formats"), "post_formats")
    if not isinstance(raw.get("hashtags"), dict) or set(raw["hashtags"]) != {"base_tags", "limit"}:
        raise MarketingConfigError("hashtags must define base_tags and limit")
    _string_list(raw["hashtags"]["base_tags"], "hashtags.base_tags", allow_empty=True)
    if isinstance(raw["hashtags"]["limit"], bool) or not isinstance(raw["hashtags"]["limit"], int) or not 0 <= raw["hashtags"]["limit"] <= 20:
        raise MarketingConfigError("hashtags.limit must be an integer from 0 to 20")
    _string_list(raw.get("seo_keywords"), "seo_keywords", allow_empty=True)

    rules = raw.get("caption_validation")
    if not isinstance(rules, dict):
        raise MarketingConfigError("caption_validation must be an object")
    required_rule_keys = {
        "min_length", "max_length", "min_arabic_ratio", "banned_claims",
        "unsupported_fact_claims", "unsupported_social_proof_claims", "unconfirmed_claims",
        "blocked_owner_topics", "required_patterns", "number_required_topics", "currency_pattern",
        "currency_allowed_topics", "number_association_rules", "style_guides", "goal_labels",
        "price_fact_templates", "prompt_tailoring_guides", "legacy_topic_aliases",
    }
    if set(rules) != required_rule_keys:
        raise MarketingConfigError("caption_validation keys are incomplete or unsupported")
    if (isinstance(rules["min_length"], bool) or not isinstance(rules["min_length"], int)
            or isinstance(rules["max_length"], bool) or not isinstance(rules["max_length"], int)
            or not 1 <= rules["min_length"] <= rules["max_length"] <= 5000):
        raise MarketingConfigError("caption_validation length bounds are invalid")
    ratio = rules["min_arabic_ratio"]
    if isinstance(ratio, bool) or not isinstance(ratio, (int, float)) or not 0 <= ratio <= 1:
        raise MarketingConfigError("min_arabic_ratio must be between 0 and 1")
    for field in ("blocked_owner_topics", "number_required_topics", "currency_allowed_topics", "style_guides"):
        _string_list(rules[field], f"caption_validation.{field}", allow_empty=True)
    for field in ("banned_claims", "unsupported_fact_claims", "unsupported_social_proof_claims", "unconfirmed_claims"):
        values = rules[field]
        if not isinstance(values, list):
            raise MarketingConfigError(f"caption_validation.{field} must be a list")
        for index, row in enumerate(values):
            if not isinstance(row, dict) or set(row) != {"pattern", "reason"}:
                raise MarketingConfigError(f"caption_validation.{field}[{index}] is invalid")
            _nonempty_string(row["pattern"], f"caption_validation.{field}[{index}].pattern")
            _nonempty_string(row["reason"], f"caption_validation.{field}[{index}].reason")
    if not isinstance(rules["required_patterns"], dict) or set(rules["required_patterns"]) - set(topics):
        raise MarketingConfigError("required_patterns must map known topics to patterns")
    for pattern in rules["required_patterns"].values():
        _nonempty_string(pattern, "caption_validation.required_patterns entry")
    if not isinstance(rules["currency_pattern"], str):
        raise MarketingConfigError("currency_pattern must be a string")
    if not isinstance(rules["number_association_rules"], list):
        raise MarketingConfigError("number_association_rules must be a list")
    for field in ("goal_labels", "price_fact_templates", "prompt_tailoring_guides", "legacy_topic_aliases"):
        if not isinstance(rules[field], dict):
            raise MarketingConfigError(f"caption_validation.{field} must be an object")
    for key, value in rules["goal_labels"].items():
        _nonempty_string(key, "caption_validation.goal_labels key")
        _nonempty_string(value, f"caption_validation.goal_labels.{key}")
    for key, template in rules["price_fact_templates"].items():
        if key not in {"fixed", "range", "depends"}:
            raise MarketingConfigError("price_fact_templates contains an unsupported price type")
        _nonempty_string(template, f"caption_validation.price_fact_templates.{key}")
    for row in rules["number_association_rules"]:
        if not isinstance(row, dict) or set(row) != {"product_pattern", "max_segment_chars", "allowed_numbers_by_match", "default_allowed_numbers"}:
            raise MarketingConfigError("number association rule has an unsupported shape")
        _nonempty_string(row["product_pattern"], "number_association_rules.product_pattern")
        if isinstance(row["max_segment_chars"], bool) or not isinstance(row["max_segment_chars"], int) or row["max_segment_chars"] < 1:
            raise MarketingConfigError("number_association_rules.max_segment_chars must be positive")
        mapping = row["allowed_numbers_by_match"]
        if not isinstance(mapping, dict) or any(not isinstance(k, str) for k in mapping):
            raise MarketingConfigError("number_association_rules.allowed_numbers_by_match must be an object")
        for values in [*mapping.values(), row["default_allowed_numbers"]]:
            _string_list(values, "number_association_rules allowed numbers", allow_empty=True)

    return deepcopy(raw)


def load_marketing_config(company_id=None, *, allow_test_profiles=False, config_dir=None):
    """Load a single company config without any fallback to another company's file."""
    resolved_id = resolve_company_id(company_id)
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    candidate = base / f"{resolved_id}.json"
    if candidate.is_symlink() or not candidate.resolve().is_relative_to(base.resolve()):
        raise MarketingConfigError("Marketing configuration path must stay inside the Marketing configuration directory")
    if not candidate.is_file():
        raise MarketingConfigNotFound(f"No Marketing configuration is available for company_id '{resolved_id}'.")
    try:
        with candidate.open(encoding="utf-8") as source:
            raw = json.load(source)
    except (OSError, json.JSONDecodeError) as exc:
        raise MarketingConfigError("The selected company's Marketing configuration is unreadable or invalid JSON.") from exc
    config = validate_marketing_config(raw, resolved_id)
    if config["test_only"] and not allow_test_profiles:
        raise MarketingConfigNotFound("The selected Marketing configuration is test-only and cannot be used in production.")
    return config
