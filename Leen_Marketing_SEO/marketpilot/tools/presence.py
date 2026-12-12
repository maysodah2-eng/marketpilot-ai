"""Company-configured digital-presence checklist rendering."""

from marketpilot.profiles import load_profile


def _display(value):
    if value is None:
        return ""
    if isinstance(value, dict) and {"lat", "lng"}.issubset(value):
        return f"{value['lat']}, {value['lng']}"
    if isinstance(value, list):
        return ", ".join(_display(item) for item in value)
    return str(value)


def _facts_for(profile):
    result = {}
    for name, evidence in profile.facts.items():
        result[name] = {
            "value": evidence.value,
            "source": evidence.source,
            "verified": evidence.status == "verified",
            "verification_status": evidence.status,
        }
    return result


def _condition_state(condition, evidence):
    if condition == "boolean_presence":
        if evidence.status != "verified" or not isinstance(evidence.value, bool):
            return "unverified"
        return "verified_true" if evidence.value else "verified_false"
    if condition == "owner_confirmation" and evidence.status == "verified" and isinstance(evidence.value, bool):
        return "verified_true" if evidence.value else "verified_false"
    if condition in {"verified_fact", "owner_confirmation"}:
        return "verified" if evidence.status == "verified" else "unverified"
    return "default"


def digital_presence_audit(location_question_count=None, profile=None):
    """Render the selected company's local audit from its profile facts and checklist."""
    if location_question_count is not None and (isinstance(location_question_count, bool)
            or not isinstance(location_question_count, int) or location_question_count < 0):
        raise ValueError("location_question_count must be a non-negative integer or None")
    profile = load_profile() if profile is None else profile
    facts = _facts_for(profile)
    if location_question_count is not None:
        facts["location_question_count"] = {
            "value": location_question_count,
            "source": "Customer Service agent (context)",
            "verified": False,
            "verification_status": "observed",
        }
    location_count = facts.get("location_question_count", {}).get("value")
    render_values = {key: _display(item.get("value")) for key, item in facts.items()}
    render_values["location_question_count"] = "unknown" if location_count is None else str(location_count)
    render_values["bio_link_pin"] = _display(facts.get("bio_link_pin", {}).get("value"))

    items = []
    for configured in profile.presence_audit["checklist"]:
        item = {key: value for key, value in configured.items()
                if key not in {"fact_key", "source_fact", "condition", "variants", "title_template", "why_template",
                               "unverified_status", "unverified_owner_input_needed"}}
        fact_key = configured.get("fact_key")
        evidence = profile.facts.get(fact_key) if fact_key else None
        state = _condition_state(configured.get("condition", "static"), evidence) if evidence else "default"
        variant = configured.get("variants", {}).get(state, {})
        item.update(variant)
        values = dict(render_values)
        if evidence is not None:
            values["value"] = _display(evidence.value)
            values["source"] = evidence.source or "Source not recorded"
        title_template = variant.get("title_template", configured.get("title_template"))
        why_template = variant.get("why_template", configured.get("why_template"))
        if title_template:
            item["title"] = title_template.format(**values)
        elif "title" in configured:
            item["title"] = configured["title"].format(**values)
        if why_template:
            item["why"] = why_template.format(**values)
        elif "why" in configured:
            item["why"] = configured["why"].format(**values)
        if state == "unverified" and configured.get("condition") == "verified_fact":
            item["status"] = configured.get("unverified_status", "unknown")
            item["owner_input_needed"] = configured.get("unverified_owner_input_needed", True)
        source_fact = configured.get("source_fact", fact_key)
        if source_fact and source_fact in profile.facts:
            item["source"] = profile.facts[source_fact].source
        elif configured.get("source") is not None:
            item["source"] = configured["source"]
        if "title" not in item or "status" not in item or "why" not in item:
            raise ValueError(f"presence checklist item '{configured.get('id')}' is incomplete")
        items.append(item)

    items.sort(key=lambda row: row["priority"])
    counts = {}
    for item in items:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    return {
        "company_id": profile.company_id,
        "facts": facts,
        "checklist": items,
        "summary": {"items": len(items), "by_status": counts,
                    "top_actions": [item["id"] for item in items if item["priority"] == 1]},
    }
