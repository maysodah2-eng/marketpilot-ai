"""Phase 3.1 tests: website task registration and profile-only resolution."""

from dataclasses import replace
from pathlib import Path
import sys
from urllib.parse import urlsplit
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from marketpilot.agents import seo_agent
from marketpilot.api import CAPABILITIES, dispatch
from marketpilot.contracts.common import make_request
from contract_v12_test_utils import validate_agent_response as validate_response
from marketpilot.profiles import EvidenceValue, load_profile
from marketpilot.tools.website_seo import resolve_profile_website


checks = []


def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL") + "  " + name)


check("task registration: website_seo is a supported SEO task", "website_seo" in seo_agent.SUPPORTED_TASKS)
capability = CAPABILITIES["seo"].get("website_seo", {})
check("capability: website_seo is advertised with optional company_id",
      "company_id" in capability.get("params", {})
      and "optional" in capability.get("params", {}).get("company_id", "")
      and capability.get("requires_approval") is False)
description = capability.get("description", "")
check("capability: description reflects verified-profile fetch and owner-confirmation gate",
      "Fetches the homepage" in description
      and "verified website URL" in description
      and "without fetching" in description)

lemon = load_profile("lemon")
synthetic = load_profile("synthetic_cafe_test")
missing_response = dispatch(make_request("seo", "website_seo"))
check("confirmed missing URL: LeMoN is not applicable and does not fetch",
      missing_response["status"] == "success"
      and missing_response["data"]["company_id"] == "lemon"
      and missing_response["data"]["website_url"] is None
      and missing_response["data"]["website_url_status"] == "verified"
      and missing_response["data"]["audit_status"] == "not_applicable"
      and missing_response["data"]["owner_confirmation_required"] is False
      and missing_response["data"]["fetch_performed"] is False)
check("missing URL: response retains the existing response contract",
      validate_response(missing_response) == [])

unverified_url = replace(
    synthetic.website_url,
    value="https://unverified-synthetic.example",
    status="unverified",
    source="Synthetic in-memory fixture only",
)
unverified_profile = replace(synthetic, website_url=unverified_url)
unverified_result = resolve_profile_website(unverified_profile)
check("unverified URL: retains its status and requires owner confirmation",
      unverified_result["website_url"] == "https://unverified-synthetic.example"
      and unverified_result["website_url_status"] == "unverified"
      and unverified_result["owner_confirmation_required"] is True
      and unverified_result["fetch_performed"] is False)

source_cases = [
    "https://evidence.example/source-path?ref=ordinary-token",
    "https://user:secret-token@evidence.example/path?token=secret-query",
    "internal owner evidence record #42",
]
safe_source_results = [resolve_profile_website(replace(synthetic, website_url=replace(
    unverified_url, status="verified", verified_at="2026-01-02", source=source)))
    for source in source_cases]
check("source provenance: URL and token sources become a safe profile-field reference",
      all(result["website_url_source"] == "company_profile.website_url"
          and result["website_url_status"] == "verified"
          and result["website_url_verified_at"] == "2026-01-02"
          for result in safe_source_results)
      and all(secret not in str(result["website_url_source"])
              for result, secret in zip(safe_source_results, ("source-path", "secret-token", "owner evidence"))))

lemon_url = replace(lemon.website_url, value="https://lemon-profile-fixture.example",
                    status="verified", source="Synthetic test evidence only")
synthetic_url = replace(synthetic.website_url, value="https://cafe-profile-fixture.example",
                        status="verified", source="Synthetic test evidence only")
profiles = {
    "lemon": replace(lemon, website_url=lemon_url),
    "synthetic_cafe_test": replace(synthetic, website_url=synthetic_url),
}
requested_company_ids = []


def profile_for(company_id=None):
    selected_id = company_id or "lemon"
    requested_company_ids.append(selected_id)
    return profiles[selected_id]


def fake_audit(profile):
    resolved = resolve_profile_website(profile)
    parsed = urlsplit(resolved["website_url"])
    origin = f"{parsed.scheme}://{parsed.netloc}"
    return {
        **resolved,
        "website_url": origin,
        "audit_status": "observed",
        "observed_at": "2026-01-01T00:00:00+00:00",
        "http_status": 200,
        "response_headers": {},
        "findings": {
            key: {"status": "observed", "value": None, "source_url": origin}
            for key in seo_agent._WEBSITE_FINDINGS
        },
        "fetch_performed": True,
        "measurement_scope": "Synthetic fake response; no website was contacted.",
    }


with patch.object(seo_agent, "load_profile", side_effect=profile_for), patch.object(
    seo_agent, "audit_profile_website", side_effect=fake_audit
):
    lemon_result = dispatch(make_request("seo", "website_seo", params={
        "company_id": "lemon", "website_url": "https://cafe-profile-fixture.example/secret-path",
    }, context={"website_url": "https://cafe-profile-fixture.example/context-secret"}))
    synthetic_result = dispatch(make_request("seo", "website_seo", params={
        "company_id": "synthetic_cafe_test", "website_url": "https://lemon-profile-fixture.example/other-company-path",
    }, context={"website_url": "https://lemon-profile-fixture.example/context-other-company"}))

check("company isolation: each request resolves only its selected profile URL",
      requested_company_ids == ["lemon", "synthetic_cafe_test"]
      and lemon_result["data"]["website_url"] == "https://lemon-profile-fixture.example"
      and synthetic_result["data"]["website_url"] == "https://cafe-profile-fixture.example"
      and lemon_result["data"]["company_id"] == "lemon"
      and synthetic_result["data"]["company_id"] == "synthetic_cafe_test")
check("profile source of truth: other-company URLs in params and context are ignored",
      lemon_result["data"]["website_url"] != "https://cafe-profile-fixture.example"
      and synthetic_result["data"]["website_url"] != "https://lemon-profile-fixture.example"
      and "secret-path" not in str(lemon_result) and "context-secret" not in str(lemon_result)
      and "other-company-path" not in str(synthetic_result)
      and "context-other-company" not in str(synthetic_result))
check("verified URL: only the injected fake fetch result is returned",
      lemon_result["status"] == "success"
      and lemon_result["data"]["resolution_status"] == "verified_target_ready"
      and lemon_result["data"]["owner_confirmation_required"] is False
      and lemon_result["data"]["fetch_performed"] is True
      and lemon_result["data"]["measurement_scope"].startswith("Synthetic fake response"))

failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
