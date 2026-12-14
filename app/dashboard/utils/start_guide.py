"""The "Where do I start?" card on the Dashboard: 4 steps, each with a button that opens the right place."""

import streamlit as st

from data import data_loader
from utils import ui
from utils.i18n import t

HIDDEN = "hide_start_guide"  # saved in data/projects/_settings.json


def _open_agent_task(task: str) -> None:
    """Open Content approval -> Ask an agent, with this task already chosen."""
    st.session_state["ask_open"] = True
    st.session_state["ask_agent_key"] = task
    st.session_state["ask_run"] = task == "analyze_performance"  # reading old posts is quick: show the answer at once
    st.switch_page("app_pages/content_approval.py")


def show(project: dict) -> None:
    if data_loader.get_setting(HIDDEN, False):
        if st.button(t("Where do I start?"), icon=":material/help:", type="tertiary", key="start_show"):
            data_loader.set_setting(HIDDEN, False)
            st.rerun()
        return

    goal = bool(project["profile"].get("marketing_goal"))
    pending = sum(1 for c in project["content"] if c["status"] == "Pending")
    next_step = 1 if not goal else 4 if pending else 3  # the step to do now gets the bright button
    steps = [
        ("flag", "indigo", t("Choose your goal"), t("More followers, sales, reviews or awareness. The agents plan for it."),
         t("Goal chosen") if goal else "", t("Set the goal")),
        ("insights", "teal", t("See what worked"), t("The agent reads your old posts and explains what worked, what did not and why."),
         "", t("Analyze my posts")),
        ("edit_calendar", "orange", t("Ask for this week's posts"), t("The agent writes the posts. It takes less than a minute."),
         "", t("Write my posts")),
        ("fact_check", "rose", t("Review, then publish"), t("Approve, edit or reject. Then post it on Instagram yourself."),
         t("{n} waiting for approval", n=pending) if pending else "", t("Review posts")),
    ]
    with st.container(key="card_start"):
        ui.section(t("Where do I start?"), t("Four steps, every week."), icon_name="rocket_launch", tone="teal")
        for n, (col, (icon_name, tone, title, text, note, action)) in enumerate(zip(st.columns(4, gap="medium"), steps), 1):
            with col:
                note_html = f"<div class='mp-step-note'>{ui.icon('check_circle', 16)} {ui.esc(note)}</div>" if note else ""
                st.markdown(f"<div class='mp-step'><div class='mp-step-h'>{ui.icon_chip(icon_name, tone, 34)}"
                            f"<span class='mp-step-t'>{n}. {ui.esc(title)}</span></div>"
                            f"<div class='mp-step-d'>{ui.esc(text)}</div>{note_html}</div>", unsafe_allow_html=True)
                if st.button(action, key=f"start_{n}", width="stretch", type="primary" if n == next_step else "secondary"):
                    if n == 1:
                        st.switch_page("app_pages/store_setup.py")
                    elif n == 4:
                        st.session_state["ask_open"] = False  # the cards first
                        st.switch_page("app_pages/content_approval.py")
                    else:
                        _open_agent_task("analyze_performance" if n == 2 else "write_captions")
        if st.button(t("Hide these steps"), icon=":material/visibility_off:", type="tertiary", key="start_hide"):
            data_loader.set_setting(HIDDEN, True)
            st.rerun()
