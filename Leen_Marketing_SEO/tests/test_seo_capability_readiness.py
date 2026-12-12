"""Offline readiness and isolation tests for independent Website SEO and GSC."""

from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marketpilot.agents import seo_agent
from marketpilot.contracts.common import make_request
from contract_v12_test_utils import validate_agent_response as validate_response, agent_error
from marketpilot.profiles import EvidenceValue, ProfileValidationError, load_profile, resolve_data_path, validate_profile
from marketpilot.profiles.gsc import resolve_gsc_readiness
from marketpilot.tools import search_console


checks = []


def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL") + "  " + name)


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self.body = body

    def json(self):
        return self.body


class FakeGoogleSession:
    def __init__(self, site_property, permissions=None):
        self.site_property = site_property
        self.permissions = list(permissions or ["siteOwner"])
        self.calls = []

    def get(self, url, timeout):
        self.calls.append(("GET", url, timeout))
        permission = self.permissions.pop(0) if len(self.permissions) > 1 else self.permissions[0]
        return FakeResponse(200, {"siteUrl": self.site_property, "permissionLevel": permission})

    def post(self, url, json, timeout):
        self.calls.append(("POST", url, json, timeout))
        return FakeResponse(200, {"rows": [{
            "keys": ["synthetic query"], "clicks": 2, "impressions": 10,
            "ctr": 0.2, "position": 4.5,
        }]})


def profile_case(company_id, *, website_value=None, website_status="unverified",
                 gsc_enabled=False, site_property=None, property_status="unverified",
                 credentials_ref=None, relationship_status=None, relationship_company_id=None,
                 relationship_property=None, relationship_date="2026-12-10"):
    profile = load_profile(company_id)
    website = replace(profile.website_url, value=website_value, status=website_status,
                      source="Synthetic in-memory website evidence" if website_value else None,
                      verified_at="2026-12-10" if website_status == "verified" and website_value else None)
    settings = dict(profile.search_console)
    property_evidence = replace(settings["site_property"], value=site_property,
                                status=property_status,
                                source="Synthetic in-memory GSC property evidence" if site_property else None,
                                verified_at="2026-12-10" if property_status == "verified" and site_property else None)
    settings.update({"enabled": gsc_enabled, "site_property": property_evidence,
                     "credentials_ref": credentials_ref,
                     "credentials_owner_company_id": company_id if credentials_ref else None})
    if relationship_status:
        settings["company_property_relationship"] = EvidenceValue(
            value={"company_id": relationship_company_id or company_id,
                   "site_property": relationship_property or site_property},
            status=relationship_status,
            source="Synthetic owner confirmation; offline test only",
            verified_at=relationship_date,
        )
    else:
        settings.pop("company_property_relationship", None)
    return replace(profile, website_url=website, search_console=settings)


def request(task, company_id="synthetic_cafe_test", **params):
    return make_request("seo", task, params={"company_id": company_id, **params})


def run_gsc(profile, *, session, params=None):
    with patch.object(seo_agent, "load_profile", return_value=profile), patch.object(
        search_console, "authorized_session_for_profile", return_value=session
    ):
        return seo_agent.handle(request(
            "search_console_performance", company_id=profile.company_id,
            start_date="2026-11-01", end_date="2026-11-30", **(params or {}),
        ))


# 1. Website only: Website SEO can run while GSC remains independently disabled.
website_only = profile_case(
    "synthetic_cafe_test", website_value="https://cafe.example/", website_status="verified")
website_response = None
with patch.object(seo_agent, "load_profile", return_value=website_only), patch.object(
    seo_agent, "audit_profile_website", side_effect=lambda profile: {
        "company_id": profile.company_id, "setup_status": "verified", "audit_status": "observed",
        "owner_confirmation_required": False, "fetch_performed": True,
        "measurement_scope": "Fake HTTP fixture only; no website was contacted.",
    }
):
    website_response = seo_agent.handle(request("website_seo"))
with patch.object(seo_agent, "load_profile", return_value=website_only), patch.object(
    seo_agent, "query_search_analytics", side_effect=AssertionError("GSC must not run")
):
    website_only_gsc = seo_agent.handle(request(
        "search_console_performance", start_date="2026-11-01", end_date="2026-11-30"))
check("website without GSC: Website audit readiness is independent; GSC is not configured and makes no query",
      website_response["data"]["setup_status"] == "verified"
      and agent_error(website_only_gsc)["setup_status"] == "not_configured")


# 2. Website and GSC: both are independently verified for the same company.
with_website_and_gsc = profile_case(
    "synthetic_cafe_test", website_value="https://cafe.example/", website_status="verified",
    gsc_enabled=True, site_property="sc-domain:cafe.example", property_status="verified",
    credentials_ref="synthetic-cafe/readonly", relationship_status="verified")
session_both = FakeGoogleSession("sc-domain:cafe.example")
both_response = run_gsc(with_website_and_gsc, session=session_both)
check("website with GSC: company relationship and fresh Google property access precede analytics",
      both_response["status"] == "escalated" and both_response["confidence"] < 0.6
      and [call[0] for call in session_both.calls] == ["GET", "POST"]
      and both_response["data"]["setup_status"] == "configured"
      and both_response["data"]["access_status"] == "unverified"
      and both_response["data"]["source_verified_by_google"] is False
      and both_response["data"]["google_account_access"]["verification_mode"] == "injected_transport"
      and both_response["data"]["google_account_access"]["access_checked_at"])


# 3. GSC without website_url: confirmed company/property relationship suffices.
gsc_without_website = profile_case(
    "synthetic_cafe_test", website_value=None, website_status="unverified",
    gsc_enabled=True, site_property="sc-domain:cafe.example", property_status="verified",
    credentials_ref="synthetic-cafe/readonly", relationship_status="verified")
session_no_website = FakeGoogleSession("sc-domain:cafe.example")
without_website_response = run_gsc(gsc_without_website, session=session_no_website)
check("GSC without separate Website URL: verified company linkage and access are sufficient",
      without_website_response["status"] == "escalated" and without_website_response["confidence"] < 0.6
      and [call[0] for call in session_no_website.calls] == ["GET", "POST"]
      and without_website_response["data"]["source_verified_by_google"] is False
      and without_website_response["data"]["access_status"] == "unverified"
      and without_website_response["data"]["company_property_relationship"]["status"] == "verified")


# 4. Neither Website nor GSC: other SEO capabilities remain available.
no_web_no_gsc = profile_case("synthetic_cafe_test")
with patch.object(seo_agent, "load_profile", return_value=no_web_no_gsc):
    website_missing = seo_agent.handle(request("website_seo"))
    presence_response = seo_agent.handle(request("digital_presence_audit"))
    competitors_response = seo_agent.handle(request("compare_competitors"))
    keyword_response = seo_agent.handle(request(
        "keyword_research", posts_csv_path=str(resolve_data_path(no_web_no_gsc, "posts_csv")), top_n=5))
    gsc_missing = seo_agent.handle(request(
        "search_console_performance", start_date="2026-11-01", end_date="2026-11-30"))
check("no Website and no GSC: Website reports not_configured while other SEO work continues",
      website_missing["data"]["setup_status"] == "not_configured"
      and presence_response["status"] == "success"
      and competitors_response["status"] in {"success", "escalated"}
      and keyword_response["status"] == ("escalated" if keyword_response["confidence"] < 0.6 else "success")
      and agent_error(gsc_missing)["setup_status"] == "not_configured")
check("GSC not configured: access_status explicitly reports not_checked",
      agent_error(gsc_missing).get("access_status") == "not_checked")
unknown_company_gsc = seo_agent.handle(request(
    "search_console_performance", company_id="no_such_company",
    start_date="2026-11-01", end_date="2026-11-30"))
check("GSC unknown company: early profile-resolution failure reports not_checked",
      agent_error(unknown_company_gsc).get("access_status") == "not_checked")

invalid_date_session = FakeGoogleSession("sc-domain:cafe.example")
with patch.object(seo_agent, "load_profile", return_value=with_website_and_gsc), patch.object(
    search_console, "authorized_session_for_profile", return_value=invalid_date_session
):
    invalid_date_gsc = seo_agent.handle(make_request(
        "seo", "search_console_performance", params={
            "company_id": "synthetic_cafe_test", "start_date": "not-a-date", "end_date": "2026-11-30",
        }))
check("GSC invalid date: validation stops before session use and reports not_checked",
      agent_error(invalid_date_gsc).get("access_status") == "not_checked"
      and not invalid_date_session.calls)
check("readiness responses retain the existing top-level response contract",
      validate_response(website_missing) == [] and validate_response(presence_response) == []
      and validate_response(gsc_missing) == [])


# Profile schema accepts an explicit company/property evidence link, but rejects mismatches.
synthetic_profile_path = Path(__file__).resolve().parents[1] / "marketpilot/data/businesses/synthetic_cafe_test.json"
synthetic_profile_raw = json.loads(synthetic_profile_path.read_text(encoding="utf-8"))
synthetic_profile_raw["search_console"].update({
    "enabled": True,
    "site_property": {"value": "sc-domain:cafe.example", "status": "verified",
                      "source": "Synthetic schema test evidence", "verified_at": "2026-12-10"},
    "credentials_ref": "synthetic-cafe/readonly",
    "credentials_owner_company_id": "synthetic_cafe_test",
    "company_property_relationship": {
        "value": {"company_id": "synthetic_cafe_test", "site_property": "sc-domain:cafe.example"},
        "status": "verified", "source": "Synthetic owner confirmation", "verified_at": "2026-12-10",
    },
})
valid_linked_profile = validate_profile(json.loads(json.dumps(synthetic_profile_raw)))
check("profile schema: verified property-company evidence is accepted without a Website URL",
      valid_linked_profile.website_url.value is None
      and valid_linked_profile.search_console["company_property_relationship"].verified_at == "2026-12-10")

for mutation in (
    lambda raw: raw["search_console"]["company_property_relationship"]["value"].update({"company_id": "lemon"}),
    lambda raw: raw["search_console"]["company_property_relationship"]["value"].update({"site_property": "sc-domain:other.example"}),
    lambda raw: raw["search_console"]["company_property_relationship"].update({"verified_at": None}),
    lambda raw: raw["search_console"].update({"credentials_owner_company_id": "lemon"}),
):
    raw = json.loads(json.dumps(synthetic_profile_raw))
    mutation(raw)
    try:
        validate_profile(raw)
        rejected = False
    except ProfileValidationError:
        rejected = True
    check("profile schema: rejects another company's ID/property and dated-evidence gaps", rejected)

enabled_without_property = json.loads(json.dumps(synthetic_profile_raw))
enabled_without_property["search_console"].update({
    "enabled": True,
    "site_property": {"value": None, "status": "unverified", "source": None, "verified_at": None},
    "credentials_ref": None,
    "credentials_owner_company_id": None,
})
enabled_without_property["search_console"].pop("company_property_relationship", None)
check("profile schema: incomplete enabled GSC config loads for a safe needs_setup response",
      validate_profile(enabled_without_property).search_console["enabled"] is True)


# 5. Cross-company property evidence is rejected before creating a session.
cross_company_property = profile_case(
    "synthetic_cafe_test", gsc_enabled=True, site_property="sc-domain:lemon.example",
    property_status="verified", credentials_ref="lemon/readonly", relationship_status="verified",
    relationship_company_id="lemon")
query_should_not_run = []
with patch.object(seo_agent, "load_profile", return_value=cross_company_property), patch.object(
    seo_agent, "query_search_analytics", side_effect=lambda *a, **k: query_should_not_run.append(k)
):
    cross_response = seo_agent.handle(request(
        "search_console_performance", start_date="2026-11-01", end_date="2026-11-30",
        site_url="sc-domain:cafe.example", credentials_ref="caller/override"))
check("cross-company property: selected profile relationship mismatch blocks query and ignores request overrides",
      agent_error(cross_response)["setup_status"] == "needs_setup"
      and agent_error(cross_response)["access_status"] == "not_checked"
      and not query_should_not_run
      and "caller/override" not in str(cross_response))


# 6. Missing or unresolvable credentials fail before any Google HTTP request.
missing_credentials = profile_case(
    "synthetic_cafe_test", gsc_enabled=True, site_property="sc-domain:cafe.example",
    property_status="verified", relationship_status="verified")
no_credential_session = []
with patch.object(seo_agent, "load_profile", return_value=missing_credentials), patch.object(
    seo_agent, "query_search_analytics", side_effect=AssertionError("must fail local readiness")
):
    missing_credentials_response = seo_agent.handle(request(
        "search_console_performance", start_date="2026-11-01", end_date="2026-11-30"))

valid_local_config = profile_case(
    "synthetic_cafe_test", gsc_enabled=True, site_property="sc-domain:cafe.example",
    property_status="verified", credentials_ref="invalid-provider:ref", relationship_status="verified")
with patch.object(seo_agent, "load_profile", return_value=valid_local_config), patch.object(
    search_console, "authorized_session_for_profile", side_effect=RuntimeError("private resolver detail")
):
    failed_resolution_response = seo_agent.handle(request(
        "search_console_performance", start_date="2026-11-01", end_date="2026-11-30"))
check("credentials: missing or unresolvable company ref returns needs_setup without HTTP or secret detail",
      agent_error(missing_credentials_response)["setup_status"] == "needs_setup"
      and agent_error(missing_credentials_response)["access_status"] == "not_checked"
      and agent_error(failed_resolution_response)["setup_status"] == "needs_setup"
      and agent_error(failed_resolution_response)["access_status"] == "not_checked"
      and "private resolver detail" not in str(failed_resolution_response))

wrong_credential_binding = profile_case(
    "synthetic_cafe_test", gsc_enabled=True, site_property="sc-domain:cafe.example",
    property_status="verified", credentials_ref="lemon/readonly", relationship_status="verified")
wrong_binding_settings = dict(wrong_credential_binding.search_console)
wrong_binding_settings["credentials_owner_company_id"] = "lemon"
wrong_credential_binding = replace(wrong_credential_binding, search_console=wrong_binding_settings)
with patch.object(seo_agent, "load_profile", return_value=wrong_credential_binding), patch.object(
    seo_agent, "query_search_analytics", side_effect=AssertionError("cross-company credential must not run")
):
    wrong_binding_response = seo_agent.handle(request(
        "search_console_performance", start_date="2026-11-01", end_date="2026-11-30"))
check("cross-company credentials: a credential reference bound to another company is rejected before query",
      agent_error(wrong_binding_response)["setup_status"] == "needs_setup")


# 7. Google access status is fresh per call, not cached as permanent verification.
session_access_changes = FakeGoogleSession("sc-domain:cafe.example", ["siteOwner", "siteUnverifiedUser"])
profile_for_access = profile_case(
    "synthetic_cafe_test", gsc_enabled=True, site_property="sc-domain:cafe.example",
    property_status="verified", credentials_ref="synthetic-cafe/readonly", relationship_status="verified")
with patch.object(seo_agent, "load_profile", return_value=profile_for_access), patch.object(
    search_console, "authorized_session_for_profile", return_value=session_access_changes
):
    first_access = seo_agent.handle(request(
        "search_console_performance", start_date="2026-11-01", end_date="2026-11-30"))
    second_access = seo_agent.handle(request(
        "search_console_performance", start_date="2026-11-01", end_date="2026-11-30"))
check("access expiry/change: each request rechecks Google permission and blocks analytics after revocation",
      first_access["data"]["google_account_access"]["access_checked_at"]
      and first_access["data"]["setup_status"] == "configured"
      and first_access["data"]["access_status"] == "unverified"
      and first_access["data"]["source_verified_by_google"] is False
      and agent_error(second_access)["setup_status"] == "configured"
      and agent_error(second_access)["access_status"] == "access_denied"
      and [call[0] for call in session_access_changes.calls] == ["GET", "POST", "GET"])


# Google error-state mapping: all calls remain offline and are scoped to the test profile.
class FailureSession:
    def __init__(self, get_response=None, post_response=None, *, get_error=None, post_error=None):
        self.get_response, self.post_response = get_response, post_response
        self.get_error, self.post_error = get_error, post_error
        self.calls = []

    def get(self, url, timeout):
        self.calls.append(("GET", url, timeout))
        if self.get_error:
            raise self.get_error
        return self.get_response

    def post(self, url, json, timeout):
        self.calls.append(("POST", url, json, timeout))
        if self.post_error:
            raise self.post_error
        return self.post_response


def run_failure_case(session):
    with patch.object(seo_agent, "load_profile", return_value=profile_for_access), patch.object(
        search_console, "authorized_session_for_profile", return_value=session
    ):
        return seo_agent.handle(request(
            "search_console_performance", start_date="2026-11-01", end_date="2026-11-30"))


preflight_403_session = FailureSession(get_response=FakeResponse(403, {"message": "sensitive"}))
preflight_403 = run_failure_case(preflight_403_session)
check("preflight 403: reports access_denied and blocks analytics while local setup remains configured",
      agent_error(preflight_403)["setup_status"] == "configured"
      and agent_error(preflight_403)["access_status"] == "access_denied"
      and agent_error(preflight_403).get("access_checked_at")
      and [call[0] for call in preflight_403_session.calls] == ["GET"]
      and "sensitive" not in str(preflight_403))

preflight_404_session = FailureSession(get_response=FakeResponse(404, {"message": "private"}))
preflight_404 = run_failure_case(preflight_404_session)
check("preflight 404: reports property_not_found without sending analytics",
      agent_error(preflight_404)["setup_status"] == "configured"
      and agent_error(preflight_404)["code"] == "GOOGLE_SEARCH_CONSOLE_PROPERTY_NOT_FOUND"
      and agent_error(preflight_404)["access_status"] == "property_not_found"
      and [call[0] for call in preflight_404_session.calls] == ["GET"]
      and "private" not in str(preflight_404))

preflight_timeout_session = FailureSession(get_error=TimeoutError("credential-bearing transport detail"))
preflight_timeout = run_failure_case(preflight_timeout_session)
check("preflight timeout: reports unknown access, a check timestamp, and no analytics or exception detail",
      agent_error(preflight_timeout)["setup_status"] == "configured"
      and agent_error(preflight_timeout)["access_status"] == "unknown"
      and agent_error(preflight_timeout).get("access_checked_at")
      and [call[0] for call in preflight_timeout_session.calls] == ["GET"]
      and "credential-bearing" not in str(preflight_timeout))

preflight_network_session = FailureSession(get_error=ConnectionError("secret network payload"))
preflight_network = run_failure_case(preflight_network_session)
check("preflight network failure: access remains unknown and error detail is sanitized",
      agent_error(preflight_network)["access_status"] == "unknown"
      and "secret network payload" not in str(preflight_network)
      and [call[0] for call in preflight_network_session.calls] == ["GET"])

successful_preflight = FakeResponse(200, {
    "siteUrl": "sc-domain:cafe.example", "permissionLevel": "siteOwner"})
post_403_session = FailureSession(
    get_response=successful_preflight, post_response=FakeResponse(403, {"message": "secret response"}))
post_403 = run_failure_case(post_403_session)
check("analytics 403 after successful preflight: access changes to access_denied and secrets stay hidden",
      agent_error(post_403)["setup_status"] == "configured"
      and agent_error(post_403)["access_status"] == "access_denied"
      and [call[0] for call in post_403_session.calls] == ["GET", "POST"]
      and "secret response" not in str(post_403))

post_404_session = FailureSession(
    get_response=successful_preflight, post_response=FakeResponse(404, {"message": "private response"}))
post_404 = run_failure_case(post_404_session)
check("analytics 404 after successful preflight: access reports property_not_found, not stale verified",
      agent_error(post_404)["setup_status"] == "configured"
      and agent_error(post_404)["code"] == "GOOGLE_SEARCH_CONSOLE_PROPERTY_NOT_FOUND"
      and agent_error(post_404)["access_status"] == "property_not_found"
      and [call[0] for call in post_404_session.calls] == ["GET", "POST"]
      and "private response" not in str(post_404))

post_network_session = FailureSession(
    get_response=successful_preflight, post_error=TimeoutError("secret read timeout"))
post_network = run_failure_case(post_network_session)
check("analytics timeout after preflight: response does not claim current access is verified",
      agent_error(post_network)["setup_status"] == "configured"
      and agent_error(post_network)["access_status"] == "unknown"
      and "secret read timeout" not in str(post_network))


failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
