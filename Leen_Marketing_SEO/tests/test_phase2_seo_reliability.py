"""Focused standalone checks for Phase 2 SEO reliability changes."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
from marketpilot.agents.seo_agent import handle
from marketpilot.contracts.common import make_request
from marketpilot.tools.competitors import compare_competitors
from marketpilot.tools.keywords import keyword_coverage, research_keywords
from marketpilot.tools.presence import digital_presence_audit


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    assert condition, name


audit = handle(make_request("seo", "digital_presence_audit"))
facts = audit["result"]["facts"]["google_business_profile"]
gbp = audit["result"]["checklist"][0]
check("presence: reported GBP value is explicitly unverified", facts["value"] is False and facts["verified"] is False and facts["verification_status"] == "unverified")
check("presence: unverified GBP is unknown, not missing", gbp["status"] == "unknown" and gbp["owner_input_needed"] is True)
check("presence: recommendation says verify before creating", "Verify whether" in gbp["title"] and "not checked on Google" in gbp["why"])
check("presence: does not claim no profile exists", "No profile exists today" not in gbp["why"])
check("presence: source stays attached to the GBP status", facts["source"] in gbp["source"])


valid_location = handle(make_request("seo", "digital_presence_audit", context={
    "top_questions": [{"topic": "store_information", "count": 21}],
}))
check("context: accepts a non-negative location count", valid_location["result"]["facts"]["location_question_count"]["value"] == 21)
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
    check(f"context: rejects malformed top_questions case {i + 1}", response["status"] == "error" and response["error"]["code"] == "BAD_PARAM")
for bad_count in (True, -1, 1.5, "21"):
    try:
        digital_presence_audit(location_question_count=bad_count)
        rejected = False
    except ValueError:
        rejected = True
    check(f"presence tool: rejects invalid location count {bad_count!r}", rejected)


default_competitors = handle(make_request("seo", "compare_competitors"))["result"]
candidate = default_competitors["competitors"][0]
check("competitors: preserves directory source", candidate["directory_source"] == "arabplaces.com, Amman bedroom-furniture list")
check("competitors: preserves selection rationale", candidate["selected_by"] == candidate["selection_rationale"] and bool(candidate["selected_by"]))
check("competitors: exposes owner verification status", candidate["confirmed_by_owner"] is False and candidate["verification_status"] == "not_owner_confirmed")
check("competitors: LeMoN Google profile remains unverified", default_competitors["lemon"]["has_google_business_profile"] is None and default_competitors["lemon"]["google_business_profile_verified"] is False)
check("competitors: review comparison does not assert LeMoN has no profile", not any("LeMoN has no Google profile" in gap for gap in default_competitors["gaps"]))

good = [{"name": "Candidate", "instagram": "candidate_jo", "has_website": True,
         "google_rating": 4.5, "google_reviews": 120, "directory_source": "owner supplied",
         "selected_by": "owner supplied list", "confirmed_by_owner": True}]
good_result = compare_competitors(good)
check("competitors: accepts well-typed records", good_result["competitors"][0]["verification_status"] == "owner_confirmed")
bad_records = [
    [], "not-a-list", [None], [{"name": 7}], [{"name": "  "}],
    [{"name": "A"}, {"name": "a"}], [{"name": "A", "has_website": "yes"}],
    [{"name": "A", "google_rating": 5.1}], [{"name": "A", "google_rating": float("nan")}],
    [{"name": "A", "google_reviews": -1}], [{"name": "A", "google_reviews": 2.5}],
    [{"name": "A", "directory_reviews": True}], [{"name": "A", "directory_source": 2}],
    [{"name": "A", "confirmed_by_owner": "true"}],
]
for i, competitors in enumerate(bad_records):
    response = handle(make_request("seo", "compare_competitors", params={"competitors": competitors}))
    check(f"competitors: rejects malformed input case {i + 1}", response["status"] == "error" and response["error"]["code"] == "BAD_PARAM")


posts = pd.DataFrame([
    {"caption": "سريري هنا", "hashtags": ""},
    {"caption": "السرير موجود", "hashtags": ""},
    {"caption": "", "hashtags": "#غرف_نوم"},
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

print("\nAll Phase 2 focused checks passed")
