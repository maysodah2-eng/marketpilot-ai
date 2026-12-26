"""Section 4: Content approval (موافقة المحتوى) — approve, edit or reject agent suggestions.
Every decision is saved to the project's JSON file immediately and shows a short confirmation.
Search, filters, the table view and manual add are inside expanders."""

import pandas as pd
import streamlit as st

import agents_bridge
import instagram
import settings
import instagram_publish
import team_db
from data import data_loader
from data.mock_data import CONTENT_STATUSES, CONTENT_TYPES, DEFAULT_AGENTS, now_iso
from utils import project_dialogs, results, state, ui
from utils.i18n import t

project = state.project()
items = project["content"]

ui.page_header(t("Content approval"), t("Review what the agents suggest before anything is published or sent."))
ask_top = st.container()  # "Ask an agent" moves here when opened from the Dashboard steps


def tell_main_agent(item: dict) -> None:
    """The owner's decision. Contract v1.2 has no endpoint for it yet, so it stays saved in the project (see bridge)."""
    if cid := project["profile"].get("company_id"):
        agents_bridge.send_owner_decision(cid, item)


def decide(item: dict, status: str, text: str | None = None) -> None:
    item["status"] = status
    item["reviewed_at"] = now_iso()
    if text is not None:
        item["text"] = text
    tell_main_agent(item)
    state.save(t({"Approved": "Approved ✓", "Edited": "Edited & approved ✓", "Rejected": "Rejected",
                  "Pending": "Moved back to pending"}[status]),
               ":material/check_circle:" if status in ("Approved", "Edited") else ":material/info:")


def publish_box(item: dict) -> None:
    """After the owner approves an Instagram post: add a picture, the system improves it and writes a caption,
    the owner checks (and can edit) both, confirms, and the system publishes."""
    if settings.test_mode():  # usability test (port 8503): no publishing section at all
        return
    iid = item["id"]
    if item.get("ig_media_id"):
        link = item.get("ig_permalink")
        st.success(t("Published on Instagram") + (f" · [{t('Open the post')}]({link})" if link else ""),
                   icon=":material/check_circle:")
        return
    if item.get("type") != "Post":
        st.caption(f":material/info: {t('Automatic publishing is for picture posts only. Publish this one from the Instagram app.')}")
        if st.button(t("Publish it as a picture post instead"), key=f"topost_{iid}", icon=":material/image:", type="tertiary"):
            item.update(type="Post", type_before=item.get("type"))
            state.save()
            st.rerun()
        return
    profile = project["profile"]
    reason = instagram_publish.ready(profile.get("company_id"))
    if reason:
        st.caption(f":material/info: {t(reason)}")
        return
    with st.expander(t("Publish on Instagram"), icon=":material/send:"):
        if item.get("publish_error"):
            st.error(t("Last try did not work: {e}", e=t(item["publish_error"])), icon=":material/error:")
        picture = st.file_uploader(t("Post picture (JPEG or PNG)"), type=["jpg", "jpeg", "png"], key=f"img_{iid}")
        if not picture:
            st.caption(t("Add a real photo of the product. The system improves it and writes a caption that fits it."))
            return
        improve = st.toggle(t("Improve the picture automatically (light, contrast, sharpness)"), value=True, key=f"improve_{iid}")
        try:
            ready_jpeg = instagram_publish.prepare(picture.getvalue(), improve)
        except instagram_publish.PublishError as err:
            st.error(t(str(err)), icon=":material/error:")
            return
        c1, c2, _ = st.columns([1, 1, 1])
        c1.image(picture, caption=t("Original"), width="stretch")
        c2.image(ready_jpeg, caption=t("What will be published"), width="stretch")

        cap_key = f"caption_{iid}"
        if cap_key not in st.session_state:
            st.session_state[cap_key] = item.get("caption") or item["text"]
        if st.button(t("Write a caption that fits the picture"), key=f"write_{iid}", icon=":material/auto_awesome:"):
            with st.spinner(t("Writing the caption…")):
                try:
                    st.session_state[cap_key] = instagram_publish.write_caption(ready_jpeg, item["text"], profile)
                except instagram_publish.PublishError as err:
                    st.error(t(str(err)), icon=":material/error:")
        caption = st.text_area(t("Caption (you can edit it)"), key=cap_key, height=170)
        if problem := instagram_publish.check_caption(caption):
            st.warning(t(problem), icon=":material/warning:")
        for word in instagram_publish.caption_warnings(caption, item["text"]):
            st.warning(t("Check this: \"{w}\" was not in the approved suggestion.", w=word), icon=":material/priority_high:")
        sure = st.checkbox(t("I checked the text and the picture. Publish it on the store's Instagram now."),
                           key=f"sure_{iid}")
        if st.button(t("Publish now"), key=f"publish_{iid}", type="primary", icon=":material/send:",
                     disabled=not sure or bool(problem)):
            cid_ = profile.get("company_id")
            with st.spinner(t("Publishing on Instagram… (up to a minute)")):
                try:
                    url = instagram_publish.upload_image(ready_jpeg, cid_)
                    item.update(image_url=url, caption=caption)
                    done = instagram_publish.publish(cid_, url, caption)
                except (instagram_publish.PublishError, instagram.InstagramError) as err:
                    item["publish_error"] = str(err)
                    state.save()
                else:
                    item.update(ig_media_id=done["media_id"], ig_permalink=done["permalink"],
                                published_at=now_iso(), publish_error="")
                    state.save(t("Published on Instagram ✓"))
            st.rerun()


# ---------------- Owner inbox: customer cases the Main Agent handed to you (mp.escalations) ----------------
cid = project["profile"].get("company_id")
cases = team_db.escalations(cid) if cid else None
TRIGGERS = {"discount_request": "Asked for a discount", "order_confirmation": "Wants to order", "complaint": "Complaint",
            "custom_size": "Custom size", "low_confidence": "The agent was not sure", "router_escalate": "Needs the owner",
            "agent_error": "Agent error", "source_not_owner": "Marketing request from a customer", "agent_escalated": "Agent asked for you"}
if cases:
    with st.container(key="card_inbox"):
        ui.section(t("Waiting for you · {n}", n=len(cases)), t("Customer messages the Main Agent handed to you"),
                   icon_name="support_agent", tone="rose")
        for case in cases:
            eid = case["escalation_id"]
            with st.container(key=f"case_{eid}", border=True):
                c1, c2 = st.columns([4, 1.3], vertical_alignment="center")
                c1.markdown(f"{ui.chips([TRIGGERS.get(case['trigger'], case['trigger'])])}"
                            f"{ui.chips([agents_bridge.CHANNEL_LABELS.get(case['channel'], case['channel'])], gray=True)}"
                            f"<span class='mp-meta'>{ui.fmt_ago(case['created_at'])}</span>", unsafe_allow_html=True)
                c2.markdown(ui.badge({"open": "Pending", "in_progress": "Running"}.get(case["status"], "Pending")))
                st.markdown(f"<div class='mp-text' dir='auto'>{ui.esc(case['message_text'])}</div>", unsafe_allow_html=True)
                st.caption(f"{t('Why')}: {case['escalation_reason']}")
                note = st.text_input(t("Your note (optional)"), value=case.get("owner_note") or "", key=f"note_{eid}",
                                     placeholder=t("e.g. Called the customer, offered 5%"))
                row = st.container(horizontal=True, gap="small")
                if row.button(t("Mark as solved"), key=f"solve_{eid}", type="primary", icon=":material/task_alt:"):
                    ok = team_db.update_escalation(cid, eid, "resolved", note)
                    state.flash(t("Case solved ✓") if ok else t("Could not save to the database."),
                                ":material/task_alt:" if ok else ":material/error:")
                    st.rerun()
                if case["status"] == "open" and row.button(t("I'm on it"), key=f"progress_{eid}", icon=":material/schedule:"):
                    ok = team_db.update_escalation(cid, eid, "in_progress", note)
                    state.flash(t("Marked as in progress") if ok else t("Could not save to the database."))
                    st.rerun()

st.markdown(f"<div class='mp-section' style='margin-top:.4rem'>{ui.icon('edit_note', 22)} {ui.esc(t('Content to approve'))}</div>",
            unsafe_allow_html=True)

# ---------------- Status tabs with counts ----------------
counts = {s: sum(i["status"] == s for i in items) for s in CONTENT_STATUSES}
f_status = st.segmented_control(
    t("Status"), CONTENT_STATUSES + ["All"], default="Pending", required=True, label_visibility="collapsed",
    format_func=lambda s: f"{t(s)} · {counts[s] if s != 'All' else len(items)}",
)

# ---------------- Search & filters (folded away) ----------------
with st.expander(t("Search & filters"), icon=":material/filter_list:"):
    c1, c2, c3 = st.columns([2, 1.3, 1.3])
    query = c1.text_input(t("Search"), placeholder=t("Search text…"))
    f_type = c2.multiselect(t("Type"), sorted({i["type"] for i in items}), format_func=t, placeholder=t("Any type"))
    f_agent = c3.multiselect(t("Agent"), sorted({i["agent"] for i in items}), format_func=t, placeholder=t("Any agent"))

shown = [i for i in items
         if (f_status == "All" or i["status"] == f_status)
         and (not f_type or i["type"] in f_type)
         and (not f_agent or i["agent"] in f_agent)
         and (not query or query.lower() in i["text"].lower())]
shown.sort(key=lambda i: str(i.get("created_at", "")), reverse=True)

pending_shown = [i for i in shown if i["status"] == "Pending"]
if len(pending_shown) > 1:
    if st.button(t("Approve all {n} shown", n=len(pending_shown)), icon=":material/done_all:"):
        for i in pending_shown:
            i["status"], i["reviewed_at"] = "Approved", now_iso()
            tell_main_agent(i)
        state.save(t("{n} items approved", n=len(pending_shown)))
        st.rerun()

if not shown:
    if f_status == "Pending" and not query and not f_type and not f_agent:
        ui.empty_state(t("All caught up — nothing waiting for approval."),
                       page="app_pages/dashboard.py", action=t("See the dashboard"))
    else:
        ui.empty_state(t("Nothing matches these filters."))

# ---------------- One clear card per suggestion ----------------
for item in shown:
    iid = item["id"]
    with st.container(key=f"card_content_{str(item['status']).lower()}_{iid}"):  # status -> colored stripe (ui.py)
        h1, h2 = st.columns([4, 1.3], vertical_alignment="center")
        h1.markdown(f"{ui.chips([item['type']])}{ui.chips([item['channel']], gray=True)}"
                    f"<span class='mp-meta'>{ui.esc(t(item['agent']))} · {ui.fmt_ago(item.get('created_at'))}</span>",
                    unsafe_allow_html=True)
        h2.markdown(ui.badge(item["status"]))
        if item.get("escalation_reason"):
            st.warning(t("Needs your decision: {reason}", reason=t(item["escalation_reason"])), icon=":material/priority_high:")
        meta_bits = ([t("Confidence {c:.0%}", c=float(item["confidence"]))] if item.get("confidence") is not None else []) +                     ([f"{t('Sources')}: {', '.join(item['sources'])}"] if item.get("sources") else [])
        if meta_bits:
            st.caption(" · ".join(meta_bits))

        if st.session_state.get(f"edit_{iid}"):
            new_text = st.text_area(t("Edit the text"), value=item["text"], key=f"text_{iid}", height=130)
            row = st.container(horizontal=True, gap="small")
            if row.button(t("Save & approve"), key=f"save_{iid}", type="primary", icon=":material/check:"):
                st.session_state[f"edit_{iid}"] = False
                decide(item, "Edited", new_text.strip())
                st.rerun()
            if row.button(t("Cancel"), key=f"cancel_{iid}"):
                st.session_state[f"edit_{iid}"] = False
                st.rerun()
        else:
            st.markdown(f"<div class='mp-text' dir='auto'>{ui.esc(item['text'])}</div>", unsafe_allow_html=True)
            row = st.container(horizontal=True, gap="small")
            if row.button(t("Approve"), key=f"approve_{iid}", type="primary", icon=":material/check:",
                          disabled=item["status"] in ("Approved", "Edited")):
                decide(item, "Approved")
                st.rerun()
            if row.button(t("Edit"), key=f"editbtn_{iid}", icon=":material/edit:"):
                st.session_state[f"edit_{iid}"] = True
                st.rerun()
            published = bool(item.get("ig_media_id"))
            if row.button(t("Reject"), key=f"reject_{iid}", icon=":material/close:",
                          disabled=item["status"] == "Rejected" or published):
                decide(item, "Rejected")
                st.rerun()
            if item["status"] != "Pending" and not published and row.button(t("Undo"), key=f"undo_{iid}",
                                                                          icon=":material/undo:", type="tertiary"):
                decide(item, "Pending")
                st.rerun()
            if item.get("channel") == "Instagram" and item["status"] in ("Approved", "Edited"):
                publish_box(item)

# ---------------- Advanced: table view + manual add (folded away) ----------------
st.write("")
if shown:
    with st.expander(t("Edit in a table"), icon=":material/table_rows:"):
        st.caption(t("Change the Status or Text directly in the table, then press Apply changes."))
        table_key = f"editor_content_{query}_{f_status}_{f_type}_{f_agent}"
        df = pd.DataFrame(shown)[["id", "status", "type", "channel", "agent", "text"]]
        edited = st.data_editor(
            df, hide_index=True, width="stretch", key=table_key, disabled=["id", "type", "channel", "agent"],
            column_config={
                "id": st.column_config.NumberColumn("#", width="small"),
                "status": st.column_config.SelectboxColumn(t("Status"), options=CONTENT_STATUSES, required=True, width="small"),
                "type": st.column_config.TextColumn(t("Type")),
                "channel": st.column_config.TextColumn(t("Channel")),
                "agent": st.column_config.TextColumn(t("Agent")),
                "text": st.column_config.TextColumn(t("Text"), width="large"),
            },
        )
        ui.unsaved_note(table_key)
        if st.button(t("Apply changes"), type="primary", icon=":material/save:", key="apply_table",
                     disabled=not ui.has_unsaved(table_key)):
            by_id = {i["id"]: i for i in items}
            changed = 0
            for row in edited.to_dict("records"):
                item = by_id[row["id"]]
                if row["text"] != item["text"] and row["status"] == "Approved":
                    row["status"] = "Edited"
                if row["status"] != item["status"] or row["text"] != item["text"]:
                    item.update(status=row["status"], text=row["text"], reviewed_at=now_iso())
                    tell_main_agent(item)
                    changed += 1
            st.session_state.pop(table_key, None)
            state.save(t("{n} item(s) updated", n=changed))
            st.rerun()

with st.expander(t("Add a suggestion manually"), icon=":material/add_comment:"):
    with st.form("add_content", clear_on_submit=True, border=False):
        c1, c2, c3 = st.columns(3)
        ctype = c1.selectbox(t("Type"), CONTENT_TYPES, format_func=t)
        channel = c2.selectbox(t("Channel"), state.channel_names(), format_func=t)
        agent = c3.selectbox(t("Agent"), [a["agent"] for a in project["agents"]] or [a["agent"] for a in DEFAULT_AGENTS], format_func=t)
        text = st.text_area(t("Text"), height=100)
        if st.form_submit_button(t("Add suggestion"), icon=":material/add:"):
            if text.strip():
                items.append({"id": data_loader.next_id(items), "type": ctype, "agent": agent, "channel": channel,
                              "text": text.strip(), "status": "Pending", "created_at": now_iso()})
                state.save(t("Suggestion added"))
                st.rerun()
            else:
                st.error(t("Please write the text."))

# ---------------- Ask an agent (agents_bridge.py, contract format) ----------------
CHOICES = list(agents_bridge.TEAM_TASKS)


def choice_label(c: str) -> str:
    if c in agents_bridge.TEAM_TASKS:
        agent, label = agents_bridge.TEAM_TASKS[c]
        return f"{t(agents_bridge.AGENT_LABELS[agent])} · {t(label)}"
    return t(agents_bridge.AGENT_LABELS[c])


# "Where do I start?" on the Dashboard opens it with the task already chosen (utils/start_guide.py)
ask_open = st.session_state.get("ask_open", False)
with (ask_top if ask_open else st.container()).expander(t("Ask an agent"), icon=":material/smart_toy:", expanded=ask_open):
    if not cid:
        st.info(t("Link this project to a company in Project setup → Team connections first."), icon=":material/link_off:")
    else:
        st.markdown(f"<div class='mp-meta'>{ui.esc(t('Plans and captions follow this strategy:'))}</div>"
                    f"{project_dialogs.strategy_chips(project['profile'])}", unsafe_allow_html=True)
        with st.form("ask_agent", border=False):
            choice = st.selectbox(t("What do you need?"), CHOICES, key="ask_agent_key", format_func=choice_label)
            per_week = st.number_input(t("Posts per week"), 1, 14, 5, help=t("For the weekly content plan."))
            # "Analyze my posts" on the Dashboard asks for the analysis at once, without pressing Send
            run_now = st.session_state.pop("ask_run", False)
            if st.form_submit_button(t("Send"), icon=":material/send:") or run_now:
                params = {"posts_per_week": int(per_week)} if choice in ("plan_content", "write_captions") else {}
                # the project's marketing goal + paid ads / organic go to the agents as context
                resp = agents_bridge.call_team_task(cid, choice, params, agents_bridge.strategy_context(project["profile"]))
                if resp is not None:
                    added = agents_bridge.add_response_to_project(project, resp) if resp["status"] != "error" else 0
                    st.session_state["agent_result"] = resp
                    if added:
                        state.save(t("{n} new suggestion(s) to review", n=added))
                        st.rerun()

        resp = st.session_state.get("agent_result")
        if resp:
            if resp["status"] == "error":
                st.warning(t(resp.get("escalation_reason") or "Error"), icon=":material/hourglass_empty:")
            else:
                st.success(f"{t(agents_bridge.AGENT_LABELS.get(resp['agent'], resp['agent']))}: {t(resp.get('reply', ''))}",
                           icon=":material/task_alt:")
                if resp.get("escalate"):  # the agent itself says its result needs the owner's check
                    st.warning(t("Needs your decision: {reason}", reason=resp["escalation_reason"]), icon=":material/priority_high:")
                results.render(resp, cid)


# ---------------- Chat with the Main Agent (n8n webhook, contract §9; history kept in mp.messages) ----------------
MODES = {"owner": "Ask as the owner", "customer": "Try it as a customer (test)", "cs": "Customer service only (test)"}
with st.expander(t("Chat with the Main Agent"), icon=":material/forum:"):
    if not cid:
        st.info(t("Link this project to a company in Project setup → Team connections first."), icon=":material/link_off:")
    elif not agents_bridge.main_agent_reachable():
        st.info(t("The Main Agent is not running at {url}. Start it with docker compose (docs/HANDOFF_ROLE5.md).",
                  url=agents_bridge.main_agent_url()), icon=":material/power_off:")
    else:
        mode = st.segmented_control(t("Mode"), list(MODES), format_func=lambda m: t(MODES[m]), default="owner",
                                    required=True, key="chat_mode")
        st.caption(t("Owner: marketing / SEO requests (channel dashboard). Customer test: questions as a customer would ask "
                     "(channel test: not counted on the dashboard).") )
        chat_key = f"chat_{project['id']}_{mode}"
        chat = st.session_state.setdefault(chat_key, {"conversation_id": None, "messages": []})
        if st.button(t("New conversation"), icon=":material/add_comment:", type="tertiary", key=f"newchat_{mode}"):
            st.session_state[chat_key] = {"conversation_id": None, "messages": []}
            st.rerun()
        for n, m in enumerate(chat["messages"]):
            with st.chat_message("user" if m["role"] in ("owner", "customer") else "assistant"):
                st.markdown(m["text"])
                if m.get("meta"):
                    st.caption(m["meta"])
                if m.get("result"):  # what the agent found (contract v1.3 `data`): captions or keywords
                    results.render(m["result"], cid, key=f"{mode}_{n}")
        prompt = st.chat_input(t("Write a message…"), key=f"chatin_{mode}")
        if prompt:
            channel, source = ("dashboard", "owner") if mode == "owner" else ("test", "customer")
            if not chat["conversation_id"]:
                chat["conversation_id"] = team_db.start_conversation(cid, channel, source)  # None while the tables are missing
            history = [{"role": "agent" if m["role"] == "agent" else m["role"], "text": m["text"]} for m in chat["messages"][-10:]]
            role = "owner" if mode == "owner" else "customer"
            chat["messages"].append({"role": role, "text": prompt})
            with st.spinner(t("The Main Agent is thinking…")):
                if mode == "cs":
                    reply = agents_bridge.ask_cs_agent(cid, prompt, chat["conversation_id"], history)
                else:
                    reply = agents_bridge.send_to_main_agent(cid, prompt, channel, source, chat["conversation_id"], history)
            if not reply["ok"]:
                chat["messages"].append({"role": "agent", "text": "⚠️ " + t(reply["error"])})
            else:
                bits = [t(agents_bridge.AGENT_LABELS.get(reply["agent"], "Main Agent")), reply.get("sub_intent") or ""]
                if reply["escalated"]:
                    bits.append(t("sent to the owner: {why}", why=reply.get("escalation_reason") or ""))
                if mode == "owner" and reply["agent"] == "marketing" and reply["escalated"] and not reply.get("data"):
                    bits.append(t("Writing a week of posts often takes longer than the 30 seconds allowed in the chat. Use Ask an agent → Marketing Agent instead."))
                if reply.get("confidence") is not None:
                    bits.append(t("Confidence {c:.0%}", c=float(reply["confidence"])))
                if price := agents_bridge.price_text(reply.get("data")):
                    bits.append(t("Price: {p}", p=price))
                if reply.get("sources"):
                    bits.append(f"{t('Sources')}: {', '.join(reply['sources'])}")
                if reply.get("stub"):
                    bits.append(t("this agent is still a test version (stub)"))
                result = agents_bridge.reply_result({}, reply)
                chat["messages"].append({"role": "agent", "text": agents_bridge.short_reply(reply),
                                         "meta": " · ".join(b for b in bits if b), "result": result})
                if chat["conversation_id"]:
                    team_db.add_message(cid, chat["conversation_id"], role, prompt)
                    team_db.add_message(cid, chat["conversation_id"], "agent", reply["reply"], reply)
                # a real (non-stub) marketing answer for the owner becomes cards to approve: one per post
                if mode == "owner" and reply["agent"] == "marketing" and result and not reply.get("stub"):
                    if added := agents_bridge.add_response_to_project(project, result):
                        state.save(t("{n} new suggestion(s) to review", n=added))
                elif mode == "owner" and reply["agent"] == "marketing" and not reply["escalated"] and not reply.get("stub"):
                    project["content"].append({"id": data_loader.next_id(project["content"]), "type": "Post",
                                               "agent": "Marketing Agent", "channel": "Instagram", "text": reply["reply"],
                                               "status": "Pending", "created_at": now_iso(), "source_ref": reply["request_id"]})
                    state.save(t("{n} new suggestion(s) to review", n=1))
            st.rerun()

