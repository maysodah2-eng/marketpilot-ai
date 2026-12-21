"""Usability test (SUS): only in test mode (MARKETPILOT_TEST=1). Start -> tasks (sidebar) -> 10 questions -> results."""

import pandas as pd
import streamlit as st

from utils import ui, usability as ut
from utils.i18n import t

ui.page_header(t("Usability test"), t("We are testing the website, not you. There are no wrong answers."))
test, saved = ut.current(), ut.load()

if st.session_state.pop("ut_thanks", False):
    st.success(t("Thank you! Your answers are saved."), icon=":material/favorite:")

# ---------------- 1. not started ----------------
if not test:
    with st.container(key="card_ut_start"):
        ui.section(t("How it works"), icon_name="science", tone="teal")
        st.markdown(t("1. You get 6 short tasks. Each one shows at the side of the screen.\n"
                      "2. Try it alone, and say what you are thinking out loud.\n"
                      "3. When you finish a task, press the button under it.\n"
                      "4. At the end you answer 10 quick questions. All of it takes about 15 minutes."))
        if saved["current"]:
            st.info(t("Tester {n} has not finished yet.", n=saved["current"]["tester"]), icon=":material/pause_circle:")
            row = st.container(horizontal=True, gap="small")
            if row.button(t("Continue this test"), type="primary", key="ut_resume"):
                ut.resume()
                st.rerun()
            if row.button(t("Cancel this test"), key="ut_cancel"):
                ut.cancel()
                st.rerun()
        else:
            tester = ut.next_tester()
            if st.button(t("Start · tester {n}", n=tester), type="primary", icon=":material/play_arrow:", key="ut_start"):
                ut.start(tester)
                st.switch_page("app_pages/dashboard.py")

# ---------------- 2. tasks are running ----------------
elif len(test["tasks"]) < len(ut.TASKS):
    n = len(test["tasks"])
    with st.container(key="card_ut_task"):
        ui.section(t("Task {n} of {total}", n=n + 1, total=len(ut.TASKS)), t(ut.TASKS[n]), icon_name="flag", tone="orange")
        st.caption(t("Use the menu to open the pages. The task stays at the side of the screen."))

# ---------------- 3. the 10 questions ----------------
else:
    with st.form("sus_form"):
        ui.section(t("10 quick questions"), t("1 = strongly disagree, 5 = strongly agree"), icon_name="rate_review", tone="indigo")
        answers = [st.radio(f"{n}. {t(q)}", [1, 2, 3, 4, 5], index=None, horizontal=True, key=f"sus_{n}")
                   for n, q in enumerate(ut.QUESTIONS, 1)]
        liked = st.text_area(t("What did you like most? (optional)"), height=80)
        hard = st.text_area(t("What was hard or confusing? (optional)"), height=80)
        if st.form_submit_button(t("Send my answers"), type="primary", icon=":material/send:"):
            missing = [str(n) for n, a in enumerate(answers, 1) if a is None]
            if missing:
                st.error(t("Please answer these questions too: {list}", list=", ".join(missing)))
            else:
                ut.submit(answers, liked, hard)
                st.rerun()

# ---------------- Results: folded, not shown to a tester during a test ----------------
results = saved["results"]
if not test and results:
    with st.expander(t("Results (for the team)") + f" · {len(results)}/{ut.TESTERS}", icon=":material/analytics:"):
        average = sum(r["score"] for r in results) / len(results)
        tasks = [x for r in results for x in r["tasks"]]
        alone = sum(x["result"] == "done" for x in tasks)
        cells = [(t("Average SUS score"), f"{average:.1f} / 100"), (t("Testers"), f"{len(results)} / {ut.TESTERS}"),
                 (t("Tasks done without help"), f"{alone} / {len(tasks)}")]
        st.markdown("<div class='mp-stats'>" + "".join(
            f"<div class='mp-stat'><div class='mp-stat-l'>{ui.esc(label)}</div><div class='mp-stat-v'><bdi>{ui.esc(v)}</bdi></div></div>"
            for label, v in cells) + "</div>", unsafe_allow_html=True)
        st.caption(t("The usual average is {n}. Above it is good.", n=ut.AVERAGE_SUS))

        RESULT = {"done": "Alone", "helped": "With help", "failed": "Could not"}
        st.markdown(f"**{t('Each task')}**")
        st.dataframe(pd.DataFrame([{
            t("Task"): f"{n + 1}. {t(task)}",
            **{t(label): sum(r["tasks"][n]["result"] == key for r in results) for key, label in RESULT.items()},
            t("Average time (sec)"): round(sum(r["tasks"][n]["seconds"] for r in results) / len(results)),
        } for n, task in enumerate(ut.TASKS)]), hide_index=True, width="stretch")

        st.markdown(f"**{t('Each tester')}**")
        table = pd.DataFrame([{
            t("Tester"): r["tester"], t("SUS score"): r["score"],
            **{f"Q{n}": a for n, a in enumerate(r["answers"], 1)},
            t("Liked"): r["liked"], t("Hard"): r["hard"],
        } for r in results])
        st.dataframe(table, hide_index=True, width="stretch")

        row = st.container(horizontal=True, gap="small")
        full = table.assign(**{f"T{n + 1}": [f"{r['tasks'][n]['result']} ({r['tasks'][n]['seconds']}s)" for r in results]
                               for n in range(len(ut.TASKS))})
        row.download_button(t("Download results (CSV)"), full.to_csv(index=False).encode("utf-8-sig"), file_name="sus_results.csv",
                            mime="text/csv", icon=":material/download:")
        with row.popover(t("Delete a result"), icon=":material/delete:"):
            who = st.selectbox(t("Tester"), [r["tester"] for r in results])
            if st.button(t("Yes, delete"), key="ut_delete"):
                ut.delete_result(who)
                st.rerun()
