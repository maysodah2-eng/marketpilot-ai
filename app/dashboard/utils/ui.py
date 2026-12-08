"""
Shared look & feel: CSS, page headers, KPI tiles, badges, chips, empty states.
All pages use these helpers so the whole app looks consistent.

Design: indigo palette, Almarai font, soft cards, colored page headers with
illustrations (see utils/art.py). Colors were contrast-checked.
"""

from __future__ import annotations

import html
import zlib

import streamlit as st

from utils import art
from utils.i18n import is_rtl, t

# ---------------- Colors ----------------
INDIGO, VIOLET = "#4F46E5", "#7C3AED"
ORANGE, TEAL, ROSE = "#F97316", "#0D9488", "#E11D48"     # chart series (validated for color-blindness)
INK, INK_2, GRID = "#1E1B4B", "#64748B", "#ECEDF6"
GOOD_TEXT, BAD_TEXT = "#047857", "#BE123C"
# kept for older imports
BLUE, AQUA, RED = INDIGO, TEAL, ROSE

# icon chip colors: tone -> (background, icon color)
TONES = {
    "indigo": ("#EEF2FF", "#4338CA"),
    "orange": ("#FFF1E6", "#C2410C"),
    "teal": ("#E6F7F5", "#0F766E"),
    "rose": ("#FFE9EE", "#BE123C"),
    "violet": ("#F3EEFF", "#6D28D9"),
    "amber": ("#FEF6E4", "#B45309"),
}

CSS = """
<style>
/* ================= layout ================= */
.block-container {padding-top: 3.4rem; padding-bottom: 4rem; max-width: 1280px;}
[data-testid="stAppDeployButton"] {display: none;}
[data-testid="stVerticalBlock"] {gap: 1.1rem;}
.mp-ico {font-family: 'Material Symbols Rounded'; font-weight: normal; font-style: normal; line-height: 1;
         letter-spacing: normal; text-transform: none; white-space: nowrap; direction: ltr;
         -webkit-font-feature-settings: 'liga'; font-feature-settings: 'liga'; -webkit-font-smoothing: antialiased;}

/* ================= cards: any st.container(key="card_...") ================= */
[class*="st-key-card"] {
  background: #fff; border: 1px solid #ECEDF6; border-radius: 18px; padding: 1.25rem 1.35rem 1.3rem;
  box-shadow: 0 1px 2px rgba(30,27,75,.04), 0 10px 28px -16px rgba(30,27,75,.14);
  transition: box-shadow .25s ease;
}

/* ================= buttons ================= */
button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {
  background: linear-gradient(135deg, #4F46E5 0%, #7C3AED 100%); border: none; color: #fff;
  box-shadow: 0 8px 18px -8px rgba(79,70,229,.65); transition: filter .2s ease, box-shadow .2s ease;
}
button[data-testid="stBaseButton-primary"]:hover, button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
  filter: brightness(1.08); box-shadow: 0 12px 22px -8px rgba(79,70,229,.7); color: #fff;
}
button[data-testid="stBaseButton-primary"]:disabled {background: #C7C9E3; box-shadow: none;}
button[data-testid="stBaseButton-secondary"], [data-testid="stDownloadButton"] button {
  border-color: #E4E6F2; transition: border-color .2s ease, background .2s ease;
}
button[data-testid="stBaseButton-secondary"]:hover {border-color: #A5B4FC; background: #F7F7FE;}

/* ================= tabs as a pill switcher ================= */
[data-baseweb="tab-list"] {background: #EEF0FB; border-radius: 14px; padding: 5px; gap: 4px; width: fit-content; max-width: 100%;}
[data-baseweb="tab-highlight"], [data-baseweb="tab-border"] {display: none;}
button[role="tab"] {border-radius: 10px; padding: 7px 16px !important; color: #4B4F7A; transition: background .2s ease;}
button[role="tab"][aria-selected="true"] {background: #fff; color: #4338CA; box-shadow: 0 2px 8px -2px rgba(30,27,75,.18);}
button[role="tab"] p {font-weight: 700;}

/* ================= expanders, forms ================= */
[data-testid="stExpander"] details {background: #fff; border: 1px solid #ECEDF6; border-radius: 16px;}
[data-testid="stExpander"] summary p {font-weight: 700;}

/* ================= page title (simple) ================= */
.mp-title {font-size: 1.75rem; font-weight: 800; line-height: 1.3; margin: 0; color: #1E1B4B;}
.mp-sub {color: #64748B; font-size: 1rem; margin: .3rem 0 .6rem; line-height: 1.6;}

/* ================= top bar ================= */
.mp-crumb {color: #64748B; font-size: .9rem;}
.mp-crumb b {color: #1E1B4B; font-weight: 800; unicode-bidi: plaintext;}
.mp-avatar {display: inline-flex; width: 34px; height: 34px; border-radius: 50%; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #6366F1, #A855F7); color: #fff; font-weight: 800; font-size: .85rem; flex: none;}
.mp-user {display: flex; align-items: center; gap: 10px; justify-content: flex-end;}
.mp-user-name {font-weight: 800; color: #1E1B4B; font-size: .9rem; line-height: 1.2;}
.mp-user-mail {color: #64748B; font-size: .76rem;}

/* ================= section titles ================= */
.mp-section {display: flex; align-items: center; gap: 10px; font-size: 1.08rem; font-weight: 800; color: #1E1B4B; margin: 0;}
.mp-section-sub {color: #64748B; font-size: .88rem; margin: .25rem 0 .6rem;}
.mp-chip-ico {display: inline-flex; border-radius: 11px; align-items: center; justify-content: center; flex: none;}

/* ================= KPI tiles ================= */
.mp-kpi {background: #fff; border: 1px solid #ECEDF6; border-radius: 18px; padding: 16px 18px 12px; height: 100%;
  box-shadow: 0 1px 2px rgba(30,27,75,.04), 0 10px 28px -16px rgba(30,27,75,.14); transition: transform .25s ease, box-shadow .25s ease;}
.mp-kpi-top {display: flex; align-items: center; gap: 10px;}
.mp-kpi-label {color: #64748B; font-size: .9rem; font-weight: 700; display: flex; align-items: center; gap: 5px;}
.mp-kpi-value {color: #1E1B4B; font-size: 1.9rem; font-weight: 800; font-variant-numeric: tabular-nums; line-height: 1.2; margin-top: 12px;}
.mp-kpi-foot {display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 6px; font-size: .8rem; color: #64748B;}
.mp-pill {display: inline-flex; align-items: center; gap: 2px; padding: 2px 8px; border-radius: 999px; font-weight: 800; font-size: .76rem;}
.mp-pill.up {background: #DCFCE7; color: #047857;} .mp-pill.down {background: #FFE4E6; color: #BE123C;}
.mp-kpi svg.spark {display: block; margin-top: 10px; width: 100%;}
.mp-help {display: inline-flex; width: 16px; height: 16px; border-radius: 50%; border: 1px solid #C7CBE0; color: #64748B;
  font-size: .68rem; align-items: center; justify-content: center; cursor: help;}

/* ================= chips, text, meta ================= */
.mp-chip {display: inline-block; padding: 3px 11px; margin: 0 0 6px 0; margin-inline-end: 6px; border-radius: 999px;
  background: #EEF2FF; color: #4338CA; font-size: .78rem; font-weight: 700;}
.mp-chip.gray {background: #F1F2F8; color: #475569;}
.mp-text {font-size: 1rem; line-height: 1.8; color: #1E1B4B; background: #F8F8FD; border-radius: 12px;
  padding: .75rem .95rem; margin: .35rem 0 .55rem; border-inline-start: 3px solid #C7D2FE; unicode-bidi: plaintext;}
.mp-meta {color: #64748B; font-size: .84rem;}

/* ================= agents ================= */
.mp-agent {display: flex; align-items: center; gap: 12px;}
.mp-agent-name {font-weight: 800; font-size: .98rem; color: #1E1B4B;}
.mp-dot {display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-inline-end: 6px; vertical-align: middle;}

/* ================= empty state ================= */
.mp-empty {text-align: center; padding: 18px 10px 6px;}
.mp-empty p {color: #64748B; margin: 8px 0 0; font-size: .95rem;}

/* ================= unsaved-changes note ================= */
.mp-unsaved {color: #9A5B00; background: #FFF6E5; border: 1px solid #FFE1A8; border-radius: 10px;
  padding: .4rem .8rem; font-size: .88rem; display: inline-block;}

/* ================= sidebar (light) ================= */
[data-testid="stSidebar"] {border-inline-end: 1px solid #ECEDF6;}

/* ================= respect "reduce motion" ================= */
@media (prefers-reduced-motion: reduce) { * {transition: none !important; animation: none !important;} }
</style>
"""

# Extra rules when the interface is Arabic (right-to-left)
RTL_CSS = """
<style>
.stMain .block-container, [data-testid="stSidebarUserContent"], [data-testid="stSidebarNav"],
[data-testid="stPopoverBody"], [data-testid="stToast"], div[role="dialog"] {direction: rtl;}
.stMain [data-testid="stMarkdownContainer"], .stMain label, [data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
[data-testid="stCaptionContainer"] {text-align: right;}
.stMain input, .stMain textarea {text-align: right;}
/* tables and charts keep their normal left-to-right layout */
[data-testid="stDataFrame"], [data-testid="stDataFrameResizable"], [data-testid="stVegaLiteChart"],
.stVegaLiteChart, [data-testid="stArrowVegaLiteChart"] {direction: ltr;}
.stMain .mp-empty {text-align: center;}
</style>
"""

# status -> (badge color, icon, label)
STATUS_STYLE = {
    "Pending": ("orange", "schedule", "Pending"),
    "Approved": ("green", "check_circle", "Approved"),
    "Edited": ("blue", "edit", "Edited & approved"),
    "Rejected": ("red", "cancel", "Rejected"),
    "Running": ("green", "play_circle", "Running"),
    "Idle": ("gray", "pause_circle", "Idle"),
    "Error": ("red", "error", "Error"),
    "Offline": ("gray", "power_off", "Offline"),
}
STATUS_DOT = {"Running": "#10B981", "Idle": "#94A3B8", "Error": "#E11D48", "Offline": "#94A3B8"}

# agent name -> (icon, tone) for the little avatar
AGENT_LOOK = {
    "Main Agent": ("hub", "indigo"),
    "Marketing Agent": ("campaign", "orange"),
    "Customer Service Agent": ("support_agent", "teal"),
    "SEO / Reputation Agent": ("travel_explore", "violet"),
}


def inject_css() -> None:
    st.markdown(CSS + (RTL_CSS if is_rtl() else ""), unsafe_allow_html=True)


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""))


def icon(name: str, size: int = 20, color: str = "") -> str:
    """A Material icon inside custom HTML (e.g. icon('visibility'))."""
    style = f"font-size:{size}px;" + (f"color:{color};" if color else "")
    return f"<span class='mp-ico' style='{style}' aria-hidden='true'>{esc(name)}</span>"


def icon_chip(name: str, tone: str = "indigo", size: int = 34) -> str:
    bg, fg = TONES.get(tone, TONES["indigo"])
    return (f"<span class='mp-chip-ico' style='background:{bg};color:{fg};width:{size}px;height:{size}px'>"
            f"{icon(name, int(size * .58))}</span>")


def arrow() -> str:
    """'Go to' arrow that points the right way in Arabic and English."""
    return ":material/arrow_back:" if is_rtl() else ":material/arrow_forward:"


def page_header(title: str, subtitle: str = "", **_ignored) -> None:
    """Page title + one short line under it."""
    st.markdown(f"<div class='mp-title'>{esc(title)}</div>"
                + (f"<div class='mp-sub'>{esc(subtitle)}</div>" if subtitle else ""), unsafe_allow_html=True)


def section(title: str, subtitle: str = "", icon_name: str = "", tone: str = "indigo") -> None:
    st.markdown(f"<div class='mp-section'>{icon_chip(icon_name, tone) if icon_name else ''}<span>{esc(title)}</span></div>"
                + (f"<div class='mp-section-sub'>{esc(subtitle)}</div>" if subtitle else ""), unsafe_allow_html=True)


def badge(status: str) -> str:
    color, icon_name, label = STATUS_STYLE.get(status, ("gray", "label", status))
    return f":{color}-badge[:material/{icon_name}: {t(label)}]"


def chips(values: list[str], gray: bool = False) -> str:
    cls = "mp-chip gray" if gray else "mp-chip"
    return "".join(f"<span class='{cls}'>{esc(t(v))}</span>" for v in values if v)


def avatar(name: str) -> str:
    initials = "".join(p[0] for p in str(name).split()[:2]).upper() or "?"
    return f"<span class='mp-avatar'>{esc(initials)}</span>"


def agent_avatar(agent: str) -> str:
    icon_name, tone = AGENT_LOOK.get(agent, ("smart_toy", "indigo"))
    return icon_chip(icon_name, tone, 40)


def _sparkline(values: list[float], color: str = INDIGO, width: int = 220, height: int = 38) -> str:
    """Tiny line with a soft gradient area underneath (always drawn left -> right = time)."""
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    step = width / (len(values) - 1)
    pts = [(i * step, height - 3 - (v - lo) / span * (height - 8)) for i, v in enumerate(values)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    gid = f"sg{zlib.crc32((line + color).encode()) & 0xffffff:x}"
    area = f"M0,{height} L" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + f" L{width},{height} Z"
    return (f"<svg class='spark' viewBox='0 0 {width} {height}' height='{height}' preserveAspectRatio='none' style='direction:ltr' aria-hidden='true'>"
            f"<defs><linearGradient id='{gid}' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='{color}' stop-opacity='.22'/>"
            f"<stop offset='1' stop-color='{color}' stop-opacity='0'/></linearGradient></defs>"
            f"<path d='{area}' fill='url(#{gid})'/>"
            f"<polyline points='{line}' fill='none' stroke='{color}' stroke-width='2' stroke-linejoin='round' "
            f"stroke-linecap='round' vector-effect='non-scaling-stroke'/></svg>")


def kpi_tile(label: str, value: str, delta: float | None = None, delta_text: str = "",
             spark: list[float] | None = None, higher_is_better: bool = True, help: str = "",
             icon_name: str = "", tone: str = "indigo") -> str:
    """Return the HTML of one KPI tile. `delta` is a % change (None = hide).
    `help` adds a small (i) that explains the number when you hover it."""
    foot = ""
    if delta is not None:
        good = (delta >= 0) == higher_is_better
        arrow_char = "▲" if delta >= 0 else "▼"
        foot = (f"<div class='mp-kpi-foot'><span class='mp-pill {'up' if good else 'down'}'><bdi>{arrow_char} {abs(delta):.1f}%</bdi></span>"
                f"<span>{esc(delta_text)}</span></div>")
    elif delta_text:
        foot = f"<div class='mp-kpi-foot'><span>{esc(delta_text)}</span></div>"
    help_html = f"<span class='mp-help' title='{esc(help)}' aria-label='{esc(help)}'>i</span>" if help else ""
    chip = icon_chip(icon_name, tone, 38) if icon_name else ""
    spark_color = TONES.get(tone, TONES["indigo"])[1]
    return (f"<div class='mp-kpi'><div class='mp-kpi-top'>{chip}<div class='mp-kpi-label'>{esc(label)}{help_html}</div></div>"
            f"<div class='mp-kpi-value'><bdi>{esc(value)}</bdi></div>{foot}"
            f"{_sparkline(spark, spark_color) if spark else ''}</div>")


def kpi_row(tiles: list[str]) -> None:
    for col, tile in zip(st.columns(len(tiles)), tiles):
        col.markdown(tile, unsafe_allow_html=True)


def empty_state(text: str, icon: str = "", page: str | None = None, action: str = "") -> None:
    """A friendly illustration + message for empty screens, optionally with a button to the next step."""
    st.markdown(f"<div class='mp-empty'>{art.empty_art()}<p>{esc(text)}</p></div>", unsafe_allow_html=True)
    if page and action:
        _, mid, _ = st.columns([1, 2, 1])
        mid.page_link(page, label=action, icon=arrow(), width="stretch")


def has_unsaved(editor_key: str) -> bool:
    """True when the st.data_editor with this key has edits that are not saved yet."""
    edits = st.session_state.get(editor_key) or {}
    return any(edits.get(k) for k in ("edited_rows", "added_rows", "deleted_rows"))


def unsaved_note(editor_key: str) -> bool:
    """Show a small orange note when a table has unsaved edits. Returns True if it has."""
    dirty = has_unsaved(editor_key)
    if dirty:
        st.markdown(f"<span class='mp-unsaved'>● {esc(t('You have unsaved changes — press Save to keep them.'))}</span>",
                    unsafe_allow_html=True)
    return dirty


def fmt_num(n: float) -> str:
    n = float(n)
    if abs(n) >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if abs(n) >= 10_000:
        return f"{n / 1_000:.1f}K"
    return f"{n:,.0f}"


def fmt_ago(iso: str | None) -> str:
    """'2025-01-01T10:00:00' -> '3 h ago' / 'قبل 3 ساعة'."""
    if not iso:
        return t("never")
    from datetime import datetime
    try:
        then = datetime.fromisoformat(str(iso))
        if then.tzinfo is not None:  # contract dates carry +03:00 -> compare in local time
            then = then.astimezone().replace(tzinfo=None)
        minutes = int((datetime.now() - then).total_seconds() // 60)
    except ValueError:
        return str(iso)
    if minutes < 1:
        return t("just now")
    if minutes < 60:
        return t("{n} min ago", n=minutes)
    if minutes < 60 * 24:
        return t("{n} h ago", n=minutes // 60)
    return t("{n} d ago", n=minutes // (60 * 24))
