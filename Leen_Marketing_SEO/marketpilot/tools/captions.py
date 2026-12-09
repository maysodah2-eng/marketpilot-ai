"""Caption writer + safety guard. The LLM only writes wording; the guard decides what may be shown."""
import re
import time
from datetime import date

from marketpilot.llm import clean
from marketpilot.tools.arabic import normalize
from marketpilot.tools.facts import CONFIRMED_PRICES
from marketpilot.tools.keywords import SEED_KEYWORDS
from marketpilot.tools.planner import POST_FORMATS, TOPICS, WEEKDAY_AR

SYSTEM_AR = """أنت كاتب محتوى لمحل أثاث أردني اسمه LeMoN على إنستغرام. اكتب كابشن واحد قصير بلهجة أردنية بسيطة ومهذبة، من سطرين إلى أربعة أسطر.
قواعد صارمة:
- استخدم فقط المعلومات المكتوبة في قسم "المعلومات المسموحة". لا تخترع أي معلومة.
- لا تكتب أي رقم أو سعر إلا إذا كان مكتوباً حرفياً في المعلومات المسموحة.
- لا تذكر التقسيط ولا الخصومات ولا مواعيد التسليم ولا عدد الأيام ولا توفر البضاعة ولا التوصيل المجاني.
- لا تقل إننا الأرخص أو الأفضل.
- اختم بدعوة لطيفة لمراسلتنا على الخاص.
- اكتب الكابشن فقط، بدون عنوان ولا شرح ولا اقتباس."""

_BANNED = [
    (r"تقسيط|اقساط|فوايد|فوائد", "mentions installments"),
    (r"خصم|خصومات|تخفيض|تنزيل|تنزيلات", "mentions discounts"),
    (r"مجاني|مجانا|ببلاش", "promises something free"),
    (r"ارخص|افضل سعر|اقل سعر", "claims the cheapest price"),
    (r"متوفر|متوفره|جاهز للتسليم|استلام فوري|فورا|فوري", "promises availability or instant delivery"),
    (r"خلال\s+(\S+\s+){0,2}(يوم|ايام|اسبوع|اسابيع|شهر)", "states a delivery time"),
    (r"باسرع وقت|اسرع وقت|بسرعه|وقت قياسي|بلمح|توصيل\s+(سريع|فوري)|تسليم\s+سريع|شحن\s+سريع|يوصل\s+سريع", "promises speed"),
    (r"نضمن|ضمان|مضمون", "promises a guarantee"),
    (r"الافضل|احسن|اجود|اعلى جوده|رقم 1|رقم واحد", "claims to be the best"),
]
# Strict checks used for generated captions. These reject factual claims that are not
# present in the project's approved topic/price data; subjective phrasing remains subject to owner review.
_UNSUPPORTED_FACT_CLAIMS = [
    (r"جوده|متين|مقاوم|ضد الماء|ضد الخدش|خشب|جلد|مخمل|قطن|قماش|معدن|حديد|سهل التنظيف|صنع في|مصنوع من|باللون|الوان", "contains an unsupported product fact"),
]
# Add normalized Arabic or English patterns here when reviewing additional ways a
# caption could imply custom work. These claims remain unapproved across all topics.
UNCONFIRMED_TAILOR_MADE_CLAIMS = [
    r"(?:تفصيل|تفصل|تتفصل|بتتفصل|يتفصل|مفصل|مفصله|مصمم|مصممه|مصنوع|مصنوعه)\s+(?:حسب|علي)\s+(?:ال)?(?:طلب(?:ك)?|مقاس(?:ك|اتك)?|قياس(?:ك)?|ذوق(?:ك)?)",
    r"(?:حسب|علي)\s+(?:ال)?(?:طلب(?:ك)?|مقاس(?:ك|اتك)?|قياس(?:ك)?)",
    r"علي\s+قياس(?:ك)?",
    r"made\s+to\s+(?:order|measure)|custom[- ]made|tailor[- ]made",
]
_BLOCKED_OWNER_FACT_TOPICS = {"tailor_made", "black_friday"}
# The caption must really talk about its topic (regex on normalized text). Prices and sizes are checked by number instead.
_REQUIRED = {
    "warranty": r"كفال|مكفول", "delivery_area": r"الاردن", "delivery_fees": r"توصيل",
    "payment_methods": r"كاش|كليك|cliq|نقد", "mattress_note": r"فرش|مرتب", "black_friday": r"عروض|عرض",
}
_NEEDS_A_NUMBER = {"price_range", "standard_sizes"}
_CURRENCY = r"دينار|دنانير|jod|\bjd\b"
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_APPROVED_SEO_KEYWORDS = {row[0] for row in SEED_KEYWORDS}


def _trusted_topic(item):
    if not isinstance(item, dict):
        return None
    key = item.get("topic_key")
    return TOPICS.get(key) if isinstance(key, str) else None


def _trusted_prices(item):
    return CONFIRMED_PRICES if isinstance(item, dict) and item.get("topic_key") == "price_range" else []


def _fact_context_issues(item, allow_legacy_alias=False):
    topic = _trusted_topic(item)
    if topic is None:
        return ["unknown or untrusted topic"]
    issues = []
    legacy_price_alias = allow_legacy_alias and item.get("topic_key") == "price_range" and item.get("topic") == "Confirmed prices only"
    if item.get("topic") != topic["angle"] and not legacy_price_alias:
        issues.append("topic does not match the trusted topic catalog")
    if item.get("confirmed_prices", []) != _trusted_prices(item):
        issues.append("confirmed prices do not match trusted owner-confirmed prices")
    return issues


def _validate_prompt_schedule(item):
    if not isinstance(item.get("format"), str) or item["format"] not in POST_FORMATS:
        raise ValueError("caption format must be a supported post format")
    try:
        on_date = date.fromisoformat(item["date"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("caption date must be an ISO date")
    if item.get("weekday") != WEEKDAY_AR[on_date.weekday()]:
        raise ValueError("caption weekday does not match its date")

# Arabic number words -> value (normalized spelling: ة->ه, أ->ا, ى->ي). 'واحد' is left out on purpose.
_UNITS = {"اثنين": 2, "اثنان": 2, "ثنتين": 2, "ثلاث": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5, "ست": 6, "سته": 6,
          "سبع": 7, "سبعه": 7, "ثمان": 8, "ثماني": 8, "ثمانيه": 8, "تسع": 9, "تسعه": 9, "عشر": 10, "عشره": 10}
_TENS = {"عشرين": 20, "ثلاثين": 30, "اربعين": 40, "خمسين": 50, "ستين": 60, "سبعين": 70, "ثمانين": 80, "تسعين": 90}
_HUNDREDS = {"مئه": 100, "مائه": 100, "ميه": 100, "مايه": 100, "مئتين": 200, "مائتين": 200, "ميتين": 200}
for _u, _m in [("ثلاث", 3), ("ثلث", 3), ("اربع", 4), ("خمس", 5), ("ست", 6), ("سبع", 7), ("ثمان", 8), ("ثماني", 8), ("تسع", 9)]:
    for _suffix in ("مئه", "مائه", "ميه", "مايه"):
        _HUNDREDS[_u + _suffix] = _m * 100
_THOUSANDS = {"الف": 1000, "الاف": 1000, "الفين": 2000}
_NUMWORDS = {**_UNITS, **_TENS, **_HUNDREDS, **_THOUSANDS}


def _word_value(token):
    for prefix in ("", "و", "ب", "بو", "ل", "لل"):
        if token.startswith(prefix) and token[len(prefix):] in _NUMWORDS:
            return token[len(prefix):]
    return None


def numbers_in_words(text):
    """'مئة وستة وخمسين' -> {'156'}: numbers written as Arabic words, so they cannot slip past the digit check."""
    found, total = set(), None
    for token in re.findall(r"[\u0600-\u06FF]+", normalize(text)):
        word = _word_value(token)
        if word is None:
            if total is not None:
                found.add(str(total)); total = None
            continue
        v = _NUMWORDS[word]
        if word in _THOUSANDS:
            total = v if word == "الفين" else (total or 1) * 1000
        else:
            total = (total or 0) + v
    if total is not None:
        found.add(str(total))
    return found


def _numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", text.translate(_DIGITS))) | numbers_in_words(text)


def allowed_numbers(item):
    topic = _trusted_topic(item)
    if topic is None:
        return set()
    nums = _numbers(topic["angle"])
    for p in _trusted_prices(item):
        for k in ("min_jod", "max_jod"):
            if p.get(k) is not None:
                nums.add(str(int(p[k])))
        nums |= set(re.findall(r"\d+(?:\.\d+)?", (p.get("size") or "").translate(_DIGITS)))   # sizes are shown to the model too
    return nums


def sanitize(text):
    """Hashtags are added by the agent, so remove any the model wrote; also drop markdown marks and bullets."""
    t = re.sub(r"#\S+", "", text or "")
    t = t.replace("**", "").replace("__", "")
    t = re.sub(r"^\s*[-•*]\s+", "", t, flags=re.M)
    return re.sub(r"[ \t]+\n", "\n", t).strip()


def check_caption(caption, item, strict_facts=False):
    """Return validation problems. Generated captions use strict_facts=True."""
    problems = []
    if not isinstance(caption, str) or not caption.strip():
        return ["empty caption"]
    problems.extend(_fact_context_issues(item, allow_legacy_alias=not strict_facts))
    text = normalize(caption)
    if not 15 <= len(caption) <= 700:
        problems.append(f"length {len(caption)} is outside 15-700 characters")
    letters = [c for c in caption if c.isalpha()]
    arabic = [c for c in letters if "\u0600" <= c <= "\u06FF"]
    if letters and len(arabic) / len(letters) < 0.6:
        problems.append("less than 60% Arabic letters")
    if re.search(r"[\[\]{}<>]|https?://|www\.", caption):
        problems.append("contains a placeholder, link or markup")
    used = _numbers(caption)
    extra = used - allowed_numbers(item)
    if extra:
        problems.append(f"uses numbers that are not allowed: {sorted(extra, key=float)}")
    trusted_prices = _trusted_prices(item)
    if re.search(_CURRENCY, text) and not (trusted_prices or item.get("topic_key") == "delivery_fees"):
        problems.append("mentions a price or currency without a confirmed price")
    for pattern, reason in _BANNED:
        if item.get("topic_key") == "black_friday" and reason == "mentions discounts":
            pattern = r"خصم|خصومات|تخفيض|تنزيل|تنزيلات"       # the word 'offers' is allowed; discounts are not
        if re.search(pattern, text):
            problems.append(reason)
    key = item.get("topic_key")
    if key in _REQUIRED and not re.search(_REQUIRED[key], text):
        problems.append("does not talk about its topic")
    if key in _NEEDS_A_NUMBER and not (used & allowed_numbers(item)):
        problems.append("does not state any of the confirmed numbers for its topic")
    if strict_facts:
        if item.get("topic_key") in _BLOCKED_OWNER_FACT_TOPICS:
            problems.append("topic needs owner confirmation before caption drafting")
        for pattern, reason in _UNSUPPORTED_FACT_CLAIMS:
            if re.search(pattern, text):
                problems.append(reason)
    if any(re.search(pattern, text) for pattern in UNCONFIRMED_TAILOR_MADE_CLAIMS):
        problems.append("contains an unconfirmed custom-tailoring claim")
    return problems


def build_user_prompt(item, goals, seo_keywords=()):
    topic = _trusted_topic(item)
    if topic is None or _fact_context_issues(item, allow_legacy_alias=True):
        raise ValueError("caption topic/prices must match trusted project facts")
    _validate_prompt_schedule(item)
    if not isinstance(seo_keywords, (list, tuple)) or any(not isinstance(k, str) or k not in _APPROVED_SEO_KEYWORDS for k in seo_keywords):
        raise ValueError("SEO keywords must come from the curated keyword list")
    facts = [f"- {topic['angle']}"]
    for p in _trusted_prices(item):
        if p["price_type"] == "depends":
            facts.append(f"- {p['category']} {p['variant']} {p['size']}: السعر حسب الموديل (بدون رقم)")
        else:
            rng = f"{p['min_jod']}" if p["min_jod"] == p["max_jod"] else f"من {p['min_jod']} إلى {p['max_jod']}"
            facts.append(f"- {p['category']} {p['variant']} {p['size'] or ''}: {rng} دينار")
    lines = [f"الصيغة: {item['format']}", f"يوم النشر: {item['weekday']} {item['date']}",
             "المعلومات المسموحة (الموضوع بالإنجليزي، واكتب الكابشن بالعربي):", *facts,
             "أهداف المحل: " + "، ".join({"sales": "مبيعات", "followers": "متابعين", "fast_replies": "رد أسرع"}.get(g, g) for g in goals)]
    if item.get("topic_key") == "black_friday":
        lines.append("مسموح تذكر كلمة \"عروض\" فقط، بدون نسب ولا أسعار.")
    if seo_keywords:
        lines.append("كلمات يفضّل إدخالها بشكل طبيعي إن ناسبت (حد أقصى كلمتين): " + "، ".join(list(seo_keywords)[:2]))
    return "\n".join(lines)


def to_hashtag(keyword):
    return "#" + keyword.strip().replace(" ", "_") if re.fullmatch(r"[\u0600-\u06FF ]+", keyword.strip()) else None


def suggest_hashtags(seo_keywords, limit=5):
    """Local tags first (only 4 of 89 posts used #amman), then Arabic keywords the SEO agent found missing. A hypothesis, not a proven boost."""
    tags = ["#عمان", "#الاردن"]
    for k in seo_keywords if isinstance(seo_keywords, (list, tuple)) else ():
        if k not in _APPROVED_SEO_KEYWORDS:
            continue
        h = to_hashtag(k)
        if h and h not in tags:
            tags.append(h)
    return tags[:limit]


def write_caption(item, llm, goals, seo_keywords=(), max_attempts=2):
    if isinstance(item, dict):
        if item.get("needs_owner_check") is True:
            reason = item.get("check_reason")
            issue = "owner confirmation required before caption drafting"
            if isinstance(reason, str) and reason.strip():
                issue += f": {reason.strip()}"
            return {"caption": None, "attempts": 0, "issues": [issue]}
        if item.get("topic_key") in _BLOCKED_OWNER_FACT_TOPICS:
            return {"caption": None, "attempts": 0, "issues": ["topic needs owner confirmation before caption drafting"]}
    user = build_user_prompt(item, goals, seo_keywords)
    problems, prompt = [], user
    for attempt in range(1, max_attempts + 1):
        raw = clean(llm(SYSTEM_AR, prompt))
        text = sanitize(raw)
        problems = check_caption(text, item, strict_facts=True)
        if not problems:
            return {"caption": text, "attempts": attempt, "issues": []}
        prompt = user + "\nالمحاولة السابقة مرفوضة للأسباب التالية، صحّحيها: " + "؛ ".join(problems)
    return {"caption": None, "attempts": max_attempts, "issues": problems, "raw_last": raw}


def compare_models(items, goals, models, make_llm, n_items=3, now=time.time):
    """Run the same items through several models so a human can judge the Arabic. make_llm(model) -> llm function."""
    out = {}
    for model in models:
        llm, rows = make_llm(model), []
        for item in items[:n_items]:
            t0 = now()
            try:
                r = write_caption(item, llm, goals)
                rows.append({"topic_key": item["topic_key"], "seconds": round(now() - t0, 1), **r})
            except Exception as e:
                rows.append({"topic_key": item["topic_key"], "seconds": round(now() - t0, 1), "caption": None,
                             "attempts": 0, "issues": [f"{type(e).__name__}: {e}"]})
        out[model] = rows
    return out
