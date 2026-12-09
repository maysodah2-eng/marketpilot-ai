"""Rule-based season calendar. Dates are APPROXIMATE and not yet confirmed by the shop owner."""
from datetime import date, timedelta

# (key, label, start, end, content_hint). Hijri-based dates (Ramadan, Eids) are approximate.
SEASONS = [
    ("wedding_season", "Wedding season (summer)", date(2026, 6, 1), date(2026, 9, 30), "Bride bedrooms and full-house furnishing"),
    ("black_friday", "Black Friday offers", date(2026, 11, 20), date(2026, 12, 1), "Offers on tailor-made and ready-made items"),
    ("new_year", "New year / 2027 brides", date(2026, 12, 20), date(2027, 1, 5), "Bedrooms for 2027 brides"),
    ("ramadan_prep", "Before Ramadan", date(2027, 1, 15), date(2027, 2, 7), "Dining tables and sofas for guests"),
    ("ramadan", "Ramadan (approx.)", date(2027, 2, 8), date(2027, 3, 9), "Dining tables and sofas for guests"),
    ("eid_fitr", "Eid al-Fitr (approx.)", date(2027, 3, 10), date(2027, 3, 14), "Home refresh before guests"),
    ("wedding_season_2027", "Wedding season (summer)", date(2027, 6, 1), date(2027, 9, 30), "Bride bedrooms and full-house furnishing"),
]


def get_season_context(on_date, lookahead_days=45):
    """Return seasons active on `on_date` and seasons starting within `lookahead_days`."""
    if isinstance(on_date, str):
        on_date = date.fromisoformat(on_date)
    active, upcoming = [], []
    for key, label, start, end, hint in SEASONS:
        item = {"key": key, "label": label, "start": start.isoformat(), "end": end.isoformat(), "content_hint": hint}
        if start <= on_date <= end:
            active.append(item)
        elif on_date < start <= on_date + timedelta(days=lookahead_days):
            item["days_until_start"] = (start - on_date).days
            upcoming.append(item)
    return {
        "date": on_date.isoformat(),
        "active": active,
        "upcoming": upcoming,
        "confirmed_by_owner": False,
        "note": "Season dates are assumptions. The owner has not confirmed the important seasons yet.",
    }
