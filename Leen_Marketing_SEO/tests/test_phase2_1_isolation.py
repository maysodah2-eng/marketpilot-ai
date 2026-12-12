"""Read-only regression checks for Phase 2.1 company data isolation fixes."""

from dataclasses import replace
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from marketpilot.agents.seo_agent import handle
from marketpilot.api import dispatch
from contract_v12_test_utils import agent_error
from marketpilot.contracts.common import make_request
from marketpilot.profiles import EvidenceValue, ProfileValidationError, load_profile, resolve_data_path
import marketpilot.profiles.loader as profile_loader
from marketpilot.tools.competitors import compare_competitors
from marketpilot.tools.captions import _APPROVED_SEO_KEYWORDS
from marketpilot.tools.keywords import SEED_KEYWORDS


checks = []


def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL") + "  " + name)


lemon = load_profile("lemon")
synthetic = load_profile("synthetic_cafe_test")
lemon_posts = resolve_data_path(lemon, "posts_csv")
synthetic_posts = resolve_data_path(synthetic, "posts_csv")
check("profiles: LeMoN and synthetic profiles resolve their existing data", lemon_posts.is_file() and synthetic_posts.is_file())

valid_lemon_posts = handle(make_request("seo", "keyword_research", params={"posts_csv_path": str(lemon_posts)}))
check("posts: legacy LeMoN path remains accepted with confidence-based status",
      "error" not in valid_lemon_posts["data"]
      and valid_lemon_posts["status"] == ("escalated" if valid_lemon_posts["confidence"] < 0.6 else "success"))
foreign_posts = handle(make_request("seo", "keyword_research", params={
    "company_id": "lemon", "posts_csv_path": str(synthetic_posts),
}))
check("posts: LeMoN cannot load the synthetic company's CSV", agent_error(foreign_posts).get("code") == "BAD_PARAM")
synthetic_with_lemon_posts = handle(make_request("seo", "keyword_research", params={
    "company_id": "synthetic_cafe_test", "posts_csv_path": str(lemon_posts),
}))
check("posts: synthetic company cannot load LeMoN's CSV", agent_error(synthetic_with_lemon_posts).get("code") == "BAD_PARAM")

legacy_faq = handle(make_request("seo", "digital_presence_audit", context={
    "top_questions": [{"topic": "location", "count": 12}],
}))
check("FAQ context: legacy unscoped LeMoN input remains accepted with a clear warning",
      legacy_faq["status"] == "success" and "assumed to belong to LeMoN" in legacy_faq["reply"])
scoped_lemon_faq = handle(make_request("seo", "digital_presence_audit", context={
    "company_id": "lemon", "top_questions": [{"topic": "location", "count": 12}],
}))
check("FAQ context: explicitly LeMoN-scoped input remains accepted", scoped_lemon_faq["status"] == "success")
foreign_lemon_faq = handle(make_request("seo", "digital_presence_audit", context={
    "company_id": "synthetic_cafe_test", "top_questions": [{"topic": "location", "count": 5}],
}))
check("FAQ context: foreign company context is rejected for LeMoN",
      agent_error(foreign_lemon_faq).get("code") == "BAD_PARAM")
unscoped_synthetic_faq = handle(make_request("seo", "digital_presence_audit",
    params={"company_id": "synthetic_cafe_test"},
    context={"top_questions": [{"topic": "location", "count": 5}]},
))
check("FAQ context: synthetic company still requires company_id",
      agent_error(unscoped_synthetic_faq).get("code") == "BAD_PARAM")

def with_source_path(profile, source_name, path):
    sources = {name: dict(value) for name, value in profile.data_sources.items()}
    sources[source_name]["path"] = str(path)
    return replace(profile, data_sources=sources)


lemon_competitors_path = resolve_data_path(lemon, "competitors_json")
synthetic_faq_path = resolve_data_path(synthetic, "faq_topic_counts")
try:
    resolve_data_path(with_source_path(synthetic, "competitors_json", lemon_competitors_path), "competitors_json")
    synthetic_cross_path_rejected = False
except ProfileValidationError:
    synthetic_cross_path_rejected = True
check("paths: synthetic profile cannot point at LeMoN competitor data", synthetic_cross_path_rejected)
try:
    resolve_data_path(with_source_path(lemon, "faq_topic_counts", synthetic_faq_path), "faq_topic_counts")
    lemon_cross_path_rejected = False
except ProfileValidationError:
    lemon_cross_path_rejected = True
check("paths: LeMoN profile cannot point at synthetic FAQ data", lemon_cross_path_rejected)
try:
    resolve_data_path(with_source_path(synthetic, "posts_csv", "../../data/foreign.csv"), "posts_csv")
    traversal_rejected = False
except ProfileValidationError:
    traversal_rejected = True
check("paths: project traversal remains rejected", traversal_rejected)

# Verify load_profile validates all configured sources, without changing either
# on-disk profile: substitute only the in-memory parsed profile for this check.
malformed_synthetic = with_source_path(synthetic, "competitors_json", lemon_competitors_path)
try:
    with patch.object(profile_loader, "validate_profile", return_value=malformed_synthetic):
        profile_loader.load_profile("synthetic_cafe_test")
    profile_reference_rejected = False
except ProfileValidationError:
    profile_reference_rejected = True
check("profiles: loading rejects a cross-company source reference", profile_reference_rejected)

# Supply synthetic dates in memory only. Statuses remain as configured, and
# missing dates stay missing; no business profile or data file is rewritten.
dated_facts = dict(lemon.facts)
date_by_fact = {
    "has_website": "2026-02-01",
    "google_business_profile": "2026-02-02",
    "google_rating": "2026-02-03",
    "google_reviews": "2026-02-04",
}
for key, checked_at in date_by_fact.items():
    evidence = dated_facts.get(key, EvidenceValue(
        value=None, status="unverified", source="synthetic unit-test evidence"
    ))
    dated_facts[key] = replace(evidence, verified_at=checked_at)
dated_instagram = replace(lemon.instagram_account, verified_at="2026-02-05")
dated_lemon = replace(lemon, facts=dated_facts, instagram_account=dated_instagram)
comparison = compare_competitors([{"name": "Audit fixture candidate"}], profile=dated_lemon)
company_channels = comparison["competitors"][0]["channel_comparisons"]
check("competitors: company-side source dates flow into channel comparisons",
      company_channels["has_website"]["company"]["checked_at"] == "2026-02-01"
      and company_channels["has_google_business_profile"]["company"]["checked_at"] == "2026-02-02"
      and company_channels["google_rating"]["company"]["checked_at"] == "2026-02-03"
      and company_channels["google_reviews"]["company"]["checked_at"] == "2026-02-04"
      and company_channels["instagram"]["company"]["checked_at"] == "2026-02-05")
check("competitors: existing evidence statuses remain intact",
      company_channels["has_website"]["company"]["status"] == "unverified"
      and company_channels["has_google_business_profile"]["company"]["status"] == "unverified"
      and company_channels["google_rating"]["company"]["status"] == "unverified")
plain_comparison = compare_competitors([{"name": "Audit fixture candidate"}], profile=lemon)
check("competitors: missing profile dates stay None", all(
    item["company"]["checked_at"] is None
    for item in plain_comparison["competitors"][0]["channel_comparisons"].values()
))

check("Marketing compatibility: exported SEO caption keywords remain tied to LeMoN",
      set(row[0] for row in SEED_KEYWORDS) == _APPROVED_SEO_KEYWORDS)

failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
