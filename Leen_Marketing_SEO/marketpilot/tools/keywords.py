"""Keyword tools. Keywords come from the customers' own words (DMs + comments) and the Highlights
categories. There is NO search-volume data, so nothing here claims a keyword is popular on Google."""
import re
from collections import Counter

from marketpilot.tools.arabic import normalize
from marketpilot.tools.question_counts import load_packaged
from marketpilot.profiles import load_profile, resolve_data_path
from marketpilot.tools.social_platforms import social_platform_recommendations

_LOW_CONFIDENCE_MIN_POSTS = 10  # same small-sample threshold used in performance analysis


def _profile(profile=None):
    return load_profile() if profile is None else profile


def _legacy_keyword_rows(profile):
    """Keep the historical Marketing import shape while SEO reads company profiles."""
    return [(row["keyword"], row["type"], row["intent"], row["source"], list(row["variants"]))
            for row in profile.seo["keywords"]]


# Backward-compatible Marketing exports. SEO functions below always take a resolved profile.
_DEFAULT_PROFILE = load_profile()
SEED_KEYWORDS = _legacy_keyword_rows(_DEFAULT_PROFILE)
LOCAL_TAGS = set(_DEFAULT_PROFILE.seo["local_hashtags"])
GENERIC_TAGS = set(_DEFAULT_PROFILE.seo["generic_hashtags"])
LONG_TAIL_CATEGORIES = list(_DEFAULT_PROFILE.seo["long_tail_categories"])
FAQ_TOPICS_BY_KEYWORD = {row["keyword"]: tuple(row["faq_topics"])
                         for row in _DEFAULT_PROFILE.seo["keywords"] if row["faq_topics"]}


def _recommendation_hold_reason(keyword):
    status = keyword.get("recommendation_status")
    if status == "approved":
        return None
    return keyword.get("recommendation_reason") or "This suggestion is not approved for public recommendation"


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


def keyword_coverage(df, profile=None):
    """Count complete normalized token/phrase mentions in captions and hashtags."""
    profile = _profile(profile)
    texts = [_tokens(f"{c} {h}") for c, h in zip(df["caption"].fillna(""), df["hashtags"].fillna(""))]
    rows = []
    for entry in profile.seo["keywords"]:
        keyword, ktype, intent, source = (entry[k] for k in ("keyword", "type", "intent", "source"))
        vs = [_tokens(v) for v in entry["variants"]]
        matching_indexes = [i for i, post in enumerate(texts) if any(_contains_phrase(post, v) for v in vs)]
        matched = df.iloc[matching_indexes]
        n = len(matching_indexes)
        hold_reason = _recommendation_hold_reason(entry)
        median_views = round(float(matched["views"].median()), 1) if n and "views" in matched else None
        median_eng_rate = round(float(matched["eng_rate"].median()), 2) if n and "eng_rate" in matched else None
        rows.append({"keyword": keyword, "type": ktype, "intent": intent, "source": source,
                     "verified_on_google": False, "posts_mentioning": n,
                     "coverage": "used" if n else "gap",
                     "coverage_basis": "complete token/phrase mentions in supplied post captions and hashtags",
                     "median_views_when_mentioned": median_views,
                     "median_eng_rate_when_mentioned": median_eng_rate,
                     "sample_confidence": "low" if n < _LOW_CONFIDENCE_MIN_POSTS else "usable",
                     "recommendation_eligible": hold_reason is None,
                     "recommendation_hold_reason": hold_reason})
    return rows


def hashtag_stats(df, top_n=10, profile=None):
    profile = _profile(profile)
    local_tags = set(profile.seo["local_hashtags"])
    generic_tags = set(profile.seo["generic_hashtags"])
    per_post = Counter()
    for h in df["hashtags"].fillna(""):
        per_post.update(_hashtags(h))
    total_uses = sum(per_post.values())
    generic_uses = sum(c for t, c in per_post.items() if t in generic_tags)
    return {
        "posts": len(df),
        "posts_without_hashtags": int(sum(1 for h in df["hashtags"].fillna("") if not _hashtags(h))),
        "top": [{"tag": t, "posts": c} for t, c in per_post.most_common(top_n)],
        "local_tags": {t: per_post.get(t, 0) for t in sorted(local_tags)},
        "generic_share_pct": round(generic_uses / total_uses * 100, 1) if total_uses else 0.0,
    }


def long_tail_ideas(profile=None):
    """Phrase IDEAS to test. They are hypotheses, not verified searches."""
    profile = _profile(profile)
    keyword_by_phrase = {row["keyword"]: row for row in profile.seo["keywords"]}
    ideas = []
    for category in profile.seo["long_tail_categories"]:
        for rule in profile.seo["long_tail_templates"]:
            phrase, kind = rule["template"].format(category=category), rule["kind"]
            hold_reason = rule.get("hold_reason")
            if hold_reason is None:
                matching_keyword = keyword_by_phrase.get(category)
                hold_reason = (_recommendation_hold_reason(matching_keyword)
                               if matching_keyword is not None else
                               "No company-specific approval is recorded for this suggestion")
            ideas.append({"phrase": phrase, "kind": kind, "verified_on_google": False,
                          "research_only": True, "recommendation_eligible": hold_reason is None,
                          "hold_reason": hold_reason})
    return ideas


def _faq_question_counts(profile=None):
    """Return aggregated FAQ topic counts; these are customer-question signals, not search demand."""
    profile = _profile(profile)
    faq_path = resolve_data_path(profile, "faq_topic_counts")
    packaged = load_packaged(str(faq_path))
    return {row["topic"]: int(row["count"]) for row in packaged["topics"]}


def research_keywords(df, top_n=8, profile=None):
    profile = _profile(profile)
    coverage = keyword_coverage(df, profile=profile)
    gaps = [r for r in coverage if r["coverage"] == "gap"]
    faq_counts = _faq_question_counts(profile)
    for row in coverage:
        entry = next(item for item in profile.seo["keywords"] if item["keyword"] == row["keyword"])
        linked_topics = entry.get("faq_topics", ())
        row["related_faq_topics"] = [
            {"topic": topic, "count": faq_counts[topic]}
            for topic in linked_topics if topic in faq_counts
        ]
        row["related_customer_question_count"] = sum(x["count"] for x in row["related_faq_topics"])
        row["question_signal_basis"] = (
            "broad related FAQ topic counts; not an exact phrase count or Google demand"
            if row["related_faq_topics"] else None
        )

    eligible_gaps = [r for r in gaps if r["recommendation_eligible"]]
    # Rank only where a matching FAQ intent supplies a direct, explainable customer-question signal.
    # No weighted score is created; equal counts remain tied in the source keyword order.
    prioritized_gaps = [r for r in eligible_gaps if r["related_customer_question_count"] > 0]
    prioritized_gaps.sort(key=lambda r: r["related_customer_question_count"], reverse=True)
    coverage_gaps_without_question_signal = [
        r["keyword"] for r in eligible_gaps if r["related_customer_question_count"] == 0
    ]
    held_gaps = [
        {"keyword": r["keyword"], "reason": r["recommendation_hold_reason"]}
        for r in gaps if not r["recommendation_eligible"]
    ]
    categories_gap = [r["keyword"] for r in eligible_gaps if r["type"] in ("category", "style")]
    return {
        "keywords": coverage,
        "gaps": [r["keyword"] for r in gaps],
        "priority_opportunities": [
            {"keyword": row["keyword"], "posts_mentioning": row["posts_mentioning"],
             "related_customer_question_count": row["related_customer_question_count"],
             "related_faq_topics": row["related_faq_topics"],
             "priority_basis": "ranked by related aggregated FAQ question count; no weighted score"}
            for row in prioritized_gaps[:top_n]
        ],
        "coverage_gaps_without_question_signal": coverage_gaps_without_question_signal,
        "held_gaps": held_gaps,
        "ranking_method": "Only gaps with an explicitly mapped FAQ topic are ordered, by aggregated customer-question count descending; no weighted score is used. Other coverage gaps are listed separately without an inferred priority. FAQ counts are broad intent signals, not exact keyword counts or Google search demand.",
        "measurement_scope": {
            "post_keyword_coverage": "observed token/phrase mentions in captions and hashtags of the supplied CSV",
            "google_search_demand": "not measured; no Google search-volume or Search Console data is connected",
        },
        "hashtags": hashtag_stats(df, profile=profile),
        "long_tail_ideas": long_tail_ideas(profile),
        "suggested_additions": {
            "captions": categories_gap[:top_n],
            "gbp_description": [r["keyword"] for r in coverage
                                if r["type"] == "category" and r["recommendation_eligible"]][:top_n],
            "future_website_pages": [r["keyword"] for r in coverage
                                      if r["type"] == "category" and r["recommendation_eligible"]],
        },
        "social_platform_recommendations": social_platform_recommendations(profile),
        "next_steps_manual": [
            "Check each keyword in Google Autocomplete and Google Trends (no search-volume data exists here).",
            "Collect 3-5 competitor names from the owner, then compare their Instagram and Google presence.",
        ],
    }
