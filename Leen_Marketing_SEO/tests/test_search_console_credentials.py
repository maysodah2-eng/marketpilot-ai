"""Offline tests for company-scoped GSC credentials and response isolation."""

from dataclasses import replace
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from marketpilot.agents import seo_agent
from marketpilot.contracts.common import make_request
from marketpilot.profiles import EvidenceValue, load_profile
from marketpilot.tools import gsc_credentials, search_console
from marketpilot.tools.gsc_credentials import (
    CredentialProviderError,
    GSC_READONLY_SCOPE,
    SERVICE_ACCOUNT_FILE_PREFIX,
    authorized_session_for_profile,
)


checks = []


def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL") + "  " + name)


class FakeCredentials:
    def __init__(self, identity):
        self.identity = identity
        self.token = "fake-token-must-not-escape"


class FakeResponse:
    status_code = 200

    @staticmethod
    def json():
        return {"rows": [{"keys": ["synthetic query"], "clicks": 1,
                          "impressions": 2, "ctr": 0.5, "position": 3}]}


class FakeAccessResponse:
    status_code = 200

    def __init__(self, site_property, permission_level="siteOwner"):
        self.site_property = site_property
        self.permission_level = permission_level

    def json(self):
        return {"siteUrl": self.site_property, "permissionLevel": self.permission_level}


class FakeSession:
    def __init__(self, identity=None, site_property="sc-domain:lemon-test.invalid"):
        self.identity = identity
        self.site_property = site_property
        self.calls = []

    def get(self, url, timeout):
        self.calls.append((url, None, timeout))
        return FakeAccessResponse(self.site_property)

    def post(self, url, json, timeout):
        self.calls.append((url, json, timeout))
        return FakeResponse()


def company_profile(company_id, credentials_ref, property_value):
    profile = load_profile(company_id)
    settings = dict(profile.search_console)
    property_evidence = replace(
        settings["site_property"], value=property_value, status="verified",
        source="Synthetic test profile only", verified_at="2026-12-10",
    )
    settings.update({"enabled": True, "site_property": property_evidence,
                     "credentials_ref": credentials_ref,
                     "credentials_owner_company_id": company_id if credentials_ref else None,
                     "company_property_relationship": EvidenceValue(
                         value={"company_id": company_id, "site_property": property_value},
                         status="verified", source="Synthetic test owner confirmation only",
                         verified_at="2026-12-10")})
    return replace(profile, search_console=settings)


adc_profile = company_profile("lemon", "adc", "sc-domain:lemon-test.invalid")
adc_calls = []
adc_session = authorized_session_for_profile(
    adc_profile,
    adc_factory=lambda scopes: (adc_calls.append(list(scopes)) or FakeCredentials("explicit-adc"), None),
    session_factory=lambda credentials: FakeSession(credentials.identity),
)
check("provider: explicit ADC uses only the read-only scope and returns an authorized session",
      adc_calls == [[GSC_READONLY_SCOPE]] and adc_session.identity == "explicit-adc")

missing_ref_profile = company_profile("lemon", None, "sc-domain:lemon-test.invalid")
adc_unexpectedly_called = []
try:
    authorized_session_for_profile(
        missing_ref_profile,
        adc_factory=lambda scopes: adc_unexpectedly_called.append(scopes),
        session_factory=lambda credentials: FakeSession(credentials.identity),
    )
    missing_ref_rejected = False
except CredentialProviderError:
    missing_ref_rejected = True
check("provider: missing credentials_ref is rejected before credential resolution",
      missing_ref_rejected and not adc_unexpectedly_called)

try:
    authorized_session_for_profile(
        adc_profile,
        adc_factory=lambda scopes: (_ for _ in ()).throw(RuntimeError("secret-token-value")),
        session_factory=lambda credentials: FakeSession(credentials.identity),
    )
    resolver_failure_sanitized = False
except CredentialProviderError as exc:
    resolver_failure_sanitized = "secret-token-value" not in str(exc)
check("provider: resolver failures are sanitized", resolver_failure_sanitized)

try:
    authorized_session_for_profile(
        company_profile("lemon", "unknown-provider:secret", "sc-domain:lemon-test.invalid"),
        session_factory=lambda credentials: FakeSession(credentials.identity),
    )
    unknown_ref_rejected = False
except CredentialProviderError as exc:
    unknown_ref_rejected = "secret" not in str(exc)
check("provider: unknown credential reference types fail safely", unknown_ref_rejected)

with tempfile.TemporaryDirectory(prefix="marketpilot-gsc-fake-") as temporary:
    base = Path(temporary)
    service_calls = []

    def fake_service_account_factory(path, scopes):
        service_calls.append((Path(path), list(scopes)))
        return FakeCredentials(Path(path).stem)

    def fake_session_factory(credentials):
        return FakeSession(credentials.identity)

    lemon_key = base / "lemon-fake.json"
    cafe_key = base / "cafe-fake.json"
    lemon_key.write_text("{}", encoding="utf-8")
    cafe_key.write_text("{}", encoding="utf-8")
    lemon_key.chmod(0o600)
    cafe_key.chmod(0o600)
    lemon_profile = company_profile("lemon", SERVICE_ACCOUNT_FILE_PREFIX + str(lemon_key),
                                    "sc-domain:lemon-test.invalid")
    cafe_profile = company_profile("synthetic_cafe_test", SERVICE_ACCOUNT_FILE_PREFIX + str(cafe_key),
                                   "https://cafe-test.invalid/")
    lemon_session = authorized_session_for_profile(
        lemon_profile, service_account_factory=fake_service_account_factory,
        session_factory=fake_session_factory)
    cafe_session = authorized_session_for_profile(
        cafe_profile, service_account_factory=fake_service_account_factory,
        session_factory=fake_session_factory)
    check("provider isolation: distinct company references resolve distinct identities",
          [call[0] for call in service_calls] == [lemon_key.resolve(), cafe_key.resolve()]
          and all(call[1] == [GSC_READONLY_SCOPE] for call in service_calls)
          and lemon_session.identity == "lemon-fake"
          and cafe_session.identity == "cafe-fake")

api_profile = company_profile("lemon", "adc", "sc-domain:lemon-test.invalid")
api_profile_session = FakeSession("private-credential-identity")
provider_refs = []


def fake_profile_session(profile):
    provider_refs.append(profile.search_console["credentials_ref"])
    return api_profile_session


with patch.object(seo_agent, "load_profile", return_value=api_profile), patch.object(
    search_console, "authorized_session_for_profile", side_effect=fake_profile_session
):
    api_response = seo_agent.handle(make_request(
        "seo", "search_console_performance",
        params={"company_id": "lemon", "start_date": "2026-11-01", "end_date": "2026-11-30",
                "credentials_ref": "request-credential-override", "site_url": "sc-domain:attacker.invalid"},
        context={"credentials_ref": "context-credential-override"},
    ))
check("API isolation: request params/context cannot change credentials_ref or property",
      api_response["status"] == "escalated" and api_response["confidence"] < 0.6
      and provider_refs == ["adc"]
      and api_response["data"]["site_property"] == "sc-domain:lemon-test.invalid"
      and "request-credential-override" not in str(api_response)
      and "context-credential-override" not in str(api_response))
check("API secrecy: credential tokens and identity never appear in response",
      "fake-token-must-not-escape" not in str(api_response)
      and "private-credential-identity" not in str(api_response))

missing_api_profile = company_profile("lemon", None, "sc-domain:lemon-test.invalid")
http_calls = []
authorized_session_calls = []
unexpected_sessions = []


def should_not_build_session(credentials):
    authorized_session_calls.append(credentials)
    session = FakeSession()
    unexpected_sessions.append(session)
    return session


with patch.object(seo_agent, "load_profile", return_value=missing_api_profile), patch.object(
    gsc_credentials, "AuthorizedSession", side_effect=should_not_build_session
):
    missing_api_response = seo_agent.handle(make_request(
        "seo", "search_console_performance",
        params={"company_id": "lemon", "start_date": "2026-11-01", "end_date": "2026-11-30"},
    ))
check("API safety: absent credential reference fails before AuthorizedSession or HTTP",
      missing_api_response.get("data", {}).get("error", {}).get("code") == "GOOGLE_SEARCH_CONSOLE_NOT_CONFIGURED"
      and not authorized_session_calls and not http_calls
      and all(not session.calls for session in unexpected_sessions))

failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
