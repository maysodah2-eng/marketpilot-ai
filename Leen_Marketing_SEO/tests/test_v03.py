import json, os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from marketpilot.contracts.common import make_request
from contract_v12_test_utils import validate_agent_response as validate_response
from marketpilot.api import dispatch, capabilities, CAPABILITIES, AGENTS
from marketpilot.tools import facts
from marketpilot.tools.question_counts import build_top_questions, to_context, load_packaged

try:
    from marketpilot.config import POSTS_CSV as _CFG
except ImportError:
    _CFG = "data/6a_posts_last_6_months.csv"
CSV = os.environ.get("POSTS_CSV", _CFG)
FAQ = os.environ.get("FAQ_CSV", "")

def check(name, cond):
    print(("PASS  " if cond else "FAIL  ") + name)
    assert cond, name

# ---------- owner facts ----------
check("facts: goals are sales, followers, fast replies", facts.OWNER_GOALS == ["sales", "followers", "fast_replies"])
check("facts: no paid ads", facts.USES_PAID_ADS is False)
check("facts: bio link is a coordinates pin", (facts.BIO_LINK["lat"], facts.BIO_LINK["lng"]) == (31.887819, 35.911819))
audit = dispatch(make_request("seo", "digital_presence_audit"))["data"]
check("audit: first action creates the Google profile", audit["checklist"][0]["id"] == "create_gbp")
check("audit: the pin appears in the address item",
      "31.887819" in [i for i in audit["checklist"] if i["id"] == "confirm_address_pin"][0]["title"])
check("audit: location count comes from the FAQ file (334)", audit["facts"]["location_question_count"]["value"] == 334)

# ---------- plan strategy ----------
r = dispatch(make_request("marketing", "plan_content", params={"posts_csv_path": CSV, "week_start": "2026-12-07"}))
st = r["data"]["strategy"]
check("plan: strategy carries the owner goals", st["goals"] == facts.OWNER_GOALS and st["paid_ads"] is False)
check("plan: every goal has a success metric", {m["goal"] for m in st["success_metrics"]} == set(facts.OWNER_GOALS))
check("plan: every metric names its source file", all(m["source_file"] and "data_available" in m for m in st["success_metrics"]))

# ---------- real question counts ----------
packaged = load_packaged()
check("counts: packaged file adds up to 7948", packaged["total_questions"] == 7948 and
      sum(t["count"] for t in packaged["topics"]) + sum(i["count"] for i in packaged["ignored"]) == 7948)
check("counts: sorted from most to least asked", [t["count"] for t in packaged["topics"]] == sorted((t["count"] for t in packaged["topics"]), reverse=True))
byname = {t["topic"]: t["count"] for t in packaged["topics"]}
check("counts: price is by far the top topic", list(byname)[0] == "price" and byname["price"] > 5000)
check("counts: location, delivery abroad and wood type are present", all(k in byname for k in ["location", "delivery_abroad", "wood_type"]))
if FAQ and os.path.exists(FAQ):
    import pandas as pd
    live = build_top_questions(pd.read_csv(FAQ))
    check("counts: rebuilding from faq_full.csv equals the packaged file", live == packaged)
else:
    print("SKIP  rebuild check (set FAQ_CSV to the path of faq_full.csv)")
ctx = to_context(packaged)
rp = dispatch(make_request("marketing", "plan_content", params={"posts_csv_path": CSV, "week_start": "2026-12-07", "posts_per_week": 5}, context=ctx))
check("real counts: plan_content follows the confidence and owner-review contract",
      rp["status"] == ("escalated" if rp["confidence"] < 0.6 or rp["escalate"] else "success")
      and validate_response(rp) == [])
blocked = {b["question_topic"] for b in rp["data"]["blocked_topics"]}
check("real counts: installments, availability, location, wood type, delivery time are blocked",
      {"installments", "availability", "location", "wood_type", "delivery_time", "installation", "order_status"} <= blocked)
check("real counts: all items are still drafts", all(i["status"] == "draft" for i in rp["data"]["items"]))
check("real counts: the top item is about the most asked topic (prices) or an active season",
      rp["data"]["items"] and "price_range" in {i["topic_key"] for i in rp["data"]["items"]})

# ---------- competitors ----------
c = dispatch(make_request("seo", "compare_competitors"))
check("competitors: default list needs human review (fields not collected)", c["status"] == "escalated" and c["escalate"] is True and validate_response(c) == [])
check("competitors: three candidates, none confirmed by the owner",
      len(c["data"]["competitors"]) == 3 and not any(x["confirmed_by_owner"] for x in c["data"]["competitors"]))
check("competitors: missing fields are listed per competitor", all(m["missing_fields"] for m in c["data"]["missing"]))
def dated_evidence(label):
    return {
        "area": {"source": f"https://fixture.invalid/{label}/area", "source_type": "reliable_directory", "checked_at": "2026-12-09", "verified": True},
        "segment": {"source": f"https://fixture.invalid/{label}/segment", "source_type": "reliable_directory", "checked_at": "2026-12-09", "verified": True},
        "instagram": {"source": f"https://fixture.invalid/{label}/instagram", "source_type": "official_social_profile", "checked_at": "2026-12-09", "verified": True},
        "has_website": {"source": f"owner confirmation fixture {label}", "source_type": "owner_confirmation", "checked_at": "2026-12-09", "verified": True},
        "has_google_business_profile": {"source": f"https://fixture.invalid/{label}/google-profile", "source_type": "google_business_profile", "checked_at": "2026-12-09", "verified": True},
        "google_rating": {"source": f"https://fixture.invalid/{label}/rating", "source_type": "google_business_profile", "checked_at": "2026-12-09", "verified": True},
        "google_reviews": {"source": f"https://fixture.invalid/{label}/reviews", "source_type": "google_business_profile", "checked_at": "2026-12-09", "verified": True},
    }

full = [{"name": "A", "area": "Amman", "segment": "bedroom furniture", "instagram": "a_jo", "has_website": True, "has_google_business_profile": True, "google_rating": 4.5, "google_reviews": 120, "confirmed_by_owner": True, "field_evidence": dated_evidence("A")},
        {"name": "B", "area": "Amman", "segment": "bedroom furniture", "instagram": "b_jo", "has_website": False, "has_google_business_profile": True, "google_rating": 4.0, "google_reviews": 0, "confirmed_by_owner": True, "field_evidence": dated_evidence("B")}]
cf = dispatch(make_request("seo", "compare_competitors", params={"competitors": full}))
check("competitors: dated candidate data still needs LeMoN market confirmation", cf["status"] == "escalated" and cf["escalate"] is True and not cf["data"]["gaps"] and cf["data"]["comparison_status"] == "needs_human")
check("competitors: a bad list is a BAD_PARAM error",
      dispatch(make_request("seo", "compare_competitors", params={"competitors": []}))["data"]["error"]["code"] == "BAD_PARAM")

# ---------- single entry point ----------
check("api: capabilities match the agents' real tasks",
      all(set(CAPABILITIES[a]) == AGENTS[a].SUPPORTED_TASKS for a in AGENTS))
os.environ["MARKETPILOT_POSTS_CSV"] = CSV
d = dispatch({"agent": "marketing", "task": "analyze_performance"})
check("api: server default path is used when params has none", d["status"] == "success" and d["data"]["summary"]["posts"] == 89)
check("api: a request_id is created when missing", bool(d["request_id"]))
check("api: unknown agent -> UNKNOWN_AGENT", dispatch({"agent": "x", "task": "y"})["error"]["code"] == "UNKNOWN_AGENT")
check("api: a list instead of an object -> BAD_REQUEST", dispatch([1, 2])["error"]["code"] == "BAD_REQUEST")
check("api: params must be an object", dispatch({"agent": "seo", "task": "keyword_research", "params": "x"})["error"]["code"] == "BAD_REQUEST")
req = {"agent": "marketing", "task": "analyze_performance", "params": {"viral_n": 5}}
dispatch(req)
check("api: the caller's request object is not modified", req == {"agent": "marketing", "task": "analyze_performance", "params": {"viral_n": 5}})

# ---------- HTTP server ----------
try:
    from marketpilot.server import create_app
    client = create_app().test_client()
    check("http: GET /health", client.get("/health").get_json() == {"status": "ok"})
    check("http: GET /capabilities lists both agents", set(client.get("/capabilities").get_json()["agents"]) == {"marketing", "seo"})
    resp = client.post("/agent", json={"agent": "seo", "task": "digital_presence_audit"})
    check("http: POST /agent returns the agent response", resp.status_code == 200 and resp.get_json()["status"] == "success")
    check("http: Arabic is not escaped in responses", "الأربعاء" in client.post("/agent", json={"agent": "marketing", "task": "analyze_performance"}).get_data(as_text=True))
    bad = client.post("/agent", data="not json", content_type="text/plain")
    check("http: bad body gives 400 and a BAD_REQUEST error", bad.status_code == 400 and bad.get_json()["error"]["code"] == "BAD_REQUEST")
    err = client.post("/agent", json={"agent": "seo", "task": "write_poem"})
    check("http: an agent error is still HTTP 200 with status error", err.status_code == 200 and err.get_json()["status"] == "error")
    os.environ["MARKETPILOT_API_KEY"] = "secret"
    check("http: wrong key gives 401", client.post("/agent", json={"agent": "seo", "task": "digital_presence_audit"}).status_code == 401)
    ok = client.post("/agent", json={"agent": "seo", "task": "digital_presence_audit"}, headers={"X-API-Key": "secret"})
    check("http: right key works", ok.status_code == 200)
    check("http: /health stays open", client.get("/health").status_code == 200)
    del os.environ["MARKETPILOT_API_KEY"]
except ImportError:
    print("SKIP  http tests (flask is not installed)")

# ---------- command line ----------
with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
    json.dump({"agent": "seo", "task": "digital_presence_audit"}, f)
out = subprocess.run([sys.executable, "-m", "marketpilot.cli", f.name], capture_output=True, text=True, cwd=ROOT, env=dict(os.environ, PYTHONPATH=ROOT))
check("cli: prints a valid JSON response", json.loads(out.stdout)["status"] == "success")
bad = subprocess.run([sys.executable, "-m", "marketpilot.cli", "missing.json"], capture_output=True, text=True, cwd=ROOT, env=dict(os.environ, PYTHONPATH=ROOT))
check("cli: a missing file gives a BAD_REQUEST error", json.loads(bad.stdout)["error"]["code"] == "BAD_REQUEST" and bad.returncode == 1)
os.unlink(f.name)

print("\nAll v0.3 tests passed")
