"""Phase 1 tests for validated business profiles and backward-compatible SEO resolution."""

from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from marketpilot.agents.seo_agent import handle
from contract_v12_test_utils import agent_error
from marketpilot.api import dispatch
from marketpilot.contracts.common import make_request
from marketpilot.profiles import (
    ProfileNotFoundError,
    ProfileValidationError,
    load_profile,
    resolve_company_id,
    resolve_data_path,
    validate_profile,
)


checks = []


def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL") + "  " + name)


profile_path = ROOT / "marketpilot" / "data" / "businesses" / "lemon.json"
raw = json.loads(profile_path.read_text(encoding="utf-8"))
profile = validate_profile(raw)

check("profile: validates the LeMoN profile and required business fields", profile.company_id == "lemon" and all(
    getattr(profile, name) is not None for name in (
        "business_name", "industry", "business_description", "products_services", "country",
        "target_market", "language", "instagram_account", "website_url", "competitors")))
check("profile: accepts all three evidence classes plus observed and unverified values",
      {"verified", "estimated", "unverified", "observed"}.issubset(
          {profile.language.status, profile.website_url.status, profile.business_name.status,
           *(fact.status for fact in profile.facts.values())}))
check("profile: preserves verified website absence and unverified Google Business Profile",
      profile.website_url.value is None and profile.website_url.status == "verified"
      and profile.facts["has_website"].value is False
      and profile.facts["has_website"].status == "verified"
      and profile.facts["google_business_profile"].status == "unverified")
check("profile: preserves the existing location pin source and value",
      profile.facts["bio_link_pin"].value["lat"] == 31.887819
      and "bio link on the Instagram page" in profile.facts["bio_link_pin"].source)
check("profile: does not fabricate verification dates", all(
    item.verified_at is None for item in profile.facts.values()))
check("profile: references existing posts, aggregate FAQ, and competitor files",
      all(resolve_data_path(profile, name).is_file() for name in
          ("posts_csv", "faq_topic_counts", "competitors_json")))
check("profile: keeps Search Console optional and unconfigured",
      profile.search_console["enabled"] is False and profile.search_console["site_property"].value is None
      and profile.search_console["credentials_ref"] is None)

bad_profiles = []
missing = deepcopy(raw)
missing.pop("industry")
bad_profiles.append(("missing required field", missing))
bad_status = deepcopy(raw)
bad_status["business_name"]["status"] = "confirmed_by_guess"
bad_profiles.append(("unsupported evidence status", bad_status))
bad_date = deepcopy(raw)
bad_date["facts"]["opening_hours"]["verified_at"] = "not-a-date"
bad_profiles.append(("invalid verification date", bad_date))
bad_source = deepcopy(raw)
bad_source["industry"]["source"] = None
bad_profiles.append(("verified value without a source", bad_source))
bad_path = deepcopy(raw)
bad_path["data_sources"]["posts_csv"]["path"] = "../../outside.csv"
bad_profiles.append(("data path traversal", bad_path))
bad_website = deepcopy(raw)
bad_website["website_url"].update(value="javascript:alert(1)", status="estimated", source="invalid fixture")
bad_profiles.append(("invalid website URL", bad_website))
bad_catalog = deepcopy(raw)
bad_catalog["products_services"]["value"] = ["not a product record"]
bad_profiles.append(("malformed product or service", bad_catalog))
for name, candidate in bad_profiles:
    try:
        validate_profile(candidate)
        rejected = False
    except ProfileValidationError:
        rejected = True
    check("profile validation: rejects " + name, rejected)

check("company resolution: omitted ID defaults to lemon", resolve_company_id() == "lemon")
check("company resolution: accepts explicit lemon ID", resolve_company_id("lemon") == "lemon")
try:
    resolve_company_id("../lemon")
    unsafe_id_rejected = False
except ProfileValidationError:
    unsafe_id_rejected = True
check("company resolution: rejects path-like IDs", unsafe_id_rejected)
try:
    load_profile("profile_that_does_not_exist")
    missing_profile_rejected = False
except ProfileNotFoundError:
    missing_profile_rejected = True
check("profile loader: reports a missing valid company profile", missing_profile_rejected)

base = make_request("seo", "digital_presence_audit", request_id="profile-compat")
explicit = make_request("seo", "digital_presence_audit", params={"company_id": "lemon"}, request_id="profile-compat")
check("backward compatibility: SEO handle defaults to LeMoN", handle(base) == handle(explicit))
check("backward compatibility: dispatcher keeps legacy requests working", dispatch(base) == dispatch(explicit))
unknown = make_request("seo", "digital_presence_audit", params={"company_id": "missing_business"})
check("company resolution: unknown profile returns a clear error", agent_error(handle(unknown)).get("code") == "UNKNOWN_COMPANY")
invalid = make_request("seo", "digital_presence_audit", params={"company_id": "../lemon"})
check("company resolution: invalid ID returns BAD_PARAM", agent_error(handle(invalid)).get("code") == "BAD_PARAM")

posts = resolve_data_path(profile, "posts_csv")
legacy_keyword_request = make_request("seo", "keyword_research", params={"posts_csv_path": str(posts)}, request_id="profile-keyword-compat")
explicit_keyword_request = make_request("seo", "keyword_research", params={"company_id": "lemon", "posts_csv_path": str(posts)}, request_id="profile-keyword-compat")
legacy_keyword = handle(legacy_keyword_request)
explicit_keyword = handle(explicit_keyword_request)
check("backward compatibility: keyword research without company_id remains unchanged",
      legacy_keyword["data"] == explicit_keyword["data"]
      and legacy_keyword.get("status") == explicit_keyword.get("status")
      and isinstance(legacy_keyword.get("confidence"), (int, float))
      and legacy_keyword["status"] == ("escalated" if legacy_keyword["confidence"] < 0.6 else "success"))
check("capabilities: advertises optional SEO company_id without adding a required field",
      all("company_id" in details["params"] and "optional" in details["params"]["company_id"]
          for details in __import__("marketpilot.api", fromlist=["CAPABILITIES"]).CAPABILITIES["seo"].values()))

failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
