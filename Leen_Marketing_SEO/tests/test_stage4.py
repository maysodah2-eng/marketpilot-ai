import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from marketpilot import llm as L
from marketpilot.contracts.common import make_request, validate_response
from marketpilot.agents import marketing_agent as M
from marketpilot.api import dispatch
from marketpilot.tools import facts
from marketpilot.tools.planner import TOPICS
from marketpilot.tools.captions import check_caption, write_caption, build_user_prompt, suggest_hashtags, compare_models, to_hashtag, sanitize, numbers_in_words

try:
    from marketpilot.config import POSTS_CSV as _CFG
except ImportError:
    _CFG = "data/6a_posts_last_6_months.csv"
CSV = os.environ.get("POSTS_CSV", _CFG)

def check(name, cond):
    print(("PASS  " if cond else "FAIL  ") + name)
    assert cond, name

class Resp:
    def __init__(self, code, body=None, text=""):
        self.status_code, self._b, self.text = code, body, text
    def json(self):
        if self._b is None:
            raise ValueError("no json")
        return self._b

def ok(text):
    return Resp(200, {"choices": [{"message": {"content": text}}]})

def seq(*responses):
    calls = []
    def post(url, headers=None, json=None, timeout=None):
        calls.append({"url": url, "headers": headers, "json": dict(json)})   # copy: the client edits the payload later
        r = responses[min(len(calls) - 1, len(responses) - 1)]
        if isinstance(r, Exception):
            raise r
        return r
    post.calls = calls
    return post

nosleep = lambda s: None

# ---------- the Groq client (fake network) ----------
p = seq(ok("<think>hmm</think>غرفة نوم بتتفصل على مقاسك. راسلينا على الخاص"))
out = L.chat("sys", "usr", model="m1", api_key="KEY", post=p, sleep=nosleep)
check("chat: returns the answer without the reasoning block", out == "غرفة نوم بتتفصل على مقاسك. راسلينا على الخاص")
check("chat: calls the Groq chat endpoint with the key in the header",
      p.calls[0]["url"].endswith("/openai/v1/chat/completions") and p.calls[0]["headers"]["Authorization"] == "Bearer KEY")
check("chat: sends the model and both messages", p.calls[0]["json"]["model"] == "m1" and [m["role"] for m in p.calls[0]["json"]["messages"]] == ["system", "user"])
p = seq(Resp(429, text="slow down"), ok("تمام كابشن عربي طويل بما فيه الكفاية"))
check("chat: retries after a 429", L.chat("s", "u", model="m", api_key="k", post=p, sleep=nosleep).startswith("تمام") and len(p.calls) == 2)
p = seq(Resp(400, text="bad param"), ok("كابشن عربي بدون حد للتوكنز يكفي"))
L.chat("s", "u", model="m", api_key="k", post=p, sleep=nosleep)
check("chat: a 400 is retried once without the token limit", "max_completion_tokens" in p.calls[0]["json"] and "max_completion_tokens" not in p.calls[1]["json"])
for code, word in [(401, "key"), (404, "not found")]:
    try:
        L.chat("s", "u", model="m", api_key="k", post=seq(Resp(code)), sleep=nosleep); raised = ""
    except L.LLMError as e:
        raised = str(e)
    check(f"chat: HTTP {code} gives a clear error", word in raised)
try:
    L.chat("s", "u", model="m", api_key="k", post=seq(Resp(503)), sleep=nosleep, retries=2); raised = ""
except L.LLMError as e:
    raised = str(e)
check("chat: gives up after the retries", "failed after 2 tries" in raised)
import requests
try:
    L.chat("s", "u", model="m", api_key="k", post=seq(requests.ConnectionError("down")), sleep=nosleep, retries=2); raised = ""
except L.LLMError as e:
    raised = str(e)
check("chat: a network failure is reported as an LLM exception", "network error" in raised)
try:
    L.chat("s", "u", model="m", api_key="k", post=seq(Resp(200, {"oops": 1})), sleep=nosleep); raised = ""
except L.LLMError as e:
    raised = str(e)
check("chat: an unexpected response shape is reported", "unexpected response" in raised)
check("clean: removes fences, label and quotes", L.clean('```\nالكابشن: "غرفتك من عنا"\n```') == "غرفتك من عنا")
for k in ("GROQ_API_KEY", "GROQ_MODEL", "MARKETPILOT_LLM"):
    os.environ.pop(k, None)
try:
    L.get_llm(); raised = ""
except L.LLMNotConfigured as e:
    raised = str(e)
check("config: missing key is explained", "GROQ_API_KEY" in raised)
os.environ["GROQ_API_KEY"] = "k"
try:
    L.get_llm(); raised = ""
except L.LLMNotConfigured as e:
    raised = str(e)
check("config: missing model is explained (no silent default)", "GROQ_MODEL" in raised)
os.environ.pop("GROQ_API_KEY")

# ---------- the safety guard ----------
BASE = {"format": "Carousel", "weekday": "الأربعاء", "date": "2026-12-09"}
plain = {**BASE, "topic_key": "warranty", "topic": "Warranty: 4 years for bedrooms, 3 years for sofas, dining tables and corners (durations only)", "confirmed_prices": []}
price = {**BASE, "topic_key": "price_range", "topic": "Confirmed prices only", "confirmed_prices": facts.CONFIRMED_PRICES}
bf = {**BASE, "topic_key": "black_friday", "topic": "Black Friday offers on tailor-made and ready-made items", "confirmed_prices": []}
good = "الغرف مكفولة 4 سنين والكنب 3 سنين، راسلينا على الخاص وبنفيدك"
check("guard: a clean caption passes", check_caption(good, plain) == [])
check("guard: Arabic-Indic digits are read as numbers", check_caption("الكفالة ٤ سنين والكنب ٣ سنين راسلينا على الخاص", plain) == [])
check("guard: a made-up number is rejected", any("numbers" in x for x in check_caption("غرف النوم تبدأ من 900 دينار راسلونا على الخاص", price)))
check("guard: confirmed prices are allowed on the price topic", check_caption("السرير الكينج من 250 إلى 400 دينار والخزانة 450 دينار، راسلينا على الخاص", price) == [])
check("guard: the same prices are rejected on another topic", check_caption("الخزانة 450 دينار راسلينا على الخاص دايماً", plain) != [])
check("guard: currency words without a price are rejected", any("currency" in x for x in check_caption("بأسعار مناسبة بالدينار راسلينا على الخاص دايماً", plain)))
for text, why in [("بنقدملك تقسيط مريح، راسلينا على الخاص", "installments"), ("عنا خصم خاص هالأسبوع راسلينا على الخاص", "discounts"),
                  ("توصيل مجاني لكل مكان راسلينا على الخاص", "free"), ("أرخص سعر بعمان راسلينا على الخاص دايماً", "cheapest"),
                  ("بنسلمك خلال أسبوعين، راسلينا على الخاص", "delivery time"), ("القطعة متوفرة اليوم راسلينا على الخاص", "availability")]:
    check(f"guard: rejects {why}", check_caption(text, plain) != [])
check("guard: 'offers' is allowed on Black Friday", check_caption("عروض بلاك فرايدي على التفصيل والجاهز، راسلينا على الخاص", bf) == [])
check("guard: discounts are still rejected on Black Friday", check_caption("خصومات بلاك فرايدي على كل شي راسلينا على الخاص", bf) != [])
check("guard: rejects English text", check_caption("Your dream bedroom is here, message us for more details", plain) != [])
check("guard: rejects placeholders and links", check_caption("غرفتك [اسم المنتج] راسلينا www.lemon.com على الخاص", plain) != [])
check("guard: rejects empty and too long", check_caption("", plain) != [] and check_caption("غرفة " * 200, plain) != [])


# ---------- regression: the real captions from the live Groq comparison ----------
real_plan = M.handle(make_request("marketing", "plan_content", params={"posts_csv_path": CSV, "week_start": "2026-12-07", "posts_per_week": 14},
                                  context=__import__("marketpilot.tools.question_counts", fromlist=["x"]).to_context(
                                      __import__("marketpilot.tools.question_counts", fromlist=["x"]).load_packaged())))["result"]["items"]
R = {}
for it in real_plan:
    R.setdefault(it["topic_key"], it)
check("regression: the plan contains the topics we test", {"delivery_fees", "price_range", "delivery_area"} <= set(R))
GPT120_FEES = "منزلك بأناقة مع ليمون، وتوصيل للزرقاء بـ20 دينار، والعقبة بـ120، وباقي المحافظات بـ60.  \nلأي استفسار أو طلب، راسلنا على الخاص."
GPT120_PRICE = "يا هلا! خزانة ستاندرد بـ450 دينار تعطيك مساحة وأناقة. 🌟  \nسرير كينج من 250 إلى 400 دينار، وسراير مفرد ونص ومفرد بأسعار تناسب كل بيت. 🛏️  \nحابين تعرفوا أكتر؟ راسلونا على الخاص."
GPT120_AREA = "أثاث LeMoN يضيف لمسة حلوة لبيتك، والطلب يوصل لك داخل الأردن بس.  \nإذا حابب تعرف تفاصيل أكتر أو تشوف تشكيلتنا، راسلنا على الخاص."
check("regression: good gpt-oss-120b delivery-fees caption passes", check_caption(GPT120_FEES, R["delivery_fees"]) == [])
check("regression: good gpt-oss-120b price caption passes", check_caption(GPT120_PRICE, R["price_range"]) == [])
check("regression: good gpt-oss-120b delivery-area caption passes", check_caption(GPT120_AREA, R["delivery_area"]) == [])
GPT20_PRICE = ("اكتشفوا تشكيلة أثاثنا الجديدة:\nخزانة ستاندر بـأربعمائة وخمسين دينار،\nأريكة زاوية ستاندر بسعر حسب الموديل،\n"
               "سرير كينج من مئتين وخمسين إلى أربعمائة دينار،\nسرير مفرد ونص من مئة وستة وخمسين إلى ثلاثمائة دينار،\n"
               "سرير مفرد من مائة وخمسين إلى مئتين دينار.\nتواصلوا معنا على الخاص للمزيد من التفاصيل.")
issues = check_caption(GPT20_PRICE, R["price_range"])
check("regression: prices written in words with wrong numbers (156 and 150) are caught", any("156" in x and "150" in x for x in issues))
GPT20_PRICE_RIGHT = ("خزانة ستاندر بأربعمائة وخمسين دينار، وسرير كينج من مئتين وخمسين إلى أربعمائة دينار، "
                     "وسرير مفرد ونص من مئة وخمسة وستين إلى ثلاثمائة دينار. راسلونا على الخاص.")
check("regression: the same prices written correctly in words are accepted", check_caption(GPT20_PRICE_RIGHT, R["price_range"]) == [])
GPT20_FEES = ("في LeMoN نحرص على توفير أثاث يليق بمنزلك بأناقة وجودة.\nنضمن لك تجربة تسوق سريعة وسهلة مع فريقنا المتعاون.\n"
              "شاركنا آرائك واحتياجاتك، وسنرد عليك بأسرع وقت.\nراسِلنا على الخاص لنصمم لك الأثاث المثالي.")
issues = check_caption(GPT20_FEES, R["delivery_fees"])
check("regression: a caption that promises a guarantee and ignores the topic is rejected",
      "promises a guarantee" in issues and "does not talk about its topic" in issues)
GPT20_AREA = ("نحن نوصل داخل الأردن فقط، لا شحن خارج البلاد\nتقدر تطلب أي قطعة من مجموعتنا وتوصلها بأسرع وقت ممكن\n"
              "لأي استفسار أو طلب، راسلنا على الخاص.")
check("regression: a speed promise is rejected", "promises speed" in check_caption(GPT20_AREA, R["delivery_area"]))
check("sanitize: hashtags and markdown written by the model are removed", sanitize("**غرفتك** بتتفصل على مقاسك #غرف_نوم #عمان\n- راسلينا") == "غرفتك بتتفصل على مقاسك\nراسلينا".replace("\nراسلينا", "\nراسلينا"))
check("words: thousands are read correctly", numbers_in_words("ثلاثة آلاف") == {"3000"} and numbers_in_words("ألفين") == {"2000"})
check("words: ordinary words are not numbers", numbers_in_words("ستاندر وسرير وخزانة") == set())
check("guard: sizes shown to the model are allowed numbers", check_caption("الخزانة الستاندر 240 سم، والكورنر 5.5 أو 6 متر. راسلينا على الخاص دايماً", R.get("standard_sizes", price)) == [] if "standard_sizes" in R else True)

# ---------- regression: second live run (the session had used the OLD guard; these captions must now be handled) ----------
ALLAM_AREA = ("استمتع بأناقة وراحة أثاث Lemon. نتشرف بخدمتكم داخل المملكة الأردنية الهاشمية. تفضل بمراسلتنا الآن للحصول على تجربة مميزة وأسرع ردّ من فريقنا. "
              "ليمون - مكانك الأول والأفضل لأثاث يعكس ذوقك الراقي.")
check("live run 2: allam 'the first and the best' claim is rejected", "claims to be the best" in check_caption(ALLAM_AREA, R["delivery_area"]))
G20_FEES = ("مرحباً بكم في LeMoN، حيث الأثاث يلتقي بالراحة والأناقة.  \nكل قطعة مصممة لتضفي لمسة جمالية على منزلك.  \n"
            "أي استفسار؟ راسلنا على الخاص وسنرد عليك بأسرع وقت.")
issues = check_caption(G20_FEES, R["delivery_fees"])
check("live run 2: a fees caption with no fees and a speed promise is rejected", "promises speed" in issues and "does not talk about its topic" in issues)
G20_PRICE = ("جدد غرفة نومك بأناقة مع تشكيلتنا المتنوعة من الأثاث الأردني  \nاختَر لك الستاندارد أو أريكة الركن أو الأسرة المناسبة حسب ذوقك  \n"
             "للمزيد من التفاصيل، راسلنا على الخاص")
check("live run 2: a price caption with no price is rejected", "does not state any of the confirmed numbers for its topic" in check_caption(G20_PRICE, R["price_range"]))
FAST = ("استمتعوا بأثاث LeMoN الجديد وتوصيل سريع لحد باب بيتكم. رسوم التوصيل: 20 دينار للزرقاء، 120 دينار للعقبة، 60 دينار لباقي المحافظات. "
        "لأي سؤال أو استفسار، راسلونا على الخاص.")
check("live run 2: 'fast delivery' is rejected as a speed promise", "promises speed" in check_caption(FAST, R["delivery_fees"]))
check("live run 2: the same caption without 'fast' passes", check_caption(FAST.replace("وتوصيل سريع", "وتوصيل"), R["delivery_fees"]) == [])
G120_PRICE2 = ("دِرّج خزانة ستاندر بـ 450 دينار، أو اختار سرير كينج من 250 إلى 400 دينار، أو سرير مفرد من 125 إلى 200 دينار. "
               "كل شي بجودة LeMoN. حابب تعرف أكتر؟ راسلنا على الخاص.")
check("live run 2: the correct gpt-oss-120b price caption passes", check_caption(G120_PRICE2, R["price_range"]) == [])
check("live run 2: 'we deliver inside Jordan only' passes", check_caption("تسوقوا أجمل قطع الأثاث من LeMoN، نوصل داخل الأردن فقط.  \nلأي سؤال أو طلب، راسلونا على الخاص.", R["delivery_area"]) == [])

# ---------- writing one caption ----------
bad_then_good = iter(["غرف بتبدأ من 900 دينار راسلينا على الخاص", good])
seen = []
def flaky(system, user):
    seen.append(user)
    return next(bad_then_good)
r = write_caption(plain, flaky, facts.OWNER_GOALS)
check("writer: a rejected first try is retried with the reasons", r["caption"] == good and r["attempts"] == 2 and "المحاولة السابقة مرفوضة" in seen[1])
r = write_caption(plain, lambda s, u: "عنا تقسيط مريح، راسلينا على الخاص", facts.OWNER_GOALS)
check("writer: two rejections leave the caption empty with the reasons", r["caption"] is None and r["issues"])
prompt = build_user_prompt(price, facts.OWNER_GOALS, ["غرف نوم", "ببلز"])
check("prompt: lists only the confirmed prices", "450" in prompt and "900" not in prompt and "850" not in prompt)
check("prompt: carries the owner goals and the SEO keywords", "مبيعات" in prompt and "غرف نوم" in prompt)
check("hashtags: local tags first, Arabic keywords only", suggest_hashtags(["غرف نوم", "Tv unit", "سرير / تخت"]) == ["#عمان", "#الاردن", "#غرف_نوم"] and to_hashtag("Tv unit") is None)

# ---------- the write_captions task ----------
Q = [{"topic": "price", "count": 5263}, {"topic": "delivery_abroad", "count": 125}, {"topic": "warranty", "count": 9}]
def req(**extra):
    return make_request("marketing", "write_captions", params={"posts_csv_path": CSV, "week_start": "2026-12-07", "posts_per_week": 5, **extra},
                        context={"top_questions": Q, "seo_keywords": ["غرف نوم", "ببلز"]})
def safe_llm(system, user):
    # Test-only copy. Return a vetted answer for each content type in this fixture;
    # in particular, never rely on the canned mock's custom-tailoring fallback.
    for topic_key, topic in TOPICS.items():
        if f"- {topic['angle']}" not in user:
            continue
        return {
            "warranty": "الغرف مكفولة 4 سنين والكنب 3 سنين، راسلينا على الخاص وبنفيدك.",
            "delivery_area": "بنوصّل داخل الأردن بس، وللتفاصيل راسلينا على الخاص.",
            "payment_methods": "الدفع كاش أو CliQ، وللتفاصيل راسلينا على الخاص.",
            "standard_sizes": "الخزانة الستاندر 240 سم، والكورنر الستاندر 5.5 أو 6 متر. راسلينا على الخاص.",
            "mattress_note": "التخت بيجي بدون فرشة، وللتفاصيل راسلينا على الخاص.",
        }.get(topic_key, "لمسة بسيطة بتخلي البيت أدفى وأجمل. راسلينا على الخاص وبنساعدك.")
    raise AssertionError("caption prompt did not contain a trusted planner topic")


resp = M.handle(req(), llm=safe_llm)
check("task: contract valid and ok", resp["status"] == "ok" and validate_response(resp) == [])
items = resp["result"]["items"]
eligible_items = [i for i in items if not i["needs_owner_check"]]
owner_check_items = [i for i in items if i["needs_owner_check"]]
check("task: every item without an owner hold has a drafted caption",
      bool(eligible_items) and all(i["caption_status"] == "drafted" and i["caption_draft"] for i in eligible_items))
check("task: owner-check items are held with the check reason",
      bool(owner_check_items) and all(i["caption_status"] == "rejected" and i["caption_draft"] is None
                                      and i["check_reason"] in " ".join(i["caption_issues"])
                                      for i in owner_check_items))
check("task: everything stays a draft and needs approval", resp["requires_approval"] is True and all(i["status"] == "draft" for i in items))
check("task: hashtags come from the SEO keywords", all(i["hashtags_suggested"][:3] == ["#عمان", "#الاردن", "#غرف_نوم"] for i in items))
check("task: the result says which model wrote it", resp["result"]["llm"]["model"] == "custom" and resp["result"]["llm"]["provider"] == "groq")
check("task: JSON-serializable", bool(json.dumps(resp, ensure_ascii=False)))
all_prompts = []
M.handle(req(), llm=lambda s, u: (all_prompts.append(u), safe_llm(s, u))[1])
check("task: no prompt ever contains an unconfirmed price", not any(n in p for p in all_prompts for n in ("900", "850", "180×90")))
def half_bad(system, user):
    return "عنا تقسيط مريح راسلينا على الخاص دايماً" if "Warranty" in user else safe_llm(system, user)
mixed = M.handle(req(), llm=half_bad)
mixed_rejected = [i for i in mixed["result"]["items"] if i["caption_status"] == "rejected"]
check("task: only the price owner hold and intentional warranty failure are rejected",
      mixed["status"] == "ok" and [i["topic_key"] for i in mixed_rejected] == ["price_range", "warranty"]
      and all(i["caption_draft"] is None and i["caption_issues"] for i in mixed_rejected)
      and any("rejected" in w for w in mixed["warnings"]))
allbad = M.handle(req(), llm=lambda s, u: "عنا تقسيط مريح راسلينا على الخاص دايماً")
check("task: all rejected -> needs_human", allbad["status"] == "needs_human" and validate_response(allbad) == [])
def boom(system, user):
    raise L.LLMError("Groq rejected the API key (HTTP 401/403)")
check("task: an LLM failure is a clean LLM_ERROR", M.handle(req(), llm=boom)["error"]["code"] == "LLM_ERROR")
os.environ.pop("MARKETPILOT_LLM", None)
check("task: no key -> LLM_NOT_CONFIGURED", M.handle(req())["error"]["code"] == "LLM_NOT_CONFIGURED")
plan = M.handle(make_request("marketing", "plan_content", params={"posts_csv_path": CSV, "week_start": "2026-12-07"}))["result"]
given = M.handle(make_request("marketing", "write_captions", params={"plan": plan}), llm=safe_llm)
check("task: accepts a ready plan from plan_content", given["status"] == "ok" and len(given["result"]["items"]) == len(plan["items"]))
check("task: the caller's plan is not modified", all(i["caption_draft"] is None for i in plan["items"]))
check("task: a broken plan is BAD_PARAM", M.handle(make_request("marketing", "write_captions", params={"plan": {"items": []}}), llm=safe_llm)["error"]["code"] == "BAD_PARAM")
check("task: bad seo_keywords is BAD_PARAM", M.handle(make_request("marketing", "write_captions", params={"posts_csv_path": CSV}, context={"seo_keywords": "x"}), llm=safe_llm)["error"]["code"] == "BAD_PARAM")
check("task: a bad plan_content parameter is passed through", M.handle(req(posts_per_week=0), llm=safe_llm)["error"]["code"] == "BAD_PARAM")

# ---------- through the single entry point, offline ----------
os.environ["MARKETPILOT_LLM"] = "mock"
d = dispatch({"agent": "marketing", "task": "write_captions", "params": {"week_start": "2026-12-07"}, "context": {"top_questions": Q}}) if os.environ.get("MARKETPILOT_POSTS_CSV") else dispatch({"agent": "marketing", "task": "write_captions", "params": {"posts_csv_path": CSV, "week_start": "2026-12-07"}, "context": {"top_questions": Q}})
check("dispatch: mock mode works offline", d["status"] == "ok" and d["result"]["llm"]["provider"] == "mock")
os.environ.pop("MARKETPILOT_LLM")

# ---------- comparing models ----------
tick = iter(range(0, 1000, 2))
comparison_items = [next(i for i in items if i["topic_key"] == "warranty"),
                    next(i for i in items if i["needs_owner_check"])]
model_calls = {"model-a": 0, "model-b": 0}
def counted_safe(system, user):
    model_calls["model-a"] += 1
    return safe_llm(system, user)
def counted_boom(system, user):
    model_calls["model-b"] += 1
    raise L.LLMError("Groq rejected the API key (HTTP 401/403)")
cmp = compare_models(comparison_items, facts.OWNER_GOALS, ["model-a", "model-b"],
                     lambda m: counted_safe if m == "model-a" else counted_boom,
                     n_items=2, now=lambda: next(tick))
check("compare: one row per item per model", len(cmp["model-a"]) == 2 and len(cmp["model-b"]) == 2)
check("compare: a failing model is reported, not fatal", cmp["model-b"][0]["caption"] is None and "LLMError" in cmp["model-b"][0]["issues"][0])
check("compare: pending owner items are held for both models without an LLM call",
      all(row["caption"] is None and row["attempts"] == 0
          and comparison_items[1]["check_reason"] in " ".join(row["issues"])
          for row in (cmp["model-a"][1], cmp["model-b"][1])) and model_calls == {"model-a": 1, "model-b": 1})

print("\nAll Stage 4 tests passed")
