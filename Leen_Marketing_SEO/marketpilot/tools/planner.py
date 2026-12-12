"""Rule-based weekly content planner. No LLM: every decision is explainable from the analysis."""
from datetime import date, timedelta

from marketpilot.tools.facts import CONFIRMED_PRICES, OWNER_GOALS, USES_PAID_ADS

WEEKDAY_AR = {0: "الاثنين", 1: "الثلاثاء", 2: "الأربعاء", 3: "الخميس", 4: "الجمعة", 5: "السبت", 6: "الأحد"}
SLOT_START_HOUR = {"before 17:00": 16, "17-18": 17, "19-20": 19, "21-23": 21}
POST_FORMATS = {"Carousel", "Image", "Reel"}

# Content topics. needs_owner_check = the content touches a fact the owner has not confirmed yet.
def _t(angle, check, reason, source):
    return {"angle": angle, "needs_owner_check": check, "check_reason": reason, "source": source}

TOPICS = {
    "warranty": _t("Warranty: 4 years for bedrooms, 3 years for sofas, dining tables and corners (durations only)",
                   False, None, "policy 'warranty' (owner confirmed)"),
    "tailor_made": _t("Made to your measurements (which products can be custom-made is still being confirmed)", True,
                      "Policy text says 'all our work is tailor-made' in one place and 'most' in another; the owner must say which products can be custom-made",
                      "policies 'returns' and 'stock'; open question 2"),
    "delivery_area": _t("We deliver inside Jordan only (no shipping abroad)", False, None,
                        "policy 'delivery_outside_jordan' (owner confirmed)"),
    "delivery_fees": _t("Delivery fees by governorate: Zarqa 20, Aqaba 120, other governorates 60 JOD", True,
                        "The Amman fee and installation details are not confirmed; unclear if fees vary by product",
                        "policy 'delivery_fees'"),
    "payment_methods": _t("Pay by cash or CliQ (the deposit depends on the order value)", False, None,
                          "policy 'payment' (owner confirmed)"),
    "standard_sizes": _t("Standard sizes: wardrobe 240x240 cm, corner sofa 5.5 or 6 m", False, None,
                         "price_rules (owner confirmed)"),
    "mattress_note": _t("Beds are sold without mattresses", False, None, "policy 'mattress' (owner confirmed)"),
    "price_range": _t("Confirmed prices only: the standard wardrobe and the bed ranges", True,
                      "Only 5 price rules are owner-confirmed, and the owner has not decided whether prices may appear in public posts",
                      "price_rules (owner_confirmed = true)"),
    "black_friday": _t("Black Friday offers on tailor-made and ready-made items", True,
                       "A public offer needs the owner's explicit approval (discount requests are handled by an employee)",
                       "season calendar"),
    "wedding_season": _t("Furnishing the bride's bedroom before the wedding", False, None, "season calendar"),
    "new_year": _t("Bedrooms for 2027 brides", False, None, "season calendar"),
    "ramadan_prep": _t("Get the dining table and sofas ready before Ramadan", False, None, "season calendar"),
    "ramadan": _t("Hosting at home: dining tables and sofas", False, None, "season calendar"),
    "eid_fitr": _t("Refresh the home before Eid guests", False, None, "season calendar"),
    "wedding_season_2027": _t("Furnishing the bride's bedroom before the wedding", False, None, "season calendar"),
    # product highlights (from the Highlights analysis)
    "bubbles_bed": _t("Showcase: the 'bubbles' bed (inflated bouclé frame, wavy headboard)", False, None, "highlights"),
    "glass_wardrobe": _t("Showcase: smoked-glass wardrobe with LED", False, None, "highlights"),
    "boucle_corner": _t("Showcase: bouclé corner sofa", False, None, "highlights"),
    "dressing_room": _t("Showcase: dressing room", False, None, "highlights"),
}
HIGHLIGHT_KEYS = ["bubbles_bed", "glass_wardrobe", "boucle_corner", "dressing_room"]
EVERGREEN_KEYS = ["warranty", "delivery_area", "payment_methods", "standard_sizes", "mattress_note"] + HIGHLIGHT_KEYS + ["tailor_made"]

# Customer-question topic -> content topic (None = blocked, with the reason).
QUESTION_MAP = {
    "price": ("price_range", None),
    "warranty": ("warranty", None),
    "tailor": ("tailor_made", None),
    "delivery_abroad": ("delivery_area", None),
    "delivery_fees": ("delivery_fees", None),
    "payment": ("payment_methods", None),
    "sizes": ("standard_sizes", None),
    "mattress": ("mattress_note", None),
    "installments": (None, "Policy 'installments' (owner confirmed): there are no installments currently, so content must not promote them"),
    "delivery_time": (None, "Policy 'delivery_timing': the employee confirms timing; never state a number of days"),
    "availability": (None, "Policy 'stock': there is no stock list; an employee confirms availability"),
    "cleaning": (None, "No approved answer for cleaning and care yet"),
    "usd_price": (None, "No approved USD answer; prices are in JOD only (policy not confirmed)"),
    "installation": (None, "The installation price (5-10 JOD) is not owner-confirmed"),
    "upholstery": (None, "Upholstery service is not confirmed (conflicting DM replies)"),
    "wood_type": (None, "Wood type per product is not owner-confirmed"),
    "location": (None, "Address and map link are not confirmed (policy 'location')"),
    "discount": (None, "Discount requests are handled by an employee; no public discount rule is confirmed"),
    "order_status": (None, "Order status is handled by an employee"),
}

# Intent names used by the Customer Service router -> our topic names.
INTENT_ALIASES = {
    "price_inquiry": "price", "availability_inquiry": "availability", "customization_request": "tailor",
    "delivery_inquiry": "delivery_fees", "payment_inquiry": "payment", "store_information": "location",
    "cleaning_care_inquiry": "cleaning", "order_inquiry": "order_status",
}


SUCCESS_METRICS = [
    {"goal": "followers", "metric": "net new followers and reach per week", "source_file": "05_Marketing/account_daily_90d.csv",
     "data_available": True, "note": "daily new-follower numbers exist for only 30 of the 90 days"},
    {"goal": "sales", "metric": "profile visits and bio-link (map) clicks per week", "source_file": "05_Marketing/account_daily_90d.csv",
     "data_available": True, "note": "there is no order data, so these are proxies for sales, not sales"},
    {"goal": "sales", "metric": "price and purchase-intent DMs per week", "source_file": "03_Customer_Messages (classified DMs)",
     "data_available": True, "note": "a proxy; the owner could also count real orders by hand each week"},
    {"goal": "fast_replies", "metric": "median reply time, day and night", "source_file": "06_Baseline/baseline_4_weeks.csv",
     "data_available": True, "note": "measured by the Customer Service agent, not by this agent"},
]


def allocate_formats(by_type, n_posts):
    """Split posts across formats by median views (halved when the group is low confidence)."""
    if not by_type:
        raise ValueError("cannot allocate formats without post-type data")
    weights = {r["type"]: r["median_views"] * (0.5 if r["low_confidence"] else 1.0) for r in by_type}
    total = sum(weights.values())
    if total <= 0:
        # Zero-view or all-low-confidence inputs still get a deterministic draft mix.
        raw = {t: n_posts / len(weights) for t in weights}
    else:
        raw = {t: n_posts * w / total for t, w in weights.items()}
    alloc = {t: int(v) for t, v in raw.items()}
    leftover = n_posts - sum(alloc.values())
    for t, _ in sorted(raw.items(), key=lambda kv: kv[1] - int(kv[1]), reverse=True)[:leftover]:
        alloc[t] += 1
    return alloc


def pick_days(by_weekday, n_posts):
    """Best weekdays by median views, skipping low-confidence days. Cycles if more posts than days."""
    eligible = sorted([r for r in by_weekday if not r["low_confidence"]], key=lambda r: r["median_views"], reverse=True)
    if not eligible:
        # For small datasets, use the available days while the caller reports low confidence.
        eligible = sorted(by_weekday, key=lambda r: r["median_views"], reverse=True)
    if not eligible:
        raise ValueError("cannot choose posting days without weekday data")
    return [eligible[i % len(eligible)] for i in range(n_posts)]


def best_slot(by_time_slot):
    eligible = [r for r in by_time_slot if not r["low_confidence"]]
    if not eligible:
        # Keep planning available for sparse histories; warnings explain the weak evidence.
        eligible = list(by_time_slot)
    if not eligible:
        raise ValueError("cannot choose a posting time without time-slot data")
    return max(eligible, key=lambda r: r["median_views"])


def rank_topics(season, top_questions, config=None):
    """Return (ordered topic keys, blocked topics), optionally company-scoped."""
    topics = config["topics"] if config else TOPICS
    question_map = config["question_map"] if config else {
        key: {"topic_key": value[0], "blocked_reason": value[1]}
        for key, value in QUESTION_MAP.items()
    }
    aliases = config["intent_aliases"] if config else INTENT_ALIASES
    evergreen = config["evergreen_keys"] if config else EVERGREEN_KEYS
    ordered, blocked, seen_blocked = [], [], set()

    def add(key):
        if key in topics and key not in ordered:
            ordered.append(key)

    for s in season["active"]:                         # 1) active seasons first
        add(s["key"])
    for q in sorted(top_questions, key=lambda q: q.get("count", 0), reverse=True):   # 2) what customers ask about
        name = aliases.get(q["topic"], q["topic"])
        mapping = question_map.get(name)
        key = mapping.get("topic_key") if mapping else None
        reason = mapping.get("blocked_reason") if mapping else f"Unknown question topic '{q['topic']}'"
        if key is None:
            if q["topic"] not in seen_blocked:
                seen_blocked.add(q["topic"])
                blocked.append({"question_topic": q["topic"], "reason": reason})
        else:
            add(key)
    for s in season["upcoming"]:                       # 3) seasons that are about to start
        add(s["key"])
    for key in evergreen:                              # 4) evergreen fallback
        add(key)
    return ordered, blocked


def build_content_plan(analysis, week_start, posts_per_week, season, top_questions, config=None):
    by_type = analysis["by_type_without_viral"]
    used_viral_fallback = not by_type
    if used_viral_fallback:
        # With very small histories, excluding the top posts can remove every format.
        by_type = analysis["by_type"]
    formats = allocate_formats(by_type, posts_per_week)
    slot = best_slot(analysis["by_time_slot"])
    hour = SLOT_START_HOUR[slot["time_slot"]]
    days = pick_days(analysis["by_weekday"], posts_per_week)
    topic_keys, blocked = rank_topics(season, top_questions, config=config)
    if not topic_keys:
        raise ValueError("the selected company has no eligible content topics")
    topics = config["topics"] if config else TOPICS
    weekdays = {int(k): v for k, v in config["weekday_labels"].items()} if config else WEEKDAY_AR
    formats_allowed = set(config["post_formats"]) if config else POST_FORMATS
    goals = config["goals"] if config else OWNER_GOALS
    paid_ads = config["uses_paid_ads"] if config else USES_PAID_ADS
    metrics = config["success_metrics"] if config else SUCCESS_METRICS
    prices = config["prices"] if config else CONFIRMED_PRICES
    topic_prices = config["topic_prices"] if config else {}

    median_by_type = {r["type"]: r["median_views"] for r in by_type}
    format_order = sorted(formats, key=lambda t: median_by_type[t], reverse=True)
    format_list = [t for t in format_order for _ in range(formats[t])]

    week_dates = {weekdays[(week_start + timedelta(days=i)).weekday()]: week_start + timedelta(days=i) for i in range(7)}

    items = []
    for i in range(posts_per_week):               # slot i = i-th strongest day, i-th strongest format, i-th priority topic
        if days[i]["day"] not in week_dates:
            raise ValueError(f"unknown weekday label in posts data: {days[i]['day']}")
        d = week_dates[days[i]["day"]]
        topic_key = topic_keys[i % len(topic_keys)]
        topic = topics[topic_key]
        fmt = format_list[i]
        if fmt not in formats_allowed:
            fmt = sorted(formats_allowed)[0]
        items.append({
            "date": d.isoformat(), "weekday": days[i]["day"], "time": f"{hour:02d}:00", "format": fmt,
            "topic_key": topic_key, "topic": topic["angle"],
            "caption_draft": None,
            "confirmed_prices": ([dict(p) for p in topic_prices.get(topic_key, prices)] if topic_key in topic_prices else (prices if topic_key == "price_range" and config is None else [])),
            "needs_owner_check": topic["needs_owner_check"], "check_reason": topic["check_reason"],
            "status": "draft",
            "evidence": [
                f"{fmt}: median views {median_by_type[fmt]:,.0f} ({'all posts used because the remaining sample was empty' if used_viral_fallback else 'viral posts excluded'})",
                f"{days[i]['day']}: median views {days[i]['median_views']:,.0f} (n={days[i]['n']})",
                f"Time slot {slot['time_slot']}: median views {slot['median_views']:,.0f} (n={slot['n']})",
                f"Topic source: {topic['source']}",
            ],
        })
    items.sort(key=lambda it: (it["date"], it["time"]))
    return {
        "week_start": week_start.isoformat(), "week_end": (week_start + timedelta(days=6)).isoformat(),
        "strategy": {"goals": goals, "paid_ads": paid_ads, "success_metrics": metrics,
                     "format_mix": formats, "best_time_slot": slot["time_slot"], "suggested_hour": hour,
                     "used_viral_fallback": used_viral_fallback,
                     "season": {"active": [s["key"] for s in season["active"]], "upcoming": [s["key"] for s in season["upcoming"]]}},
        "items": items,
        "blocked_topics": blocked,
        "assumptions": [
            f"Plan is rule-based from {analysis['summary']['posts']} posts ({analysis['summary']['from']} to {analysis['summary']['to']}); small samples may reduce confidence.",
            "Captions are not written yet (caption_draft is null until the LLM stage).",
            "Season dates are approximate and not confirmed by the shop owner.",
        ],
    }
