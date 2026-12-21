"""
Readable views of what the team's agents return (Ask an agent, on Content approval).

Input: one contract v1.2 output from agents_bridge (resp["data"]["result"] holds the
agent's own result). Each task gets a small, clean layout: key numbers, a table, a
checklist. The raw JSON stays available, folded away, for the team.
Only real values from the agent are shown; nothing is invented.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

import agents_bridge
from utils import insights_view, ui
from utils.i18n import t

STATUS_CHIP = {"ready": "green", "done": "green", "missing": "red", "needs_owner": "amber", "unknown": "gray",
               "gap": "amber", "covered": "green", "weak": "amber"}


def _stats(pairs: list[tuple[str, object]]) -> None:
    cells = "".join(f"<div class='mp-stat'><div class='mp-stat-l'>{ui.esc(label)}</div>"
                    f"<div class='mp-stat-v'><bdi>{ui.esc(value)}</bdi></div></div>" for label, value in pairs)
    st.markdown(f"<div class='mp-stats'>{cells}</div>", unsafe_allow_html=True)


def _chip(text: str, tone: str = "") -> str:
    return f"<span class='mp-chip {tone}'>{ui.esc(text)}</span>"


def _notes(lines: list[str]) -> None:
    for line in lines:
        st.markdown(f"<div class='mp-note'>{ui.icon('info', 16)}<span dir='auto'>{ui.esc(line)}</span></div>",
                    unsafe_allow_html=True)


def _table(rows: list[dict], columns: dict[str, str], progress: str | None = None) -> None:
    if not rows:
        return
    df = pd.DataFrame(rows)
    keep = [c for c in columns if c in df.columns]
    config = {c: st.column_config.Column(t(columns[c])) for c in keep}
    if progress and progress in df.columns:
        config[progress] = st.column_config.ProgressColumn(t(columns[progress]), format="compact",
                                                           min_value=0, max_value=float(df[progress].max() or 1))
    st.dataframe(df[keep], hide_index=True, width="stretch", column_config=config)


# ---------------------------------------------------------------- per task
def _performance(r: dict) -> None:
    s = r.get("summary", {})
    _stats([(t("Posts analysed"), s.get("posts", "—")), (t("Period"), f"{s.get('from', '')} → {s.get('to', '')}"),
            (t("Total views"), ui.fmt_num(s.get("total_views", 0)))])
    cols = {"type": "Type", "n": "Posts", "median_views": "Median views", "median_eng_rate": "Median engagement %",
            "median_shares": "Median shares"}
    tab1, tab2, tab3 = st.tabs([t("By content type"), t("By weekday"), t("By time")])
    with tab1:
        _table(r.get("by_type_without_viral") or r.get("by_type", []), cols, "median_views")
        st.caption(t("Viral posts are left out so one big hit does not hide the normal pattern."))
    with tab2:
        _table(r.get("by_weekday", []), {"day": "Day", **{k: v for k, v in cols.items() if k != "type"}}, "median_views")
    with tab3:
        _table(r.get("by_time_slot", []), {"time_slot": "Time", **{k: v for k, v in cols.items() if k != "type"}}, "median_views")
    top = (r.get("viral") or {}).get("top_posts", [])
    if top:
        st.markdown(f"**{ui.esc(t('Top posts'))}**")
        _table(top, {"date": "Date", "type": "Type", "caption": "Caption", "views": "Views", "shares": "Shares"}, "views")


def _plan(r: dict) -> None:
    items = r.get("items", [])
    strategy = r.get("strategy") or {}
    _stats([(t("Week"), f"{r.get('week_start', '')} → {r.get('week_end', '')}"), (t("Posts"), len(items)),
            (t("Need owner check"), sum(1 for i in items if i.get("needs_owner_check")))])
    if strategy.get("goals") is not None:  # what the agent actually planned for (goal + paid ads / organic)
        goals = "".join(_chip(t(g), "green") for g in strategy.get("goals", []))
        ads = _chip(t("Paid ads"), "amber") if strategy.get("paid_ads") else _chip(t("Organic only"), "teal")
        st.markdown(f"**{ui.esc(t('Planned for'))}**<br>{goals}{ads}", unsafe_allow_html=True)
    rows = "".join(
        f"<li>{_chip(i.get('format', ''), 'gray')}<div><div class='mp-li-t'>{ui.esc(i.get('caption_draft') or i.get('topic', ''))}</div>"
        f"<div class='mp-li-s'><bdi>{ui.esc(i.get('weekday', ''))} · {ui.esc(i.get('date', ''))} · {ui.esc(i.get('time', ''))}</bdi>"
        + (f" · {ui.esc(i['check_reason'])}" if i.get("needs_owner_check") and i.get("check_reason") else "")
        + "</div></div></li>" for i in items)
    st.markdown(f"<ul class='mp-list'>{rows}</ul>", unsafe_allow_html=True)
    st.caption(t("Each post was added to “Content to approve” as a card to approve, edit or reject."))


def _keywords(r: dict) -> None:
    kws = r.get("keywords", [])
    held = [h.get("keyword", "") for h in r.get("held_gaps", [])]
    gaps = [g for g in r.get("gaps", []) if g not in held]
    tags = r.get("hashtags") or {}
    _stats([(t("Keywords"), len(kws)), (t("Not used in posts yet"), len(gaps)),
            (t("Posts without hashtags"), f"{tags.get('posts_without_hashtags', '—')} / {tags.get('posts', '—')}")])
    if gaps:
        st.markdown(f"**{ui.esc(t('Keywords missing from your posts'))}**<br>" + "".join(_chip(g, "amber") for g in gaps),
                    unsafe_allow_html=True)
    if held:
        st.markdown(f"**{ui.esc(t('Waiting for you to confirm you offer them'))}**<br>" + "".join(_chip(h, "gray") for h in held),
                    unsafe_allow_html=True)
    _table(kws, {"keyword": "Keyword", "type": "Type", "intent": "Intent", "coverage": "Coverage", "posts_mentioning": "Posts"})
    if tags.get("top"):
        st.markdown(f"**{ui.esc(t('Most used hashtags'))}**<br>"
                    + "".join(_chip(f"{h['tag']} · {h['posts']}", "gray") for h in tags["top"]), unsafe_allow_html=True)
    ideas = r.get("long_tail_ideas", [])
    if ideas:
        st.markdown(f"**{ui.esc(t('Long-tail ideas'))}**<br>" + "".join(_chip(i["phrase"]) for i in ideas), unsafe_allow_html=True)
    _notes(r.get("next_steps_manual", []))


def _presence(r: dict) -> None:
    summ = r.get("summary", {})
    by = summ.get("by_status", {})
    _stats([(t("Checks"), summ.get("items", len(r.get("checklist", []))))] + [(t(k), v) for k, v in by.items()])
    rows = "".join(
        f"<li>{_chip(t(c.get('status', '')), STATUS_CHIP.get(c.get('status', ''), 'gray'))}<div>"
        f"<div class='mp-li-t'>{ui.esc(c.get('title', ''))}</div><div class='mp-li-s'>{ui.esc(c.get('why', ''))}</div></div></li>"
        for c in sorted(r.get("checklist", []), key=lambda c: c.get("priority", 9)))
    st.markdown(f"<ul class='mp-list'>{rows}</ul>", unsafe_allow_html=True)


def _competitors(r: dict) -> None:
    comps = r.get("competitors", [])
    _stats([(t("Competitors"), len(comps)), (t("With missing details"), len(r.get("missing", [])))])
    _table(comps, {"name": "Name", "area": "Area", "segment": "Segment", "directory_reviews": "Directory reviews",
                   "instagram": "Instagram", "has_website": "Website", "google_rating": "Google rating"}, "directory_reviews")
    if r.get("how_to_collect"):
        st.markdown(f"**{ui.esc(t('How to fill the missing details'))}**")
        _notes(r["how_to_collect"])


def _website(r: dict) -> None:
    findings = r.get("findings") or {}
    _stats([(t("Website"), r.get("website_url") or "—"), (t("Status"), t(r.get("audit_status") or "—"))])
    if r.get("note"):
        _notes([t(r["note"])])
    _table([{"check": k.replace("_", " "), "status": str(v.get("status", "")), "value": str(v.get("value", ""))[:200]}
            for k, v in findings.items() if isinstance(v, dict)], {"check": "Check", "status": "Status", "value": "Found"})


def _search_console(r: dict) -> None:
    rows = r.get("rows", [])
    _stats([(t("Search words"), len(rows)), (t("Clicks"), f"{sum(x.get('clicks', 0) for x in rows):,.0f}"),
            (t("Times shown"), f"{sum(x.get('impressions', 0) for x in rows):,.0f}")])
    _table(rows, {"query": "Keyword", "clicks": "Clicks", "impressions": "Times shown", "ctr_percent": "Click rate %",
                  "position": "Average position"}, "clicks")


# each kind of result gets its own icon + color band, so the user sees at a glance what it is
TASK_LOOK = {
    "write_captions": ("edit_calendar", "indigo"), "plan_content": ("calendar_month", "indigo"),
    "analyze_performance": ("insights", "violet"), "keyword_research": ("key", "amber"),
    "digital_presence_audit": ("verified", "sky"), "compare_competitors": ("groups", "rose"),
    "website_seo": ("language", "sky"), "search_console_performance": ("travel_explore", "teal"),
}


def _head(task: str, agent: str) -> None:
    icon_name, tone = TASK_LOOK.get(task, ("smart_toy", "indigo"))
    color = ui.TONES[tone][1]
    title = t(agents_bridge.TEAM_TASKS[task][1]) if task in agents_bridge.TEAM_TASKS else task
    who = t(agents_bridge.AGENT_LABELS.get(agent, agent)) if agent else ""
    st.markdown(f"<div class='mp-result-head' style='--tone:{color}'>{ui.icon_chip(icon_name, tone, 40)}"
                f"<div><div class='mp-rh-t'>{ui.esc(title)}</div><div class='mp-rh-s'>{ui.esc(who)}</div></div></div>",
                unsafe_allow_html=True)


RENDERERS = {"analyze_performance": _performance, "plan_content": _plan, "write_captions": _plan,
             "keyword_research": _keywords, "digital_presence_audit": _presence, "compare_competitors": _competitors,
             "website_seo": _website, "search_console_performance": _search_console}


def render(resp: dict, company_id: str | None = None, key: str = "ask") -> None:
    """Show one agent result nicely (falls back to plain JSON for unknown tasks)."""
    data = resp.get("data") or {}
    result, task = data.get("result"), data.get("task")
    if isinstance(result, dict) and task in RENDERERS:
        _head(task, resp.get("agent", ""))
        try:
            if task == "analyze_performance" and insights_view.show(company_id, key):  # verdict + reasons first
                with st.expander(t("More numbers (all posts)"), icon=":material/table_chart:"):
                    RENDERERS[task](result)
            else:
                RENDERERS[task](result)
        except Exception:  # noqa: BLE001 — a new result shape must never break the page
            st.json(result, expanded=1)
    warnings = data.get("warnings", [])
    if warnings:
        with st.expander(t("Notes from the agent ({n})", n=len(warnings)), icon=":material/info:"):
            _notes(warnings)
    with st.expander(t("Full result (JSON)"), icon=":material/data_object:"):
        st.json(result if result is not None else resp, expanded=1)
