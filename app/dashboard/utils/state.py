"""
App memory (session_state) + saving.

* `init_state()` loads the active project once per browser session.
* Pages read/change `project()` and then call `save()` -> written to JSON.
* `labels()` gives business-specific words ("Products", "Menu items", ...).
"""

from __future__ import annotations

import streamlit as st

from data import data_loader


def init_state() -> None:
    if "project" in st.session_state:
        return
    projects = data_loader.list_projects()
    if not projects:
        pid = data_loader.create_project("My first project", "Services / Other")
    else:
        active = data_loader.get_active_project_id()
        pid = active if any(p["id"] == active for p in projects) else projects[0]["id"]
    st.session_state.project = data_loader.load_project(pid)


def project() -> dict:
    return st.session_state.project


def save(message: str | None = None, icon: str = ":material/check_circle:") -> None:
    """Write the current project to its JSON file (and show a message after reload)."""
    data_loader.save_project(st.session_state.project)
    if message:
        flash(message, icon)


def switch_project(project_id: str) -> None:
    st.session_state.project = data_loader.load_project(project_id)
    data_loader.set_active_project_id(project_id)
    # forget widget states that belong to the previous project
    for key in list(st.session_state.keys()):
        if key.startswith(("editor_", "edit_", "text_")):
            del st.session_state[key]


def labels() -> dict:
    """Business-specific words, e.g. {'item': 'Menu item', 'items': 'Menu items', ...}."""
    from utils.i18n import t  # shown in the current language (عربي / English)

    p = st.session_state.project["profile"]
    return {
        "item": t(p.get("item_singular") or "Item"),
        "items": t(p.get("item_plural") or "Items"),
        "attribute": t(p.get("attribute_label") or "Details"),
        "currency": p.get("currency") or "",
    }


def channel_names() -> list[str]:
    names = [c["channel"] for c in st.session_state.project["profile"]["channels"] if c.get("channel")]
    return names or ["Instagram"]


# ---------------------------------------------------------------------------
# One-time messages that survive st.rerun()
# ---------------------------------------------------------------------------
def flash(message: str, icon: str = ":material/check_circle:") -> None:
    st.session_state["_flash"] = (message, icon)


def show_flash() -> None:
    if msg := st.session_state.pop("_flash", None):
        st.toast(msg[0], icon=msg[1])
