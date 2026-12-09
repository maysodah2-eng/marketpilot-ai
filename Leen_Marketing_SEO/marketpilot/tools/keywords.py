"""Keyword tools. Keywords come from the customers' own words (DMs + comments) and the Highlights
categories. There is NO search-volume data, so nothing here claims a keyword is popular on Google."""
import re
from collections import Counter

from marketpilot.tools.arabic import normalize

# (keyword, type, intent, source, variants that count as "used" in a caption/hashtag)
_CV, _HL = "customer vocabulary (DMs + comments)", "Highlights categories"
SEED_KEYWORDS = [
    ("غرف نوم", "category", "browse", _CV, ["غرفه نوم", "غرف نوم", "ماستر"]),
    ("غرف شبابية", "category", "browse", _HL, ["غرف شباب", "غرفه شباب", "شبابيه"]),
    ("غرف فردية", "category", "browse", _HL, ["غرف فرديه", "غرفه فرديه"]),
    ("سرير / تخت", "category", "browse", _CV, ["سرير", "تخت"]),
    ("مفرد ونص", "category", "browse", _CV, ["مفرد ونص"]),
    ("كينج سايز", "category", "browse", _CV, ["كينج", "king"]),
    ("كورنر", "category", "browse", _CV, ["كورنر", "corner"]),
    ("طقم كنب", "category", "browse", _CV, ["كنب", "sofa"]),
    ("سفرة", "category", "browse", _CV, ["سفره"]),
    ("خزانة", "category", "browse", _CV, ["خزانه", "خزاين", "خزانات", "wardrobe"]),
    ("تسريحة / تواليت", "category", "browse", _CV, ["تسريحه", "تواليت"]),
    ("دريسنج روم", "category", "browse", _CV, ["دريسنج", "dressing"]),
    ("مكتب / بيرو", "category", "browse", _CV, ["بيرو", "مكتب"]),
    ("كومدينا", "category", "browse", _CV, ["كومدينا", "كوميدينا"]),
    ("مراية", "category", "browse", _CV, ["مرايه", "مرايا"]),
    ("ببلز", "style", "browse", _HL, ["ببلز", "bubbles"]),
    ("بوكليه", "style", "browse", _HL, ["بوكليه", "بوكلي", "boucle"]),
    ("تيدي", "style", "browse", _HL, ["تيدي", "teddy"]),
    ("تشسترفيلد", "style", "browse", _HL, ["تشسترفيلد", "chesterfield"]),
    ("قزاز مدخن", "style", "browse", _HL, ["قزاز"]),
    ("كابيتونيه", "style", "browse", _HL, ["كابيتونيه", "كابتونيه"]),
    ("Tv unit", "style", "browse", _HL, ["tv unit", "tvunit"]),
    ("غرف عرسان", "audience", "browse", _CV, ["عرسان", "عروس", "عريس"]),
    ("تفصيل", "service", "buy", _CV, ["تفصيل", "نفصل", "بنفصل"]),
    ("توصيل", "service", "service", _CV, ["توصيل"]),
    ("كفالة", "service", "service", _CV, ["كفاله"]),
]

LOCAL_TAGS = {"#amman", "#jordan", "#عمان", "#الاردن", "#jo"}
GENERIC_TAGS = {"#fyp", "#explore", "#post", "#reels", "#viral", "#foryou", "#trend", "#love"}
LONG_TAIL_CATEGORIES = ["غرف نوم", "كورنر", "طقم كنب", "سفرة", "خزانة"]


def _hashtags(text):
    return {t.lower() for t in re.findall(r"#\w+", text) if isinstance(text, str)} if isinstance(text, str) else set()


def _tokens(text):
    """Tokenize normalized text; treat hashtag underscores as word separators."""
    return re.findall(r"[^\W_]+", normalize(text).replace("_", " "))


def _token_matches(actual, expected):
    if actual == expected:
        return True
    # Match common attached Arabic articles/conjunctions while retaining token boundaries.
    if re.search(r"[\u0600-\u06FF]", expected):
        return any(actual == prefix + expected for prefix in
                   ("ال", "وال", "فال", "بال", "كال", "لل", "وبال", "ولل", "فبال", "و", "ف", "ب", "ك", "ل"))
    return False


def _contains_phrase(post_tokens, variant_tokens):
    size = len(variant_tokens)
    return bool(size) and any(
        all(_token_matches(post_tokens[i + j], variant_tokens[j]) for j in range(size))
        for i in range(len(post_tokens) - size + 1)
    )


def keyword_coverage(df):
    """Count complete normalized token/phrase mentions in captions and hashtags."""
    texts = [_tokens(f"{c} {h}") for c, h in zip(df["caption"].fillna(""), df["hashtags"].fillna(""))]
    rows = []
    for keyword, ktype, intent, source, variants in SEED_KEYWORDS:
        vs = [_tokens(v) for v in variants]
        n = sum(1 for post in texts if any(_contains_phrase(post, v) for v in vs))
        rows.append({"keyword": keyword, "type": ktype, "intent": intent, "source": source,
                     "verified_on_google": False, "posts_mentioning": n,
                     "coverage": "used" if n else "gap",
                     "coverage_basis": "complete token/phrase mentions in supplied post captions and hashtags"})
    return rows


def hashtag_stats(df, top_n=10):
    per_post = Counter()
    for h in df["hashtags"].fillna(""):
        per_post.update(_hashtags(h))
    total_uses = sum(per_post.values())
    generic_uses = sum(c for t, c in per_post.items() if t in GENERIC_TAGS)
    return {
        "posts": len(df),
        "posts_without_hashtags": int(sum(1 for h in df["hashtags"].fillna("") if not _hashtags(h))),
        "top": [{"tag": t, "posts": c} for t, c in per_post.most_common(top_n)],
        "local_tags": {t: per_post.get(t, 0) for t in sorted(LOCAL_TAGS)},
        "generic_share_pct": round(generic_uses / total_uses * 100, 1) if total_uses else 0.0,
    }


def long_tail_ideas():
    """Phrase IDEAS to test. They are hypotheses, not verified searches."""
    ideas = []
    for c in LONG_TAIL_CATEGORIES:
        for phrase, kind in [(f"{c} عمان", "local"), (f"اسعار {c}", "price"), (f"تفصيل {c}", "tailor")]:
            ideas.append({"phrase": phrase, "kind": kind, "verified_on_google": False})
    return ideas


def research_keywords(df, top_n=8):
    coverage = keyword_coverage(df)
    gaps = [r for r in coverage if r["coverage"] == "gap"]
    categories_gap = [r["keyword"] for r in gaps if r["type"] in ("category", "style")]
    return {
        "keywords": coverage,
        "gaps": [r["keyword"] for r in gaps],
        "measurement_scope": {
            "post_keyword_coverage": "observed token/phrase mentions in captions and hashtags of the supplied CSV",
            "google_search_demand": "not measured; no Google search-volume or Search Console data is connected",
        },
        "hashtags": hashtag_stats(df),
        "long_tail_ideas": long_tail_ideas(),
        "suggested_additions": {
            "captions": categories_gap[:top_n],
            "gbp_description": [r["keyword"] for r in coverage if r["type"] == "category"][:top_n],
            "future_website_pages": [r["keyword"] for r in coverage if r["type"] == "category"],
        },
        "next_steps_manual": [
            "Check each keyword in Google Autocomplete and Google Trends (no search-volume data exists here).",
            "Collect 3-5 competitor names from the owner, then compare their Instagram and Google presence.",
        ],
    }
