"""
MarketPilot AI — main entry point.

Run with:   python -m streamlit run app.py
"""

from pathlib import Path

import streamlit as st

import instagram
import settings
from data import data_loader
from utils import help_bot, i18n, perf, project_dialogs, session, state, ui, usability
from utils.i18n import t

# Paths are relative to this file, so the app runs from any folder (e.g. app/dashboard/ in the team repo)
ASSETS = Path(__file__).resolve().parent / "assets"

st.set_page_config(page_title="MarketPilot AI", page_icon=str(ASSETS / "icon.svg"), layout="wide")
perf.install()  # timing logs, only with MARKETPILOT_TIMING=1 (utils/perf.py)
perf.begin()
i18n.lang()          # read the saved language (عربي / English) once
ui.inject_css()      # styles (+ right-to-left rules when Arabic)


@st.cache_resource(show_spinner=False)  # once for the whole app, not once per visitor
def _daily_followers():
    return instagram.start_daily_reader()  # reads the follower count every day (does nothing without INSTAGRAM_TOKEN)


TESTING = settings.test_mode()  # the usability test: one more page + a task card, on a copy of the data
if not TESTING:
    _daily_followers()

# ---------------- Not logged in -> only the login / sign-up screen ----------------
session.restore()  # after a browser refresh: log in again from the cookie (utils/session.py)
if "user" not in st.session_state:
    st.markdown("<style>[data-testid='stSidebar'], [data-testid='stSidebarCollapsedControl'], "
                "[data-testid='stExpandSidebarButton'] {display:none;}</style>", unsafe_allow_html=True)
    nav = st.navigation([st.Page("app_pages/login.py", title=t("Log in"), icon=":material/login:")], position="hidden")
    state.show_flash()
    help_bot.remove()  # the floating help button stays on the page between reruns: take it off after log-out
    session.sync_cookie()  # deletes the cookie after log-out
    nav.run()
    st.stop()

user = st.session_state.user
st.logo(str(ASSETS / "logo.svg"), size="large", icon_image=str(ASSETS / "icon.svg"))

# Load the active project into memory (first visit only)
state.init_state()
pending = sum(1 for c in state.project()["content"] if c["status"] == "Pending")

# ---------------- The 4 sections (simple flat menu) ----------------
pages = [
    st.Page("app_pages/store_setup.py", title=f"1 · {t('Project setup')}", icon=":material/storefront:"),
    st.Page("app_pages/data_input.py", title=f"2 · {t('Data input')}", icon=":material/edit_note:"),
    st.Page("app_pages/dashboard.py", title=f"3 · {t('Dashboard')}", icon=":material/monitoring:", default=not TESTING),
    st.Page("app_pages/content_approval.py", title=f"4 · {t('Content approval')}" + (f" ({pending})" if pending else ""),
            icon=":material/fact_check:"),
]
if TESTING:
    pages.insert(0, st.Page("app_pages/usability_test.py", title=t("Usability test"), icon=":material/science:", default=True))
nav = st.navigation(pages)

# ---------------- Sidebar: which project is open ----------------
with st.sidebar:
    if TESTING:
        usability.task_card()
    projects = data_loader.list_projects()
    ids = [p["id"] for p in projects]
    names = {p["id"]: p["name"] for p in projects}
    current = state.project()["id"]
    chosen = st.selectbox(t("Active project"), ids, index=ids.index(current) if current in ids else 0,
                          format_func=lambda pid: names.get(pid, pid))
    if st.button(t("New project"), icon=":material/add:", width="stretch", key="sidebar_new_project"):
        project_dialogs.open_create_dialog()
    if chosen != current:
        state.switch_project(chosen)
        state.flash(t("Switched to {name}", name=names[chosen]), ":material/swap_horiz:")
        st.rerun()

# ---------------- Top bar: language switch + account ----------------
with st.container(key="topbar"):
    _, lang_col, user_col = st.columns([5, 1.3, 1.3], vertical_alignment="center")
    with lang_col:
        i18n.language_toggle()
    with user_col.popover(user["name"].split()[0], icon=":material/account_circle:", width="stretch"):
        st.markdown(f"**{ui.esc(user['name'])}**  \n{ui.esc(user['email'])}")
        if st.button(t("Log out"), icon=":material/logout:", width="stretch", key="logout"):
            session.end()  # clears session_state, the saved token and the cookie
            st.rerun()

state.show_flash()
session.sync_cookie()  # writes the cookie right after log-in
help_bot.render(nav.url_path)  # floating help button (quick help + AI answers; hidden in the usability test, off with MARKETPILOT_HELP_BOT=0)
try:
    with perf.step("page"):
        nav.run()
finally:
    perf.end("/" + nav.url_path)
