"""Offline contract tests for the read-only Search Console adapter."""
from datetime import datetime, timezone
from dataclasses import replace
import os
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marketpilot.agents import seo_agent
from marketpilot.agents.seo_agent import handle
from marketpilot.api import CAPABILITIES
from marketpilot.contracts.common import make_request
from marketpilot.profiles import load_profile
from marketpilot.profiles import EvidenceValue
from marketpilot.tools.search_console import (
    SearchConsoleNotConfigured,
    SearchConsolePermissionError,
    query_search_analytics,
)


checks = []


def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL") + "  " + name)


gsc_capability = CAPABILITIES["seo"]["search_console_performance"]
check("GSC capability: Property is profile-scoped and site_url is not advertised as an input",
      "site_url" not in gsc_capability["params"]
      and "Company Profile" in gsc_capability["description"]
      and "ignored" in gsc_capability["description"])


class Response:
    def __init__(self, status, body=None, text=""):
        self.status_code, self.body, self.text = status, body, text

    def json(self):
        return self.body


class Session:
    def __init__(self, response):
        self.response, self.calls = response, []

    def post(self, url, json, timeout):
        self.calls.append((url, json, timeout))
        return self.response


site = "sc-domain:example.com"
fake = Session(Response(200, {"rows": [
    {"keys": ["bedroom furniture"], "clicks": 12, "impressions": 240, "ctr": 0.05, "position": 7.25},
    {"keys": ["corner sofa"], "clicks": 4, "impressions": 80, "ctr": 0.05, "position": 11.0},
]}))
result = query_search_analytics("2026-11-01", "2026-11-30", site_url=site, session=fake,
                                now=lambda: datetime(2026, 12, 9, tzinfo=timezone.utc))
url, payload, timeout = fake.calls[0]
check("GSC: uses the official read-only query endpoint with query dimension and final data", url.startswith("https://www.googleapis.com/webmasters/v3/sites/") and url.endswith("/searchAnalytics/query") and payload["dimensions"] == ["query"] and payload["dataState"] == "final")
check("GSC: sends the exact date range and bounded row limit", payload["startDate"] == "2026-11-01" and payload["endDate"] == "2026-11-30" and payload["rowLimit"] == 1000)
check("GSC: injected session returns metrics without claiming Live Verification", result["source_verified_by_google"] is False and result["access_status"] == "not_checked" and result["rows"][0] == {"query": "bedroom furniture", "clicks": 12.0, "impressions": 240.0, "ctr": 0.05, "ctr_percent": 5.0, "position": 7.25})
check("GSC: marks source, property, date timezone and observation date", result["site_property"] == site and result["date_range"]["api_date_timezone"] == "Pacific Time (PT)" and result["observed_at"] == "2026-12-09T00:00:00+00:00")

for args in [
    {"start_date": "2026-02-30", "end_date": "2026-03-01", "site_url": site},
    {"start_date": "2026-03-02", "end_date": "2026-03-01", "site_url": site},
    {"start_date": "2026-03-01", "end_date": "2026-03-02", "site_url": "bad property"},
    {"start_date": "2026-03-01", "end_date": "2026-03-02", "site_url": site, "row_limit": 25001},
    {"start_date": "2026-03-01", "end_date": "2026-03-02", "site_url": site, "search_type": "maps"},
]:
    try:
        query_search_analytics(**args)
        invalid_rejected = False
    except ValueError:
        invalid_rejected = True
    check("GSC: rejects invalid dates, properties, row limits and search types", invalid_rejected)

denied = Session(Response(403, text="sensitive server response"))
try:
    query_search_analytics("2026-11-01", "2026-11-30", site_url=site, session=denied)
    permission_message = ""
except SearchConsolePermissionError as exc:
    permission_message = str(exc)
check("GSC: reports permission issue without echoing response content", "read-only OAuth" in permission_message and "sensitive" not in permission_message)

old_site = os.environ.get("GOOGLE_SEARCH_CONSOLE_SITE_URL")
try:
    os.environ["GOOGLE_SEARCH_CONSOLE_SITE_URL"] = "sc-domain:global-fallback.invalid"
    try:
        query_search_analytics("2026-11-01", "2026-11-30")
        missing_config = False
    except SearchConsoleNotConfigured:
        missing_config = True
    check("GSC: global property environment fallback is rejected", missing_config)
    response = handle(make_request("seo", "search_console_performance", params={"start_date": "2026-11-01", "end_date": "2026-11-30"}))
    check("GSC: LeMoN legacy flag and global setting do not auto-enable the task",
          response["data"]["error"]["code"] == "GOOGLE_SEARCH_CONSOLE_NOT_CONFIGURED" and "rows" not in response)
finally:
    if old_site is None:
        os.environ.pop("GOOGLE_SEARCH_CONSOLE_SITE_URL", None)
    else:
        os.environ["GOOGLE_SEARCH_CONSOLE_SITE_URL"] = old_site


def configured_profile(profile, property_value, *, enabled=True, status="verified"):
    settings = dict(profile.search_console)
    settings["enabled"] = enabled
    settings["site_property"] = replace(
        settings["site_property"], value=property_value, status=status,
        source="Synthetic test profile only", verified_at="2026-12-10" if status == "verified" else None,
    )
    settings["company_property_relationship"] = EvidenceValue(
        value={"company_id": profile.company_id, "site_property": property_value},
        status="verified" if status == "verified" else "unverified",
        source="Synthetic test owner confirmation only",
        verified_at="2026-12-10" if status == "verified" else None,
    )
    settings["credentials_ref"] = "synthetic-test/readonly"
    settings["credentials_owner_company_id"] = profile.company_id
    return replace(profile, search_console=settings)


lemon_profile = configured_profile(load_profile("lemon"), "sc-domain:lemon-test.invalid")
cafe_profile = configured_profile(load_profile("synthetic_cafe_test"), "https://cafe-test.invalid/")
unverified_profile = configured_profile(
    load_profile("synthetic_cafe_test"), "https://unverified-cafe.invalid/", status="unverified")
disabled_profile = configured_profile(
    load_profile("synthetic_cafe_test"), "sc-domain:disabled-test.invalid", enabled=False)
profiles = {"lemon": lemon_profile, "synthetic_cafe_test": cafe_profile}
query_calls = []


def profile_resolver(company_id=None):
    return profiles[company_id or "lemon"]


def fake_query(start_date, end_date, **kwargs):
    query_calls.append(kwargs)
    return {"site_property": kwargs["site_url"], "rows": [], "completeness_note": "synthetic"}


with patch.object(seo_agent, "load_profile", side_effect=profile_resolver), patch.object(
    seo_agent, "query_search_analytics", side_effect=fake_query
):
    lemon_response = handle(make_request("seo", "search_console_performance", params={
        "company_id": "lemon", "start_date": "2026-11-01", "end_date": "2026-11-30",
        "site_url": "sc-domain:attacker-selected.invalid",
    }, context={"site_url": "https://context-selected.invalid/"}))
    cafe_response = handle(make_request("seo", "search_console_performance", params={
        "company_id": "synthetic_cafe_test", "start_date": "2026-11-01", "end_date": "2026-11-30",
        "site_url": "sc-domain:lemon-test.invalid",
    }, context={"site_url": "sc-domain:lemon-test.invalid"}))
check("GSC isolation: each company uses only its own verified profile property",
      [call["site_url"] for call in query_calls] == ["sc-domain:lemon-test.invalid", "https://cafe-test.invalid/"]
      and lemon_response["data"]["site_property"] == "sc-domain:lemon-test.invalid"
      and cafe_response["data"]["site_property"] == "https://cafe-test.invalid/")
check("GSC isolation: params and context cannot override LeMoN's profile property",
      all("attacker-selected" not in str(call) and "context-selected" not in str(call)
          for call in query_calls)
      and "attacker-selected" not in str(lemon_response)
      and "context-selected" not in str(lemon_response))

with patch.object(seo_agent, "load_profile", return_value=unverified_profile), patch.object(
    seo_agent, "query_search_analytics", side_effect=AssertionError("must not query")
):
    unverified_response = handle(make_request("seo", "search_console_performance", params={
        "company_id": "synthetic_cafe_test", "start_date": "2026-11-01", "end_date": "2026-11-30",
    }))
check("GSC configuration: enabled but unverified property is rejected before query",
      unverified_response.get("data", {}).get("error", {}).get("code") == "GOOGLE_SEARCH_CONSOLE_NOT_CONFIGURED")

with patch.object(seo_agent, "load_profile", return_value=disabled_profile), patch.object(
    seo_agent, "query_search_analytics", side_effect=AssertionError("must not query")
):
    disabled_response = handle(make_request("seo", "search_console_performance", params={
        "company_id": "synthetic_cafe_test", "start_date": "2026-11-01", "end_date": "2026-11-30",
    }))
check("GSC configuration: verified property is still rejected when GSC is disabled",
      disabled_response.get("data", {}).get("error", {}).get("code") == "GOOGLE_SEARCH_CONSOLE_NOT_CONFIGURED")

failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
