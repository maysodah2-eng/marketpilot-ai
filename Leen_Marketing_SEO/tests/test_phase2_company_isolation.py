"""Phase 2 regression and isolation tests using only the synthetic company fixture."""

import os
from pathlib import Path
import sys
from dataclasses import replace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from marketpilot.api import dispatch
from contract_v12_test_utils import agent_error
from marketpilot.contracts.common import make_request
from marketpilot.profiles import EvidenceValue, load_profile, resolve_data_path
from marketpilot.tools.competitors import load_default_competitors
from marketpilot.tools.keywords import SEED_KEYWORDS, research_keywords
from marketpilot.tools.data_loader import load_posts
from marketpilot.tools.question_counts import load_packaged
from marketpilot.tools.presence import digital_presence_audit
from marketpilot.tools.captions import _APPROVED_SEO_KEYWORDS


checks = []


def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL") + "  " + name)


lemon = load_profile("lemon")
synthetic = load_profile("synthetic_cafe_test")

lemon_response = dispatch(make_request("seo", "keyword_research", request_id="phase2-lemon",
                                       params={"company_id": "lemon"}))
synthetic_response = dispatch(make_request("seo", "keyword_research", request_id="phase2-synthetic",
                                           params={"company_id": "synthetic_cafe_test"}))
lemon_result, synthetic_result = lemon_response.get("data", {}), synthetic_response.get("data", {})
lemon_terms = [row["keyword"] for row in lemon_result.get("keywords", [])]
synthetic_terms = [row["keyword"] for row in synthetic_result.get("keywords", [])]
check("keywords: LeMoN retains its existing 26 company-specific terms",
      len(lemon_terms) == 26 and lemon_response["status"] == ("escalated" if lemon_response["confidence"] < 0.6 else "success"))
check("keywords: second company receives only its synthetic catalog",
      synthetic_terms == ["coffee beans", "espresso", "opening hours"]
      and synthetic_response["status"] == ("escalated" if synthetic_response["confidence"] < 0.6 else "success"))
check("keywords: switching company_id changes matching, FAQ signals, and hashtag config",
      lemon_terms != synthetic_terms
      and synthetic_result["keywords"][0]["related_customer_question_count"] == 3
      and "#synthetic_cafe" in synthetic_result["hashtags"]["local_tags"]
      and synthetic_result["long_tail_ideas"][0]["phrase"] == "sample coffee sample")
check("FAQ: the synthetic request reads only its own aggregate", 
      load_packaged(str(resolve_data_path(synthetic, "faq_topic_counts")))["total_questions"] == 5
      and load_packaged(str(resolve_data_path(lemon, "faq_topic_counts")))["total_questions"] == 7948)

presence_lemon = dispatch(make_request("seo", "digital_presence_audit", request_id="presence-lemon"))
presence_synthetic = dispatch(make_request("seo", "digital_presence_audit", request_id="presence-synthetic",
                                           params={"company_id": "synthetic_cafe_test"}))
check("presence: LeMoN checklist remains the default", presence_lemon["data"]["checklist"][0]["id"] == "create_gbp")
check("presence: selected profile supplies its own facts and actions",
      presence_synthetic["data"]["company_id"] == "synthetic_cafe_test"
      and presence_synthetic["data"]["checklist"][0]["id"] == "verify_test_profile"
      and "bio_link_pin" not in presence_synthetic["data"]["facts"])
verified_facts = dict(synthetic.facts)
verified_facts["google_business_profile"] = EvidenceValue(
    value=True, status="verified", source="synthetic test fixture only", verified_at=None)
verified_synthetic = replace(synthetic, facts=verified_facts)
verified_audit = digital_presence_audit(profile=verified_synthetic)
check("presence: an evidence status change updates the selected company's audit state",
      verified_audit["checklist"][0]["status"] == "ready"
      and verified_audit["checklist"][0]["owner_input_needed"] is True)
check("presence: external FAQ context cannot cross company boundaries",
      dispatch(make_request("seo", "digital_presence_audit", params={"company_id": "synthetic_cafe_test"},
                            context={"top_questions": [{"topic": "location", "count": 99}]}))
      .get("data", {}).get("error", {}).get("code") == "BAD_PARAM")
scoped_context = dispatch(make_request("seo", "digital_presence_audit", params={"company_id": "synthetic_cafe_test"},
                                       context={"company_id": "synthetic_cafe_test",
                                                "top_questions": [{"topic": "location", "count": 99}]}))
check("presence: company-matched external context is accepted", 
      scoped_context["status"] == "success" and scoped_context["data"]["facts"]["location_question_count"]["value"] == 99)
check("presence: context tagged for another company is rejected",
      dispatch(make_request("seo", "digital_presence_audit", params={"company_id": "synthetic_cafe_test"},
                            context={"company_id": "lemon"})).get("data", {}).get("error", {}).get("code") == "BAD_PARAM")

lemon_competitors = dispatch(make_request("seo", "compare_competitors", request_id="comp-lemon"))
synthetic_competitors = dispatch(make_request("seo", "compare_competitors", params={"company_id": "synthetic_cafe_test"},
                                               request_id="comp-synthetic"))
synthetic_names = [row["name"] for row in synthetic_competitors.get("data", {}).get("competitors", [])]
check("competitors: LeMoN retains its default competitor compatibility field", "lemon" in lemon_competitors["data"])
check("competitors: second company loads only its own candidate file",
      synthetic_competitors["data"]["company"]["name"] == "Synthetic Cafe Test Fixture"
      and synthetic_names == ["Synthetic Roaster Candidate"]
      and "lemon" not in synthetic_competitors["data"])
check("competitors: company relevance terms come from the selected profile",
      synthetic_competitors["data"]["competitors"][0]["relevance_assessment"]["product_segment"]["matched_confirmed_categories"] == ["coffee"]
      and synthetic_competitors["data"]["competitors"][0]["relevance_assessment"]["product_segment"]["status"] == "matches_unverified_profile_category_terms")

posts_from_lemon = str(resolve_data_path(lemon, "posts_csv"))
wrong_posts = dispatch(make_request("seo", "keyword_research", params={"company_id": "synthetic_cafe_test",
                                                                          "posts_csv_path": posts_from_lemon}))
check("isolation: a LeMoN posts file cannot be supplied to the synthetic company", 
      agent_error(wrong_posts).get("code") == "BAD_PARAM")

previous_site = os.environ.get("GOOGLE_SEARCH_CONSOLE_SITE_URL")
os.environ["GOOGLE_SEARCH_CONSOLE_SITE_URL"] = "sc-domain:lemon-only-test.invalid"
try:
    gsc = dispatch(make_request("seo", "search_console_performance", params={"company_id": "synthetic_cafe_test",
                                                                                "start_date": "2026-11-01",
                                                                                "end_date": "2026-11-30"}))
finally:
    if previous_site is None:
        os.environ.pop("GOOGLE_SEARCH_CONSOLE_SITE_URL", None)
    else:
        os.environ["GOOGLE_SEARCH_CONSOLE_SITE_URL"] = previous_site
check("isolation: synthetic business cannot inherit LeMoN's global Search Console property",
      agent_error(gsc).get("code") == "GOOGLE_SEARCH_CONSOLE_NOT_CONFIGURED" and "result" not in gsc)

profile_posts = load_posts(resolve_data_path(synthetic, "posts_csv"))
direct_synthetic = research_keywords(profile_posts, profile=synthetic)
check("keywords: direct tool calls honor the supplied company profile",
      [row["keyword"] for row in direct_synthetic["keywords"]] == synthetic_terms)
check("Marketing compatibility: exported caption allowlist still matches LeMoN terms",
      [row[0] for row in SEED_KEYWORDS] == [row["keyword"] for row in lemon.seo["keywords"]]
      and _APPROVED_SEO_KEYWORDS == set(lemon_terms))

failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
