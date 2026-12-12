"""Turn the Customer Service FAQ table (03_Customer_Messages/faq_full.csv) into the
`top_questions` context that plan_content and the SEO audit understand."""
import json, os, re
import pandas as pd

# faq_full columns (Arabic) -> short names
COLS = ["category", "qtype", "n", "dm", "comments", "example", "reply", "answered_pct"]
IGNORED_CATEGORIES = {"شكوى": "complaint", "استبدال": "returns", "أخرى": "other", "طلب": "order"}


def _topic(category, qtype):
    """First matching rule wins. Returns a topic name or None (= not a content topic)."""
    if re.search("تقسيط|أقساط|اقساط|فوائد", qtype):
        return "installments"
    if category == "أخرى" and re.search("موقع|معرض|عنوان", qtype):
        return "location"
    if re.search("نوع الخشب|الخشب", qtype):
        return "wood_type"
    if category == "توصيل":
        if "خارج" in qtype:
            return "delivery_abroad"
        if re.search("مدة|متى|وقت|يوم|تجهيز|تسليم", qtype):
            return "delivery_time"
        return "delivery_fees"
    if category in ("طلب", "أخرى") and re.search("تفصّ|تفص|بتفصل", qtype):
        return "tailor"
    if "وين وصل طلبي" in qtype:
        return "order_status"
    return {"سعر": "price", "توفر": "availability", "مقاسات": "sizes", "دفع": "payment",
            "تركيب": "installation", "كفالة": "warranty"}.get(category)


def build_top_questions(faq_df):
    df = faq_df.copy()
    df.columns = COLS
    df["topic"] = [_topic(c, q) for c, q in zip(df["category"], df["qtype"])]
    mapped = df[df["topic"].notna()].groupby("topic").agg(count=("n", "sum"), dm=("dm", "sum"),
                                                          comments=("comments", "sum"), types=("n", "size"))
    topics = [{"topic": t, "count": int(r["count"]), "dm": int(r["dm"]), "comments": int(r["comments"]), "types": int(r["types"])}
              for t, r in mapped.sort_values("count", ascending=False).iterrows()]
    ign = df[df["topic"].isna()].groupby("category")["n"].sum()
    return {"total_questions": int(df["n"].sum()),
            "topics": topics,
            "ignored": [{"category": c, "count": int(n)} for c, n in ign.sort_values(ascending=False).items()],
            "source": "03_Customer_Messages/faq_full.csv"}


def to_context(result):
    """The exact shape the agents expect in request['context']."""
    return {"top_questions": [{"topic": t["topic"], "count": t["count"]} for t in result["topics"]]}


def load_packaged(path=None):
    """Load packaged question aggregates; optional path supports company-scoped SEO profiles."""
    path = path or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "top_questions_real.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)
