"""Caption writer + safety guard. The LLM only writes wording; the guard decides what may be shown."""
import re
import time
from datetime import date

from marketpilot.llm import clean
from marketpilot.tools.arabic import normalize
from marketpilot.tools.facts import CONFIRMED_PRICES
from marketpilot.tools.keywords import SEED_KEYWORDS
from marketpilot.tools.planner import POST_FORMATS, TOPICS, WEEKDAY_AR

SYSTEM_AR = """أنت كاتب محتوى لمحل أثاث أردني اسمه LeMoN على إنستغرام. اكتب كابشنًا قصيرًا من سطرين إلى أربعة أسطر بلهجة أردنية محكية وطبيعية، لا بالفصحى الرسمية.
قواعد صارمة:
- استخدم فقط المعلومات المكتوبة في قسم "المعلومات المسموحة". لا تخترع أي معلومة.
- لا تكتب أي رقم أو سعر إلا إذا كان مكتوباً حرفياً في المعلومات المسموحة.
- لا تذكر التقسيط ولا الخصومات ولا مواعيد التسليم ولا عدد الأيام ولا توفر البضاعة ولا التوصيل المجاني.
- لا تقل إننا الأرخص أو الأفضل.
- لا تدّعِ أن العملاء يسألون عن موضوع كثيراً أو أنه أكثر سؤال/طلب إلا إذا ورد هذا العدد أو الترتيب صراحة في البيانات المسموحة.
- اختم بدعوة تواصل فقط مثل "راسلونا على الخاص"؛ لا تعد بالرد أو بتوقيت الرد أو بخدمة غير مؤكدة.
- نوّع الافتتاحية وترتيب الجمل، واستخدم تعبيرات أردنية بسيطة مثل "عنا" و"إذا حابين" عندما تلائم السياق.
- ابتعد عن وصف الجودة أو الراحة أو الخامات أو الميزات إلا إذا وردت حرفيًا ضمن المعلومات المسموحة.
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
    (r"بنرد|رح نرد|راح نرد|نرد عليك|نرد عليكم|منكون معك|منكون معكم|بنكون معك|بنكون معكم|جاهزين نسمعك|جاهزين نسمعكم", "promises an unverified customer response"),
    (r"الافضل|احسن|اجود|اعلى جوده|رقم 1|رقم واحد", "claims to be the best"),
]
# Strict checks used for generated captions. These reject factual claims that are not
# present in the project's approved topic/price data; subjective phrasing remains subject to owner review.
_UNSUPPORTED_FACT_CLAIMS = [
    (r"جوده|متين|مقاوم|ضد الماء|ضد الخدش|خشب|جلد|مخمل|قطن|قماش|معدن|حديد|سهل التنظيف|صنع في|صناعة اردنيه|مستورد|مصنوع من|بخامه|باللون|الوان|مريح|مريحه|راحه|يتحمل|يستحمل|مضاد للحساسيه|امن للاطفال|صديق للبيئه|قابل للطي|تخزين اضافي", "contains an unsupported product fact"),
]
_UNSUPPORTED_SOCIAL_PROOF_CLAIMS = [
    (r"(?:اول|اكثر)\s+(?:سؤال|شي|شيء)\s+(?:بنسمعه|بنسمع|بنسمعو)|(?:دايما|دائما)\s+(?:اول|اكثر)\s+(?:سؤال|شي|شيء)\s+(?:بنسمعه|بنسمع)",
     "contains an unverified customer-demand or social-proof claim"),
    (r"(?:كثير|كتير)\s+(?:منكم|من العملاء|من الزباين).*?(?:بسال|بتسأل|بسأل)|(?:اغلب|معظم|كل)\s+(?:الناس|العملاء|الزباين).*?(?:بسال|بتسأل|بسأل)",
     "contains an unverified customer-demand or social-proof claim"),
    (r"most\s+(?:asked|popular)|customers?\s+(?:often|always)\s+ask", "contains an unverified customer-demand or social-proof claim"),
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
    "warranty": r"ضمان|كفال|مكفول", "delivery_area": r"الاردن", "delivery_fees": r"توصيل",
    "payment_methods": r"كاش|كليك|cliq|نقد", "mattress_note": r"فرش|مرتب", "black_friday": r"عروض|عرض",
    "standard_sizes": r"خزانه|دولاب|wardrobe|كورنر|corner|(?:ال)?زاويه|ركن",
}
_NEEDS_A_NUMBER = {"price_range", "standard_sizes", "warranty"}
_CURRENCY = r"دينار|دنانير|jod|\bjd\b"
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_APPROVED_SEO_KEYWORDS = {row[0] for row in SEED_KEYWORDS}
_CAPTION_STYLE_GUIDES = (
    "البنية 1: ابدأ بمعلومة الموضوع مباشرة، ثم جملة قصيرة، ثم دعوة للمراسلة.",
    "البنية 2: ابدأ بسؤال أردني بسيط مرتبط بالموضوع، ثم اذكر الحقيقة المسموحة، واختم بدعوة مختلفة.",
    "البنية 3: ابدأ بعبارة محكية خفيفة مرتبطة بالموضوع، ثم اذكر الحقيقة فقط، ولا تكرر ترتيب البنية السابقة.",
)


def opening_phrase(caption):
    """Normalized first four words, used to avoid repeated openings in one content plan."""
    if not isinstance(caption, str):
        return ""
    first_line = normalize(caption.strip().splitlines()[0]) if caption.strip() else ""
    return " ".join(re.findall(r"[\w\u0600-\u06FF]+", first_line)[:4])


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
        if item.get("topic_key") == "warranty" and reason == "promises a guarantee":
            pattern = r"نضمن|مضمون"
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
        trusted_angle = normalize(_trusted_topic(item)["angle"]) if _trusted_topic(item) else ""
        for pattern, reason in _UNSUPPORTED_FACT_CLAIMS:
            if re.search(pattern, text) and not re.search(pattern, trusted_angle):
                problems.append(reason)
        for pattern, reason in _UNSUPPORTED_SOCIAL_PROOF_CLAIMS:
            if re.search(pattern, text) and not re.search(pattern, trusted_angle):
                problems.append(reason)
        if item.get("topic_key") == "standard_sizes" and _wrong_standard_size_product(text):
            problems.append("assigns a confirmed size to the wrong product")
        if item.get("topic_key") == "warranty" and _wrong_warranty_duration_product(text):
            problems.append("assigns a confirmed warranty duration to the wrong product")
    if any(re.search(pattern, text) for pattern in UNCONFIRMED_TAILOR_MADE_CLAIMS):
        problems.append("contains an unconfirmed custom-tailoring claim")
    return problems


def _wrong_standard_size_product(text):
    """Check the approved wardrobe/corner size association, not just the number set."""
    text = text.translate(_DIGITS)
    product_matches = list(re.finditer(r"خزانه|دولاب|wardrobe|كورنر|corner|(?:ال)?زاويه|ركن", text))
    for i, match in enumerate(product_matches):
        end = product_matches[i + 1].start() if i + 1 < len(product_matches) else len(text)
        segment = text[match.end():min(end, match.end() + 50)]
        numbers = set(re.findall(r"\d+(?:\.\d+)?", segment))
        term = match.group(0)
        allowed = {"5.5", "6"} if term in ("كورنر", "corner", "زاويه", "الزاويه", "ركن") else {"240"}
        if numbers - allowed:
            return True
    return False


def _wrong_warranty_duration_product(text):
    """Do not allow the confirmed 4/3-year durations to be swapped between product groups."""
    text = text.translate(_DIGITS)
    product_matches = list(re.finditer(r"غرفه? النوم|غرف|كنب|سفره|كورنر|corner", text))
    for i, match in enumerate(product_matches):
        end = product_matches[i + 1].start() if i + 1 < len(product_matches) else len(text)
        segment = text[match.end():min(end, match.end() + 40)]
        numbers = set(re.findall(r"\d+(?:\.\d+)?", segment))
        term = match.group(0)
        allowed = {"4"} if term.startswith("غرف") else {"3"}
        if numbers - allowed:
            return True
    return False


def build_user_prompt(item, goals, seo_keywords=(), style_index=0, avoid_openings=()):
    topic = _trusted_topic(item)
    if topic is None or _fact_context_issues(item, allow_legacy_alias=True):
        raise ValueError("caption topic/prices must match trusted project facts")
    _validate_prompt_schedule(item)
    if not isinstance(seo_keywords, (list, tuple)) or any(not isinstance(k, str) or k not in _APPROVED_SEO_KEYWORDS for k in seo_keywords):
        raise ValueError("SEO keywords must come from the curated keyword list")
    if isinstance(style_index, bool) or not isinstance(style_index, int):
        raise ValueError("style_index must be an integer")
    if not isinstance(avoid_openings, (list, tuple)) or any(not isinstance(x, str) for x in avoid_openings):
        raise ValueError("avoid_openings must be a list of strings")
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
    lines.append(_CAPTION_STYLE_GUIDES[style_index % len(_CAPTION_STYLE_GUIDES)])
    if avoid_openings:
        lines.append("تجنب افتتاحيات الكابشنات السابقة ولا تكررها حرفيًا أو بنفس ترتيب الجمل: " + " | ".join(avoid_openings[:5]))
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


def write_caption(item, llm, goals, seo_keywords=(), max_attempts=2, style_index=0, avoid_openings=()):
    if isinstance(item, dict):
        if item.get("needs_owner_check") is True:
            reason = item.get("check_reason")
            issue = "owner confirmation required before caption drafting"
            if isinstance(reason, str) and reason.strip():
                issue += f": {reason.strip()}"
            return {"caption": None, "attempts": 0, "issues": [issue]}
        if item.get("topic_key") in _BLOCKED_OWNER_FACT_TOPICS:
            return {"caption": None, "attempts": 0, "issues": ["topic needs owner confirmation before caption drafting"]}
    user = build_user_prompt(item, goals, seo_keywords, style_index=style_index, avoid_openings=avoid_openings)
    problems, prompt = [], user
    for attempt in range(1, max_attempts + 1):
        raw = clean(llm(SYSTEM_AR, prompt))
        text = sanitize(raw)
        problems = check_caption(text, item, strict_facts=True)
        current_opening = opening_phrase(text)
        if current_opening and current_opening in {opening_phrase(value) for value in avoid_openings}:
            problems.append("repeats an opening used by another caption in this plan")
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


def write_caption_from_config(item, llm, config, seo_keywords=(), max_attempts=2, style_index=0, avoid_openings=()):
    """Generate and validate a caption using only the selected company's Marketing config."""
    import re
    rules = config["caption_validation"]
    topic = config["topics"].get(item.get("topic_key"))
    if not topic or item.get("topic") != topic["angle"]:
        return {"caption": None, "attempts": 0, "issues": ["topic does not match selected company's configuration"]}
    if item.get("needs_owner_check") or item.get("topic_key") in rules["blocked_owner_topics"]:
        reason = item.get("check_reason") or "topic requires owner confirmation"
        return {"caption": None, "attempts": 0, "issues": [reason]}
    if item.get("confirmed_prices", []) != config.get("topic_prices", {}).get(item["topic_key"], []):
        return {"caption": None, "attempts": 0, "issues": ["price facts do not match selected company's configured topic prices"]}
    if item.get("format") not in config["post_formats"]:
        return {"caption": None, "attempts": 0, "issues": ["unsupported post format for selected company"]}
    try:
        on_date = date.fromisoformat(item["date"])
    except (KeyError, TypeError, ValueError):
        return {"caption": None, "attempts": 0, "issues": ["caption date must be an ISO date"]}
    if item.get("weekday") != config["weekday_labels"][str(on_date.weekday())]:
        return {"caption": None, "attempts": 0, "issues": ["caption weekday does not match its date"]}
    approved_keywords = set(config["seo_keywords"])
    if any(k not in approved_keywords for k in seo_keywords):
        return {"caption": None, "attempts": 0, "issues": ["SEO keyword is not approved by selected company's configuration"]}

    facts = [topic["angle"]]
    for price in item.get("confirmed_prices", []):
        template = rules["price_fact_templates"][price["price_type"]]
        facts.append(template.format(category=price["category"], variant=price["variant"],
                                     size=price.get("size") or "", min=price.get("min_jod"),
                                     max=price.get("max_jod"), currency="JOD"))
    labels = rules["goal_labels"]
    goals = "، ".join(labels.get(goal, goal) for goal in config["goals"])
    guides = rules["style_guides"]
    guide = guides[style_index % len(guides)] if guides else "Write a concise caption using only the supplied facts."
    prompt_lines = [f"Business: {config['business_name']}", f"Language: {config['language']}",
                    f"Tone: {config['tone']}", f"Post format: {item['format']}",
                    f"Publish date: {item['date']}", "Approved facts:", *[f"- {fact}" for fact in facts],
                    f"Marketing goals: {goals}", guide]
    if seo_keywords:
        prompt_lines.append("Approved SEO keywords: " + ", ".join(seo_keywords))
    if avoid_openings:
        prompt_lines.append("Avoid these previous openings: " + " | ".join(avoid_openings[:5]))
    prompt_lines.append("Do not invent prices, product attributes, availability, guarantees, delivery promises, or customer claims.")
    user_prompt = "\n".join(prompt_lines)

    def validate(text):
        issues = []
        if not isinstance(text, str) or not text.strip():
            return ["empty caption"]
        if not rules["min_length"] <= len(text) <= rules["max_length"]:
            issues.append("caption length is outside configured bounds")
        letters = [c for c in text if c.isalpha()]
        arabic = [c for c in letters if "\u0600" <= c <= "\u06ff"]
        if letters and len(arabic) / len(letters) < rules["min_arabic_ratio"]:
            issues.append("caption language ratio is below configured minimum")
        if re.search(r"[\[\]{}<>]|https?://|www\.", text):
            issues.append("contains a placeholder, link or markup")
        norm = normalize(text)
        for field in ("banned_claims", "unsupported_fact_claims", "unsupported_social_proof_claims", "unconfirmed_claims"):
            for row in rules[field]:
                if re.search(row["pattern"], norm):
                    issues.append(row["reason"])
        required = rules["required_patterns"].get(item["topic_key"])
        required_terms = topic.get("required_terms", [])
        if required and not re.search(required, norm):
            issues.append("caption does not include the configured topic terms")
        if required_terms and not any(re.search(term, norm) for term in required_terms):
            issues.append("caption does not include any configured required term")
        if re.search(rules["currency_pattern"], norm) and item["topic_key"] not in rules["currency_allowed_topics"] and not item.get("confirmed_prices"):
            issues.append("mentions currency without configured confirmed prices")
        allowed = set(re.findall(r"\d+(?:\.\d+)?", topic["angle"].translate(_DIGITS)))
        for price in item.get("confirmed_prices", []):
            allowed.update(str(int(price[k])) for k in ("min_jod", "max_jod") if price.get(k) is not None)
            allowed.update(re.findall(r"\d+(?:\.\d+)?", (price.get("size") or "").translate(_DIGITS)))
        used = _numbers(text)
        if used - allowed:
            issues.append("uses numbers not present in selected company's approved facts")
        if item["topic_key"] in rules["number_required_topics"] and not (used & allowed):
            issues.append("caption omits a required confirmed number")
        for row in rules["number_association_rules"]:
            matches = list(re.finditer(row["product_pattern"], norm))
            for index, match in enumerate(matches):
                end = matches[index + 1].start() if index + 1 < len(matches) else len(norm)
                segment = norm[match.end():min(end, match.end() + row["max_segment_chars"])]
                segment_numbers = set(re.findall(r"\d+(?:\.\d+)?", segment))
                allowed_for_match = set(row["allowed_numbers_by_match"].get(match.group(0), row["default_allowed_numbers"]))
                if segment_numbers - allowed_for_match:
                    issues.append("number is associated with the wrong product")
                    break
        return issues

    previous, raw = [], ""
    for attempt in range(1, max_attempts + 1):
        raw = clean(llm(config["system_prompt"], user_prompt))
        caption = sanitize(raw)
        issues = validate(caption)
        opening = opening_phrase(caption)
        if opening and opening in {opening_phrase(value) for value in avoid_openings}:
            issues.append("repeats an opening used by another caption in this plan")
        if not issues:
            return {"caption": caption, "attempts": attempt, "issues": []}
        user_prompt += "\nPrevious draft rejected. Fix: " + "; ".join(issues)
        previous = issues
    return {"caption": None, "attempts": max_attempts, "issues": previous, "raw_last": raw}
