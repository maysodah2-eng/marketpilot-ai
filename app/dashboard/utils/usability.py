"""
Usability test (SUS) with 5 people: the tasks, the timer, the saved answers and the score.

It is switched on only by MARKETPILOT_TEST=1 (see README, "Usability test"). In that mode the app works on a COPY of
the pilot project (data/test_projects/), never writes to the team's database, and starts fresh for every tester.
Answers are saved in data/usability_results.json (in .gitignore; testers are numbers, no names).
"""

from __future__ import annotations

import json
import os
import shutil
import time
from datetime import datetime

import streamlit as st

import settings
from data import data_loader
from utils import ui
from utils.i18n import lang, t

RESULTS_FILE = data_loader.DATA_DIR / "usability_results.json"
TESTERS = 5
AVERAGE_SUS = 68  # the usual average SUS score in published studies

TASKS = [
    "Look at the Dashboard and find the number of views in the last 7 days. Say it out loud.",
    "Find out which reels worked best for this store, and why.",
    "Ask the agent to write this week's posts.",
    "Approve one post you like. Then change a word in another post and approve it.",
    "Create a new project for a shop of your own. Choose its name, city and goal.",
    "Add one product with its price to your new project.",
]

# System Usability Scale (John Brooke, 1996). Odd questions are positive, even questions are negative: keep the order.
QUESTIONS = [
    "I think that I would like to use this website often.",
    "I found the website more complicated than it needs to be.",
    "I thought the website was easy to use.",
    "I think I would need help from a technical person to use this website.",
    "I found that the parts of this website work well together.",
    "I thought there was too much inconsistency in this website.",
    "I think most people would learn to use this website very quickly.",
    "I found the website very awkward to use.",
    "I felt confident using the website.",
    "I needed to learn a lot of things before I could start using this website.",
]


# ---------------------------------------------------------------------------
# Score
# ---------------------------------------------------------------------------
def sus_score(answers: list[int]) -> float:
    """10 answers from 1 to 5 -> 0..100. Odd questions: answer - 1. Even questions: 5 - answer. Sum x 2.5."""
    if len(answers) != 10 or any(a not in (1, 2, 3, 4, 5) for a in answers):
        raise ValueError("SUS needs 10 answers from 1 to 5")
    return sum((a - 1) if n % 2 == 0 else (5 - a) for n, a in enumerate(answers)) * 2.5


# ---------------------------------------------------------------------------
# Saved answers
# ---------------------------------------------------------------------------
def load() -> dict:
    """{"current": the test that is running or None, "results": [one per tester]}"""
    try:
        saved = json.loads(RESULTS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return {"current": saved.get("current"), "results": saved.get("results", [])}


def _write(saved: dict) -> None:
    tmp = RESULTS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, RESULTS_FILE)


def current() -> dict | None:
    return st.session_state.get("ut")


def _keep(test: dict | None) -> None:
    st.session_state["ut"] = test
    _write(load() | {"current": test})  # a page refresh does not lose the test


def next_tester() -> int:
    used = {r["tester"] for r in load()["results"]}
    return next(n for n in range(1, len(used) + 2) if n not in used)


# ---------------------------------------------------------------------------
# One test: start -> 6 tasks -> questions -> saved
# ---------------------------------------------------------------------------
def prepare_data() -> None:
    """A fresh copy of the pilot project, with 3 real agent posts waiting for approval. The real project is only read."""
    if not settings.test_mode():  # never touch the real projects
        raise RuntimeError("The usability test needs MARKETPILOT_TEST=1")
    target, real = data_loader.PROJECTS_DIR, data_loader.DATA_DIR / "projects"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True, exist_ok=True)
    for f in real.glob("*.json"):
        if f.name.startswith("_"):
            continue
        project = json.loads(f.read_text(encoding="utf-8"))
        if project.get("profile", {}).get("company_id") != data_loader.PILOT["company_id"]:
            continue
        for item in project.get("content", [])[-3:]:
            item["status"] = "Pending"
            item.pop("reviewed_at", None)
        (target / f.name).write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
    pid = data_loader.seed_pilot_project()
    data_loader.set_active_project_id(pid)
    data_loader.set_setting("language", lang())
    for key in list(st.session_state.keys()):
        if key not in ("user", "lang"):
            del st.session_state[key]
    st.session_state.project = data_loader.load_project(pid)


def start(tester: int) -> None:
    prepare_data()
    now = time.time()
    _keep({"tester": tester, "language": lang(), "started_at": datetime.now().isoformat(timespec="seconds"),
           "task_started": now, "tasks": []})


def resume() -> None:
    test = load()["current"]
    _keep(test | {"task_started": time.time()})


def finish_task(result: str) -> None:
    test, now = current(), time.time()
    tasks = test["tasks"] + [{"result": result, "seconds": round(now - test["task_started"])}]
    _keep(test | {"tasks": tasks, "task_started": now})


def submit(answers: list[int], liked: str, hard: str) -> None:
    test = current()
    row = {k: test[k] for k in ("tester", "language", "started_at", "tasks")}
    row |= {"answers": answers, "score": sus_score(answers), "liked": liked.strip(), "hard": hard.strip()}
    results = [r for r in load()["results"] if r["tester"] != row["tester"]] + [row]
    _write({"current": None, "results": sorted(results, key=lambda r: r["tester"])})
    st.session_state["ut"] = None
    st.session_state["ut_thanks"] = True


def cancel() -> None:
    _keep(None)


def delete_result(tester: int) -> None:
    saved = load()
    _write(saved | {"results": [r for r in saved["results"] if r["tester"] != tester]})


# ---------------------------------------------------------------------------
# The task card in the sidebar (on every page while the test runs)
# ---------------------------------------------------------------------------
def task_card() -> None:
    test = current()
    if not test:
        return
    done = len(test["tasks"])
    with st.container(key="ut_card"):
        if done >= len(TASKS):
            st.markdown(f"<div class='mp-ut-t'>{ui.esc(t('All tasks are done'))}</div>", unsafe_allow_html=True)
            if st.button(t("Answer the questions"), type="primary", width="stretch", key="ut_questions"):
                st.switch_page("app_pages/usability_test.py")
            return
        st.markdown(f"<div class='mp-ut-n'>{ui.esc(t('Task {n} of {total}', n=done + 1, total=len(TASKS)))}</div>"
                    f"<div class='mp-ut-t'>{ui.esc(t(TASKS[done]))}</div>", unsafe_allow_html=True)
        for result, label, kind in (("done", "I did it", "primary"), ("helped", "I did it with help", "secondary"),
                                    ("failed", "I could not do it", "secondary")):
            if st.button(t(label), key=f"ut_{result}_{done}", type=kind, width="stretch"):
                finish_task(result)
                if len(current()["tasks"]) >= len(TASKS):
                    st.switch_page("app_pages/usability_test.py")
                st.rerun()
