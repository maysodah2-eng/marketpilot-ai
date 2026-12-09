import pandas as pd


def analyze_insights(df, viral_n=5, min_n=10):
    """Performance analysis of posts. Same logic as before, now a reusable tool."""
    if df.empty:
        raise ValueError("posts data must contain at least one row")
    if isinstance(viral_n, bool) or not isinstance(viral_n, int) or viral_n < 1:
        raise ValueError("viral_n must be a positive integer")
    df = df.copy()
    df["datetime"] = pd.to_datetime(df["date"] + " " + df["time"])
    df["hour"] = df["datetime"].dt.hour
    df["month"] = df["datetime"].dt.strftime("%Y-%m")
    df["time_slot"] = pd.cut(df["hour"], [0, 17, 19, 21, 24], right=False,
                             labels=["before 17:00", "17-18", "19-20", "21-23"])

    def summarize(group_col, data):
        g = data.groupby(group_col, observed=True).agg(
            n=("views", "size"),
            median_views=("views", "median"),
            median_eng_rate=("eng_rate", "median"),
            median_shares=("shares", "median"))
        g["low_confidence"] = g["n"] < min_n
        return g.round(1).reset_index().to_dict("records")

    top = df.nlargest(viral_n, "views")
    rest = df.drop(top.index)
    total_views = df["views"].sum()

    return {
        "summary": {"posts": len(df), "from": df["date"].min(), "to": df["date"].max(),
                    "total_views": int(total_views)},
        "by_type": summarize("type", df),
        "by_type_without_viral": summarize("type", rest),
        "viral": {"top_posts": top[["date", "type", "caption", "views", "reach", "shares"]].to_dict("records"),
                  "share_of_total_views_pct": round(top["views"].sum() / total_views * 100, 1) if total_views else 0.0},
        "by_time_slot": summarize("time_slot", df),
        "by_weekday": summarize("day", df),
        "monthly_trend": summarize("month", df),
    }
