"""
MOCK DATA & TEMPLATES (بيانات تجريبية وقوالب)
=============================================
Everything "fake" or "default" lives here, in ONE place:

  * CHANNELS / STATUSES ......... fixed option lists used by the forms
  * BUSINESS_TEMPLATES .......... defaults per business type (furniture,
                                  restaurant, fashion, ...). Add a new type
                                  here and the whole app supports it.
  * DEFAULT_AGENTS .............. the 4 MarketPilot agents
  * build_demo_projects() ....... the demo projects shown on first run
                                  (furniture store in Amman + a café)

The pages never import demo data directly: they go through
`data/data_loader.py`, which is the only file you edit to connect
your teammates' real files.
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta

# ---------------------------------------------------------------------------
# Fixed option lists
# ---------------------------------------------------------------------------
CHANNELS = [
    "Instagram", "WhatsApp", "Snapchat",   # Facebook and TikTok are not used by the team
    "Google Business", "Website", "X (Twitter)", "Other",
]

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


def make_mock_performance(channels: list[str], days: int = 90, seed: int = 42, scale: float = 1.0,
                          start_followers: int = 3000) -> list[dict]:
    """Fake daily numbers per channel (fixed seed = same numbers every run)."""
    rng = random.Random(seed)
    rows = []
    for c_idx, channel in enumerate(channels):
        share = 1.0 if c_idx == 0 else 0.45 / c_idx  # the first channel is the biggest
        followers = int(start_followers * share)
        for i in range(days):
            day = date.today() - timedelta(days=days - 1 - i)
            weekend_boost = 1.25 if day.weekday() in (3, 4) else 1.0  # Thu/Fri busier
            grow = 1 + i / days * 0.6
            reels = int((rng.randint(1400, 3200) * grow * weekend_boost) * share * scale)
            posts = int((rng.randint(400, 1100) * grow) * share * scale)
            stories = int((rng.randint(300, 850) * grow) * share * scale)
            gained = int(rng.randint(8, 40) * share * scale * grow)
            lost = int(rng.randint(2, 14) * share * scale)
            followers += gained - lost
            views = reels + posts + stories
            rows.append({
                "date": day.isoformat(), "channel": channel,
                "views": views,
                "interactions": int(views * rng.uniform(0.045, 0.085)),
                "reels_views": reels, "posts_views": posts, "stories_views": stories,
                "followers_gained": gained, "followers_lost": lost,
                "total_followers": followers,
            })
    return rows


def _ago(minutes: int) -> str:
    return (datetime.now() - timedelta(minutes=minutes)).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Demo project 1: furniture store in Amman (the first test case)
# ---------------------------------------------------------------------------
def build_demo_furniture() -> dict:
    p = build_empty_project("demo-furniture-amman", "Bait Al-Athath Furniture", "Furniture store", "Amman")
    p["profile"].update({
        "description": "Bedrooms, youth rooms and living rooms — showroom in Amman.",
        "channels": [
            {"channel": "Instagram", "handle": "@baitalathath.jo", "primary": True},
            {"channel": "Facebook", "handle": "Bait Al-Athath", "primary": False},
            {"channel": "WhatsApp", "handle": "+962 7X XXX XXXX", "primary": False},
        ],
    })
    p["items"] = [
        {"id": 1, "name": "Royal Bedroom Set", "category": "Bedrooms", "price": 1450, "attribute": "Solid wood", "availability": "In stock"},
        {"id": 2, "name": "Classic White Bedroom", "category": "Bedrooms", "price": 980, "attribute": "MDF", "availability": "Low stock"},
        {"id": 3, "name": "Modern Youth Room", "category": "Youth rooms", "price": 650, "attribute": "MDF", "availability": "In stock"},
        {"id": 4, "name": "Gamer Youth Room", "category": "Youth rooms", "price": 720, "attribute": "Mixed", "availability": "Made to order"},
        {"id": 5, "name": "Bunk Bed Kids Set", "category": "Kids rooms", "price": 540, "attribute": "Solid wood", "availability": "In stock"},
        {"id": 6, "name": "L-Shape Sofa", "category": "Living rooms", "price": 890, "attribute": "Fabric", "availability": "Out of stock"},
        {"id": 7, "name": "6-Seat Dining Table", "category": "Dining rooms", "price": 760, "attribute": "Oak", "availability": "In stock"},
        {"id": 8, "name": "Executive Desk", "category": "Office", "price": 430, "attribute": "Oak", "availability": "In stock"},
    ]
    p["performance"] = make_mock_performance(["Instagram", "Facebook"], seed=42, start_followers=3200)
    p["notes"] = [
        {"id": 1, "date": (date.today() - timedelta(days=3)).isoformat(), "tag": "Customer feedback", "note": "Customers asked a lot about youth room prices this week."},
        {"id": 2, "date": (date.today() - timedelta(days=1)).isoformat(), "tag": "Idea", "note": "Friday reel about the Royal Bedroom got many shares — do more room tours."},
    ]
    p["agents"] = [
        {"agent": "Main Agent", "role": "Coordinates the other agents", "status": "Running", "last_run": _ago(10), "last_task": "Built this week's content plan", "tasks_done": 42},
        {"agent": "Marketing Agent", "role": "Creates posts, reels and stories", "status": "Running", "last_run": _ago(25), "last_task": "Generated 3 post ideas for youth rooms", "tasks_done": 67},
        {"agent": "Customer Service Agent", "role": "Drafts replies to messages", "status": "Idle", "last_run": _ago(60), "last_task": "Drafted 2 replies to Instagram DMs", "tasks_done": 118},
        {"agent": "SEO / Reputation Agent", "role": "Handles reviews and search visibility", "status": "Error", "last_run": _ago(180), "last_task": "Google reviews fetch failed (mock)", "tasks_done": 23},
    ]
    p["content"] = [
        {"id": 1, "type": "Reel", "agent": "Marketing Agent", "channel": "Instagram", "status": "Pending", "created_at": _ago(30),
         "text": "🛏️ غرفة نوم ملكية من خشب الزان الطبيعي — فخامة تدوم سنين! زورونا في معرضنا في عمّان. #أثاث_عمان #غرف_نوم"},
        {"id": 2, "type": "Post", "agent": "Marketing Agent", "channel": "Instagram", "status": "Pending", "created_at": _ago(55),
         "text": "غرف شباب عصرية تبدأ من 650 دينار 🎮 تصاميم تناسب ذوق الشباب. اطلبها الآن عبر الواتساب!"},
        {"id": 3, "type": "Story", "agent": "Marketing Agent", "channel": "Instagram", "status": "Approved", "created_at": _ago(300),
         "text": "عرض نهاية الأسبوع: خصم 10% على جميع غرف الأطفال 🧸 العرض ساري حتى السبت."},
        {"id": 4, "type": "Reply", "agent": "Customer Service Agent", "channel": "Instagram", "status": "Pending", "created_at": _ago(80),
         "text": "أهلاً وسهلاً! سعر غرفة الشباب المودرن 650 دينار، والتوصيل مجاني داخل عمّان. بتحب نرسلك صور إضافية؟"},
        {"id": 5, "type": "Review reply", "agent": "SEO / Reputation Agent", "channel": "Google Business", "status": "Pending", "created_at": _ago(200),
         "text": "شكراً جزيلاً على تقييمك الرائع! يسعدنا إنك مبسوط بغرفة السفرة، وننتظر زيارتك القادمة 🌟"},
        {"id": 6, "type": "Post", "agent": "Marketing Agent", "channel": "Facebook", "status": "Rejected", "created_at": _ago(1500),
         "text": "Big sale on all sofas this weekend — up to 30% off!"},
    ]
    p["meta"]["source"] = "mock"
    return p


# ---------------------------------------------------------------------------
# Demo project 2: a café (shows the app is not furniture-only)
# ---------------------------------------------------------------------------
def build_demo_cafe() -> dict:
    p = build_empty_project("demo-cafe-amman", "Jabal Coffee House", "Restaurant / Café", "Amman")
    p["profile"].update({
        "description": "Specialty coffee and breakfast in Jabal Amman.",
        "channels": [
            {"channel": "Instagram", "handle": "@jabalcoffee", "primary": True},
            {"channel": "TikTok", "handle": "@jabalcoffee", "primary": False},
            {"channel": "Google Business", "handle": "Jabal Coffee House", "primary": False},
        ],
        "open_days": WEEK_DAYS, "open_time": "07:00", "close_time": "23:00",
    })
    p["items"] = [
        {"id": 1, "name": "Spanish Latte", "category": "Hot drinks", "price": 3.5, "attribute": "Medium", "availability": "In stock"},
        {"id": 2, "name": "Iced Caramel Macchiato", "category": "Cold drinks", "price": 3.75, "attribute": "Large", "availability": "In stock"},
        {"id": 3, "name": "Arabic Breakfast Tray", "category": "Breakfast", "price": 9.0, "attribute": "Family", "availability": "In stock"},
        {"id": 4, "name": "Pistachio Cheesecake", "category": "Desserts", "price": 4.5, "attribute": "Single", "availability": "Seasonal"},
    ]
    p["performance"] = make_mock_performance(["Instagram", "TikTok"], seed=7, scale=0.6, start_followers=1800)
    p["agents"][0].update({"status": "Running", "last_run": _ago(5), "last_task": "Planned Ramadan content", "tasks_done": 12})
    p["content"] = [
        {"id": 1, "type": "Reel", "agent": "Marketing Agent", "channel": "TikTok", "status": "Pending", "created_at": _ago(20),
         "text": "☕ صباحك أحلى مع السبانش لاتيه من جبل كوفي! جرّبه اليوم بـ 3.5 دينار فقط."},
        {"id": 2, "type": "Review reply", "agent": "SEO / Reputation Agent", "channel": "Google Business", "status": "Pending", "created_at": _ago(140),
         "text": "Thank you for the lovely review! We're happy you enjoyed the breakfast tray — see you again soon."},
    ]
    p["meta"]["source"] = "mock"
    return p


def build_demo_projects() -> list[dict]:
    return [build_demo_furniture(), build_demo_cafe()]
