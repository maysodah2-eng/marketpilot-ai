"""Section 3: Dashboard (لوحة التحكم) — the 4 key numbers, 2 main charts, agent status.
Extra charts and the raw numbers are inside an expander."""

import streamlit as st

import pandas as pd

import agents_bridge
import cs_data
import posts_insights
import team_db
from utils import charts, followers, metrics, start_guide, state, ui
from utils.i18n import t

project = state.project()

ui.page_header(t("Dashboard"), t("How {name} is performing across its channels.", name=project["profile"]["name"]))
start_guide.show(project)  # "Where do I start?": the 4 weekly steps

# ---------------- Filters (one row) ----------------
PERIODS = [7, 30, 90]
f1, f2, _ = st.columns([1.6, 1.6, 2], vertical_alignment="bottom")
days = f1.segmented_control(t("Period"), PERIODS, format_func=lambda d: t("{n} days", n=d), default=30, required=True)
all_channels = sorted({r["channel"] for r in project["performance"]}) or state.channel_names()
chosen = f2.multiselect(t("Channels"), all_channels, format_func=t, placeholder=t("All channels"))

df = metrics.daily(project["performance"], chosen or None)
current, previous = metrics.split_period(df, days)
s = metrics.summary(current, previous)

if df.empty and project["meta"].get("bridge") == "waiting_db":
    ui.empty_state(t(agents_bridge.WAITING_DB))
elif df.empty and "performance" in project["meta"].get("missing", []):
    ui.empty_state(t("Performance numbers: {msg}", msg=t(agents_bridge.NOT_AVAILABLE)))
elif df.empty:
    ui.empty_state(t("No performance numbers yet. Add them on the Data input page (or import a CSV)."),
                   page="app_pages/data_input.py", action=t("Add performance numbers"))
else:
    no_followers = "followers" in project["meta"].get("missing", [])
    if project["meta"].get("performance_source") == "posts_csv":
        st.caption(":material/insights: " + t("Numbers from the team's Instagram posts file, {start} → {end}.",
                                              start=df["date"].min().date(), end=df["date"].max().date()))
    # ---------------- 4 key numbers ----------------
    # Each tile shows the previous period's own number and a calm word, not a % change: one viral post made the
    # % jump to +800%, and a drop would show a big red number. The owner sees the real numbers and compares.
    def before(now: float, old: float, shown: str) -> tuple[str, str, str]:
        if previous.empty:
            return t("Previous {n} days", n=days), "—", t("nothing to compare yet")
        word = (t("about the same") if abs(now - old) <= 0.05 * max(abs(old), 1e-9)
                else t("higher than before") if now > old else t("lower than before"))
        return t("Previous {n} days", n=days), shown, word

    prev_views, prev_inter = float(previous["views"].sum()), float(previous["interactions"].sum())
    prev_rate = prev_inter / prev_views * 100 if prev_views else 0.0
    ui.kpi_row([
        ui.kpi_tile(t("Total views"), ui.fmt_num(s["views"][0]), icon_name="visibility", tone="indigo",
                    before=before(s["views"][0], prev_views, ui.fmt_num(prev_views)),
                    help=t("Reels + posts + stories views in the chosen period.")),
        ui.kpi_tile(t("Interactions"), ui.fmt_num(s["interactions"][0]), icon_name="favorite", tone="rose",
                    before=before(s["interactions"][0], prev_inter, ui.fmt_num(prev_inter)),
                    help=t("Likes, comments, shares and saves.")),
        ui.kpi_tile(t("Engagement rate"), f"{s['engagement_rate'][0]:.2f}%", icon_name="bolt", tone="orange",
                    before=before(s["engagement_rate"][0], prev_rate, f"{prev_rate:.2f}%"),
                    help=t("Interactions divided by views. Higher means people react more to your content.")),
        followers.tile(project) if no_followers else
        ui.kpi_tile(t("Followers now"), f"{s['total_followers']:,.0f}", None,
                    f"{t('Net new followers')}: {s['net_followers'][0]:+,.0f}", icon_name="groups", tone="teal"),
    ])

    # ---------------- 2 main charts ----------------
    def views_by_type_card() -> None:
        """Views per content type over the chosen period: real totals, no daily spikes, no trend lines.
        From the posts file: average views per post (types have different post counts). Typed-in numbers: totals."""
        start, end = metrics.window(df, days)
        posts = None
        if project["meta"].get("performance_source") == "posts_csv" and (not chosen or "Instagram" in chosen):
            posts = posts_insights.load(project["profile"].get("company_id"))
        by_type = (metrics.views_by_type_from_posts(posts, start, end) if posts is not None
                   else metrics.views_by_type_from_days(current))
        per_post = posts is not None
        by_type["label"] = by_type["label"].map(t)
        value = "average" if per_post else "total"
        by_type["text"] = [ui.fmt_num(r[value]) if (r["posts"] if per_post else r["total"]) else t("none in this period")
                           for _, r in by_type.iterrows()]
        by_type["tip_posts"] = [f"{int(n):,}" if per_post else "—" for n in by_type["posts"]]
        by_type["tip_total"] = [f"{v:,.0f}" for v in by_type["total"]]
        by_type["tip_avg"] = [f"{v:,.0f}" if per_post and n else "—" for v, n in zip(by_type["average"], by_type["posts"])]
        span = t("{start} → {end}", start=f"{start:%d %b %Y}", end=f"{end:%d %b %Y}")
        ui.section(t("Views by content type"),
                   t("Average views per post · {span}", span=span) if per_post else t("Total views · {span}", span=span))
        charts.show(charts.type_bars(by_type, value, t("Average views per post") if per_post else t("Total views")), height=190)
        if per_post:
            counts = " · ".join(f"{r['label']} {int(r['posts'])}" for _, r in by_type.iterrows())
            st.caption(":material/fact_check: " + t("Source: the store's Instagram posts file. {n} posts in this period ({counts}). "
                                                    "Bars show real averages, without trend lines or forecasts.",
                                                    n=int(by_type["posts"].sum()), counts=counts))
            if not int(by_type.loc[by_type["type"] == "stories_views", "posts"].iloc[0]):
                st.caption(":material/info: " + t("The posts file has no stories, so stories show no views."))
        else:
            st.caption(":material/fact_check: " + t("Source: the daily numbers entered on Data input. "
                                                    "Bars show real totals, without trend lines or forecasts."))

    chart_df, xfmt = metrics.resample_for_chart(current, days)
    grain = t("per week") if days > 31 else t("per day")
    left, right = st.columns(2, gap="medium")
    with left:
        with st.container(key="card_chart_views"):
            views_by_type_card()
    with right:
        with st.container(key="card_chart_followers"):
            ui.section(t("Follower movement"), t("How many you gained or lost") if no_followers
                       else t("New followers vs. unfollows {grain}", grain=grain))
            if no_followers:  # the posts file has no follower numbers: the owner saves them here
                followers.card(project)
            else:
                charts.show(charts.gain_loss_bars(chart_df, "date", "followers_gained", "followers_lost", xfmt))

    # ---------------- extra charts + raw numbers (folded away) ----------------
    with st.expander(t("More charts and numbers"), icon=":material/add_chart:"):
        left, right = st.columns(2, gap="medium")
        with left:
            ui.section(t("Interactions"), t("Likes, comments, shares and saves {grain}", grain=grain))
            charts.show(charts.line_chart(chart_df, "date", "interactions", t("Interactions"), x_format=xfmt), height=220)
        with right:
            if not no_followers:  # else the line is already in the Follower movement card
                ui.section(t("Total followers"), t("Audience size over the period"))
                charts.show(charts.line_chart(chart_df, "date", "total_followers", t("Followers"), x_format=xfmt), height=220)
        table = current.assign(date=current["date"].dt.date).sort_values("date", ascending=False)
        cols = {"date": t("Date"), "views": t("Views"), "interactions": t("Interactions"), "engagement_rate": t("Engagement %"),
                "reels_views": t("Reels"), "posts_views": t("Posts"), "stories_views": t("Stories"),
                "followers_gained": t("New followers"), "followers_lost": t("Unfollows"), "total_followers": t("Followers")}
        if no_followers:  # not in the posts file: no column of zeros
            cols = {k: v for k, v in cols.items() if "followers" not in k}
        st.dataframe(table[list(cols)], hide_index=True, width="stretch", height=260,
                     column_config={k: st.column_config.Column(v) for k, v in cols.items()}
                     | {"engagement_rate": st.column_config.NumberColumn(t("Engagement %"), format="%.2f")})

# ---------------- Main Agent: what happened with the customers' messages (mp.agent_logs / mp.escalations) ----------------
INTENT_LABELS = {"customer_service": "Customer service", "marketing": "Marketing", "seo": "SEO / Reputation",
                 "escalate": "Sent to the owner", "other": "Other (greetings…)"}
cid = project["profile"].get("company_id")
with st.container(key="card_main_agent"):
    ui.section(t("Main Agent · last 7 days"), t("Messages it sorted, and the ones it handed to you"), icon_name="hub", tone="violet")
    stats = team_db.intent_stats(cid, 7) if cid else None
    if not cid:
        st.caption(t("Link this project to a company in Project setup → Team connections first."))
    elif stats is None:
        st.caption(t(agents_bridge.WAITING_DB) + " · " + t(team_db.status()["reason"]))
    else:
        open_cases = team_db.escalations(cid) or []
        total = int(sum(r["total"] for r in stats))
        escalated = int(sum(r["escalated"] for r in stats))
        latency = [r["avg_latency_ms"] for r in stats if r.get("avg_latency_ms")]
        cells = [(t("Messages"), f"{total:,}"), (t("Sent to you"), f"{escalated:,}"),
                 (t("Open cases"), f"{len(open_cases):,}"),
                 (t("Average answer time"), f"{sum(latency) / len(latency) / 1000:.1f} {t('sec')}" if latency else "—")]
        st.markdown("<div class='mp-stats'>" + "".join(
            f"<div class='mp-stat'><div class='mp-stat-l'>{ui.esc(label)}</div><div class='mp-stat-v'><bdi>{ui.esc(v)}</bdi></div></div>"
            for label, v in cells) + "</div>", unsafe_allow_html=True)
        if total:
            left, right = st.columns([1, 1.4], gap="medium")
            with left:
                df_int = pd.DataFrame([{"intent": t(INTENT_LABELS.get(r["intent"], r["intent"])), "total": int(r["total"])} for r in stats])
                charts.show(charts.hbar(df_int, "intent", "total", t("Messages")), height=180)
            with right:
                recent = team_db.recent_decisions(cid, 8) or []
                st.dataframe(pd.DataFrame([{"time": ui.fmt_ago(r["created_at"]), "channel": t(agents_bridge.CHANNEL_LABELS.get(r["channel"], r["channel"])),
                                            "message": r["message_text"], "intent": t(INTENT_LABELS.get(r["intent"], r["intent"])),
                                            "to_owner": bool(r["escalated"])} for r in recent]),
                             hide_index=True, width="stretch", height=230,
                             column_config={"time": t("When"), "channel": t("Channel"), "message": st.column_config.TextColumn(t("Message"), width="large"),
                                            "intent": t("Went to"), "to_owner": st.column_config.CheckboxColumn(t("To you"))})
        else:
            st.caption(t("No customer messages in the last 7 days yet."))
        if open_cases:
            st.page_link("app_pages/content_approval.py", label=t("{n} case(s) waiting for you", n=len(open_cases)),
                         icon=":material/priority_high:")

# ---------------- Customer Service agent: its own log (cs_agent_turns, read by cs_data.py) ----------------
CS_STATUS = {"success": "Answered", "needs_info": "Asked the customer", "escalated": "Sent to you", "error": "Error"}
turns = cs_data.turns(cid, 7)
if cid:
    with st.container(key="card_cs_agent"):
        ui.section(t("Customer Service Agent · last 7 days"), t("How it answered the customers"), icon_name="support_agent", tone="teal")
        if turns is None:
            st.caption(t(cs_data.status(cid)["reason"]))
        elif not turns:
            st.caption(t("No customer messages in the last 7 days yet."))
        else:
            count = lambda s: sum(r["status"] == s for r in turns)  # noqa: E731
            cells = [(t("Answers"), len(turns)), (t("Answered"), count("success")), (t("Asked the customer"), count("needs_info")),
                     (t("Sent to you"), count("escalated")), (t("Stopped by the price check"), sum(map(cs_data.was_blocked, turns)))]
            st.markdown("<div class='mp-stats'>" + "".join(
                f"<div class='mp-stat'><div class='mp-stat-l'>{ui.esc(label)}</div><div class='mp-stat-v'><bdi>{ui.esc(v)}</bdi></div></div>"
                for label, v in cells) + "</div>", unsafe_allow_html=True)
            st.dataframe(pd.DataFrame([{"time": ui.fmt_ago(r["created_at"]), "message": r["customer_text"], "reply": r["reply"],
                                        "status": t(CS_STATUS.get(r["status"], r["status"]))} for r in turns[:20]]),
                         hide_index=True, width="stretch", height=230,
                         column_config={"time": t("When"), "message": st.column_config.TextColumn(t("Message"), width="medium"),
                                        "reply": st.column_config.TextColumn(t("Reply"), width="large"), "status": t("Status")})

# ---------------- Agents (one simple row each) ----------------
with st.container(key="card_agents"):
    ui.section(t("AI agents"), icon_name="smart_toy", tone="indigo")
    for a in project["agents"]:
        with st.container(key=f"agentrow_{a.get('key') or a['agent'].split()[0].lower()}"):
            c1, c2, c3 = st.columns([3, 1.6, 1.1], vertical_alignment="center")
            c1.markdown(f"<div class='mp-agent'>{ui.agent_avatar(a['agent'])}<div><div class='mp-agent-name'>{ui.esc(t(a['agent']))}</div>"
                        f"<div class='mp-agent-role'>{ui.esc(t(a.get('role', '')))}</div></div></div>", unsafe_allow_html=True)
            waiting = a.get("last_task") == agents_bridge.WAITING_AGENT
            c2.markdown(f"<span class='mp-meta'>{ui.esc(t(a['last_task']) if waiting else ui.fmt_ago(a.get('last_run')))}</span>",
                        unsafe_allow_html=True)
            c3.markdown(ui.badge(a["status"]))
