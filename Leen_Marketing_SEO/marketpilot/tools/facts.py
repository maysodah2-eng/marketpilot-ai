"""Facts the Marketing/SEO agents may rely on. They MIRROR 02_seed_policies_prices.sql
(owner_confirmed = true only). tests/test_sync_cs.py compares them with the SQL file."""

CONFIRMED_PRICES = [
    {"category": "wardrobe", "variant": "ستاندر", "size": "240×240 سم", "price_type": "fixed", "min_jod": 450, "max_jod": 450},
    {"category": "corner_sofa", "variant": "ستاندر", "size": "5.5 أو 6 متر", "price_type": "depends", "min_jod": None, "max_jod": None},
    {"category": "bed", "variant": "كينج", "size": None, "price_type": "range", "min_jod": 250, "max_jod": 400},
    {"category": "bed", "variant": "مفرد ونص", "size": None, "price_type": "range", "min_jod": 165, "max_jod": 300},
    {"category": "bed", "variant": "مفرد", "size": None, "price_type": "range", "min_jod": 125, "max_jod": 200},
]

# Prices that exist only in DM replies. They must never appear in generated content.
UNCONFIRMED_PRICE_CATEGORIES = {"bedroom_set", "sofa_set", "dining", "dresser", "mirror", "installation"}

CONFIRMED_POLICY_KEYS = {"returns", "warranty", "defect_broken", "delivery_outside_jordan", "delivery_fees",
                         "delivery_timing", "payment", "installments", "mattress", "discount", "hours", "stock"}
UNCONFIRMED_POLICY_KEYS = {"location", "upholstery", "order_status", "wood_type", "usd_price"}


# ---- facts reported by the team after talking to the owner (v0.3) ----
OWNER_GOALS = ["sales", "followers", "fast_replies"]
USES_PAID_ADS = False
BIO_LINK = {"type": "google_maps_pin", "host": "maps.google.com", "lat": 31.887819, "lng": 35.911819,
            "source": "bio link on the Instagram page (a raw coordinates pin, not a business listing)"}
GOOGLE_BUSINESS_PROFILE = {"exists": False,
                           "source": "team report (not checked on Google): the bio link is a map pin, not a business profile"}
