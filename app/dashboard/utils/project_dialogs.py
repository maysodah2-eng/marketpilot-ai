"""
Pop-up windows for managing projects (used on Project setup and in the sidebar).

* open_create_dialog()        new project: name, business type, city, marketing goal, paid ads or organic (+ budget)
* open_delete_dialog(id, name) asks "are you sure?" before deleting a project file
* strategy_chips(profile)      small colored labels that show a project's goal and funding

The goal and the paid-ads choice are saved in the project's JSON file (data/projects/, not in GitHub)
and agents_bridge.strategy_context() sends them to the agents as context.
"""

from __future__ import annotations

import streamlit as st

from data import data_loader
from data.mock_data import BUSINESS_TEMPLATES, FUNDING_MODES, MARKETING_GOALS
from utils import state, ui
from utils.i18n import t

GOAL_ICONS = {"followers": "group_add", "reviews": "reviews", "sales": "payments", "awareness": "campaign"}


def goal_label(key: str) -> str:
    return t(MARKETING_GOALS.get(key, "Goal not set")) if key else t("Goal not set")


def strategy_chips(profile: dict) -> str:
    """HTML chips: the marketing goal + organic / paid ads (with the budget if there is one)."""
    goal = profile.get("marketing_goal") or ""
    chips = f"<span class='mp-chip {'lime' if goal else 'gray'}'>{ui.icon(GOAL_ICONS.get(goal, 'flag'), 15)}&nbsp;{ui.esc(goal_label(goal))}</span>"
    if profile.get("paid_ads"):
        budget = profile.get("ads_budget")
        extra = f" · <bdi>{float(budget):,.0f} {ui.esc(profile.get('currency', ''))}</bdi>/{ui.esc(t('month'))}" if budget else ""
        chips += f"<span class='mp-chip amber'>{ui.icon('ads_click', 15)}&nbsp;{ui.esc(t('Paid ads'))}{extra}</span>"
    else:
        chips += f"<span class='mp-chip teal'>{ui.icon('verified', 15)}&nbsp;{ui.esc(t('Organic only'))}</span>"
    return chips


def strategy_inputs(prefix: str, goal: str = "", paid: bool = False, budget=None, currency: str = "JOD",
                    steps: bool = False) -> dict:
    """The goal + funding questions (shared by the create window and the setup form). Returns the profile fields.
    steps=True puts the numbered step titles (2 · The goal, 3 · Funding) above each question."""
    goals = list(MARKETING_GOALS)
    if steps:
        st.markdown(f"**2 · {ui.esc(t('The goal'))}**")
    goal = st.radio(t("Main marketing goal"), goals, index=goals.index(goal) if goal in goals else 0, key=f"{prefix}_goal",
                    format_func=lambda g: f":material/{GOAL_ICONS[g]}: {t(MARKETING_GOALS[g])}", horizontal=True,
                    help=t("The agents shape the weekly plan and the captions around this goal."))
    if steps:
        st.markdown(f"**3 · {ui.esc(t('Funding'))}**")
    mode = st.segmented_control(t("Will the plan use paid ads?"), list(FUNDING_MODES), default="paid" if paid else "organic",
                                required=True, key=f"{prefix}_funding", format_func=lambda m: t(FUNDING_MODES[m]))
    new_budget = None
    if mode == "paid":
        value = st.number_input(t("Rough monthly ads budget ({cur}) — optional", cur=currency), min_value=0.0, step=50.0,
                                value=float(budget or 0), key=f"{prefix}_budget",
                                help=t("Leave 0 if you do not know yet."))
        new_budget = value or None
    return {"marketing_goal": goal, "paid_ads": mode == "paid", "ads_budget": new_budget}


def open_create_dialog() -> None:
    @st.dialog(t("Create a new project"), width="large")
    def _dialog() -> None:
        st.caption(t("Three quick steps: who you are, what you want, and how you will reach people."))
        st.markdown(f"**1 · {ui.esc(t('The business'))}**")
        c1, c2, c3 = st.columns([1.4, 1.2, 1])
        name = c1.text_input(t("Project name *"), placeholder=t("e.g. Petra Fashion House"), key="np_name")
        btype = c2.selectbox(t("Business sector"), list(BUSINESS_TEMPLATES), format_func=t, key="np_type")
        city = c3.text_input(t("City"), placeholder=t("e.g. Amman"), key="np_city")
        fields = strategy_inputs("np", steps=True)
        st.write("")
        b1, b2 = st.columns(2)
        if b1.button(t("Create project"), type="primary", icon=":material/add:", width="stretch", key="np_create"):
            if not name.strip():
                st.error(t("Please enter a project name."), icon=":material/error:")
                return
            pid = data_loader.create_project(name.strip(), btype, city.strip(), profile_extra=fields)
            state.switch_project(pid)
            state.flash(t("Project “{name}” created", name=name.strip()), ":material/rocket_launch:")
            st.rerun()
        if b2.button(t("Cancel"), width="stretch", key="np_cancel"):
            st.rerun()

    _dialog()


def open_delete_dialog(project_id: str, name: str) -> None:
    @st.dialog(t("Delete this project?"))
    def _dialog() -> None:
        st.warning(t("“{name}” and all its saved data (products, numbers, notes, content) will be deleted. "
                     "This cannot be undone.", name=name), icon=":material/warning:")
        b1, b2 = st.columns(2)
        if b1.button(t("Yes, delete"), type="primary", icon=":material/delete:", width="stretch", key="del_yes"):
            delete_project(project_id, name)
        if b2.button(t("Cancel"), width="stretch", key="del_no"):
            st.rerun()

    _dialog()


def delete_project(project_id: str, name: str) -> None:
    """Delete one project file; if it was the open project, open another one."""
    data_loader.delete_project(project_id)
    if state.project()["id"] == project_id:
        others = data_loader.list_projects()
        if others:
            state.switch_project(others[0]["id"])
        else:  # never leave the app without a project
            state.switch_project(data_loader.create_project("My first project", "Services / Other"))
    state.flash(t("Project “{name}” deleted", name=name), ":material/delete:")
    st.rerun()
