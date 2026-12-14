"""Follower count on the Dashboard: how many followers now, and how many were gained or lost.

Where the numbers come from (the team's posts file has none):
  1. Instagram itself, read once a day by instagram.py when the page is connected
  2. numbers the owner typed: project["followers_log"] = [{"date": "2026-12-14", "total": 52300}, ...]
The change is always the difference between two real numbers; nothing is guessed for the days between them."""

from datetime import date, timedelta

import pandas as pd
import streamlit as st

import instagram
from utils import charts, state, ui
from utils.i18n import t

COMPARE_DAYS = 7  # "gained / lost" compares with a week ago (or the oldest number, if there is less than a week)

CONNECT_STEPS = """1. The Instagram page must be a **business** or **creator** account.
2. Open [developers.facebook.com](https://developers.facebook.com/apps) and create an app that uses **Instagram**.
3. In the app, open **Instagram → API setup with Instagram login**, add the page's account and press **Generate token**. The page owner must log in there.
4. Paste the token in the file `.env` in the project's main folder, after `INSTAGRAM_TOKEN=`.
5. Come back here and press **Read now**.

Never send the token to anyone and never upload it to GitHub."""


def _cid(project: dict) -> str | None:
    return project["profile"].get("company_id")


def history(project: dict) -> list[dict]:
    """One row per day in date order, each with its change since the row before (None for the first).
    Where both exist for a day, Instagram's number wins over the typed one."""
    days = {r["date"]: r["total"] for r in project.get("followers_log", [])}
    days |= {r["date"]: r["total"] for r in instagram.saved(_cid(project)).get("log", [])}
    rows = [{"date": d, "total": days[d]} for d in sorted(days)]
    return [r | {"change": r["total"] - rows[i - 1]["total"] if i else None} for i, r in enumerate(rows)]


def _week_ago(rows: list[dict]) -> dict:
    limit = (date.fromisoformat(rows[-1]["date"]) - timedelta(days=COMPARE_DAYS)).isoformat()
    return next((r for r in reversed(rows) if r["date"] <= limit), rows[0])


def _change_text(change: int, since: str) -> str:
    if change > 0:
        return t("▲ Gained {n} since {d}", n=f"{change:,}", d=since)
    if change < 0:
        return t("▼ Lost {n} since {d}", n=f"{-change:,}", d=since)
    return t("No change since {d}", d=since)


def tile(project: dict) -> str:
    """The "Followers now" number at the top of the Dashboard."""
    rows = history(project)
    if not rows:
        value, text = "—", t("Connect Instagram in “Follower movement” below")
    elif len(rows) == 1:
        value, text = f"{rows[0]['total']:,}", t("First reading: {d}. The change shows from the second one.", d=rows[0]["date"])
    else:
        before = _week_ago(rows)
        value, text = f"{rows[-1]['total']:,}", _change_text(rows[-1]["total"] - before["total"], before["date"])
    return ui.kpi_tile(t("Followers now"), value, None, text, icon_name="groups", tone="teal")


def _status(project: dict) -> None:
    """Is Instagram connected, and when was it read last?"""
    cid = _cid(project)
    if not instagram.connected(cid):
        st.info(t("Instagram is not connected yet, so the app cannot read the number by itself."), icon=":material/link_off:")
        with st.expander(t("How to connect it (once)"), icon=":material/link:"):
            st.markdown(t(CONNECT_STEPS))
        return
    info = instagram.saved(cid)
    if info.get("error"):
        st.warning(t(info["error"]), icon=":material/error:")
    name = f"@{info['username']} · " if info.get("username") else ""
    st.caption(f":material/sync: {name}" + t("Read from Instagram every day. Last time: {ago}.", ago=ui.fmt_ago(info.get("checked_at"))))
    if st.button(t("Read now"), icon=":material/refresh:", key="followers_read"):
        with st.spinner(t("Reading from Instagram…")):
            instagram.read(cid, force=True)
        st.rerun()


def _typed(project: dict) -> None:
    """Typing a number by hand: for old dates, or while Instagram is not connected."""
    log = project.setdefault("followers_log", [])
    with st.form("add_followers", clear_on_submit=True, border=False):
        c1, c2 = st.columns(2)
        total = c1.number_input(t("Followers on Instagram"), min_value=1, value=None, step=1, placeholder=t("Example: 52300"))
        day = c2.date_input(t("Date"), value=date.today(), max_value=date.today())
        if st.form_submit_button(t("Save number"), icon=":material/save:"):
            if total is None:
                st.error(t("Write the number of followers first."))
            else:
                log[:] = [r for r in log if r["date"] != day.isoformat()] + [{"date": day.isoformat(), "total": int(total)}]
                state.save(t("Followers saved"))
                st.rerun()
    if log and st.button(t("Delete the last number I typed"), icon=":material/delete:", type="tertiary", key="followers_undo"):
        log.remove(max(log, key=lambda r: r["date"]))
        state.save(t("Deleted"))
        st.rerun()


def card(project: dict) -> None:
    _status(project)
    rows = history(project)
    if len(rows) > 1:
        st.markdown(f"**{ui.esc(_change_text(rows[-1]['total'] - rows[0]['total'], rows[0]['date']))}**")
        df = pd.DataFrame(rows).assign(date=lambda d: pd.to_datetime(d["date"]))
        charts.show(charts.line_chart(df, "date", "total", t("Followers")), height=180)
        st.caption(t("This is the final difference: new followers minus the ones who left."))
    if rows:
        with st.expander(t("Saved numbers ({n} rows)", n=len(rows)), icon=":material/table_chart:"):
            st.dataframe(pd.DataFrame(rows[::-1])[["date", "total", "change"]], hide_index=True, width="stretch",
                         column_config={"date": st.column_config.Column(t("Date")),
                                        "total": st.column_config.NumberColumn(t("Followers"), format="localized"),
                                        "change": st.column_config.NumberColumn(t("Change"), format="%+d")})
    with st.expander(t("Add a number by hand"), icon=":material/edit:"):
        _typed(project)
