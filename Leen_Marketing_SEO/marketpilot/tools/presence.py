"""Digital-presence checklist. Facts come from owner answers and the analysis doc; anything not known is 'unknown'."""

OWNER = "owner answers"
ANALYSIS = "analysis doc (not recomputed)"

KNOWN_FACTS = {
    "has_website": {"value": False, "source": f"{ANALYSIS}: bio link opens Google Maps"},
    # Retain the team's reported value for traceability, but explicitly mark it unverified.
    "google_business_profile": {"value": False, "verified": False, "verification_status": "unverified",
                                "source": "team report (not checked on Google): the bio link is a map pin, not a business profile"},
    "bio_link_pin": {"value": "31.887819, 35.911819", "source": "bio link on the Instagram page (coordinates pin)"},
    "whatsapp_business": {"value": False, "source": f"{OWNER} (Q8)"},
    "opening_hours": {"value": "Sat-Thu 11:00-21:00, Fri 14:00-20:00", "source": f"{OWNER} (Q18)"},
    "address_confirmed": {"value": False, "source": f"{ANALYSIS}: two different map links; owner Q18 still open"},
    "location_question_count": {"value": 334, "source": "faq_full.csv: 127 DMs + 207 comments ask where the store is (the analysis doc says 172, an older count)"},
}


def digital_presence_audit(location_question_count=None):
    if location_question_count is not None and (isinstance(location_question_count, bool)
            or not isinstance(location_question_count, int) or location_question_count < 0):
        raise ValueError("location_question_count must be a non-negative integer or None")
    facts = {k: dict(v) for k, v in KNOWN_FACTS.items()}
    if location_question_count is not None:
        facts["location_question_count"] = {"value": location_question_count, "source": "Customer Service agent (context)"}
    loc_n = facts["location_question_count"]["value"]
    gbp = facts["google_business_profile"]
    if gbp.get("verified") is True and gbp.get("value") is False:
        gbp_status = "missing"
        gbp_title = "Create and verify a Google Business Profile for the store"
        gbp_why = "The profile was checked and confirmed missing; verification still needs the owner."
    elif gbp.get("verified") is True and gbp.get("value") is True:
        gbp_status = "ready"
        gbp_title = "Review the existing Google Business Profile"
        gbp_why = "The existing profile was verified; review its details with the owner."
    else:
        gbp_status = "unknown"
        gbp_title = "Verify whether a Google Business Profile already exists"
        gbp_why = "The available team report was not checked on Google; confirm the current status before creating or changing a listing."

    items = [
        {"id": "create_gbp", "title": gbp_title,
         "status": gbp_status, "priority": 1, "owner_input_needed": True,
         "why": gbp_why, "source": gbp["source"]},
        {"id": "confirm_address_pin", "title": f"Confirm that the pin in the bio link ({facts['bio_link_pin']['value']}) is the real store entrance, and settle the second map link",
         "status": "needs_owner", "priority": 1, "owner_input_needed": True,
         "why": f"'Where are you?' is asked {loc_n} times, so a wrong pin hurts directly.", "source": facts["address_confirmed"]["source"]},
        {"id": "publish_hours", "title": f"Publish opening hours: {facts['opening_hours']['value']}",
         "status": "ready", "priority": 1, "owner_input_needed": False,
         "why": "Confirmed by the owner; only needs to be entered on the profile.", "source": facts["opening_hours"]["source"]},
        {"id": "official_contact", "title": "Choose one official contact number to show publicly",
         "status": "needs_owner", "priority": 2, "owner_input_needed": True,
         "why": "There is no WhatsApp Business; customers mention a phone number in comments.", "source": facts["whatsapp_business"]["source"]},
        {"id": "primary_category", "title": "Set the primary category to a furniture store and add sub-categories",
         "status": "unknown", "priority": 2, "owner_input_needed": False,
         "why": "Category drives which searches the profile can appear in.", "source": "Google Business Profile guidelines"},
        {"id": "real_photos", "title": "Upload photos of real delivered work only",
         "status": "missing", "priority": 2, "owner_input_needed": True,
         "why": "Some Highlights (desks, chairs, TV units) look like inspiration images, not the store's work.", "source": ANALYSIS},
        {"id": "review_policy", "title": "Agree who replies to reviews, and the tone",
         "status": "needs_owner", "priority": 2, "owner_input_needed": True,
         "why": "Negative comments are hurting the store's image (business case).", "source": "business case"},
        {"id": "bio_link", "title": "Keep the Maps link in the bio until a website exists",
         "status": "ready", "priority": 3, "owner_input_needed": False,
         "why": "It gets 864 clicks in 30 days and currently points to a raw coordinates pin.", "source": ANALYSIS},
        {"id": "services_list", "title": "List the product categories and the tailor-made service on the profile",
         "status": "missing", "priority": 3, "owner_input_needed": False,
         "why": "Use the category keywords from keyword_research.", "source": "keyword_research"},
        {"id": "website_plan", "title": "Decide on a simple website (cost was the barrier)",
         "status": "needs_owner", "priority": 3, "owner_input_needed": True,
         "why": "No website today; the owner is interested in search visibility later.", "source": facts["has_website"]["source"]},
    ]
    counts = {}
    for it in items:
        counts[it["status"]] = counts.get(it["status"], 0) + 1
    return {
        "facts": facts,
        "checklist": sorted(items, key=lambda i: i["priority"]),
        "summary": {"items": len(items), "by_status": counts,
                    "top_actions": [i["id"] for i in items if i["priority"] == 1]},
    }
