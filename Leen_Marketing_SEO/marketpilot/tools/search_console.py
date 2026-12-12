"""Read-only Google Search Console Search Analytics integration.

Google rows returned here remain separate from local post keyword coverage and FAQ signals.
Authentication uses Application Default Credentials; credential values are never logged.
"""
from datetime import date, datetime, timezone
import math
import re
from urllib.parse import quote

from marketpilot.profiles.gsc import resolve_gsc_readiness
from marketpilot.tools.gsc_credentials import (
    GSC_READONLY_SCOPE,
    authorized_session_for_profile,
)

_DEFAULT_AUTHORIZED_SESSION_FOR_PROFILE = authorized_session_for_profile


SCOPES = (GSC_READONLY_SCOPE,)
API_ROOT = "https://www.googleapis.com/webmasters/v3/sites"
SEARCH_TYPES = {"web", "image", "video", "news", "discover", "googleNews", "webMultimodal"}
SUPPORTED_DIMENSIONS = {"query", "page", "country", "device", "date"}
FILTER_DIMENSIONS = {"query", "page", "country", "device"}
FILTER_OPERATORS = {"equals", "notEquals", "contains", "notContains", "includingRegex", "excludingRegex"}
MAX_ROWS = 50000  # Google documents a maximum of 50K rows/day/search type.
MAX_PAGES = 50
DIMENSION_FIELDS = {"query": "query", "page": "page", "country": "country", "device": "device", "date": "date"}


class SearchConsoleError(Exception):
    """Safe, credential-free Search Console integration error."""

    def __init__(self, message, *, access_status="unknown", access_checked_at=None):
        super().__init__(message)
        self.access_status = access_status
        self.access_checked_at = access_checked_at


class SearchConsoleNotConfigured(SearchConsoleError):
    def __init__(self, message, *, access_status="not_checked", access_checked_at=None):
        super().__init__(message, access_status=access_status, access_checked_at=access_checked_at)


class SearchConsolePermissionError(SearchConsoleError):
    def __init__(self, message, *, access_checked_at=None):
        super().__init__(message, access_status="access_denied", access_checked_at=access_checked_at)


class SearchConsolePropertyNotFound(SearchConsoleError):
    def __init__(self, message, *, access_checked_at=None):
        super().__init__(message, access_status="property_not_found", access_checked_at=access_checked_at)


def _timestamp(now=None):
    observed = (now or (lambda: datetime.now(timezone.utc)))()
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=timezone.utc)
    return observed.astimezone(timezone.utc).isoformat()


def _preflight_property_access(session, site_url, now=None):
    """Re-check current Google account access to the exact configured property."""
    endpoint = f"{API_ROOT}/{quote(site_url, safe='')}"
    checked_at = _timestamp(now)
    try:
        response = session.get(endpoint, timeout=30)
    except Exception as exc:
        raise SearchConsoleError(
            f"Google Search Console property access check failed ({type(exc).__name__}).",
            access_status="unknown", access_checked_at=checked_at,
        ) from None
    if response.status_code in (401, 403):
        raise SearchConsolePermissionError(
            "Google credentials do not currently have access to the configured Search Console property.",
            access_checked_at=checked_at,
        )
    if response.status_code == 404:
        raise SearchConsolePropertyNotFound(
            "The configured Search Console property was not found or is not accessible to this company's Google account.",
            access_checked_at=checked_at,
        )
    if response.status_code != 200:
        raise SearchConsoleError(
            f"Google Search Console property access check returned HTTP {response.status_code}.",
            access_status="unknown", access_checked_at=checked_at,
        )
    try:
        body = response.json()
        returned_property = body.get("siteUrl")
        permission_level = body.get("permissionLevel")
    except (AttributeError, TypeError, ValueError):
        raise SearchConsoleError("Google returned an unexpected Search Console property access response.",
                                access_status="unknown", access_checked_at=checked_at) from None
    if returned_property != site_url:
        raise SearchConsolePermissionError(
            "Google did not confirm access to the exact Search Console property configured for this company.",
            access_checked_at=checked_at,
        )
    if not isinstance(permission_level, str) or permission_level not in {
        "siteOwner", "siteFullUser", "siteRestrictedUser"
    }:
        raise SearchConsolePermissionError(
            "Google credentials do not have a supported read permission for the configured property.",
            access_checked_at=checked_at,
        )
    return {
        "status": "verified",
        "access_status": "verified",
        "permission_level": permission_level,
        "last_verified_at": checked_at,
    }


def _parse_date(value, field):
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO date (YYYY-MM-DD)")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO date (YYYY-MM-DD)") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{field} must be an ISO date (YYYY-MM-DD)")
    return parsed


def _normalize_dimensions(dimensions):
    if dimensions is None:
        return ["query"]
    if not isinstance(dimensions, (list, tuple)) or not dimensions:
        raise ValueError("dimensions must be a non-empty list of supported dimension names")
    normalized = list(dimensions)
    if any(not isinstance(value, str) or value not in SUPPORTED_DIMENSIONS for value in normalized):
        raise ValueError(f"dimensions may contain only {sorted(SUPPORTED_DIMENSIONS)}")
    if len(set(normalized)) != len(normalized):
        raise ValueError("dimensions must not contain duplicates")
    return normalized


def _normalize_filters(filters):
    """Validate groups shaped as {group_type: and|or, filters: [...]}.

    Google's current API supports AND groups. OR is supported only for an
    exact-value filterList on country/device; other OR forms are rejected.
    Separate groups are ANDed by Google.
    """
    if filters is None:
        return [], []
    if not isinstance(filters, list):
        raise ValueError("filters must be a list of filter groups")
    api_groups, output_groups = [], []
    regular_dimensions, list_dimensions = set(), set()
    for group_index, group in enumerate(filters):
        if not isinstance(group, dict) or set(group) - {"group_type", "filters"}:
            raise ValueError(f"filters[{group_index}] must contain only group_type and filters")
        group_type = group.get("group_type", "and")
        clauses = group.get("filters")
        if not isinstance(group_type, str) or group_type not in {"and", "or"}:
            raise ValueError(f"filters[{group_index}].group_type must be 'and' or 'or'")
        if not isinstance(clauses, list) or not clauses:
            raise ValueError(f"filters[{group_index}].filters must be a non-empty list")
        normalized_clauses = []
        for clause_index, clause in enumerate(clauses):
            label = f"filters[{group_index}].filters[{clause_index}]"
            if not isinstance(clause, dict) or set(clause) - {"dimension", "operator", "expression"}:
                raise ValueError(f"{label} must contain only dimension, operator, and expression")
            dimension = clause.get("dimension")
            operator = clause.get("operator", "equals")
            expression = clause.get("expression")
            if not isinstance(dimension, str) or dimension not in FILTER_DIMENSIONS:
                raise ValueError(f"{label}.dimension must be one of {sorted(FILTER_DIMENSIONS)}")
            if not isinstance(operator, str) or operator not in FILTER_OPERATORS:
                raise ValueError(f"{label}.operator is not supported")
            if not isinstance(expression, str) or not expression.strip() or len(expression) > 4096:
                raise ValueError(f"{label}.expression must be a non-empty string of at most 4096 characters")
            if operator in {"includingRegex", "excludingRegex"}:
                if re.search(r"\(\?(?:[=!]|<[=!])|\\(?:[1-9]|k<|g<)|\(\?\(", expression):
                    raise ValueError(f"{label}.expression uses a regular-expression feature unsupported by Google's RE2 syntax")
                try:
                    re.compile(expression)
                except re.error as exc:
                    raise ValueError(f"{label}.expression must be a valid regular expression") from exc
            if dimension in {"country", "device"} and operator not in {"equals", "notEquals"}:
                raise ValueError(f"{label} supports only equals/notEquals for {dimension}")
            if dimension == "country" and (len(expression) != 3 or not expression.isascii() or not expression.isalpha()):
                raise ValueError(f"{label}.expression must be a 3-letter ISO country code")
            if dimension == "device" and expression.upper() not in {"DESKTOP", "MOBILE", "TABLET"}:
                raise ValueError(f"{label}.expression must be DESKTOP, MOBILE, or TABLET")
            if dimension in {"country", "device"}:
                expression = expression.upper()
            normalized_clause = {"dimension": dimension, "operator": operator, "expression": expression}
            normalized_clauses.append(normalized_clause)

        if group_type == "or":
            dimensions = {item["dimension"] for item in normalized_clauses}
            if len(dimensions) != 1 or not dimensions <= {"country", "device"} or any(
                item["operator"] != "equals" for item in normalized_clauses
            ):
                raise ValueError("Google supports OR only for exact country/device values in this request")
            dimension = next(iter(dimensions))
            if dimension in list_dimensions:
                raise ValueError("a filter dimension cannot be repeated across OR value lists")
            list_dimensions.add(dimension)
            expressions = [item["expression"] for item in normalized_clauses]
            if len(set(expressions)) != len(expressions):
                raise ValueError("OR value lists must not contain duplicate expressions")
            api_groups.append({"groupType": "and", "filterLists": [{"dimension": dimension,
                                                                       "expressions": expressions}]})
            output_groups.append({"group_type": "or", "filters": normalized_clauses})
        else:
            for item in normalized_clauses:
                if item["dimension"] in list_dimensions:
                    raise ValueError("a filter dimension cannot be used in both filters and filterLists")
                regular_dimensions.add(item["dimension"])
            api_groups.append({"groupType": "and", "filters": normalized_clauses})
            output_groups.append({"group_type": "and", "filters": normalized_clauses})
    if regular_dimensions & list_dimensions:
        raise ValueError("a filter dimension cannot be used in both filters and filterLists")
    return api_groups, output_groups


def _post_page(session, endpoint, payload, page_number):
    checked_at = _timestamp()
    try:
        response = session.post(endpoint, json=payload, timeout=30)
    except Exception as exc:
        raise SearchConsoleError(
            f"Google Search Console request failed on page {page_number} ({type(exc).__name__}); no partial results returned.",
            access_status="unknown", access_checked_at=checked_at,
        ) from None
    if response.status_code in (401, 403):
        raise SearchConsolePermissionError(
            f"Google denied Search Console access on page {page_number}. Check API enablement, property access, and read-only OAuth consent.",
            access_checked_at=checked_at,
        )
    if response.status_code == 404:
        raise SearchConsolePropertyNotFound(
            "Search Console property was not found; check the exact property URL or sc-domain value.",
            access_checked_at=checked_at,
        )
    if response.status_code == 400:
        raise SearchConsoleError(
            f"Google rejected the requested dimensions, filters, or search_type on page {page_number}; no partial results returned."
        )
    if response.status_code != 200:
        raise SearchConsoleError(
            f"Google Search Console returned HTTP {response.status_code} on page {page_number}; no partial results returned.",
            access_status="unknown", access_checked_at=checked_at,
        )
    try:
        body = response.json()
        rows = body.get("rows", [])
        if not isinstance(rows, list):
            raise TypeError
        return body, rows
    except (AttributeError, TypeError, ValueError):
        raise SearchConsoleError(
            f"Google Search Console returned an unexpected response on page {page_number}; no partial results returned.",
            access_status="unknown", access_checked_at=checked_at,
        ) from None


def query_search_analytics(start_date, end_date, site_url=None, search_type="web", row_limit=1000,
                           session=None, now=None, profile=None,
                           authorized_session_factory=None, dimensions=None, filters=None,
                           max_rows=5000, max_pages=10):
    """Fetch Search Analytics metrics, grouped by validated dimensions.

    `dimensions` defaults to the legacy ["query"] shape. `filters` is a list
    of {group_type: "and"|"or", filters: [{dimension, operator, expression}]}.
    Google currently supports OR only for exact country/device value lists.
    `session`, `authorized_session_factory`, and `now` are injectable offline.
    """
    start, end = _parse_date(start_date, "start_date"), _parse_date(end_date, "end_date")
    if start > end:
        raise ValueError("start_date must be on or before end_date")
    if not isinstance(site_url, str) or not site_url.strip():
        raise SearchConsoleNotConfigured("A company-specific, verified Search Console property is required.")
    site_url = site_url.strip()
    if any(ch.isspace() for ch in site_url) or not (site_url.startswith("sc-domain:") or site_url.startswith(("http://", "https://"))):
        raise ValueError("site_url must be a Search Console sc-domain: property or an http(s) URL-prefix property")
    if not isinstance(search_type, str) or search_type not in SEARCH_TYPES:
        raise ValueError(f"search_type must be one of {sorted(SEARCH_TYPES)}")
    if isinstance(row_limit, bool) or not isinstance(row_limit, int) or not 1 <= row_limit <= 25000:
        raise ValueError("row_limit must be an integer between 1 and 25000")
    if isinstance(max_rows, bool) or not isinstance(max_rows, int) or not 1 <= max_rows <= MAX_ROWS:
        raise ValueError(f"max_rows must be an integer between 1 and {MAX_ROWS}")
    if isinstance(max_pages, bool) or not isinstance(max_pages, int) or not 1 <= max_pages <= MAX_PAGES:
        raise ValueError(f"max_pages must be an integer between 1 and {MAX_PAGES}")
    selected_dimensions = _normalize_dimensions(dimensions)
    normalized_filters, output_filters = _normalize_filters(filters)

    if profile is not None:
        readiness = resolve_gsc_readiness(profile)
        if readiness["status"] != "configured":
            raise SearchConsoleNotConfigured("Search Console setup is incomplete for this company.")
        if readiness["site_property"] != site_url:
            raise SearchConsoleNotConfigured("Search Console property does not match the selected company profile.")

    trusted_google_provider = False
    if session is None:
        if profile is None:
            raise SearchConsoleNotConfigured("A company profile is required to resolve Search Console credentials.")
        try:
            provider = authorized_session_factory or authorized_session_for_profile
            trusted_google_provider = (
                authorized_session_factory is None
                and provider is _DEFAULT_AUTHORIZED_SESSION_FOR_PROFILE
            )
            session = provider(profile)
        except Exception:
            raise SearchConsoleNotConfigured(
                "Search Console credentials are unavailable or invalid for this company."
            ) from None

    endpoint = f"{API_ROOT}/{quote(site_url, safe='')}/searchAnalytics/query"
    account_access = _preflight_property_access(session, site_url, now=now) if profile is not None else None
    if account_access is not None and not trusted_google_provider:
        # Injected sessions and patched providers are for offline tests or custom
        # transports. Their responses must never be presented as Live Verification.
        account_access = {
            "status": "unverified",
            "access_status": "unverified",
            "verification_mode": "injected_transport",
            "access_checked_at": account_access["last_verified_at"],
        }
    rows = []
    seen_keys = set()
    requested_pages = min(max_pages, (max_rows + row_limit - 1) // row_limit)
    pagination_complete = False
    pages_fetched = 0
    for page_index in range(requested_pages):
        start_row = page_index * row_limit
        page_size = min(row_limit, max_rows - len(rows))
        payload = {"startDate": start.isoformat(), "endDate": end.isoformat(),
                   "dimensions": selected_dimensions, "type": search_type,
                   "dataState": "final", "rowLimit": page_size, "startRow": start_row}
        if normalized_filters:
            payload["dimensionFilterGroups"] = normalized_filters
        body, source_rows = _post_page(session, endpoint, payload, page_index + 1)
        pages_fetched += 1
        if not source_rows:
            pagination_complete = True
            break
        if len(source_rows) > page_size:
            raise SearchConsoleError(f"Google Search Console exceeded the requested page size on page {page_index + 1}; no partial results returned.")
        page_results = []
        for source_row in source_rows:
            keys = source_row.get("keys", []) if isinstance(source_row, dict) else []
            if not isinstance(keys, list) or len(keys) != len(selected_dimensions) or not all(isinstance(key, str) for key in keys):
                raise SearchConsoleError(f"Google Search Console returned an unexpected row on page {page_index + 1}; no partial results returned.")
            try:
                clicks, impressions, ctr = (float(source_row[field]) for field in ("clicks", "impressions", "ctr"))
            except (KeyError, TypeError, ValueError):
                raise SearchConsoleError(f"Google Search Console returned incomplete metrics on page {page_index + 1}; no partial results returned.") from None
            if not all(math.isfinite(value) for value in (clicks, impressions, ctr)):
                raise SearchConsoleError(f"Google Search Console returned invalid metrics on page {page_index + 1}; no partial results returned.")
            row_result = {DIMENSION_FIELDS[name]: value for name, value in zip(selected_dimensions, keys)}
            row_result.update({"clicks": clicks, "impressions": impressions,
                               "ctr": ctr, "ctr_percent": round(ctr * 100, 4)})
            if "position" in source_row:
                try:
                    position = float(source_row["position"])
                    if math.isfinite(position):
                        row_result["position"] = position
                except (TypeError, ValueError):
                    pass
            row_key = tuple(keys)
            if row_key in seen_keys or any(tuple(item[DIMENSION_FIELDS[name]] for name in selected_dimensions) == row_key
                                           for item in page_results):
                raise SearchConsoleError(f"Google Search Console repeated a dimension row on page {page_index + 1}; no partial results returned.")
            page_results.append(row_result)
        rows.extend(page_results)
        if len(source_rows) < page_size:
            pagination_complete = True
            break
        seen_keys.update(tuple(source_row["keys"]) for source_row in source_rows
                         if isinstance(source_row, dict) and isinstance(source_row.get("keys"), list)
                         and len(source_row["keys"]) == len(selected_dimensions))

    if len(rows) >= max_rows or len(rows) >= requested_pages * row_limit:
        pagination_complete = False
    position_known_unavailable = search_type in {"discover", "googleNews"}
    position_count = sum("position" in row for row in rows)
    position_available = False if position_known_unavailable else (bool(position_count) if rows else None)
    position_coverage = ("unavailable" if position_known_unavailable or (rows and not position_count)
                         else "complete" if rows and position_count == len(rows)
                         else "partial" if rows and position_count
                         else "unknown")

    observed = (now or (lambda: datetime.now(timezone.utc)))()
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=timezone.utc)
    return {
        "source": "Google Search Console Search Analytics API",
        "source_verified_by_google": bool(trusted_google_provider and account_access is not None),
        "site_property": site_url,
        "setup_status": "configured",
        "access_status": (
            "verified" if trusted_google_provider and account_access is not None
            else "unverified" if account_access is not None else "not_checked"
        ),
        "company_property_relationship": {
            "status": "verified",
            "source": "company_profile.search_console.company_property_relationship",
            "verified_at": profile.search_console["company_property_relationship"].verified_at,
        } if profile is not None else None,
        "google_account_access": account_access,
        "search_type": search_type,
        "dimensions": selected_dimensions,
        "filters": output_filters,
        "dimension_compatibility_note": "Dimension availability may depend on search_type; Google validates combinations and no local or estimated rows are substituted.",
        "date_range": {"start_date": start.isoformat(), "end_date": end.isoformat(),
                       "api_date_timezone": "Pacific Time (PT)"},
        "data_state": "final",
        "observed_at": observed.astimezone(timezone.utc).isoformat(),
        "returned_rows": len(rows),
        "row_limit": row_limit,
        "max_rows": max_rows,
        "max_pages": max_pages,
        "pages_fetched": pages_fetched,
        "pagination_complete": pagination_complete,
        "position_available": position_available,
        "position_coverage": position_coverage,
        "available_metrics": ["clicks", "impressions", "ctr"] + (["position"] if position_available else []),
        "metrics_basis": "Google Search Console API fields: clicks, impressions, CTR (ratio and percent), and average position only when returned by Google",
        "completeness_note": "Search Analytics returns top rows within API limits and does not guarantee all matching rows; reaching a configured row/page cap may leave additional rows unrequested. An empty result is not proof of zero demand.",
        "rows": rows,
    }
