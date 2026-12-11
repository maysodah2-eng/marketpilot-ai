"""
OPTION LISTS & TEMPLATES (قوائم وقوالب)
=======================================
Fixed option lists and empty-project defaults live here, in ONE place.
There is NO fake data any more: numbers come from the team's files / database (agents_bridge.py).
(The file keeps its old name so the imports in the pages stay the same.)

  * CHANNELS / STATUSES ......... fixed option lists used by the forms
  * BUSINESS_TEMPLATES .......... defaults per business type (furniture,
                                  restaurant, fashion, ...). Add a new type
                                  here and the whole app supports it.
  * DEFAULT_AGENTS .............. the 4 MarketPilot agents
  * build_empty_project() ....... a new, empty project (no invented numbers)

The pages never import demo data directly: they go through
`data/data_loader.py`, which is the only file you edit to connect
your teammates' real files.
"""

from __future__ import annotations

from datetime import datetime

# ---------------------------------------------------------------------------
# Fixed option lists
# ---------------------------------------------------------------------------
CHANNELS = [
    "Instagram", "WhatsApp", "Snapchat",   # Facebook and TikTok are not used by the team
    "Google Business", "Website", "X (Twitter)", "Other",
]
# channels the team does not work on: hidden everywhere (old project files are cleaned when they load)
UNUSED_CHANNELS = {"Facebook", "TikTok"}

AVAILABILITY_OPTIONS = ["In stock", "Low stock", "Out of stock", "Made to order", "Seasonal"]

# Main marketing goal of a project (key -> English label; Arabic in utils/i18n.py)
MARKETING_GOALS = {
    "followers": "Follower growth",
    "reviews": "Increase reviews",
    "sales": "Boost sales & revenue",
    "awareness": "Brand awareness",
}
FUNDING_MODES = {"organic": "Organic content only", "paid": "Paid ads + content"}

CONTENT_TYPES = ["Post", "Reel", "Story", "Reply", "Review reply", "Ad copy", "Other"]
CONTENT_STATUSES = ["Pending", "Approved", "Edited", "Rejected"]

NOTE_TAGS = ["Customer feedback", "Idea", "Issue", "Competitor", "Other"]

WEEK_DAYS = ["Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

CURRENCIES = ["JOD", "USD", "EUR", "SAR", "AED", "EGP", "KWD", "QAR"]

DEFAULT_AGENTS = [
    {"agent": "Main Agent", "role": "Coordinates the other agents", "status": "Idle", "last_run": None, "last_task": "—", "tasks_done": 0},
    {"agent": "Marketing Agent", "role": "Creates posts, reels and stories", "status": "Idle", "last_run": None, "last_task": "—", "tasks_done": 0},
    {"agent": "Customer Service Agent", "role": "Drafts replies to messages", "status": "Idle", "last_run": None, "last_task": "—", "tasks_done": 0},
    {"agent": "SEO / Reputation Agent", "role": "Handles reviews and search visibility", "status": "Idle", "last_run": None, "last_task": "—", "tasks_done": 0},
]

# ---------------------------------------------------------------------------
# Business templates: the app adapts its labels to the business type
#   item_singular / item_plural  -> "Product"/"Products", "Dish"/"Menu items"...
#   attribute_label              -> the extra column (Material, Size, Duration...)
# ---------------------------------------------------------------------------
BUSINESS_TEMPLATES: dict[str, dict] = {
    "Furniture store": {
        "item_singular": "Product", "item_plural": "Products",
        "categories": ["Bedrooms", "Youth rooms", "Kids rooms", "Living rooms", "Dining rooms", "Office", "Other"],
        "attribute_label": "Material",
        "attribute_options": ["MDF", "Solid wood", "Oak", "Metal", "Fabric", "Mixed"],
        "channels": ["Instagram", "WhatsApp", "Google Business"],
    },
    "Restaurant / Café": {
        "item_singular": "Menu item", "item_plural": "Menu items",
        "categories": ["Breakfast", "Main dishes", "Sandwiches", "Desserts", "Hot drinks", "Cold drinks", "Other"],
        "attribute_label": "Size",
        "attribute_options": ["Small", "Medium", "Large", "Single", "Family"],
        "channels": ["Instagram", "WhatsApp", "Google Business"],
    },
    "Fashion & clothing": {
        "item_singular": "Product", "item_plural": "Products",
        "categories": ["Women", "Men", "Kids", "Shoes", "Accessories", "Other"],
        "attribute_label": "Size range",
        "attribute_options": ["XS–S", "M–L", "XL+", "One size"],
        "channels": ["Instagram", "WhatsApp", "Snapchat"],
    },
    "Beauty & salon": {
        "item_singular": "Service", "item_plural": "Services",
        "categories": ["Hair", "Nails", "Skin care", "Makeup", "Packages", "Other"],
        "attribute_label": "Duration",
        "attribute_options": ["30 min", "60 min", "90 min", "120 min+"],
        "channels": ["Instagram", "WhatsApp", "Google Business"],
    },
    "Electronics": {
        "item_singular": "Product", "item_plural": "Products",
        "categories": ["Phones", "Laptops", "Accessories", "Home appliances", "Gaming", "Other"],
        "attribute_label": "Brand",
        "attribute_options": ["Apple", "Samsung", "Xiaomi", "Lenovo", "Other"],
        "channels": ["Instagram", "WhatsApp", "Website"],
    },
    "Services / Other": {
        "item_singular": "Item", "item_plural": "Items",
        "categories": ["Category A", "Category B", "Other"],
        "attribute_label": "Details",
        "attribute_options": [],
        "channels": ["Instagram", "WhatsApp"],
    },
}

DEFAULT_BUSINESS_TYPE = "Services / Other"


# ---------------------------------------------------------------------------
# Helpers to build projects
# ---------------------------------------------------------------------------
def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def build_empty_project(project_id: str, name: str, business_type: str, city: str = "", country: str = "Jordan") -> dict:
    """A brand-new project, pre-filled from its business template."""
    tpl = BUSINESS_TEMPLATES.get(business_type, BUSINESS_TEMPLATES[DEFAULT_BUSINESS_TYPE])
    return {
        "id": project_id,
        "profile": {
            "name": name,
            "business_type": business_type,
            "description": "",
            "city": city,
            "country": country,
            "currency": "JOD",
            "channels": [{"channel": c, "handle": "", "primary": i == 0} for i, c in enumerate(tpl["channels"])],
            "open_days": WEEK_DAYS[:6],
            "open_time": "10:00",
            "close_time": "21:00",
            "item_singular": tpl["item_singular"],
            "item_plural": tpl["item_plural"],
            "categories": list(tpl["categories"]),
            "attribute_label": tpl["attribute_label"],
            "attribute_options": list(tpl["attribute_options"]),
            # marketing strategy (sent to the agents as context): see MARKETING_GOALS / FUNDING_MODES
            "marketing_goal": "",        # "" = not chosen yet (the agents then use their own defaults)
            "paid_ads": False,           # True = the plan may rely on paid ads
            "ads_budget": None,          # rough monthly ads budget (optional, in the project currency)
        },
        "items": [],
        "performance": [],
        "notes": [],
        "agents": [dict(a) for a in DEFAULT_AGENTS],
        "content": [],
        "meta": {"created_at": now_iso(), "updated_at": now_iso(), "source": "app"},
    }
