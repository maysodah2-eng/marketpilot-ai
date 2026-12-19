"""Company-specific strategic recommendations for multiple social platforms."""

from marketpilot.profiles import load_profile


def _usable_value(evidence, allowed=("verified", "estimated")):
    if evidence is None or getattr(evidence, "status", None) not in allowed:
        return None
    return getattr(evidence, "value", None)


def _platform_plan(industry):
    industry_text = str(industry or "").casefold()

    if any(word in industry_text for word in ("furniture", "أثاث", "اثاث")):
        return [
            {
                "platform": "instagram",
                "priority": "high",
                "recommendation_status": "recommended_to_test",
                "reason": "مناسب لعرض الأثاث بصريًا وبناء محتوى حول المنتجات وتنسيق المساحات.",
                "content_ideas": [
                    "Reels قصيرة تعرض المنتجات المؤكدة.",
                    "صور متعددة للغرف والقطع حسب الفئة.",
                    "Stories للإجابة عن أسئلة العملاء بمعلومات معتمدة."
                ]
            },
            {
                "platform": "facebook",
                "priority": "high",
                "recommendation_status": "recommended_to_test",
                "reason": "قناة إضافية لعرض مجموعات المنتجات والتواصل مع المهتمين محليًا.",
                "content_ideas": [
                    "ألبومات للغرف والأسرّة والخزائن والكنب.",
                    "منشورات تفصيلية عن المنتجات بمعلومات مؤكدة.",
                    "منشورات للأسئلة المتكررة وطرق التواصل المعتمدة."
                ]
            },
            {
                "platform": "tiktok",
                "priority": "medium",
                "recommendation_status": "recommended_to_test",
                "reason": "الفيديو القصير يتيح عرض شكل القطع وتنسيق المساحات بطريقة مرئية.",
                "content_ideas": [
                    "فيديوهات قصيرة لاستعراض قطعة أثاث.",
                    "أفكار لتنسيق غرف النوم والمساحات.",
                    "لقطات من المنتجات أو العمل الفعلي دون ادعاءات غير موثقة."
                ]
            },
            {
                "platform": "pinterest",
                "priority": "experimental",
                "recommendation_status": "experimental",
                "reason": "مناسب لاختبار اكتشاف أفكار الأثاث والديكور وحفظها بصريًا.",
                "content_ideas": [
                    "لوحات إلهام لغرف النوم.",
                    "صور مصنفة حسب فئات الأثاث المؤكدة.",
                    "صور عمودية مرتبطة بوجهة تواصل يعتمدها مالك الشركة."
                ]
            }
        ], [
            {
                "platform": "linkedin",
                "status": "conditional",
                "reason": "لا توجد حاليًا معلومات مؤكدة عن خدمات أو تعاقدات B2B؛ يعاد تقييمه إذا أكد المالك هذا النشاط."
            }
        ]

    if any(word in industry_text for word in ("cafe", "coffee", "restaurant", "food", "مقهى", "مطعم", "قهوة")):
        return [
            {
                "platform": "instagram",
                "priority": "high",
                "recommendation_status": "recommended_to_test",
                "reason": "مناسب لعرض المنتجات وتجربة المكان بصريًا.",
                "content_ideas": [
                    "صور المنتجات المعتمدة.",
                    "Reels قصيرة للتحضير أو العرض.",
                    "Stories للإجابة عن الأسئلة."
                ]
            },
            {
                "platform": "tiktok",
                "priority": "high",
                "recommendation_status": "recommended_to_test",
                "reason": "مناسب لاختبار الفيديوهات القصيرة وتجربة عرض المنتجات.",
                "content_ideas": [
                    "لقطات تحضير المنتجات.",
                    "فيديوهات قصيرة للمنتجات المتاحة.",
                    "مقاطع من المكان بمعلومات مؤكدة."
                ]
            },
            {
                "platform": "facebook",
                "priority": "medium",
                "recommendation_status": "recommended_to_test",
                "reason": "قناة إضافية لنشر المعلومات والتواصل مع المهتمين محليًا.",
                "content_ideas": [
                    "منشورات المنتجات.",
                    "معلومات العمل والتواصل بعد تأكيدها.",
                    "الإجابة عن الأسئلة المتكررة."
                ]
            },
            {
                "platform": "pinterest",
                "priority": "experimental",
                "recommendation_status": "experimental",
                "reason": "يمكن اختبار المحتوى البصري والأفكار المرتبطة بالمنتجات والأجواء.",
                "content_ideas": [
                    "لوحات صور للمنتجات.",
                    "أفكار عرض وتقديم المنتجات."
                ]
            }
        ], [
            {
                "platform": "linkedin",
                "status": "conditional",
                "reason": "تُدرس المنصة إذا وُجد نشاط موثق لخدمات الشركات أو التوريد."
            }
        ]

    return [
        {
            "platform": "instagram",
            "priority": "high",
            "recommendation_status": "recommended_to_test",
            "reason": "قناة مرئية يمكن اختبارها لعرض منتجات أو خدمات الشركة.",
            "content_ideas": [
                "صور وفيديوهات للمنتجات أو الخدمات المؤكدة.",
                "Stories للإجابة عن أسئلة العملاء."
            ]
        },
        {
            "platform": "facebook",
            "priority": "high",
            "recommendation_status": "recommended_to_test",
            "reason": "قناة إضافية لعرض المعلومات والتواصل مع العملاء.",
            "content_ideas": [
                "منشورات عن المنتجات أو الخدمات المؤكدة.",
                "محتوى للإجابة عن الأسئلة المتكررة."
            ]
        },
        {
            "platform": "tiktok",
            "priority": "medium",
            "recommendation_status": "recommended_to_test",
            "reason": "يمكن اختبار الفيديو القصير لعرض نشاط الشركة.",
            "content_ideas": [
                "فيديوهات قصيرة مرتبطة بالنشاط المؤكد."
            ]
        }
    ], []


def social_platform_recommendations(profile=None):
    """Build recommendations from the selected company's verified profile data."""
    profile = load_profile() if profile is None else profile

    industry = _usable_value(profile.industry)
    products = _usable_value(profile.products_services, allowed=("verified",))
    product_categories = [
        item["category"]
        for item in products
        if isinstance(item, dict) and isinstance(item.get("category"), str)
    ] if isinstance(products, list) else []

    recommendations, conditional = _platform_plan(industry)

    for item in recommendations:
        if item["platform"] == "instagram":
            item["account_presence_status"] = getattr(
                profile.instagram_account, "status", "unverified"
            )
        else:
            item["account_presence_status"] = "not_recorded"

    website_absent = (
        getattr(profile.website_url, "status", None) == "verified"
        and getattr(profile.website_url, "value", None) is None
    )

    return {
        "company_id": profile.company_id,
        "business_context": {
            "industry": industry,
            "verified_product_categories": product_categories,
            "target_market_status": getattr(profile.target_market, "status", "unverified"),
            "website_confirmed_absent": website_absent
        },
        "recommendations": recommendations,
        "conditional_platforms": conditional,
        "notes": [
            "These are strategic recommendations, not confirmation that social accounts exist or are connected.",
            "Account presence must be verified separately for each platform.",
            "Recommendations use the company's available industry and verified product data.",
            "The target market is not treated as confirmed unless the company profile verifies it."
        ] + ([
            "The company profile confirms there is no website; do not suggest website links as an existing destination."
        ] if website_absent else [])
    }
