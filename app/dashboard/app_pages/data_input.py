"""Section 2: Data input (إدخال البيانات) — items, daily numbers, notes.
Every save is written to the project's JSON file (data/projects/<id>.json).
Import / export lives in an expander at the bottom."""

from datetime import date

import pandas as pd
import streamlit as st

import agents_bridge
import cs_data
from data import data_loader
from data.mock_data import AVAILABILITY_OPTIONS, NOTE_TAGS
from utils import state, ui
from utils.i18n import t

project = state.project()
profile = project["profile"]
lbl = state.labels()

ui.page_header(t("Data input"), t("Add your {items}, daily numbers and notes. Everything is saved automatically.",
                                  items=lbl["items"].lower()))

# Linked to a company? Say where the data comes from (no invented numbers).
if profile.get("company_id"):
    missing = project["meta"].get("missing", [])
    if project["meta"].get("catalog_empty"):
        st.caption(":material/database: " + t("The team database is connected, but its product list is still empty. You can add products here."))
    elif "items" in missing:
        st.info(f"{lbl['items']}: {t(agents_bridge.WAITING_DB)}", icon=":material/hourglass_empty:")
    else:
        st.caption(":material/database: " + t("Products are read from the database. A database change replaces edits made here."))
    if project["meta"].get("performance_source") == "posts_csv":
        st.caption(":material/insights: " + t("Daily numbers come from the team's Instagram posts file (05_Marketing)."))
    elif "performance" in missing:
        st.caption(f"{t('Daily numbers')}: {t(agents_bridge.NOT_AVAILABLE)}")

tab_items, tab_perf, tab_notes, tab_cs = st.tabs([
    f":material/inventory_2: {lbl['items']}", f":material/insights: {t('Daily numbers')}", f":material/sticky_note_2: {t('Notes')}",
    f":material/support_agent: {t('Prices & policies')}",
])

# =================================================================== ITEMS
with tab_items:
    items = project["items"]
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    search = c1.text_input(t("Search"), placeholder=t("Search by name…"), label_visibility="collapsed")
    with c2.popover(t("Add {item}", item=lbl["item"].lower()), icon=":material/add:", type="primary", width="stretch"):
        with st.form("add_item", clear_on_submit=True, border=False):
            name = st.text_input(t("{item} name *", item=lbl["item"]))
            category = st.selectbox(t("Category"), profile["categories"], format_func=t)
            price = st.number_input(t("Price ({currency})", currency=lbl["currency"]), min_value=0.0, step=1.0)
            if profile["attribute_options"]:
                attribute = st.selectbox(lbl["attribute"], profile["attribute_options"])
            else:
                attribute = st.text_input(lbl["attribute"])
            availability = st.selectbox(t("Availability"), AVAILABILITY_OPTIONS, format_func=t)
            if st.form_submit_button(t("Add"), type="primary", icon=":material/add:", width="stretch"):
                if not name.strip():
                    st.error(t("Name is required."))
                else:
                    items.append({"id": data_loader.next_id(items), "name": name.strip(), "category": category,
                                  "price": price, "attribute": attribute, "availability": availability})
                    state.save(t("{item} “{name}” added", item=lbl["item"], name=name.strip()))
                    st.rerun()

    view = [i for i in items if not search or search.lower() in str(i["name"]).lower()]
    categories = sorted(set(profile["categories"]) | {i["category"] for i in items if i.get("category")})
    items_key = f"editor_items_{search}"
    if not items:
        ui.empty_state(t("No {items} yet. Press “Add” to create the first one.", items=lbl["items"].lower()))
    else:
        edited = st.data_editor(
            pd.DataFrame(view, columns=data_loader.ITEM_COLUMNS),
            num_rows="dynamic", hide_index=True, width="stretch", key=items_key,
            column_config={
                "id": None,  # hidden: the app manages ids
                "name": st.column_config.TextColumn(t("Name"), required=True, width="large"),
                "category": st.column_config.SelectboxColumn(t("Category"), options=categories, required=True),
                "price": st.column_config.NumberColumn(t("Price ({currency})", currency=lbl["currency"]), min_value=0, format="%.2f"),
                "attribute": (st.column_config.SelectboxColumn(lbl["attribute"], options=profile["attribute_options"])
                              if profile["attribute_options"] else st.column_config.TextColumn(lbl["attribute"])),
                "availability": st.column_config.SelectboxColumn(t("Availability"), options=AVAILABILITY_OPTIONS),
            },
        )
        dirty = ui.unsaved_note(items_key)
        if not dirty:
            st.caption(t("Tip: click any cell to change it, then press Save."))
        if st.button(t("Save"), type="primary", icon=":material/save:", key="save_items", disabled=not dirty):
            rows = edited.dropna(subset=["name"]).astype(object).where(edited.notna(), None).to_dict("records")
            shown_ids = {i["id"] for i in view}
            kept = [i for i in items if i["id"] not in shown_ids]  # rows hidden by the search stay untouched
            for r in rows:
                if not r.get("id"):
                    r["id"] = data_loader.next_id(kept + rows)
                r["id"] = int(r["id"])
                r["price"] = float(r.get("price") or 0)
            project["items"] = sorted(kept + rows, key=lambda r: r["id"])
            st.session_state.pop(items_key, None)  # reset the table to the saved data
            state.save(t("{items} saved", items=lbl["items"]))
            st.rerun()

# =================================================================== DAILY NUMBERS
with tab_perf:
    channels = state.channel_names()
    with st.container(key="card_perf_form"):
        with st.form("add_perf", clear_on_submit=True, border=False):
            c1, c2 = st.columns(2)
            day = c1.date_input(t("Date"), value=date.today(), max_value=date.today())
            channel = c2.selectbox(t("Channel"), channels, format_func=t)
            c3, c4, c5 = st.columns(3)
            reels = c3.number_input(t("Reels views"), min_value=0, step=50)
            posts = c4.number_input(t("Posts views"), min_value=0, step=50)
            stories = c5.number_input(t("Stories views"), min_value=0, step=50)
            c6, c7, c8 = st.columns(3)
            interactions = c6.number_input(t("Interactions"), min_value=0, step=10,
                                           help=t("Interactions (likes, comments, shares, saves)"))
            gained = c7.number_input(t("New followers"), min_value=0, step=1)
            lost = c8.number_input(t("Unfollows"), min_value=0, step=1)
            if st.form_submit_button(t("Save numbers"), type="primary", icon=":material/save:"):
                rows = [r for r in project["performance"] if not (r["date"] == day.isoformat() and r["channel"] == channel)]
                rows.append({"date": day.isoformat(), "channel": channel, "views": int(reels + posts + stories),
                             "interactions": int(interactions), "reels_views": int(reels), "posts_views": int(posts),
                             "stories_views": int(stories), "followers_gained": int(gained), "followers_lost": int(lost),
                             "total_followers": 0})
                data_loader.recompute_followers(rows)
                project["performance"] = rows
                state.save(t("Numbers for {day} · {channel} saved", day=day.isoformat(), channel=t(channel)))
                st.rerun()
        st.caption(t("If the date and channel already exist, they are replaced."))

    with st.expander(t("Saved numbers ({n} rows)", n=len(project["performance"])), icon=":material/table_chart:"):
        ch = st.selectbox(t("Channel"), ["All channels"] + channels, format_func=t, key="perf_channel")
        perf = pd.DataFrame(project["performance"], columns=data_loader.PERFORMANCE_COLUMNS)
        if ch != "All channels":
            perf = perf[perf["channel"] == ch]
        perf = perf.sort_values(["date", "channel"], ascending=[False, True]).reset_index(drop=True)
        edited_perf = st.data_editor(
            perf, hide_index=True, width="stretch", height=380, num_rows="dynamic", key=f"editor_perf_{ch}",
            disabled=["date", "channel", "views", "total_followers"],
            column_config={
                "date": st.column_config.TextColumn(t("Date")),
                "channel": st.column_config.TextColumn(t("Channel")),
                "views": st.column_config.NumberColumn(t("Views"), format="localized"),
                "interactions": st.column_config.NumberColumn(t("Interactions"), format="localized"),
                "reels_views": st.column_config.NumberColumn(t("Reels"), format="localized"),
                "posts_views": st.column_config.NumberColumn(t("Posts"), format="localized"),
                "stories_views": st.column_config.NumberColumn(t("Stories"), format="localized"),
                "followers_gained": st.column_config.NumberColumn(t("New")),
                "followers_lost": st.column_config.NumberColumn(t("Unfollows")),
                "total_followers": st.column_config.NumberColumn(t("Followers"), format="localized"),
            },
        )
        ui.unsaved_note(f"editor_perf_{ch}")
        if st.button(t("Save"), type="primary", icon=":material/save:", key="save_perf",
                     disabled=not ui.has_unsaved(f"editor_perf_{ch}")):
            shown = {(r["date"], r["channel"]) for r in perf.to_dict("records")}
            kept = [r for r in project["performance"] if (r["date"], r["channel"]) not in shown]
            rows = edited_perf.dropna(subset=["date", "channel"]).to_dict("records")
            for r in rows:
                for col in data_loader.PERFORMANCE_COLUMNS[2:]:
                    r[col] = int(r.get(col) or 0)
                r["views"] = r["reels_views"] + r["posts_views"] + r["stories_views"] or r["views"]
            rows = kept + rows
            data_loader.recompute_followers(rows)
            project["performance"] = rows
            st.session_state.pop(f"editor_perf_{ch}", None)
            state.save(t("Performance table saved"))
            st.rerun()

# =================================================================== NOTES
with tab_notes:
    with st.container(key="card_note_form"):
        with st.form("add_note", clear_on_submit=True, border=False):
            tag = st.pills(t("Type"), NOTE_TAGS, default=NOTE_TAGS[0], format_func=t)
            note = st.text_area(t("Note"), height=100, placeholder=t("e.g. Customers keep asking about delivery to Zarqa."))
            if st.form_submit_button(t("Save note"), type="primary", icon=":material/save:"):
                if not note.strip():
                    st.error(t("Please write something first."))
                else:
                    project["notes"].append({"id": data_loader.next_id(project["notes"]), "date": date.today().isoformat(),
                                             "tag": tag or "Other", "note": note.strip()})
                    state.save(t("Note saved"))
                    st.rerun()
    if not project["notes"]:
        ui.empty_state(t("No notes yet."))
    for n in sorted(project["notes"], key=lambda x: x["date"], reverse=True):
        c1, c2 = st.columns([12, 1], vertical_alignment="center")
        c1.markdown(f"{ui.chips([n.get('tag', 'Other')], gray=True)}<span class='mp-meta'>{n['date']}</span>"
                    f"<div dir='auto'>{ui.esc(n['note'])}</div>", unsafe_allow_html=True)
        if c2.button("", icon=":material/delete:", key=f"del_note_{n['id']}", help=t("Delete note"), type="tertiary"):
            project["notes"] = [x for x in project["notes"] if x["id"] != n["id"]]
            state.save(t("Note deleted"))
            st.rerun()

# =================================================================== PRICES & POLICIES (Customer Service agent, read only)
with tab_cs:
    cid = profile.get("company_id")
    rules, rule_texts = cs_data.price_rules(cid), cs_data.policies(cid)
    st.caption(t("What the Customer Service agent may tell customers. It only says what you confirmed; the rest it sends to you."))
    if not cid:
        st.info(t("Link this project to a company in Project setup → Team connections first."), icon=":material/link_off:")
    elif rules is None or rule_texts is None:
        st.info(t(cs_data.status(cid)["reason"]), icon=":material/hourglass_empty:")
    else:
        waiting = [r for r in rules + rule_texts if not r.get("owner_confirmed")]
        faqs = cs_data.faq_count(cid)
        st.markdown("<div class='mp-stats'>" + "".join(
            f"<div class='mp-stat'><div class='mp-stat-l'>{ui.esc(label)}</div><div class='mp-stat-v'><bdi>{ui.esc(v)}</bdi></div></div>"
            for label, v in [(t("Prices"), len(rules)), (t("Policies"), len(rule_texts)),
                             (t("Saved questions"), "—" if faqs is None else faqs), (t("Not confirmed yet"), len(waiting))])
            + "</div>", unsafe_allow_html=True)
        ui.section(t("Prices"), icon_name="sell", tone="amber")
        if rules:
            st.dataframe(pd.DataFrame(rules).reindex(columns=["category", "variant", "size_desc", "price_min_jod", "price_max_jod",
                                                              "notes_ar", "owner_confirmed"]),
                         hide_index=True, width="stretch",
                         column_config={"category": t("Category"), "variant": t("Variant"), "size_desc": t("Size"),
                                        "price_min_jod": st.column_config.NumberColumn(t("From (JOD)"), format="%.0f"),
                                        "price_max_jod": st.column_config.NumberColumn(t("To (JOD)"), format="%.0f"),
                                        "notes_ar": st.column_config.TextColumn(t("Note"), width="medium"),
                                        "owner_confirmed": st.column_config.CheckboxColumn(t("Confirmed"))})
        else:
            st.caption(t("Nothing here yet."))
        ui.section(t("Policies"), icon_name="gavel", tone="sky")
        if rule_texts:
            st.dataframe(pd.DataFrame(rule_texts).reindex(columns=["topic_ar", "answer_ar", "must_escalate", "owner_confirmed"]),
                         hide_index=True, width="stretch",
                         column_config={"topic_ar": t("Topic"), "answer_ar": st.column_config.TextColumn(t("Approved answer"), width="large"),
                                        "must_escalate": st.column_config.CheckboxColumn(t("Sent to you")),
                                        "owner_confirmed": st.column_config.CheckboxColumn(t("Confirmed"))})
        else:
            st.caption(t("Nothing here yet."))

# =================================================================== IMPORT / EXPORT (folded away)
st.write("")
with st.expander(t("Import / export files"), icon=":material/swap_vert:"):
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown(f"**{t('Import a CSV file')}**")
        kinds = {"items": lbl["items"], "performance": t("Daily numbers")}
        kind = st.segmented_control(t("What is in the file?"), list(kinds), format_func=kinds.get, default="items")
        file = st.file_uploader("CSV", type=["csv"], label_visibility="collapsed")
        if file is not None and kind:
            try:
                raw = pd.read_csv(file)
                rows = (data_loader.normalize_items(raw) if kind == "items"
                        else data_loader.normalize_performance(raw, state.channel_names()[0]))
                st.caption(t("Preview — {n} rows recognised", n=len(rows)))
                st.dataframe(pd.DataFrame(rows).head(5), hide_index=True, width="stretch")
                modes = {"add": t("Add to existing data"), "replace": t("Replace existing data")}
                mode = st.radio(t("How to import"), list(modes), format_func=modes.get, horizontal=True)
                if st.button(t("Import rows"), type="primary", icon=":material/upload:"):
                    if mode == "add":
                        if kind == "items":
                            start = data_loader.next_id(project["items"])
                            for n, r in enumerate(rows):
                                r["id"] = start + n
                        rows = project[kind] + rows
                    if kind == "performance":
                        data_loader.recompute_followers(rows)
                    project[kind] = rows
                    state.save(t("Imported {kind} from CSV", kind=kinds[kind].lower()))
                    st.rerun()
            except ValueError as err:
                st.error(t("Could not read this file: {err}", err=err))
    with right:
        st.markdown(f"**{t('Download')}**")
        st.download_button(t("Full project (JSON)"), data_loader.export_project(project), file_name=f"{project['id']}.json",
                           mime="application/json", icon=":material/data_object:", width="stretch")
        st.download_button(t("{items} (CSV)", items=lbl["items"]),
                           pd.DataFrame(project["items"], columns=data_loader.ITEM_COLUMNS).to_csv(index=False),
                           file_name=f"{project['id']}_items.csv", mime="text/csv", icon=":material/table:", width="stretch")
        st.download_button(t("Performance (CSV)"),
                           pd.DataFrame(project["performance"], columns=data_loader.PERFORMANCE_COLUMNS).to_csv(index=False),
                           file_name=f"{project['id']}_performance.csv", mime="text/csv", icon=":material/table:", width="stretch")
        st.caption(t("Saved at: {path}", path=f"data/projects/{project['id']}.json"))
