"""Section 1: Project setup (إعداد المشروع / المتجر).

One simple form for the main details. Everything else (channel accounts,
catalog words, managing projects) is folded inside expanders."""

from datetime import time

import pandas as pd
import streamlit as st

import agents_bridge
from data import data_loader
from data.mock_data import BUSINESS_TEMPLATES, CHANNELS, CURRENCIES, WEEK_DAYS
from utils import project_dialogs, state, ui
from utils.i18n import t

project = state.project()
profile = project["profile"]

ui.page_header(t("Project setup"), t("Tell us about your store. You can change it any time."))

# ====================================================== your projects (create / open / delete)
with st.container(key="card_projects"):
    h1, h2 = st.columns([3, 1.3], vertical_alignment="center")
    h1.markdown(f"<div class='mp-section'>{ui.icon_chip('folder_open', 'indigo')}<span>{ui.esc(t('Your projects'))}</span></div>",
                unsafe_allow_html=True)
    if h2.button(t("Create project"), type="primary", icon=":material/add:", width="stretch", key="create_project_btn"):
        project_dialogs.open_create_dialog()
    all_projects = data_loader.list_projects()
    for p in all_projects:
        is_current = p["id"] == project["id"]
        with st.container(key=f"projrow_{p['id']}"):
            c1, c2, c3 = st.columns([4.2, 1.1, 0.55], vertical_alignment="center")
            c1.markdown(
                f"<div class='mp-proj-name'>{ui.esc(p['name'])}"
                + (f" <span class='mp-chip green'>{ui.esc(t('Active'))}</span>" if is_current else "") + "</div>"
                f"<div class='mp-meta'>{ui.esc(t(p['business_type']))} · {ui.esc(t(p['city']) or '—')}</div>"
                f"<div class='mp-proj-chips'>{project_dialogs.strategy_chips(p)}</div>", unsafe_allow_html=True)
            if not is_current and c2.button(t("Open"), key=f"open_{p['id']}", icon=":material/login:", width="stretch"):
                state.switch_project(p["id"])
                state.flash(t("Switched to {name}", name=p["name"]), ":material/swap_horiz:")
                st.rerun()
            if c3.button("", key=f"delete_{p['id']}", icon=":material/delete:", help=t("Delete this project"),
                         disabled=len(all_projects) < 2, width="stretch"):
                project_dialogs.open_delete_dialog(p["id"], p["name"])

# ====================================================== marketing strategy of the open project (sent to the agents)
with st.container(key="card_strategy"):
    ui.section(t("Marketing strategy"), t("The agents use this when they build the weekly plan and write captions."),
               icon_name="flag", tone="green")
    fields = project_dialogs.strategy_inputs(f"strat_{project['id']}", profile.get("marketing_goal", ""),
                                             bool(profile.get("paid_ads")), profile.get("ads_budget"), profile.get("currency", "JOD"))
    changed = any(fields[k] != profile.get(k) for k in fields)
    if st.button(t("Save strategy"), type="primary", icon=":material/save:", key="save_strategy",
                 disabled=not changed and bool(profile.get("marketing_goal"))):
        profile.update(fields)
        state.save(t("Strategy saved — the agents will use it from now on"), ":material/flag:")
        st.rerun()


def to_time(text: str) -> time:
    h, m = str(text).split(":")[:2]
    return time(int(h), int(m))


# ====================================================== main form (the essentials)
types = list(BUSINESS_TEMPLATES) + ([profile["business_type"]] if profile["business_type"] not in BUSINESS_TEMPLATES else [])
currencies = CURRENCIES + ([profile["currency"]] if profile["currency"] not in CURRENCIES else [])
current_channels = [c["channel"] for c in profile["channels"] if c.get("channel")]

with st.container(key="card_profile"):
    with st.form("profile_form", border=False):
        c1, c2 = st.columns(2)
        name = c1.text_input(t("Project / business name *"), value=profile["name"])
        btype = c2.selectbox(t("Business type"), types, index=types.index(profile["business_type"]), format_func=t)
        c3, c4 = st.columns(2)
        city = c3.text_input(t("City"), value=profile["city"], placeholder=t("e.g. Amman"))
        channels = c4.multiselect(t("Channels"), sorted(set(CHANNELS) | set(current_channels)),
                                  default=current_channels, format_func=t)

        with st.expander(t("More details (optional)"), icon=":material/tune:"):
            description = st.text_area(t("Short description"), value=profile.get("description", ""),
                                       placeholder=t("What do you sell, and who are your customers?"), height=80)
            c5, c6 = st.columns(2)
            country = c5.text_input(t("Country"), value=profile["country"])
            currency = c6.selectbox(t("Currency"), currencies, index=currencies.index(profile["currency"]))
            days = st.pills(t("Working days"), WEEK_DAYS, selection_mode="multi", default=profile["open_days"], format_func=t)
            c7, c8 = st.columns(2)
            open_t = c7.time_input(t("Opens at"), value=to_time(profile["open_time"]))
            close_t = c8.time_input(t("Closes at"), value=to_time(profile["close_time"]))
            apply_tpl = st.checkbox(t("When the business type changes, also apply its default categories and labels"), value=True)

        if st.form_submit_button(t("Save"), type="primary", icon=":material/save:"):
            if not name.strip():
                st.error(t("Please enter a project name."))
            elif not channels:
                st.error(t("Add at least one channel."))
            elif not days:
                st.error(t("Choose at least one working day."))
            elif close_t <= open_t:
                st.error(t("Closing time must be after opening time."))
            else:
                # keep the account / "main" info of channels that stay in the list
                old = {c["channel"]: c for c in profile["channels"]}
                rows = [dict(old.get(ch, {"channel": ch, "handle": "", "primary": False})) for ch in channels]
                main = next((i for i, r in enumerate(rows) if r.get("primary")), 0)
                for i, r in enumerate(rows):
                    r["primary"] = i == main
                changed_type = btype != profile["business_type"]
                profile.update({"name": name.strip(), "business_type": btype, "description": description.strip(),
                                "city": city.strip(), "country": country.strip(), "currency": currency, "channels": rows,
                                "open_days": [d for d in WEEK_DAYS if d in days],
                                "open_time": open_t.strftime("%H:%M"), "close_time": close_t.strftime("%H:%M")})
                if changed_type and apply_tpl and btype in BUSINESS_TEMPLATES:
                    tpl = BUSINESS_TEMPLATES[btype]
                    profile.update({k: tpl[k] for k in ("item_singular", "item_plural", "attribute_label")})
                    profile["categories"] = list(tpl["categories"])
                    profile["attribute_options"] = list(tpl["attribute_options"])
                st.session_state.pop("editor_channels", None)
                state.save(t("Saved"))
                st.rerun()

# ====================================================== team connections (agents_bridge.py + team_db.py)
conn = agents_bridge.connection_status(profile.get("company_id"))
db = conn["database_info"]
cid = profile.get("company_id")
with st.expander(t("Team connections"), icon=":material/hub:", expanded=bool(cid)):
    checks = [
        (db["ok"], t("Team database (PostgreSQL · schema mp)"), t(db["reason"])),
        (bool(db["tables"].get("business_profile")), t("Dashboard tables (business_profile, conversations, messages)"),
         "database/dashboard/001_role5_tables.sql"),
        (conn["main_agent"], t("n8n is running (Main Agent address)"), conn["main_agent_url"]),
        (conn["llm"], t("AI key for all the agents"), "ANTHROPIC_API_KEY · n8n/main_agent/.env"),
        (all(conn["agent_workflows"].values()), t("Customer Service agent linked to the Main Agent"),
         " · ".join(agents_bridge.AGENT_WORKFLOW_VARS[k] for k, ok in conn["agent_workflows"].items() if not ok)
         or "n8n/main_agent/.env"),
        (conn["cs_data"]["ok"], t("Customer service data (prices, policies, FAQ)"), t(conn["cs_data"]["reason"])),
        (conn["team_server"], t("Marketing & SEO server for the Main Agent"),
         conn["team_server_url"] + ("" if conn["team_server"] else " · python -m marketpilot.server")),
        (bool(conn["team_agents"]), t("Marketing & SEO agents"), conn["team_agents_error"] or "Leen_Marketing_SEO/"),
        (bool(conn["team_profile"]), t("This company's profile for Marketing & SEO"),
         conn["team_profile"] or "Leen_Marketing_SEO/marketpilot/data/company_map.json"),
        (bool(conn["posts_csv"]), t("Instagram posts file"), "05_Marketing/6a_posts_last_6_months.csv"),
    ]
    for ok, label, detail in checks:
        icon = ":green[:material/check_circle:]" if ok else ":gray[:material/radio_button_unchecked:]"
        st.markdown(f"{icon} **{label}** · `{detail}`" + ("" if ok else f" — {t('not added yet')}"))
    if db["ok"] and not db["tables"].get("business_profile"):
        if st.button(t("Create the dashboard tables"), icon=":material/table_chart:",
                     help=t("Runs database/dashboard/001_role5_tables.sql (safe: creates only what is missing).")):
            done, msg = agents_bridge.team_db.create_role5_tables()
            state.flash(t("Dashboard tables created") if done else f"{t('Could not create the tables')}: {msg}",
                        ":material/table_chart:" if done else ":material/error:")
            st.rerun()

    st.caption(t("Link the project with its company_id to use the team's data and agents."))
    companies = agents_bridge.list_companies()
    names = {c["company_id"]: agents_bridge.project_from_company(c)["name"] for c in companies}
    with st.form("link_company", border=False):
        cur = cid or ""
        if companies:
            ids = [""] + list(names) + ([cur] if cur and cur not in names else [])
            cid_in = st.selectbox(t("Linked company (company_id)"), ids, index=ids.index(cur) if cur in ids else 0,
                                  format_func=lambda c: f"{names.get(c, t('Not in the database yet'))} · {c[:8]}…" if c else t("Not linked"))
        else:
            cid_in = st.text_input(t("Linked company (company_id)"), value=cur, placeholder="uuid",
                                   help=t("The company_id from the database. Leave empty for a local project."))
        if st.form_submit_button(t("Link & refresh"), icon=":material/sync:"):
            profile["company_id"] = cid_in.strip() or None
            project["meta"].pop("db_seen", None)  # read everything again
            project["meta"].pop("profile_pushed", None)
            changes = agents_bridge.sync_project(project)
            state.save(t("Updated: {changes}", changes=", ".join(t(c) for c in changes) or "—"), ":material/sync:")
            st.rerun()
    if db["ok"] and (not cid or cid not in names):
        if st.button(t("Register this project in the database"), icon=":material/add_business:",
                     help=t("Adds it to mp.companies (+ business_profile) so the Main Agent can work for it.")):
            new_cid = agents_bridge.register_project(project)
            if new_cid:
                state.save(t("Registered · company_id {cid}", cid=new_cid[:8] + "…"), ":material/add_business:")
            else:
                state.flash(t("Could not register the project."), ":material/error:")
            st.rerun()

# ====================================================== advanced (folded away)
with st.expander(t("Channel accounts (optional)"), icon=":material/share:"):
    st.caption(t("Add the account, link or number for each channel. Tick “Main” for the most important one."))
    edited = st.data_editor(
        pd.DataFrame(profile["channels"], columns=["channel", "handle", "primary"]),
        hide_index=True, width="stretch", key="editor_channels", disabled=["channel"],
        column_config={
            "channel": st.column_config.TextColumn(t("Channel"), width="medium"),
            "handle": st.column_config.TextColumn(t("Account / link / number"), width="large",
                                                  help=t("e.g. @mystore, a page link, or a WhatsApp number")),
            "primary": st.column_config.CheckboxColumn(t("Main"), width="small"),
        },
    )
    ui.unsaved_note("editor_channels")
    if st.button(t("Save"), type="primary", icon=":material/save:", key="save_channels",
                 disabled=not ui.has_unsaved("editor_channels")):
        rows = edited.fillna({"handle": "", "primary": False}).to_dict("records")
        main = next((i for i, r in enumerate(rows) if r["primary"]), 0)
        for i, r in enumerate(rows):
            r["primary"] = i == main
            r["handle"] = str(r["handle"]).strip()
        profile["channels"] = rows
        st.session_state.pop("editor_channels", None)
        state.save(t("Channels saved"))
        st.rerun()

with st.expander(t("Catalog words & categories"), icon=":material/category:"):
    with st.form("catalog_form", border=False):
        c1, c2, c3 = st.columns(3)
        singular = c1.text_input(t("One item is called"), value=profile["item_singular"], help=t("e.g. Product, Dish, Service"))
        plural = c2.text_input(t("Many items are called"), value=profile["item_plural"], help=t("e.g. Products, Menu items"))
        attr = c3.text_input(t("Extra detail column"), value=profile["attribute_label"], help=t("e.g. Material, Size, Duration"))
        c4, c5 = st.columns(2)
        cats = c4.text_area(t("Categories (one per line)"), value="\n".join(profile["categories"]), height=160)
        opts = c5.text_area(t("Suggested values for “{attr}” (one per line, optional)", attr=t(profile["attribute_label"])),
                            value="\n".join(profile["attribute_options"]), height=160)
        if st.form_submit_button(t("Save"), type="primary", icon=":material/save:"):
            categories = [c.strip() for c in cats.splitlines() if c.strip()]
            if not (singular.strip() and plural.strip() and categories):
                st.error(t("Item names and at least one category are required."))
            else:
                profile.update({"item_singular": singular.strip(), "item_plural": plural.strip(),
                                "attribute_label": attr.strip() or "Details", "categories": categories,
                                "attribute_options": [o.strip() for o in opts.splitlines() if o.strip()]})
                state.save(t("Catalog settings saved"))
                st.rerun()

with st.expander(t("More project tools"), icon=":material/build:"):
    c1, c2, c3 = st.columns(3)
    c1.download_button(t("Export this project (JSON)"), data_loader.export_project(project),
                       file_name=f"{project['id']}.json", mime="application/json", icon=":material/download:", width="stretch")
    if c2.button(t("Sync team files"), icon=":material/sync:", width="stretch",
                 help=t("Reads new files from data/team/{pid}/", pid=project["id"])):
        changes = data_loader.sync_team_files(project, force=True)
        if changes:
            state.save(t("Updated from team files: {changes}", changes=", ".join(changes)))
            st.rerun()
        else:
            st.toast(t("No team files found in data/team/{pid}/", pid=project["id"]), icon=":material/folder_off:")
    if c3.button(t("Open the LeMoN pilot project"), icon=":material/storefront:", width="stretch",
                 help=t("The pilot store with the team's real data (posts file + database).")):
        state.switch_project(data_loader.seed_pilot_project())
        st.rerun()

    uploaded = st.file_uploader(t("Import a project JSON file"), type=["json"])
    if uploaded and st.button(t("Import"), icon=":material/upload:"):
        try:
            pid = data_loader.import_project(uploaded.getvalue())
            state.switch_project(pid)
            state.flash(t("Project imported"))
            st.rerun()
        except (ValueError, UnicodeDecodeError) as err:
            st.error(t("Could not import: {err}", err=err))
