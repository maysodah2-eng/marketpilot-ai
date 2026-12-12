"""Offline coverage for dimensions, filters, paging, and optional GSC metrics."""
from datetime import datetime, timezone
from dataclasses import replace
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marketpilot.tools.search_console import SearchConsoleError, query_search_analytics
from marketpilot.agents import seo_agent
from marketpilot.api import CAPABILITIES
from marketpilot.contracts.common import make_request
from marketpilot.profiles import EvidenceValue, load_profile


checks = []


def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL") + "  " + name)


class Response:
    status_code = 200

    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


class Session:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, json, timeout):
        self.calls.append((url, json, timeout))
        response = self.responses.pop(0) if self.responses else Response({"rows": []})
        return response


def row(keys, *, position=5.5):
    result = {"keys": keys, "clicks": 3, "impressions": 20, "ctr": 0.15}
    if position is not None:
        result["position"] = position
    return result


def fetch(session, **kwargs):
    return query_search_analytics("2026-11-01", "2026-11-30", site_url="sc-domain:test.invalid",
                                  session=session, now=lambda: datetime(2026, 12, 10, tzinfo=timezone.utc), **kwargs)


multi = Session([Response({"rows": [row(["blue chair", "https://example.invalid/chair", "jor", "MOBILE", "2026-11-03"])]})])
multi_result = fetch(multi, dimensions=["query", "page", "country", "device", "date"])
check("dimensions: multiple requested keys map to named row fields in order",
      multi.calls[0][1]["dimensions"] == ["query", "page", "country", "device", "date"]
      and multi_result["rows"][0]["country"] == "jor" and multi_result["rows"][0]["date"] == "2026-11-03")

single = Session([Response({"rows": [row(["https://example.invalid/product"])]})])
single_result = fetch(single, dimensions=["page"])
check("dimensions: one non-query dimension works", single_result["rows"][0]["page"] == "https://example.invalid/product")

for invalid_dimensions in (["query", "query"], ["searchAppearance"], [], "query"):
    try:
        fetch(Session([]), dimensions=invalid_dimensions)
        rejected = False
    except ValueError:
        rejected = True
    check("dimensions: rejects unsupported, duplicate, empty, and malformed dimensions", rejected)

and_filters = [{"group_type": "and", "filters": [
    {"dimension": "query", "operator": "contains", "expression": "wood"},
    {"dimension": "device", "expression": "MOBILE"},
]}]
and_session = Session([Response({"rows": []})])
and_result = fetch(and_session, filters=and_filters)
check("filters: validated AND group maps to Google's request shape",
      and_session.calls[0][1]["dimensionFilterGroups"][0]["groupType"] == "and"
      and and_result["filters"][0]["group_type"] == "and")

multiple_groups = Session([Response({"rows": []})])
fetch(multiple_groups, filters=[
    {"group_type": "and", "filters": [{"dimension": "query", "expression": "chair"}]},
    {"group_type": "and", "filters": [{"dimension": "page", "operator": "contains", "expression": "/shop/"}]},
])
check("filters: separate Google filter groups are combined with AND",
      [group["groupType"] for group in multiple_groups.calls[0][1]["dimensionFilterGroups"]] == ["and", "and"])

or_filters = [{"group_type": "or", "filters": [
    {"dimension": "country", "expression": "JOR"},
    {"dimension": "country", "expression": "USA"},
]}]
or_session = Session([Response({"rows": []})])
fetch(or_session, filters=or_filters)
check("filters: country OR maps to Google's exact-value filterList",
      or_session.calls[0][1]["dimensionFilterGroups"][0]["filterLists"] ==
      [{"dimension": "country", "expressions": ["JOR", "USA"]}])

bad_filter_sets = [
    [{"group_type": "or", "filters": [{"dimension": "query", "expression": "a"},
                                         {"dimension": "query", "expression": "b"}]}],
    [{"filters": [{"dimension": "device", "operator": "contains", "expression": "MOBILE"}]}],
    [{"filters": [{"dimension": "device", "expression": "TV"}]}],
    [{"filters": [{"dimension": "country", "expression": "JO"}]}],
    [{"filters": [{"dimension": "query", "operator": "bogus", "expression": "x"}]}],
    [{"filters": [{"dimension": "query", "expression": ""}]}],
    [{"filters": [{"dimension": "query", "operator": "includingRegex", "expression": "("}]}],
    [{"filters": [{"dimension": "page", "operator": "includingRegex", "expression": "(?=private)"}]}],
    [{"group_type": "xor", "filters": [{"dimension": "query", "expression": "x"}]}],
    [{"group_type": [], "filters": [{"dimension": "query", "expression": "x"}]}],
    [{"filters": [{"dimension": [], "expression": "x"}]}],
]
for invalid_filters in bad_filter_sets:
    try:
        fetch(Session([]), filters=invalid_filters)
        rejected = False
    except ValueError:
        rejected = True
    check("filters: rejects unsupported OR, operators, dimensions values, and malformed input", rejected)

pagination = Session([
    Response({"rows": [row(["one"]), row(["two"])]}),
    Response({"rows": [row(["three"])]}),
])
page_result = fetch(pagination, row_limit=2, max_rows=10, max_pages=5)
check("pagination: fetches multiple pages until a short page and advances startRow",
      [call[1]["startRow"] for call in pagination.calls] == [0, 2]
      and [item["query"] for item in page_result["rows"]] == ["one", "two", "three"]
      and page_result["pagination_complete"] is True and page_result["pages_fetched"] == 2)

empty_page = Session([Response({"rows": [row(["one"]), row(["two"])]}), Response({"rows": []})])
empty_result = fetch(empty_page, row_limit=2, max_rows=8)
check("pagination: stops when an exact full page is followed by no rows",
      len(empty_page.calls) == 2 and empty_page.calls[1][1]["startRow"] == 2
      and empty_result["pagination_complete"] is True)

row_cap = Session([Response({"rows": [row(["one"]), row(["two"])]}),
                   Response({"rows": [row(["three"])]})])
row_cap_result = fetch(row_cap, row_limit=2, max_rows=3)
check("pagination: respects a non-page-aligned row cap",
      [call[1]["rowLimit"] for call in row_cap.calls] == [2, 1]
      and len(row_cap_result["rows"]) == 3 and row_cap_result["pagination_complete"] is False)

page_cap = Session([Response({"rows": [row(["one"])]}), Response({"rows": [row(["two"])]})])
page_cap_result = fetch(page_cap, row_limit=1, max_rows=10, max_pages=2)
check("pagination: respects page cap without unbounded requests",
      len(page_cap.calls) == 2 and page_cap_result["pagination_complete"] is False)

for invalid_limits in ({"max_rows": 0}, {"max_rows": 50001}, {"max_pages": 0}, {"max_pages": 51}):
    try:
        fetch(Session([]), **invalid_limits)
        rejected = False
    except ValueError:
        rejected = True
    check("pagination: rejects row/page limits outside the configured bounds", rejected)

repeat = Session([Response({"rows": [row(["same"])]}), Response({"rows": [row(["same"])]})])
try:
    fetch(repeat, row_limit=1, max_rows=5)
    duplicate_rejected = False
except SearchConsoleError as exc:
    duplicate_rejected = "repeated a dimension row" in str(exc) and "same" not in str(exc)
check("pagination: repeated page rows are rejected without echoing row data", duplicate_rejected and len(repeat.calls) == 2)

later_failure = Session([Response({"rows": [row(["first"])]}), Response({"rows": []})])
later_failure.responses[1].status_code = 503
try:
    fetch(later_failure, row_limit=1, max_rows=5)
    safe_error = False
except SearchConsoleError as exc:
    safe_error = "page 2" in str(exc) and "no partial results" in str(exc)
check("pagination: later-page Google errors fail safely without partial output", safe_error)

discover_session = Session([Response({"rows": [row(["story"], position=None)]})])
discover_result = fetch(discover_session, search_type="discover", dimensions=["query"])
check("metrics: Discover response without position has no fabricated position value",
      "position" not in discover_result["rows"][0]
      and discover_result["position_available"] is False
      and discover_result["position_coverage"] == "unavailable"
      and "position" not in discover_result["available_metrics"])

missing_web_position = Session([Response({"rows": [row(["term"], position=None)]})])
missing_position_result = fetch(missing_web_position)
check("metrics: missing position in an otherwise supported response stays absent",
      "position" not in missing_position_result["rows"][0]
      and missing_position_result["position_available"] is False
      and missing_position_result["position_coverage"] == "unavailable")

google_news_session = Session([Response({"rows": [row(["headline"], position=None)]})])
google_news_result = fetch(google_news_session, search_type="googleNews")
check("metrics: Google News position stays unavailable without a fabricated value",
      "position" not in google_news_result["rows"][0]
      and google_news_result["position_coverage"] == "unavailable")

capability = CAPABILITIES["seo"]["search_console_performance"]
check("API capability: advertises supported dimensions, filter logic, and bounded pagination",
      "dimensions" in capability["params"] and "filters" in capability["params"]
      and "max_rows" in capability["params"] and "max_pages" in capability["params"]
      and "OR is limited" in capability["description"])

profile = load_profile("lemon")
settings = dict(profile.search_console)
settings["enabled"] = True
settings["site_property"] = replace(settings["site_property"], value="sc-domain:phase44-test.invalid",
                                     status="verified", source="synthetic offline fixture",
                                     verified_at="2026-12-10")
settings["credentials_ref"] = "synthetic-expansion-test/readonly"
settings["credentials_owner_company_id"] = profile.company_id
settings["company_property_relationship"] = EvidenceValue(
    value={"company_id": profile.company_id, "site_property": "sc-domain:phase44-test.invalid"},
    status="verified", source="synthetic offline owner confirmation", verified_at="2026-12-10")
profile = replace(profile, search_console=settings)
agent_calls = []


def fake_agent_query(start_date, end_date, **kwargs):
    agent_calls.append(kwargs)
    return {"rows": [], "completeness_note": "offline fixture",
            "source_verified_by_google": False, "pagination_complete": True}


requested_dimensions = ["page", "device"]
requested_filters = [{"group_type": "and", "filters": [
    {"dimension": "device", "expression": "MOBILE"},
]}]
with patch.object(seo_agent, "load_profile", return_value=profile), patch.object(
    seo_agent, "query_search_analytics", side_effect=fake_agent_query
):
    agent_response = seo_agent.handle(make_request("seo", "search_console_performance", params={
        "start_date": "2026-11-01", "end_date": "2026-11-30", "dimensions": requested_dimensions,
        "filters": requested_filters, "row_limit": 7, "max_rows": 14, "max_pages": 2,
        "site_url": "sc-domain:caller-override.invalid",
    }))
check("SEO integration: passes new analysis options while retaining profile-only property resolution",
      agent_response["status"] == "escalated" and agent_response["confidence"] < 0.6
      and agent_response["data"]["source_verified_by_google"] is False and len(agent_calls) == 1
      and agent_calls[0]["dimensions"] == requested_dimensions
      and agent_calls[0]["filters"] == requested_filters
      and agent_calls[0]["max_rows"] == 14 and agent_calls[0]["max_pages"] == 2
      and agent_calls[0]["site_url"] == "sc-domain:phase44-test.invalid")

failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
