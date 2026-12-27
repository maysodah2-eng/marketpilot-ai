from marketpilot.profiles import load_profile
from marketpilot.tools.social_platforms import social_platform_recommendations


# LeMoN: verified furniture business
lemon = social_platform_recommendations(load_profile("lemon"))

platforms = [item["platform"] for item in lemon["recommendations"]]

assert platforms == ["instagram", "facebook", "tiktok", "pinterest"]
assert lemon["business_context"]["industry"] == "Furniture"
assert lemon["business_context"]["website_confirmed_absent"] is True
assert lemon["recommendations"][0]["account_presence_status"] == "unverified"
assert "linkedin" in [
    item["platform"] for item in lemon["conditional_platforms"]
]

print("PASS: LeMoN receives four furniture-specific platform recommendations.")
print("PASS: Unverified accounts are not treated as connected.")

# Synthetic Cafe: industry is unverified, so it must not be treated as confirmed.
cafe_profile = load_profile("synthetic_cafe_test")
cafe = social_platform_recommendations(cafe_profile)

assert cafe_profile.industry.status == "unverified"
assert cafe["business_context"]["industry"] is None
assert "pinterest" not in [
    item["platform"] for item in cafe["recommendations"]
]

print("PASS: Unverified synthetic industry data is not used as a confirmed fact.")
print("All social platform recommendation tests passed.")
