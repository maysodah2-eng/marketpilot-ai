"""Focused standalone checks for Phase 2 SEO reliability changes."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
from marketpilot.agents.seo_agent import handle
from contract_v12_test_utils import agent_error
from marketpilot.contracts.common import make_request
from marketpilot.tools.competitors import compare_competitors
from marketpilot.tools.keywords import keyword_coverage, research_keywords
from marketpilot.tools.presence import digital_presence_audit


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    assert condition, name


audit = handle(make_request("seo", "digital_presence_audit"))
facts = audit["data"]["facts"]["google_business_profile"]
gbp = audit["data"]["checklist"][0]
check("presence: reported GBP value is explicitly unverified", facts["value"] is False and facts["verified"] is False and facts["verification_status"] == "unverified")
check("presence: unverified GBP is unknown, not missing", gbp["status"] == "unknown" and gbp["owner_input_needed"] is True)
check("presence: recommendation says verify before creating", "Verify whether" in gbp["title"] and "not checked on Google" in gbp["why"])
check("presence: does not claim no profile exists", "No profile exists today" not in gbp["why"])
check("presence: source stays attached to the GBP status", facts["source"] in gbp["source"])
website = audit["data"]["facts"]["has_website"]
check("presence: LeMoN website absence is owner-confirmed", website["value"] is False and website["verified"] is True and website["verification_status"] == "verified")
services = next(item for item in audit["data"]["checklist"] if item["id"] == "services_list")
check("presence: service listing requires owner confirmation", services["owner_input_needed"] is True and services["status"] == "needs_owner")
check("presence: audit does not propose unconfirmed tailor-made service", "tailor-made service" not in services["title"])
bio = next(item for item in audit["data"]["checklist"] if item["id"] == "bio_link")
check("presence: unconfirmed bio location pin remains unknown independently of website status", bio["status"] == "unknown" and bio["owner_input_needed"] is True and "store location" in bio["title"].lower())

website_plan = next(item for item in audit["data"]["checklist"] if item["id"] == "website_plan")
check("presence: website plan asks about future owner preference", website_plan["status"] == "needs_owner" and website_plan["owner_input_needed"] is True and "future" in website_plan["title"].lower() and "confirmed that no website currently exists" in website_plan["why"])


valid_location = handle(make_request("seo", "digital_presence_audit", context={
    "top_questions": [{"topic": "store_information", "count": 21}],
}))
check("context: accepts a non-negative location count", valid_location["data"]["facts"]["location_question_count"]["value"] == 21)
invalid_contexts = [
    "location",
    [None],
    [{"topic": "location"}],
    [{"topic": "location", "count": -1}],
    [{"topic": "location", "count": True}],
    [{"topic": "location", "count": "21"}],
    [{"topic": "location", "count": 1}, {"topic": "store_information", "count": 2}],
]
for i, questions in enumerate(invalid_contexts):
    response = handle(make_request("seo", "digital_presence_audit", context={"top_questions": questions}))
    check(f"context: rejects malformed top_questions case {i + 1}", response["status"] == "error" and agent_error(response)["code"] == "BAD_PARAM")
for bad_count in (True, -1, 1.5, "21"):
    try:
        digital_presence_audit(location_question_count=bad_count)
        rejected = False
    except ValueError:
        rejected = True
    check(f"presence tool: rejects invalid location count {bad_count!r}", rejected)


default_competitors = handle(make_request("seo", "compare_competitors"))["data"]
candidate = default_competitors["competitors"][0]
check("competitors: preserves directory source", candidate["directory_source"] == "arabplaces.com, Amman bedroom-furniture list")
check("competitors: preserves historical rationale but does not adopt it as a ranking", bool(candidate["historical_selection_rationale"]) and "no competitor strength ranking" in candidate["selection_rationale"])
check("competitors: exposes owner verification status", candidate["confirmed_by_owner"] is False and candidate["verification_status"] == "not_owner_confirmed")
check("competitors: default candidate is pending, with no fabricated verification dates", candidate["selection_status"] == "pending_owner_confirmation" and all(v["checked_at"] is None for v in candidate["field_provenance"].values()))
check("competitors: directory review figure keeps its source but is not treated as current verification", candidate["field_provenance"]["directory_reviews"]["source"] == candidate["directory_source"] and candidate["field_provenance"]["directory_reviews"]["status"] == "unverified_or_missing_source_date")
check("competitors: channel comparisons state when LeMoN-side data is unavailable", set(candidate["channel_comparisons"]) == {"instagram", "has_website", "has_google_business_profile", "google_rating", "google_reviews"} and all(not row["comparable"] for row in candidate["channel_comparisons"].values()))
check("competitors: review counts are not a selection or strength score", "not used to select or rank" in default_competitors["selection_method"])
check("competitors: relevance is limited to supplied segment overlap and local market stays unknown", candidate["relevance_assessment"]["product_segment"]["status"] == "matches_confirmed_product_category" and candidate["relevance_assessment"]["local_market"] == "unknown_until_LeMoN_store_area_is_owner_confirmed")
check("competitors: LeMoN Google profile remains unverified", default_competitors["lemon"]["has_google_business_profile"] is None and default_competitors["lemon"]["google_business_profile_verified"] is False)
check("competitors: review comparison does not assert LeMoN has no profile", not any("LeMoN has no Google profile" in gap for gap in default_competitors["gaps"]))
check("competitors: LeMoN website absence is owner-confirmed", default_competitors["lemon"]["has_website"] is False and default_competitors["lemon"]["has_website_verified"] is True and default_competitors["lemon"]["has_website_status"] == "verified")

good = [{"name": "Candidate", "area": "Amman", "segment": "bedroom furniture", "instagram": "candidate_jo", "has_website": True,
         "has_google_business_profile": True,
         "google_rating": 4.5, "google_reviews": 120, "directory_source": "owner supplied",
         "selected_by": "owner supplied list", "confirmed_by_owner": True,
         "field_evidence": {
             "area": {"source": "https://directory.example/area", "source_type": "reliable_directory", "checked_at": "2026-12-09", "verified": True},
             "segment": {"source": "https://directory.example/segment", "source_type": "reliable_directory", "checked_at": "2026-12-09", "verified": True},
             "instagram": {"source": "https://instagram.com/candidate_jo", "source_type": "official_social_profile", "checked_at": "2026-12-09", "verified": True},
             "has_website": {"source": "https://candidate.example", "source_type": "official_website", "checked_at": "2026-12-09", "verified": True},
             "has_google_business_profile": {"source": "https://maps.google.com/?cid=example", "source_type": "google_business_profile", "checked_at": "2026-12-09", "verified": True},
             "google_rating": {"source": "https://maps.google.com/?cid=example", "source_type": "google_business_profile", "checked_at": "2026-12-09", "verified": True},
             "google_reviews": {"source": "https://maps.google.com/?cid=example", "source_type": "google_business_profile", "checked_at": "2026-12-09", "verified": True},
         }}]
good_result = compare_competitors(good)
check("competitors: accepts well-typed records", good_result["competitors"][0]["verification_status"] == "owner_confirmed")
check("competitors: dated fields do not produce a comparison before LeMoN's market is confirmed",
      not good_result["gaps"] and good_result["competitors"][0]["selection_status"] == "pending_market_relevance_confirmation")
check("competitors: supplied ratings remain side by side, not a strength ranking", good_result["competitors"][0]["channel_comparisons"]["google_rating"]["candidate"]["value"] == 4.5 and good_result["competitors"][0]["channel_comparisons"]["google_rating"]["lemon"]["status"] == "not_provided" and not good_result["competitors"][0]["channel_comparisons"]["google_rating"]["comparable"])
bad_records = [
    [], "not-a-list", [None], [{"name": 7}], [{"name": "  "}],
    [{"name": "A"}, {"name": "a"}], [{"name": "A", "has_website": "yes"}],
    [{"name": "A", "google_rating": 5.1}], [{"name": "A", "google_rating": float("nan")}],
    [{"name": "A", "google_reviews": -1}], [{"name": "A", "google_reviews": 2.5}],
    [{"name": "A", "directory_reviews": True}], [{"name": "A", "directory_source": 2}],
    [{"name": "A", "confirmed_by_owner": "true"}],
    [{"name": "A", "has_google_business_profile": "yes"}],
    [{"name": "A", "field_verified_at": {"instagram": "yesterday"}}],
    [{"name": "A", "field_evidence": {"google_rating": {"source": "https://example.com", "source_type": "reliable_directory", "checked_at": "2026-12-09", "verified": True}}}],
]
for i, competitors in enumerate(bad_records):
    response = handle(make_request("seo", "compare_competitors", params={"competitors": competitors}))
    check(f"competitors: rejects malformed input case {i + 1}", response["status"] == "error" and agent_error(response)["code"] == "BAD_PARAM")


posts = pd.DataFrame([
    {"caption": "سريري هنا", "hashtags": "", "views": 100, "eng_rate": 2.0},
    {"caption": "السرير موجود", "hashtags": "", "views": 300, "eng_rate": 4.0},
    {"caption": "", "hashtags": "#غرف_نوم", "views": 500, "eng_rate": 6.0},
])
coverage = {row["keyword"]: row for row in keyword_coverage(posts)}
midword_only = keyword_coverage(posts.iloc[[0]])
article_only = keyword_coverage(posts.iloc[[1]])
check("keywords: avoids a mid-word substring match", next(r for r in midword_only if r["keyword"] == "سرير / تخت")["posts_mentioning"] == 0)
check("keywords: matches a complete Arabic word with the definite article", next(r for r in article_only if r["keyword"] == "سرير / تخت")["posts_mentioning"] == 1)
check("keywords: recognizes phrase hashtags separated by underscores", coverage["غرف نوم"]["posts_mentioning"] == 1)
result = research_keywords(posts)
scope = result["measurement_scope"]
check("keywords: states coverage is observed post mentions", "supplied CSV" in scope["post_keyword_coverage"])
check("keywords: states Google demand was not measured", "not measured" in scope["google_search_demand"])
check("keywords: labels each metric as post coverage", all("captions and hashtags" in row["coverage_basis"] for row in result["keywords"]))
check("keywords: attaches observed post views and engagement to matching phrases",
      coverage["غرف نوم"]["median_views_when_mentioned"] == 500.0
      and coverage["غرف نوم"]["median_eng_rate_when_mentioned"] == 6.0
      and coverage["غرف نوم"]["sample_confidence"] == "low")
check("keywords: ranks only gaps with related FAQ signals by the actual aggregate counts",
      len(result["priority_opportunities"]) > 0
      and [x["related_customer_question_count"] for x in result["priority_opportunities"]]
      == sorted((x["related_customer_question_count"] for x in result["priority_opportunities"]), reverse=True)
      and "no weighted score" in result["ranking_method"])
check("keywords: separates coverage gaps without FAQ signals", bool(result["coverage_gaps_without_question_signal"]))
check("keywords: holds tailor-made terms instead of recommending the unconfirmed service",
      any(row["keyword"] == "تفصيل" for row in result["held_gaps"])
      and all(row != "تفصيل" for row in result["suggested_additions"]["captions"])
      and all(idea["recommendation_eligible"] is False for idea in result["long_tail_ideas"] if idea["kind"] == "tailor"))
limited = research_keywords(posts, top_n=1)
check("keywords: top_n limits actionable ranked opportunities", len(limited["priority_opportunities"]) <= 1)

print("\nAll Phase 2 focused checks passed")
