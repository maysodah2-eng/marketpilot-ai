"""KPI calculations shared by the Overview and Dashboard pages."""

from __future__ import annotations

import pandas as pd

NUMERIC = ["views", "interactions", "reels_views", "posts_views", "stories_views",
           "followers_gained", "followers_lost", "total_followers"]


def daily(performance: list[dict], channels: list[str] | None = None) -> pd.DataFrame:
    """One row per day (channels added together). Empty DataFrame if no data."""
    df = pd.DataFrame(performance)
    if df.empty:
        return pd.DataFrame(columns=["date", *NUMERIC])
    if channels:
        df = df[df["channel"].isin(channels)]
    df["date"] = pd.to_datetime(df["date"])
    for col in NUMERIC:
        df[col] = pd.to_numeric(df.get(col, 0), errors="coerce").fillna(0)
    out = df.groupby("date", as_index=False)[NUMERIC].sum().sort_values("date")
    out["net_followers"] = out["followers_gained"] - out["followers_lost"]
    out["engagement_rate"] = (out["interactions"] / out["views"].where(out["views"] > 0)).fillna(0) * 100
    return out


def split_period(df: pd.DataFrame, days: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(current period, previous period of the same length), based on the latest date."""
    if df.empty:
        return df, df
    end = df["date"].max()
    start = end - pd.Timedelta(days=days - 1)
    current = df[df["date"] >= start]
    previous = df[(df["date"] < start) & (df["date"] >= start - pd.Timedelta(days=days))]
    return current, previous


def pct_change(now: float, before: float | None) -> float | None:
    if before in (None, 0):
        return None
    return (now - before) / abs(before) * 100


def summary(current: pd.DataFrame, previous: pd.DataFrame) -> dict:
    """Totals for the period + % change vs. previous period."""
    def total(df, col):
        return float(df[col].sum()) if not df.empty else 0.0

    def rate(df):
        v = total(df, "views")
        return total(df, "interactions") / v * 100 if v else 0.0

    has_prev = not previous.empty
    out = {}
    for col in ["views", "interactions", "reels_views", "posts_views", "stories_views", "net_followers"]:
        now = total(current, col)
        out[col] = (now, pct_change(now, total(previous, col)) if has_prev else None)
    out["engagement_rate"] = (rate(current), pct_change(rate(current), rate(previous)) if has_prev else None)
    out["total_followers"] = float(current["total_followers"].iloc[-1]) if not current.empty else 0.0
    return out


def resample_for_chart(df: pd.DataFrame, days: int) -> tuple[pd.DataFrame, str]:
    """Daily bars for short periods, weekly bars for long ones (keeps charts readable)."""
    if days <= 31 or df.empty:
        return df, "%d %b"
    weekly = df.set_index("date").resample("W-SAT")[NUMERIC[:-1] + ["net_followers"]].sum().reset_index()
    weekly["total_followers"] = df.set_index("date")["total_followers"].resample("W-SAT").last().values
    return weekly, "%d %b"


TYPES = [("reels_views", "Reels"), ("posts_views", "Posts"), ("stories_views", "Stories")]  # column, label (fixed order)
_POST_KIND = {"Reel": "reels_views", "Story": "stories_views"}  # anything else (Image, Carousel...) is a post


def window(df: pd.DataFrame, days: int) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """First and last day of the chosen period (the same window split_period uses)."""
    if df.empty:
        return None
    end = df["date"].max()
    return end - pd.Timedelta(days=days - 1), end


def views_by_type_from_posts(posts: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """One row per content type from the real posts list: how many posts, total views, average views per post."""
    day = pd.to_datetime(posts["date"]).dt.normalize()
    inside = posts[(day >= start) & (day <= end)]
    kind = inside["type"].astype(str).map(_POST_KIND).fillna("posts_views")
    views = pd.to_numeric(inside["views"], errors="coerce").fillna(0)
    rows = []
    for col, label in TYPES:
        v = views[kind == col]
        rows.append({"type": col, "label": label, "posts": int(len(v)), "total": float(v.sum()),
                     "average": float(v.mean()) if len(v) else 0.0})
    return pd.DataFrame(rows)


def views_by_type_from_days(current: pd.DataFrame) -> pd.DataFrame:
    """Totals per content type from daily numbers typed in on Data input (no post counts there: no averages)."""
    return pd.DataFrame([{"type": col, "label": label, "posts": None,
                          "total": float(current[col].sum()) if not current.empty else 0.0, "average": None}
                         for col, label in TYPES])
