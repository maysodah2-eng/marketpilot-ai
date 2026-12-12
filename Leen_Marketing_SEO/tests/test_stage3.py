import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from marketpilot.contracts.common import make_request
from contract_v12_test_utils import validate_agent_response as validate_response, agent_error
from marketpilot.agents.seo_agent import handle
from marketpilot.tools.arabic import normalize

try:
    from marketpilot.config import POSTS_CSV as _CFG
except ImportError:
    _CFG = "data/6a_posts_last_6_months.csv"
CSV = os.environ.get("POSTS_CSV", _CFG)

def check(name, cond):
    print(("PASS  " if cond else "FAIL  ") + name)
    assert cond, name

# ---- arabic normalization ----
check("normalize: ة and ه are equal", normalize("مراية") == normalize("مرايه"))
check("normalize: alef variants are equal", normalize("أثاث") == normalize("اثاث"))
check("normalize: diacritics removed", normalize("كُنَب") == normalize("كنب"))
check("normalize: non-string gives empty text", normalize(None) == "")

# ---- keyword_research ----
req = make_request("seo", "keyword_research", params={"posts_csv_path": CSV})
resp = handle(req)
check("kw: response follows the contract", validate_response(resp) == [])
check("kw: status follows the v1.2 confidence threshold",
      resp["status"] == ("escalated" if resp["confidence"] < 0.6 else "success"))
check("kw: JSON-serializable", bool(json.dumps(resp, ensure_ascii=False)))
r = resp["data"]
kws = r["keywords"]
check("kw: 26 seed keywords", len(kws) == 26)
check("kw: no keyword claims search volume or Google verification",
      all(k["verified_on_google"] is False and "search_volume" not in k for k in kws))
check("kw: posts_mentioning never exceeds 89", all(0 <= k["posts_mentioning"] <= 89 for k in kws))
check("kw: gaps list matches coverage field", r["gaps"] == [k["keyword"] for k in kws if k["coverage"] == "gap"])
check("kw: every keyword has a source", all(k["source"] for k in kws))
h = r["hashtags"]
check("hashtags: #fyp used in 82 posts", h["top"][0] == {"tag": "#fyp", "posts": 82})
check("hashtags: #amman used in only 4 posts", h["local_tags"]["#amman"] == 4)
check("hashtags: 3 posts have no hashtags", h["posts_without_hashtags"] == 3)
check("hashtags: generic share is a percentage", 0 < h["generic_share_pct"] < 100)
check("kw: long-tail ideas are marked unverified", all(i["verified_on_google"] is False for i in r["long_tail_ideas"]))
check("kw: suggested captions are limited by top_n", len(r["suggested_additions"]["captions"]) <= 8)
small = handle(make_request("seo", "keyword_research", params={"posts_csv_path": CSV, "top_n": 3}))
check("kw: top_n=3 limits suggestions", len(small["data"]["suggested_additions"]["captions"]) <= 3)
check("kw: deterministic", handle(req)["data"] == r)
check("kw: preserves the no-search-volume warning inside contract data",
      "search-volume" in resp["reply"])

# ---- digital_presence_audit ----
a = handle(make_request("seo", "digital_presence_audit"))
check("audit: response follows the contract", validate_response(a) == [])
ar = a["data"]
items = ar["checklist"]
check("audit: works without any data file", a["status"] == "success")
check("audit: statuses are valid", all(i["status"] in {"ready", "missing", "unknown", "needs_owner"} for i in items))
check("audit: every item has a source and a reason", all(i["source"] and i["why"] for i in items))
check("audit: sorted by priority", [i["priority"] for i in items] == sorted(i["priority"] for i in items))
check("audit: first action is to create the Google profile", items[0]["id"] == "create_gbp")
check("audit: Google profile is reported as not existing", ar["facts"]["google_business_profile"]["value"] is False)
check("audit: no WhatsApp Business", ar["facts"]["whatsapp_business"]["value"] is False)
check("audit: owner hours are included", "11:00-21:00" in ar["facts"]["opening_hours"]["value"])
check("audit: address is flagged for the owner", [i for i in items if i["id"] == "confirm_address_pin"][0]["owner_input_needed"])
ctx = handle(make_request("seo", "digital_presence_audit", context={"top_questions": [{"topic": "location", "count": 200}]}))
check("audit: uses location count from Customer Service context", ctx["data"]["facts"]["location_question_count"]["value"] == 200)
check("audit: reports its completion without an approval flag", a["status"] == "success")

# ---- errors ----
for name, bad in [
    ("missing path", make_request("seo", "keyword_research")),
    ("wrong file", make_request("seo", "keyword_research", params={"posts_csv_path": "nope.csv"})),
    ("bad top_n", make_request("seo", "keyword_research", params={"posts_csv_path": CSV, "top_n": 0})),
    ("unknown task", make_request("seo", "write_poem")),
    ("wrong agent", make_request("marketing", "keyword_research")),
]:
    e = handle(bad)
    check(f"error '{name}' -> valid error", e["status"] == "error" and validate_response(e) == [] and agent_error(e).get("code"))

print("\nAll Stage 3 tests passed")
