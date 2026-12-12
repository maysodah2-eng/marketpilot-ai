"""Company-scoped Google Search Console readiness resolution."""

from datetime import date


def _field(value, name, default=None):
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def resolve_gsc_readiness(profile):
    """Resolve local GSC setup without network access or Website SEO dependency.

    ``configured`` means the selected profile has a verified property, a
    separately verified company-property relationship, and a credential
    reference. Google account access is deliberately verified online for each
    request and is never inferred from this local configuration.
    """
    settings = getattr(profile, "search_console", None)
    if not isinstance(settings, dict) or settings.get("enabled") is not True:
        return {"status": "not_configured", "reason": "disabled"}

    property_evidence = settings.get("site_property")
    property_value = _field(property_evidence, "value")
    if (not isinstance(property_value, str) or not property_value.strip()
            or _field(property_evidence, "status") != "verified"):
        return {"status": "needs_setup", "reason": "verified_property_required"}

    relationship = settings.get("company_property_relationship")
    relationship_value = _field(relationship, "value")
    relationship_source = _field(relationship, "source")
    if (_field(relationship, "status") != "verified"
            or not isinstance(relationship_source, str) or not relationship_source.strip()
            or not _field(relationship, "verified_at")
            or not isinstance(relationship_value, dict)
            or relationship_value.get("company_id") != getattr(profile, "company_id", None)
            or relationship_value.get("site_property") != property_value):
        return {"status": "needs_setup", "reason": "company_property_relationship_required"}
    try:
        if date.fromisoformat(_field(relationship, "verified_at")).isoformat() != _field(relationship, "verified_at"):
            raise ValueError
    except (TypeError, ValueError):
        return {"status": "needs_setup", "reason": "company_property_relationship_date_invalid"}

    credentials_ref = settings.get("credentials_ref")
    if not isinstance(credentials_ref, str) or not credentials_ref.strip() or credentials_ref != credentials_ref.strip():
        return {"status": "needs_setup", "reason": "company_credentials_required"}
    if settings.get("credentials_owner_company_id") != getattr(profile, "company_id", None):
        return {"status": "needs_setup", "reason": "company_credentials_binding_required"}

    # Keep sensitive credential references internal to the provider boundary.
    return {"status": "configured", "site_property": property_value}
