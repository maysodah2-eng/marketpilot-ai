"""
Shared look & feel: CSS, page headers, KPI tiles, badges, chips, empty states.
All pages use these helpers so the whole app looks consistent.

Design ("MarketPilot Blue"): Swiss / minimal AI-SaaS look, blue + amber, IBM Plex Sans Arabic.
All colors live as CSS variables in :root (--mp-*). Text colors pass WCAG AA; chart colors were
validated for color-blind safety (dataviz validator).
"""

from __future__ import annotations

import html
import zlib

import streamlit as st

from utils import art
from utils.i18n import is_rtl, t

# ---------------- Colors ----------------
INDIGO, VIOLET = "#2563EB", "#0EA5E9"   # INDIGO is kept as the name of the main blue series
ORANGE, TEAL, ROSE = "#D97706", "#0D9488", "#E11D48"     # chart series (validated for color-blindness)
INK, INK_2, GRID = "#0F172A", "#475569", "#E2E8F0"
GOOD_TEXT, BAD_TEXT = "#047857", "#BE123C"
# kept for older imports
BLUE, AQUA, RED = INDIGO, TEAL, ROSE

# icon chip colors: tone -> (background, icon color)
TONES = {
    "indigo": ("#EFF6FF", "#1D4ED8"),
    "orange": ("#FEF3C7", "#B45309"),
    "teal": ("#E6F7F5", "#0F766E"),
    "rose": ("#FFE9EE", "#BE123C"),
    "violet": ("#E0F2FE", "#0369A1"),
    "amber": ("#FEF6E4", "#B45309"),
}

CSS = """
<style>
/* =====================================================================
   MarketPilot Blue — design tokens (one place to re-brand)
   ===================================================================== */
:root {
  --mp-primary: #1D4ED8; --mp-primary-hover: #1E40AF; --mp-primary-soft: #EFF6FF; --mp-primary-line: #BFDBFE;
  --mp-accent: #B45309; --mp-accent-soft: #FEF3C7;
  --mp-ink: #0F172A; --mp-ink-2: #475569; --mp-ink-3: #64748B;
  --mp-bg: #F8FAFC; --mp-surface: #FFFFFF; --mp-surface-2: #F8FAFC; --mp-rail: #F1F5F9;
  --mp-line: #E2E8F0; --mp-line-strong: #CBD5E1;
  --mp-good: #047857; --mp-good-soft: #ECFDF5; --mp-warn: #B45309; --mp-warn-soft: #FFFBEB;
  --mp-bad: #BE123C; --mp-bad-soft: #FFF1F2; --mp-info: #1D4ED8;
  --mp-radius: 14px; --mp-radius-sm: 10px;
  --mp-shadow: 0 1px 2px rgba(15,23,42,.05), 0 1px 3px rgba(15,23,42,.04);
  --mp-shadow-hover: 0 4px 14px -4px rgba(15,23,42,.12);
  --mp-ring: 0 0 0 3px rgba(29,78,216,.22);
  --mp-ease: cubic-bezier(.2,.7,.2,1);
}

/* ================= layout ================= */
.block-container {padding-top: 3.2rem; padding-bottom: 4rem; max-width: 1240px;}
[data-testid="stAppDeployButton"] {display: none;}
[data-testid="stVerticalBlock"] {gap: 1rem;}
[data-testid="stHeader"] {background: rgba(248,250,252,.85); backdrop-filter: blur(6px);}
.mp-ico {font-family: 'Material Symbols Rounded'; font-weight: normal; font-style: normal; line-height: 1;
         letter-spacing: normal; text-transform: none; white-space: nowrap; direction: ltr;
         -webkit-font-feature-settings: 'liga'; font-feature-settings: 'liga'; -webkit-font-smoothing: antialiased;}
/* numbers never jump around and never get mixed into Arabic text order */
.mp-num, .mp-kpi-value, .mp-stat-v, [data-testid="stMetricValue"] {font-variant-numeric: tabular-nums; unicode-bidi: isolate;}

/* ================= sidebar ================= */
[data-testid="stSidebar"] {border-inline-end: 1px solid var(--mp-line);}
[data-testid="stSidebarHeader"] {padding-bottom: .25rem;}
[data-testid="stSidebarNav"] {padding-top: .35rem;}
[data-testid="stSidebarNav"] a {border-radius: var(--mp-radius-sm); margin: 2px 0; padding: .45rem .7rem;
  transition: background .2s var(--mp-ease), color .2s var(--mp-ease);}
[data-testid="stSidebarNav"] a span {color: var(--mp-ink-2); font-weight: 500;}
[data-testid="stSidebarNav"] a:hover {background: var(--mp-rail);}
[data-testid="stSidebarNav"] a[aria-current="page"] {background: var(--mp-primary-soft); box-shadow: inset 3px 0 0 var(--mp-primary);}
[data-testid="stSidebarNav"] a[aria-current="page"] span {color: var(--mp-primary); font-weight: 600;}
[data-testid="stSidebarUserContent"] {padding-top: .5rem;}
[data-testid="stSidebarUserContent"] label p {color: var(--mp-ink-3); font-size: .78rem; font-weight: 600; letter-spacing: .02em;}

/* ================= cards: any st.container(key="card_...") ================= */
[class*="st-key-card"] {
  background: var(--mp-surface); border: 1px solid var(--mp-line); border-radius: var(--mp-radius);
  padding: 1.15rem 1.25rem 1.2rem; box-shadow: var(--mp-shadow);
  transition: box-shadow .2s var(--mp-ease), border-color .2s var(--mp-ease);
}
[class*="st-key-card"]:hover {border-color: var(--mp-line-strong); box-shadow: var(--mp-shadow-hover);}

/* approval cards: a thin status stripe on the reading-start side */
[class*="st-key-card_content_"] {border-inline-start: 4px solid var(--mp-line-strong);}
[class*="st-key-card_content_pending"], [class*="st-key-card_content_pending"]:hover {border-inline-start-color: #F59E0B;}
[class*="st-key-card_content_approved"], [class*="st-key-card_content_approved"]:hover {border-inline-start-color: #10B981;}
[class*="st-key-card_content_edited"], [class*="st-key-card_content_edited"]:hover {border-inline-start-color: #3B82F6;}
[class*="st-key-card_content_rejected"], [class*="st-key-card_content_rejected"]:hover {border-inline-start-color: #F43F5E; opacity: .92;}

/* ================= buttons ================= */
button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--mp-primary); border: 1px solid var(--mp-primary); color: #fff; font-weight: 600;
  box-shadow: 0 1px 2px rgba(29,78,216,.25); transition: background .18s var(--mp-ease), box-shadow .18s var(--mp-ease);
}
button[data-testid="stBaseButton-primary"]:hover, button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background: var(--mp-primary-hover); border-color: var(--mp-primary-hover); color: #fff; box-shadow: 0 4px 10px -3px rgba(29,78,216,.45);
}
button[data-testid="stBaseButton-primary"]:disabled {background: #CBD5E1; border-color: #CBD5E1; color: #fff; box-shadow: none;}
button[data-testid="stBaseButton-secondary"], button[data-testid="stBaseButton-secondaryFormSubmit"], [data-testid="stDownloadButton"] button {
  background: var(--mp-surface); border: 1px solid var(--mp-line); color: var(--mp-ink); font-weight: 500;
  transition: border-color .18s var(--mp-ease), background .18s var(--mp-ease);
}
button[data-testid="stBaseButton-secondary"]:hover, button[data-testid="stBaseButton-secondaryFormSubmit"]:hover {
  border-color: var(--mp-primary-line); background: var(--mp-primary-soft); color: var(--mp-primary);}
button[data-testid="stBaseButton-tertiary"] {color: var(--mp-ink-2);}
button[data-testid="stBaseButton-tertiary"]:hover {color: var(--mp-primary);}
button:focus-visible, a:focus-visible, [role="tab"]:focus-visible {outline: none; box-shadow: var(--mp-ring) !important;}

/* ================= inputs ================= */
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] {border-radius: var(--mp-radius-sm) !important;}
[data-baseweb="input"]:focus-within, [data-baseweb="select"] > div:focus-within, [data-baseweb="textarea"]:focus-within {
  box-shadow: var(--mp-ring); border-color: var(--mp-primary) !important;}
[data-testid="stWidgetLabel"] p {font-weight: 500; color: var(--mp-ink-2);}

/* ================= tabs / segmented controls ================= */
[data-baseweb="tab-list"] {background: var(--mp-rail); border-radius: 12px; padding: 4px; gap: 2px; width: fit-content; max-width: 100%;}
[data-baseweb="tab-highlight"], [data-baseweb="tab-border"] {display: none;}
button[role="tab"] {border-radius: 9px; padding: 6px 14px !important; color: var(--mp-ink-2); transition: background .18s var(--mp-ease), color .18s;}
button[role="tab"]:hover {color: var(--mp-ink);}
button[role="tab"][aria-selected="true"] {background: var(--mp-surface); color: var(--mp-primary); box-shadow: 0 1px 3px rgba(15,23,42,.12);}
button[role="tab"] p {font-weight: 600;}
[data-testid="stButtonGroup"] button[kind="segmented_controlActive"], [data-testid="stButtonGroup"] button[kind="pillsActive"] {
  background: var(--mp-primary-soft); border-color: var(--mp-primary-line); color: var(--mp-primary);}

/* ================= expanders ================= */
[data-testid="stExpander"] details {background: var(--mp-surface); border: 1px solid var(--mp-line); border-radius: var(--mp-radius);
  box-shadow: var(--mp-shadow); transition: border-color .2s var(--mp-ease);}
[data-testid="stExpander"] details:hover {border-color: var(--mp-line-strong);}
[data-testid="stExpander"] details[open] > summary {border-bottom: 1px solid var(--mp-line);}
[data-testid="stExpander"] summary {padding: .8rem 1rem;}
[data-testid="stExpander"] summary p {font-weight: 600; color: var(--mp-ink);}
[data-testid="stExpander"] summary svg {color: var(--mp-ink-3);}

/* ================= tables ================= */
[data-testid="stDataFrame"], [data-testid="stDataFrameResizable"], [data-testid="stTable"] {
  border: 1px solid var(--mp-line); border-radius: var(--mp-radius-sm); overflow: hidden; background: var(--mp-surface);}
[data-testid="stTable"] table {font-size: .9rem;}
[data-testid="stTable"] th {background: var(--mp-surface-2); color: var(--mp-ink-2); font-weight: 600;}

/* ================= alerts (info / warning / success / error) ================= */
[data-testid="stAlertContainer"] {border-radius: var(--mp-radius-sm); border: 1px solid transparent;}
[data-testid="stAlertContentInfo"] {color: #1E3A8A;}
div[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) [data-testid="stAlertContainer"] {border-color: #DBEAFE;}
div[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) [data-testid="stAlertContainer"] {border-color: #FDE68A;}
div[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) [data-testid="stAlertContainer"] {border-color: #A7F3D0;}
div[data-testid="stAlert"]:has([data-testid="stAlertContentError"]) [data-testid="stAlertContainer"] {border-color: #FECDD3;}
[data-testid="stCaptionContainer"] {color: var(--mp-ink-3);}

/* ================= page title ================= */
.mp-title {font-size: 1.6rem; font-weight: 700; line-height: 1.35; margin: 0; color: var(--mp-ink); letter-spacing: -.01em;}
.mp-sub {color: var(--mp-ink-3); font-size: .98rem; margin: .25rem 0 .5rem; line-height: 1.65;}
.mp-eyebrow {display: inline-flex; align-items: center; gap: 6px; color: var(--mp-primary); background: var(--mp-primary-soft);
  border: 1px solid var(--mp-primary-line); border-radius: 999px; padding: 2px 10px; font-size: .74rem; font-weight: 600; margin-bottom: .45rem;}

/* ================= top bar ================= */
[class*="st-key-topbar"] {margin-bottom: -.25rem;}
.mp-avatar {display: inline-flex; width: 32px; height: 32px; border-radius: 50%; align-items: center; justify-content: center;
  background: var(--mp-primary); color: #fff; font-weight: 600; font-size: .8rem; flex: none;}

/* ================= section titles ================= */
.mp-section {display: flex; align-items: center; gap: 10px; font-size: 1.02rem; font-weight: 600; color: var(--mp-ink); margin: 0;}
.mp-section-sub {color: var(--mp-ink-3); font-size: .86rem; margin: .2rem 0 .55rem;}
.mp-chip-ico {display: inline-flex; border-radius: 10px; align-items: center; justify-content: center; flex: none;}

/* ================= KPI tiles ================= */
.mp-kpi {background: var(--mp-surface); border: 1px solid var(--mp-line); border-radius: var(--mp-radius); padding: 15px 16px 13px; height: 100%;
  box-shadow: var(--mp-shadow); transition: border-color .2s var(--mp-ease), box-shadow .2s var(--mp-ease);}
.mp-kpi:hover {border-color: var(--mp-line-strong); box-shadow: var(--mp-shadow-hover);}
.mp-kpi-top {display: flex; align-items: center; gap: 10px;}
.mp-kpi-label {color: var(--mp-ink-2); font-size: .86rem; font-weight: 500; display: flex; align-items: center; gap: 5px;}
.mp-kpi-value {color: var(--mp-ink); font-size: 1.75rem; font-weight: 700; line-height: 1.2; margin-top: 12px; letter-spacing: -.01em;}
.mp-kpi-foot {display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 6px; font-size: .78rem; color: var(--mp-ink-3);}
.mp-pill {display: inline-flex; align-items: center; gap: 2px; padding: 1px 7px; border-radius: 999px; font-weight: 600; font-size: .74rem; unicode-bidi: isolate;}
.mp-pill.up {background: var(--mp-good-soft); color: var(--mp-good);} .mp-pill.down {background: var(--mp-bad-soft); color: var(--mp-bad);}
.mp-kpi svg.spark {display: block; margin-top: 10px; width: 100%;}
.mp-help {display: inline-flex; width: 15px; height: 15px; border-radius: 50%; border: 1px solid var(--mp-line-strong); color: var(--mp-ink-3);
  font-size: .64rem; align-items: center; justify-content: center; cursor: help;}

/* ================= chips, text, meta ================= */
.mp-chip {display: inline-flex; align-items: center; padding: 2px 10px; margin: 0 0 6px 0; margin-inline-end: 6px; border-radius: 999px;
  background: var(--mp-primary-soft); color: var(--mp-primary); border: 1px solid var(--mp-primary-line); font-size: .75rem; font-weight: 600;}
.mp-chip.gray {background: var(--mp-rail); color: var(--mp-ink-2); border-color: var(--mp-line);}
.mp-chip.amber {background: var(--mp-accent-soft); color: var(--mp-accent); border-color: #FDE68A;}
.mp-chip.green {background: var(--mp-good-soft); color: var(--mp-good); border-color: #A7F3D0;}
.mp-chip.red {background: var(--mp-bad-soft); color: var(--mp-bad); border-color: #FECDD3;}
.mp-text {font-size: .98rem; line-height: 1.85; color: var(--mp-ink); background: var(--mp-surface-2); border: 1px solid var(--mp-line);
  border-radius: var(--mp-radius-sm); padding: .7rem .9rem; margin: .3rem 0 .5rem; unicode-bidi: plaintext; white-space: pre-line;}
.mp-meta {color: var(--mp-ink-3); font-size: .82rem;}
.mp-meta bdi {unicode-bidi: isolate;}

/* ================= agents ================= */
.mp-agent {display: flex; align-items: center; gap: 12px;}
.mp-agent-name {font-weight: 600; font-size: .95rem; color: var(--mp-ink);}
.mp-agent-role {color: var(--mp-ink-3); font-size: .8rem;}
.mp-dot {display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-inline-end: 6px; vertical-align: middle;}
[class*="st-key-agentrow"] {border-bottom: 1px solid var(--mp-line); padding: .35rem 0 .55rem;}
[class*="st-key-agentrow"]:last-child {border-bottom: none;}

/* ================= agent results (performance, keywords, competitors) ================= */
.mp-stats {display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin: .25rem 0 .5rem;}
.mp-stat {background: var(--mp-surface-2); border: 1px solid var(--mp-line); border-radius: var(--mp-radius-sm); padding: 10px 12px;}
.mp-stat-l {color: var(--mp-ink-3); font-size: .78rem; font-weight: 500;}
.mp-stat-v {color: var(--mp-ink); font-size: 1.25rem; font-weight: 700; margin-top: 2px;}
.mp-list {list-style: none; padding: 0; margin: .2rem 0 .4rem;}
.mp-list li {display: flex; gap: 10px; align-items: flex-start; padding: 9px 0; border-bottom: 1px dashed var(--mp-line); line-height: 1.6;}
.mp-list li:last-child {border-bottom: none;}
.mp-list .mp-li-t {font-weight: 500; color: var(--mp-ink); unicode-bidi: plaintext;}
.mp-list .mp-li-s {color: var(--mp-ink-3); font-size: .82rem; unicode-bidi: plaintext;}
.mp-note {display: flex; gap: 8px; align-items: flex-start; color: var(--mp-ink-2); font-size: .82rem; line-height: 1.6;
  background: var(--mp-surface-2); border: 1px solid var(--mp-line); border-radius: var(--mp-radius-sm); padding: 8px 11px; margin: 4px 0;}
.mp-note .mp-ico {color: var(--mp-ink-3); margin-top: 2px;}

/* ================= empty state ================= */
.mp-empty {text-align: center; padding: 18px 10px 6px;}
.mp-empty p {color: var(--mp-ink-3); margin: 8px 0 0; font-size: .95rem;}

/* ================= unsaved-changes note ================= */
.mp-unsaved {color: var(--mp-warn); background: var(--mp-warn-soft); border: 1px solid #FDE68A; border-radius: var(--mp-radius-sm);
  padding: .35rem .75rem; font-size: .86rem; display: inline-block;}

/* ================= toasts & popovers ================= */
[data-testid="stToast"] {border: 1px solid var(--mp-line); box-shadow: 0 10px 30px -12px rgba(15,23,42,.25); border-radius: 12px;}
[data-testid="stPopoverBody"] {border-radius: var(--mp-radius); border: 1px solid var(--mp-line);}

/* ================= small screens ================= */
@media (max-width: 640px) {
  .block-container {padding-left: 1rem; padding-right: 1rem;}
  .mp-title {font-size: 1.35rem;} .mp-kpi-value {font-size: 1.45rem;}
}
/* ================= respect "reduce motion" ================= */
@media (prefers-reduced-motion: reduce) { * {transition: none !important; animation: none !important;} }
</style>
"""

# Extra rules when the interface is Arabic (right-to-left)
RTL_CSS = """
<style>
.stMain .block-container, [data-testid="stSidebarUserContent"], [data-testid="stSidebarNav"],
[data-testid="stPopoverBody"], [data-testid="stToast"], div[role="dialog"], [data-testid="stExpander"] summary {direction: rtl;}
.stMain [data-testid="stMarkdownContainer"], .stMain label, [data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
[data-testid="stCaptionContainer"], [data-testid="stAlertContainer"] {text-align: right;}
.stMain input, .stMain textarea {text-align: right;}
/* the active-page bar sits on the right in Arabic */
[data-testid="stSidebarNav"] a[aria-current="page"] {box-shadow: inset -3px 0 0 var(--mp-primary);}
/* numbers, URLs, emails, ids keep left-to-right order inside Arabic sentences */
.stMain code, .mp-num, input[type="number"] {direction: ltr; unicode-bidi: isolate;}
/* tables and charts keep their normal left-to-right layout */
[data-testid="stDataFrame"], [data-testid="stDataFrameResizable"], [data-testid="stVegaLiteChart"],
.stVegaLiteChart, [data-testid="stArrowVegaLiteChart"], [data-testid="stJson"] {direction: ltr;}
[data-testid="stTable"] th, [data-testid="stTable"] td {text-align: right;}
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
