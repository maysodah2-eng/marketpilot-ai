"""Shows posts_insights.py: did the reels work, why, what is wrong and what to do next."""

import streamlit as st

import agents_bridge
import posts_insights
from utils import ui
from utils.i18n import is_rtl, lang, t

VERDICTS = {"strong": ("Worked", "green"), "normal": ("Normal", "gray"), "weak": ("Weak", "red"), "new": ("Too new to judge", "sky")}
HEADLINES = {"down": ("Some reels did very well, but your reels are getting weaker lately.", "amber", "trending_down"),
             "up": ("Your reels are getting better.", "green", "trending_up"),
             "flat": ("Your reels are steady: no clear rise or fall.", "sky", "trending_flat")}
PARTS = {"why_worked": ("Why the strong ones worked", "thumb_up", "teal"), "why_weak": ("Why the weak ones did not", "thumb_down", "rose"),
         "strategy": ("The way you post", "strategy", "violet"), "next_reels": ("Ideas for your next reels", "lightbulb", "amber")}


@st.cache_data(show_spinner=False, max_entries=20)
def _explain_reels(company_id: str, file_time: float, language: str) -> dict:  # noqa: ARG001 — a new posts file = a new answer
    return posts_insights.explain(posts_insights.analyse(company_id), language)


def _text(pair: tuple) -> str:
    """A finding's sentence with its numbers, in the page's language."""
    values = {k: f"{v:,}" if isinstance(v, int) else t(v) if isinstance(v, str) else v for k, v in pair[1].items()}
    return t(pair[0], **values)


def _title(text: str, icon_name: str, tone: str) -> None:
    st.markdown(f"<div class='mp-ins-h'>{ui.icon_chip(icon_name, tone, 30)}<span>{ui.esc(text)}</span></div>", unsafe_allow_html=True)


def _bullets(lines: list[str]) -> None:
    items = "".join(f"<li dir='auto'>{line}</li>" for line in lines)
    st.markdown(f"<ul class='mp-ins-ul'>{items}</ul>", unsafe_allow_html=True)


def _reels(rows: list[dict]) -> None:
    html = ""
    for r in rows:
        label, tone = VERDICTS[r["verdict"]]
        name = ui.esc(r["caption"] or t("No caption"))
        if str(r["url"]).startswith("https://"):
            name = f"<a href='{ui.esc(r['url'])}' target='_blank' rel='noopener'>{name}</a>"
        why = "".join(f"<div class='mp-ins-why' dir='auto'>{ui.esc(_text(reason))}</div>" for reason in r["reasons"])
        html += (f"<li><span class='mp-chip {tone}'>{ui.esc(t(label))}</span><div><div class='mp-li-t' dir='auto'>{name}</div>"
                 f"<div class='mp-li-s'>{ui.esc(t('{v} views · {x} times your typical reel', v=format(r['views'], ','), x=r['times']))}"
                 f" · <bdi>{ui.esc(r['date'])}</bdi></div>{why}</div></li>")
    st.markdown(f"<ul class='mp-list'>{html}</ul>", unsafe_allow_html=True)


def _claude(company_id: str, key: str) -> None:
    """Claude's explanation. If it fails, the page says so and the calculated part above stays."""
    _title(t("Why? The agent's explanation"), "psychology", "violet")
    language = "simple Arabic as spoken in Jordan" if is_rtl() else "simple English"
    file_time = agents_bridge.posts_csv_path(company_id).stat().st_mtime
    failed = f"insights_failed_{company_id}_{lang()}"
    if failed in st.session_state:
        st.warning(t("The explanation could not be written: {reason}", reason=st.session_state[failed]), icon=":material/error:")
        if not st.button(t("Try again"), icon=":material/refresh:", key=f"insights_retry_{key}"):
            return
        del st.session_state[failed]
    try:
        with st.spinner(t("Reading your reels… about 20 seconds.")):
            parts = _explain_reels(company_id, file_time, language)
    except Exception as err:  # noqa: BLE001 — missing key, no internet, cut answer
        st.session_state[failed] = str(err)
        st.rerun()
    for col, name in zip([*st.columns(2, gap="medium"), *st.columns(2, gap="medium")], [p for p in PARTS if parts[p]]):
        with col:
            _title(t(PARTS[name][0]), *PARTS[name][1:])
            _bullets([ui.esc(line) for line in parts[name]])
    st.caption(t("Written by Claude from your numbers and captions. It did not watch the videos, so these are likely reasons, not proof."))


def show(company_id: str | None, key: str) -> bool:
    """False = nothing to analyse for this company (the caller shows the agent's tables)."""
    report = posts_insights.analyse(company_id)
    if report is None:
        return False
    text, tone, icon_name = HEADLINES[report["trend"]]
    counts = report["counts"]
    st.markdown(f"<div class='mp-verdict {tone}'>{ui.icon(icon_name, 26)}<div><div class='mp-verdict-t'>{ui.esc(t(text))}</div>"
                f"<div class='mp-verdict-s'>{ui.esc(t('Out of {n} reels: {a} worked, {b} normal, {c} weak, {d} too new to judge.', n=report['total'], a=counts.get('strong', 0), b=counts.get('normal', 0), c=counts.get('weak', 0), d=counts.get('new', 0)))}"
                f"</div></div></div>", unsafe_allow_html=True)
    st.caption(t("Compared with your own typical reel ({m} views). Worked = 1.5 times that or more. Weak = under three quarters of it.",
                 m=f"{report['median']:,}"))

    _title(t("Problems, and what to do"), "build", "rose")
    _bullets([f"{ui.esc(_text(p))}<div class='mp-ins-fix'>{ui.icon('arrow_back' if is_rtl() else 'arrow_forward', 16)} {ui.esc(t(p[2]))}</div>"
              for p in report["problems"]] or [ui.esc(t("No clear problem in the numbers."))])
    if report["works"]:
        _title(t("What helps your reels"), "trending_up", "teal")
        _bullets([ui.esc(_text(w)) for w in report["works"]])

    _claude(company_id, key)

    best = [r for r in report["reels"] if r["verdict"] == "strong"]
    worst = [r for r in reversed(report["reels"]) if r["verdict"] == "weak"]
    tabs = st.tabs([t("Best reels"), t("Weakest reels"), t("All reels ({n})", n=report["total"])])
    for tab, rows in zip(tabs, (best[:5], worst[:5], report["reels"])):
        with tab:
            _reels(rows)
    return True
