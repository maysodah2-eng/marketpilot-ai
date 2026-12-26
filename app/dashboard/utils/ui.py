"""
Shared look & feel: CSS, page headers, KPI tiles, badges, chips, empty states.
All pages use these helpers so the whole app looks consistent.

Design ("MarketPilot Growth"): deep green panels + lime highlights + lavender headline gradient,
clean white content, pill buttons, Cairo font (Arabic + English).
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
# "MarketPilot Growth": deep green panels, white content, lime highlights, lavender headline gradient.
INDIGO, VIOLET = "#00897B", "#7C6CF0"   # INDIGO is kept as the name of the main (teal) chart series
ORANGE, TEAL, ROSE = "#7A9E00", "#7C6CF0", "#E0457B"     # chart slots 2-4: lime, lavender, rose (validated for color-blindness)
INK, INK_2, GRID = "#0F2A27", "#4A5E5A", "#E3EAE7"
GOOD_TEXT, BAD_TEXT = "#047857", "#BE123C"
GREEN, GREEN_DARK, LIME, LAVENDER = "#0F5C52", "#0B3B36", "#C6F36B", "#D9D3FF"
# kept for older imports
BLUE, AQUA, RED = INDIGO, TEAL, ROSE

# icon chip colors: tone -> (soft background, icon / accent color). All accents pass AA on white.
TONES = {
    "indigo": ("#E2F0EB", "#0F5C52"),   # brand green (the "main" tone)
    "orange": ("#FEF3C7", "#B45309"),
    "teal": ("#DDF3EF", "#00796B"),
    "rose": ("#FFE4EC", "#BE185D"),
    "violet": ("#EEEBFF", "#5B4BD6"),   # lavender
    "amber": ("#FEF3C7", "#B45309"),
    "green": ("#ECF7D4", "#4D7C0F"),    # lime family
    "sky": ("#E0F2FE", "#0369A1"),
}

# content type -> chip color, so a post, a reply and an ad are told apart at a glance
TYPE_TONE = {"Post": "", "Reel": "rose", "Story": "amber", "Reply": "teal", "Review reply": "sky", "Ad copy": "lime"}

CSS = """
<style>
/* =====================================================================
   MarketPilot Growth — design tokens (one place to re-brand)
   ===================================================================== */
:root {
  --mp-primary: #0F5C52; --mp-primary-dark: #0B3B36; --mp-primary-text: #0F5C52;
  --mp-primary-soft: #E2F0EB; --mp-primary-line: #B7D8CE;
  --mp-lime: #C6F36B; --mp-lime-strong: #B5E852; --mp-lime-text: #3F6212; --mp-lavender: #D9D3FF;
  --mp-accent: #B45309; --mp-accent-soft: #FEF3C7;
  --mp-ink: #0F2A27; --mp-ink-2: #3F5450; --mp-ink-3: #5E716D;
  --mp-bg: #F3F6F4; --mp-surface: #FFFFFF; --mp-surface-2: #F7FAF8; --mp-rail: #EAF0ED;
  --mp-line: #DCE5E1; --mp-line-strong: #C3D1CB;
  --mp-good: #047857; --mp-good-soft: #E7F8EF; --mp-warn: #B45309; --mp-warn-soft: #FFF8E6;
  --mp-bad: #BE123C; --mp-bad-soft: #FFF0F3; --mp-info: #0369A1; --mp-info-soft: #EEF7FD;
  --mp-radius: 18px; --mp-radius-sm: 12px;
  --mp-shadow: 0 1px 2px rgba(15,42,39,.05), 0 6px 18px -12px rgba(15,42,39,.18);
  --mp-shadow-hover: 0 2px 4px rgba(15,42,39,.06), 0 16px 32px -16px rgba(15,42,39,.28);
  --mp-ring: 0 0 0 3px rgba(198,243,107,.85), 0 0 0 5px rgba(15,92,82,.45);
  --mp-ease: cubic-bezier(.2,.7,.2,1);
  --mp-dir: 90deg;                                  /* tints and gradients start from the reading-start side */
  --mp-hero: radial-gradient(900px 300px at 100% 0%, rgba(198,243,107,.10), transparent 60%),
             linear-gradient(135deg, #0B3B36 0%, #0E4A43 55%, #0B3B36 100%);
}

/* ================= layout ================= */
.block-container {padding-top: 3.1rem; padding-bottom: 4rem; max-width: 1260px;}
[data-testid="stAppDeployButton"] {display: none;}
[data-testid="stVerticalBlock"] {gap: 1rem;}
[data-testid="stHeader"] {background: rgba(243,246,244,.8); backdrop-filter: blur(8px);}
::selection {background: var(--mp-lime); color: var(--mp-primary-dark);}
.mp-ico {font-family: 'Material Symbols Rounded'; font-weight: normal; font-style: normal; line-height: 1;
         letter-spacing: normal; text-transform: none; white-space: nowrap; direction: ltr;
         -webkit-font-feature-settings: 'liga'; font-feature-settings: 'liga'; -webkit-font-smoothing: antialiased;}
/* numbers never jump around and never get mixed into Arabic text order */
.mp-num, .mp-kpi-value, .mp-stat-v, [data-testid="stMetricValue"] {font-variant-numeric: tabular-nums; unicode-bidi: isolate;}

/* ================= sidebar (deep green control panel, lime active page) ================= */
[data-testid="stSidebar"] {background: linear-gradient(180deg, #0B3B36 0%, #0D433D 60%, #0B3B36 100%);}
[data-testid="stSidebarHeader"] {padding-bottom: .4rem;}
[data-testid="stSidebarNav"] {padding-top: .5rem;}
[data-testid="stSidebarNav"] a {border-radius: 999px; margin: 4px 0; padding: .55rem .9rem;
  transition: background .2s var(--mp-ease), color .2s var(--mp-ease);}
[data-testid="stSidebarNav"] a span {color: #CFE0DB; font-weight: 600;}
[data-testid="stSidebarNav"] a [data-testid="stIconMaterial"] {color: #9FBDB5;}
[data-testid="stSidebarNav"] a:hover {background: rgba(255,255,255,.07);}
[data-testid="stSidebarNav"] a[aria-current="page"] {background: var(--mp-lime); box-shadow: 0 8px 20px -10px rgba(198,243,107,.9);}
[data-testid="stSidebarNav"] a[aria-current="page"] span,
[data-testid="stSidebarNav"] a[aria-current="page"] [data-testid="stIconMaterial"] {color: var(--mp-primary-dark); font-weight: 800;}
[data-testid="stSidebarUserContent"] {padding-top: .7rem; border-top: 1px solid rgba(255,255,255,.10); margin-top: .5rem;}
/* usability test: the current task (utils/usability.py) */
.st-key-ut_card {background: #FFFFFF; border-radius: 16px; padding: .9rem; margin-bottom: .6rem; gap: .45rem;}
.st-key-ut_card > div {flex-shrink: 0 !important;}
.mp-ut-t {color: #0F2A27; font-weight: 700; line-height: 1.6; padding-bottom: 1.3rem;}
.st-key-card_ut_start li {text-align: start !important; line-height: 1.8;}
.mp-ut-n {color: #0F5C52; font-size: .8rem; font-weight: 800;}
[data-testid="stSidebarUserContent"] label p {color: #9FBDB5; font-size: .76rem; font-weight: 700; letter-spacing: .04em; text-transform: uppercase;}

/* ================= cards: any st.container(key="card_...") ================= */
[class*="st-key-card"] {
  background: var(--mp-surface); border: 1px solid var(--mp-line); border-radius: var(--mp-radius);
  padding: 1.2rem 1.3rem 1.25rem; box-shadow: var(--mp-shadow);
  transition: box-shadow .2s var(--mp-ease), border-color .2s var(--mp-ease);
}
[class*="st-key-card"]:hover {border-color: var(--mp-line-strong); box-shadow: var(--mp-shadow-hover);}

/* approval cards: a thick status stripe + a soft status tint from the reading-start side */
[class*="st-key-card_content_"] {border-inline-start: 5px solid var(--mp-line-strong); --mp-tint: transparent;
  background: linear-gradient(var(--mp-dir), var(--mp-tint) 0%, #FFFFFF 42%);}
[class*="st-key-card_content_pending"], [class*="st-key-card_content_pending"]:hover {border-inline-start-color: #F59E0B; --mp-tint: #FFF6E0;}
[class*="st-key-card_content_approved"], [class*="st-key-card_content_approved"]:hover {border-inline-start-color: #10B981; --mp-tint: #E7F8EF;}
[class*="st-key-card_content_edited"], [class*="st-key-card_content_edited"]:hover {border-inline-start-color: #3B82F6; --mp-tint: #EAF2FF;}
[class*="st-key-card_content_rejected"], [class*="st-key-card_content_rejected"]:hover {border-inline-start-color: #F43F5E; --mp-tint: #FFEEF1;}
[class*="st-key-card_content_rejected"] .mp-text {opacity: .7;}

/* ================= buttons (pills) ================= */
button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--mp-primary); border: 1px solid var(--mp-primary); color: #fff; font-weight: 700; padding-inline: 1.15rem;
  box-shadow: 0 6px 16px -8px rgba(15,92,82,.7); transition: background .18s var(--mp-ease), box-shadow .18s var(--mp-ease), transform .18s;
}
button[data-testid="stBaseButton-primary"]:hover, button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background: var(--mp-primary-dark); border-color: var(--mp-primary-dark); color: var(--mp-lime);
  box-shadow: 0 10px 22px -10px rgba(11,59,54,.85);}
button[data-testid="stBaseButton-primary"]:active {transform: translateY(1px);}
button[data-testid="stBaseButton-primary"]:disabled {background: var(--mp-rail); border-color: var(--mp-line); color: var(--mp-ink-3); box-shadow: none;}
button[data-testid="stBaseButton-secondary"], button[data-testid="stBaseButton-secondaryFormSubmit"], [data-testid="stDownloadButton"] button {
  background: var(--mp-surface); border: 1px solid var(--mp-line-strong); color: var(--mp-ink); font-weight: 600;
  transition: border-color .18s var(--mp-ease), background .18s var(--mp-ease), color .18s;
}
button[data-testid="stBaseButton-secondary"]:hover, button[data-testid="stBaseButton-secondaryFormSubmit"]:hover {
  border-color: var(--mp-primary); background: var(--mp-primary-soft); color: var(--mp-primary);}
button[data-testid="stBaseButton-tertiary"] {color: var(--mp-ink-2);}
button[data-testid="stBaseButton-tertiary"]:hover {color: var(--mp-primary);}
button:focus-visible, a:focus-visible, [role="tab"]:focus-visible {outline: none; box-shadow: var(--mp-ring) !important;}
.mp-verdict {display: flex; gap: 14px; align-items: center; padding: 14px 18px; margin: 4px 0 8px; border-radius: 14px; border: 1px solid;}
.mp-verdict.amber {background: #FEF3C7; color: #78350F; border-color: #FDE68A;}
.mp-verdict.green {background: var(--mp-good-soft); color: var(--mp-good); border-color: #A7F3D0;}
.mp-verdict.sky {background: #E0F2FE; color: #075985; border-color: #B9E2FA;}
.mp-verdict-t {font-weight: 800; font-size: 1.08rem; line-height: 1.5;}
.mp-verdict-s {font-size: .92rem; line-height: 1.6;}
.mp-ins-h {display: flex; align-items: center; gap: 10px; margin: 14px 0 4px; font-weight: 800;}
.mp-ins-ul {margin: 0 0 6px !important; padding-inline-start: 22px !important;}
.mp-ins-ul li {text-align: start !important; line-height: 1.75; margin-bottom: 8px;}
.mp-ins-fix {display: flex; gap: 5px; align-items: center; font-weight: 700; font-size: .92rem; color: var(--mp-primary);}
.mp-ins-why {font-size: .88rem; line-height: 1.7;}
.mp-step {min-height: 132px; margin-bottom: 6px;}
.mp-step-h {display: flex; align-items: center; gap: 10px; margin-bottom: 8px;}
.mp-step-t {font-weight: 800; line-height: 1.35;}
.mp-step-d {font-size: .9rem; line-height: 1.6; opacity: .78;}
.mp-step-note {display: flex; align-items: center; gap: 5px; margin-top: 6px; font-size: .82rem; font-weight: 700; color: var(--mp-primary);}
[data-testid="stPageLink"] a {background: var(--mp-lime); border-radius: 999px; box-shadow: 0 8px 18px -10px rgba(122,158,0,.9);}
[data-testid="stPageLink"] a span {color: var(--mp-primary-dark); font-weight: 800;}

/* ================= inputs ================= */
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] {border-radius: var(--mp-radius-sm) !important;}
[data-baseweb="input"]:focus-within, [data-baseweb="select"] > div:focus-within, [data-baseweb="textarea"]:focus-within {
  box-shadow: 0 0 0 3px rgba(15,92,82,.18); border-color: var(--mp-primary) !important;}
[data-testid="stWidgetLabel"] p {font-weight: 600; color: var(--mp-ink-2);}
/* hide the small "Press Enter to submit" hint that appears inside text boxes, so the typed text stays clear */
[data-testid="InputInstructions"] {display: none !important;}
.stMain [data-baseweb="tag"] {background: var(--mp-primary-soft) !important; border: 1px solid var(--mp-primary-line);}
.stMain [data-baseweb="tag"] span {color: var(--mp-primary) !important;}

/* ================= tabs / segmented controls ================= */
[data-baseweb="tab-list"] {background: var(--mp-rail); border-radius: 999px; padding: 4px; gap: 2px; width: fit-content; max-width: 100%;}
[data-baseweb="tab-highlight"], [data-baseweb="tab-border"] {display: none;}
button[role="tab"] {border-radius: 999px; padding: 6px 16px !important; color: var(--mp-ink-2); transition: background .18s var(--mp-ease), color .18s;}
button[role="tab"]:hover {color: var(--mp-ink);}
button[role="tab"][aria-selected="true"] {background: var(--mp-primary); color: #fff; box-shadow: 0 4px 12px -6px rgba(15,92,82,.8);}
button[role="tab"] p {font-weight: 700;}
[data-testid="stButtonGroup"] button {font-weight: 600;}
[data-testid="stButtonGroup"] button[aria-checked="true"], [data-testid="stButtonGroup"] button[aria-pressed="true"] {
  background: var(--mp-primary) !important; border-color: var(--mp-primary) !important; color: #fff !important;}
[data-testid="stButtonGroup"] button[aria-checked="true"] p, [data-testid="stButtonGroup"] button[aria-pressed="true"] p {color: #fff;}

/* ================= expanders ================= */
[data-testid="stExpander"] details {background: var(--mp-surface); border: 1px solid var(--mp-line); border-radius: var(--mp-radius);
  box-shadow: var(--mp-shadow); transition: border-color .2s var(--mp-ease);}
[data-testid="stExpander"] details:hover, [data-testid="stExpander"] details[open] {border-color: var(--mp-line-strong);}
[data-testid="stExpander"] details[open] > summary {border-bottom: 1px solid var(--mp-line);}
[data-testid="stExpander"] summary {padding: .85rem 1.05rem;}
[data-testid="stExpander"] summary p {font-weight: 700; color: var(--mp-ink);}
[data-testid="stExpander"] summary [data-testid="stIconMaterial"] {color: var(--mp-primary);}

/* ================= tables ================= */
[data-testid="stDataFrame"], [data-testid="stDataFrameResizable"], [data-testid="stTable"] {
  border: 1px solid var(--mp-line); border-radius: var(--mp-radius-sm); overflow: hidden; background: var(--mp-surface);}
[data-testid="stTable"] table {font-size: .9rem;}
[data-testid="stTable"] th {background: var(--mp-rail); color: var(--mp-ink-2); font-weight: 700;}

/* ================= alerts (info / warning / success / error) ================= */
[data-testid="stAlertContainer"] {border-radius: var(--mp-radius-sm); border: 1px solid transparent;}
div[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) [data-testid="stAlertContainer"] {border-color: #CDE7F6;}
div[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) [data-testid="stAlertContainer"] {border-color: #FDE68A;}
div[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) [data-testid="stAlertContainer"] {border-color: #A7F3D0;}
div[data-testid="stAlert"]:has([data-testid="stAlertContentError"]) [data-testid="stAlertContainer"] {border-color: #FECDD3;}
[data-testid="stCaptionContainer"] {color: var(--mp-ink-3);}

/* ================= page header: deep green band, lavender gradient title, lime growth line ================= */
.mp-band {position: relative; overflow: hidden; background: var(--mp-hero); border-radius: 24px; padding: 26px 30px 24px;
  box-shadow: 0 18px 40px -26px rgba(11,59,54,.9); margin-bottom: .2rem;}
.mp-band .mp-band-art {position: absolute; inset-inline-end: 18px; bottom: 0; width: 300px; height: 100%; opacity: .95; pointer-events: none;}
.mp-band .mp-band-text {position: relative; max-width: 70%;}
.mp-title {font-size: 2.1rem; font-weight: 800; line-height: 1.3; margin: 0; letter-spacing: -.015em;
  background: linear-gradient(90deg, #FFFFFF 0%, #D9D3FF 100%); -webkit-background-clip: text; background-clip: text; color: transparent;}
.mp-sub {color: #BCD3CD; font-size: 1rem; margin: .4rem 0 0; line-height: 1.7;}
.mp-eyebrow {display: inline-flex; align-items: center; gap: 6px; color: var(--mp-primary-dark); background: var(--mp-lime);
  border-radius: 999px; padding: 2px 11px; font-size: .74rem; font-weight: 800; margin-bottom: .55rem;}

/* ================= top bar ================= */
[class*="st-key-topbar"] {margin-bottom: -.25rem;}
.mp-avatar {display: inline-flex; width: 32px; height: 32px; border-radius: 50%; align-items: center; justify-content: center;
  background: var(--mp-primary); color: var(--mp-lime); font-weight: 800; font-size: .8rem; flex: none;}

/* ================= section titles ================= */
.mp-section {display: flex; align-items: center; gap: 10px; font-size: 1.1rem; font-weight: 800; color: var(--mp-ink); margin: 0;}
.mp-section-sub {color: var(--mp-ink-3); font-size: .87rem; margin: .2rem 0 .6rem;}
.mp-chip-ico {display: inline-flex; border-radius: 12px; align-items: center; justify-content: center; flex: none;}

/* ================= KPI tiles: bold deep green cards, white numbers, colored accent ================= */
.mp-kpi {--tone: #C6F36B; position: relative; overflow: hidden; height: 100%;
  background: radial-gradient(120% 100% at 100% 0%, color-mix(in srgb, var(--tone) 26%, transparent), transparent 58%),
              linear-gradient(150deg, #0E4A43 0%, #0B3B36 100%);
  border: 1px solid #1D5A52; border-radius: var(--mp-radius); padding: 17px 18px 15px;
  box-shadow: 0 16px 34px -22px rgba(11,59,54,.95); transition: box-shadow .2s var(--mp-ease), transform .2s var(--mp-ease);}
.mp-kpi::before {content: ""; position: absolute; inset: 0 0 auto 0; height: 4px; background: var(--tone);}
.mp-kpi:hover {transform: translateY(-3px); box-shadow: 0 22px 40px -22px rgba(11,59,54,1), 0 0 0 1px color-mix(in srgb, var(--tone) 55%, transparent);}
.mp-kpi .mp-chip-ico {background: rgba(255,255,255,.10) !important; color: var(--tone) !important; box-shadow: inset 0 0 0 1px rgba(255,255,255,.12);}
.mp-kpi-top {display: flex; align-items: center; gap: 10px;}
.mp-kpi-label {color: #CFE0DB; font-size: .9rem; font-weight: 700; display: flex; align-items: center; gap: 5px;}
.mp-kpi-value {color: #FFFFFF; font-size: 2.45rem; font-weight: 800; line-height: 1.12; margin-top: 14px; letter-spacing: -.02em;}
.mp-kpi-foot {display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 8px; font-size: .8rem; color: #A9C4BD;}
.mp-pill {display: inline-flex; align-items: center; gap: 2px; padding: 1px 8px; border-radius: 999px; font-weight: 800; font-size: .76rem; unicode-bidi: isolate;}
.mp-pill.up {background: #C6F36B; color: #0B3B36;} .mp-pill.down {background: #FFE4EC; color: #9F1239;}
.mp-kpi svg.spark {display: block; margin-top: 10px; width: 100%;}
.mp-help {display: inline-flex; width: 15px; height: 15px; border-radius: 50%; border: 1px solid rgba(255,255,255,.35); color: #CFE0DB;
  font-size: .64rem; align-items: center; justify-content: center; cursor: help;}

/* ================= projects list + strategy ================= */
[class*="st-key-projrow_"] {border: 1px solid var(--mp-line); border-radius: 14px; padding: .55rem .8rem .35rem; background: var(--mp-surface-2);
  transition: border-color .2s var(--mp-ease), background .2s var(--mp-ease);}
[class*="st-key-projrow_"]:hover {border-color: var(--mp-primary-line); background: #FFFFFF;}
.mp-proj-name {font-weight: 800; font-size: 1.02rem; color: var(--mp-ink); display: flex; align-items: center; gap: 8px; flex-wrap: wrap;}
.mp-proj-name .mp-chip {margin: 0;}
.mp-proj-chips {margin-top: 6px;}
[class*="st-key-delete_"] button {color: var(--mp-bad); border-color: #FBC4D4;}
[class*="st-key-delete_"] button:hover {background: var(--mp-bad-soft); border-color: var(--mp-bad); color: var(--mp-bad);}
.st-key-del_yes button {background: #BE123C !important; border-color: #BE123C !important; box-shadow: 0 8px 18px -10px rgba(190,18,60,.8) !important;}
.st-key-del_yes button:hover {background: #9F1239 !important; color: #fff !important;}
/* pop-up windows */
[role="dialog"] {border-radius: 22px !important; border-top: 5px solid var(--mp-lime) !important;}
[role="dialog"] [data-testid="stRadio"] label[data-baseweb="radio"] {border: 1px solid var(--mp-line); border-radius: 12px; padding: 6px 12px;
  margin: 3px 0; background: var(--mp-surface-2);}
[data-testid="stRadio"] [role="radiogroup"] {gap: 6px 10px;}
/* sidebar "New project" button on the dark green panel */
.st-key-sidebar_new_project button {background: transparent; border: 1px dashed rgba(198,243,107,.6); color: #C6F36B; font-weight: 700;}
.st-key-sidebar_new_project button:hover {background: rgba(198,243,107,.12); border-style: solid; color: #C6F36B;}

/* ================= chips, text, meta ================= */
.mp-chip {display: inline-flex; align-items: center; padding: 2px 11px; margin: 0 0 6px 0; margin-inline-end: 6px; border-radius: 999px;
  background: var(--mp-primary-soft); color: var(--mp-primary); border: 1px solid var(--mp-primary-line); font-size: .76rem; font-weight: 700;}
.mp-chip.gray {background: var(--mp-rail); color: var(--mp-ink-2); border-color: var(--mp-line);}
.mp-chip.amber {background: #FEF3C7; color: #92400E; border-color: #FDE68A;}
.mp-chip.green {background: var(--mp-good-soft); color: var(--mp-good); border-color: #A7F3D0;}
.mp-chip.lime {background: #ECF7D4; color: #3F6212; border-color: #CDEB93;}
.mp-chip.red, .mp-chip.rose {background: #FFE4EC; color: #9F1239; border-color: #FBC4D4;}
.mp-chip.teal {background: #DDF3EF; color: #00695C; border-color: #A9DED5;}
.mp-chip.sky {background: #E0F2FE; color: #075985; border-color: #B9E2FA;}
.mp-text {font-size: 1rem; line-height: 1.9; color: var(--mp-ink); background: var(--mp-surface-2); border: 1px solid var(--mp-line);
  border-radius: var(--mp-radius-sm); padding: .75rem .95rem; margin: .3rem 0 .55rem; unicode-bidi: plaintext; white-space: pre-line;}
.mp-meta {color: var(--mp-ink-3); font-size: .83rem;}
.mp-meta bdi {unicode-bidi: isolate;}

/* ================= agents ================= */
.mp-agent {display: flex; align-items: center; gap: 12px;}
.mp-agent-name {font-weight: 700; font-size: .97rem; color: var(--mp-ink);}
.mp-agent-role {color: var(--mp-ink-3); font-size: .81rem;}
.mp-dot {display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-inline-end: 6px; vertical-align: middle;}
[class*="st-key-agentrow"] {border-bottom: 1px solid var(--mp-line); padding: .4rem .3rem .6rem; border-radius: 12px; transition: background .2s var(--mp-ease);}
[class*="st-key-agentrow"]:hover {background: var(--mp-surface-2);}
[class*="st-key-agentrow"]:last-child {border-bottom: none;}

/* ================= agent results (plan, keywords, performance, competitors) ================= */
.mp-result-head {--tone: #0F5C52; display: flex; align-items: center; gap: 12px; padding: 12px 14px; margin: .2rem 0 .4rem;
  border: 1px solid color-mix(in srgb, var(--tone) 30%, transparent); border-inline-start: 5px solid var(--tone); border-radius: var(--mp-radius-sm);
  background: linear-gradient(var(--mp-dir), color-mix(in srgb, var(--tone) 10%, #fff), #fff 75%);}
.mp-result-head .mp-rh-t {font-weight: 800; font-size: 1.02rem; color: var(--mp-ink);}
.mp-result-head .mp-rh-s {font-size: .8rem; color: var(--tone); font-weight: 700;}
.mp-stats {display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; margin: .25rem 0 .55rem;}
.mp-stat {background: var(--mp-surface); border: 1px solid var(--mp-line); border-radius: var(--mp-radius-sm); padding: 11px 13px; box-shadow: var(--mp-shadow);}
.mp-stat-l {color: var(--mp-ink-3); font-size: .79rem; font-weight: 600;}
.mp-stat-v {color: var(--mp-ink); font-size: 1.45rem; font-weight: 800; margin-top: 2px;}
.mp-list {list-style: none; padding: 0; margin: .2rem 0 .4rem;}
.mp-list li {display: flex; gap: 10px; align-items: flex-start; padding: 10px 2px; border-bottom: 1px dashed var(--mp-line); line-height: 1.65;}
.mp-list li:last-child {border-bottom: none;}
.mp-list li > div {flex: 1; min-width: 0; text-align: start;}
.mp-list li > .mp-chip {flex: none;}
.mp-list .mp-li-t {font-weight: 600; color: var(--mp-ink); unicode-bidi: plaintext;}
.mp-list .mp-li-s {color: var(--mp-ink-3); font-size: .83rem; unicode-bidi: plaintext;}
.mp-note {display: flex; gap: 8px; align-items: flex-start; color: var(--mp-ink-2); font-size: .84rem; line-height: 1.65;
  background: var(--mp-info-soft); border: 1px solid #CDE7F6; border-radius: var(--mp-radius-sm); padding: 8px 11px; margin: 4px 0;}
.mp-note .mp-ico {color: var(--mp-info); margin-top: 2px;}

/* ================= empty state ================= */
.mp-empty {text-align: center; padding: 18px 10px 6px;}
.mp-empty p {color: var(--mp-ink-3); margin: 8px 0 0; font-size: .96rem;}

/* ================= unsaved-changes note ================= */
.mp-unsaved {color: var(--mp-warn); background: var(--mp-warn-soft); border: 1px solid #FDE68A; border-radius: var(--mp-radius-sm);
  padding: .35rem .75rem; font-size: .86rem; display: inline-block;}

/* ================= toasts & popovers ================= */
[data-testid="stToast"] {background: var(--mp-primary-dark); color: #fff; border: 1px solid #1D5A52; box-shadow: 0 16px 40px -14px rgba(11,59,54,.7); border-radius: 14px;}
[data-testid="stToast"] p, [data-testid="stToast"] [data-testid="stIconMaterial"] {color: #fff;}
[data-testid="stPopoverBody"] {border-radius: var(--mp-radius); border: 1px solid var(--mp-line);}

/* ================= small screens ================= */
@media (max-width: 760px) {
  .block-container {padding-left: 1rem; padding-right: 1rem;}
  .mp-title {font-size: 1.55rem;} .mp-kpi-value {font-size: 1.7rem;}
  .mp-band .mp-band-art {display: none;} .mp-band .mp-band-text {max-width: 100%;}
}
/* ================= respect "reduce motion" ================= */
@media (prefers-reduced-motion: reduce) { * {transition: none !important; animation: none !important;} .mp-kpi:hover {transform: none;} }
</style>
"""

# Extra rules when the interface is Arabic (right-to-left)
RTL_CSS = """
<style>
:root {--mp-dir: 270deg;}  /* tints and gradients start from the right */
/* segmented controls: the first option sits on the RIGHT, so round its right end (and the last one's left end) */
[data-testid="stButtonGroup"] button[data-variant="segmented_control"]:first-child {border-radius: 0 999px 999px 0 !important;}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"]:last-child {border-radius: 999px 0 0 999px !important;}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"]:only-child {border-radius: 999px !important;}
.stMain .block-container, [data-testid="stSidebarUserContent"], [data-testid="stSidebarNav"],
[data-testid="stPopoverBody"], [data-testid="stToast"], [role="dialog"], [data-testid="stExpander"] summary {direction: rtl;}
[role="dialog"] [data-testid="stMarkdownContainer"], [role="dialog"] label, [role="dialog"] [data-testid="stCaptionContainer"],
[role="dialog"] input, [role="dialog"] [data-testid="stAlertContainer"] {text-align: right;}
.stMain [data-testid="stMarkdownContainer"], .stMain label, [data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
[data-testid="stCaptionContainer"], [data-testid="stAlertContainer"] {text-align: right;}
.stMain input, .stMain textarea {text-align: right;}
[data-testid="stSidebarUserContent"] label p {letter-spacing: 0;}
/* the gradient title reads from the right */
.mp-title {background: linear-gradient(270deg, #FFFFFF 0%, #D9D3FF 100%); -webkit-background-clip: text; background-clip: text;}
.mp-kpi {background: radial-gradient(120% 100% at 0% 0%, color-mix(in srgb, var(--tone) 26%, transparent), transparent 58%),
                     linear-gradient(210deg, #0E4A43 0%, #0B3B36 100%);}
/* Arabic letters must never be spaced out */
.mp-title, .mp-kpi-value, .mp-kpi-label, .mp-section {letter-spacing: 0;}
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
    st.markdown(CSS + AMBIENT_CSS + (RTL_CSS if is_rtl() else ""), unsafe_allow_html=True)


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
    """Page title + one short line under it, on a deep green band with a lime growth line."""
    st.markdown(f"<div class='mp-band'><div class='mp-band-art'>{art.growth_line(compact=True)}</div>"
                f"<div class='mp-band-text'><div class='mp-title'>{esc(title)}</div>"
                + (f"<div class='mp-sub'>{esc(subtitle)}</div>" if subtitle else "") + "</div></div>", unsafe_allow_html=True)


def section(title: str, subtitle: str = "", icon_name: str = "", tone: str = "indigo") -> None:
    st.markdown(f"<div class='mp-section'>{icon_chip(icon_name, tone) if icon_name else ''}<span>{esc(title)}</span></div>"
                + (f"<div class='mp-section-sub'>{esc(subtitle)}</div>" if subtitle else ""), unsafe_allow_html=True)


def badge(status: str) -> str:
    color, icon_name, label = STATUS_STYLE.get(status, ("gray", "label", status))
    return f":{color}-badge[:material/{icon_name}: {t(label)}]"


def chips(values: list[str], gray: bool = False) -> str:
    """Small rounded labels. Content types get their own color (TYPE_TONE); gray=True for neutral ones."""
    return "".join(f"<span class='mp-chip {'gray' if gray else TYPE_TONE.get(v, '')}'>{esc(t(v))}</span>" for v in values if v)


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
             icon_name: str = "", tone: str = "indigo", before: tuple[str, str, str] | None = None) -> str:
    """Return the HTML of one KPI tile. `delta` is a % change (None = hide).
    `before` = (label, value, calm word), e.g. ("Previous 30 days", "520K", "Higher than before"): a plain comparison
    with no % and no red/green arrow (used on the Dashboard instead of `delta`).
    `help` adds a small (i) that explains the number when you hover it."""
    foot = ""
    if before is not None:
        when, old, word = before
        foot = (f"<div class='mp-kpi-foot'><span>{esc(when)}: <bdi>{esc(old)}</bdi>"
                + (f" · {esc(word)}" if word else "") + "</span></div>")
    elif delta is not None:
        good = (delta >= 0) == higher_is_better
        arrow_char = "▲" if delta >= 0 else "▼"
        foot = (f"<div class='mp-kpi-foot'><span class='mp-pill {'up' if good else 'down'}'><bdi>{arrow_char} {abs(delta):.1f}%</bdi></span>"
                f"<span>{esc(delta_text)}</span></div>")
    elif delta_text:
        foot = f"<div class='mp-kpi-foot'><span>{esc(delta_text)}</span></div>"
    help_html = f"<span class='mp-help' title='{esc(help)}' aria-label='{esc(help)}'>i</span>" if help else ""
    chip = icon_chip(icon_name, tone, 38) if icon_name else ""
    # bright accents that read well on the dark green tile
    spark_color = {"indigo": "#C6F36B", "rose": "#FDA4AF", "orange": "#FCD34D", "amber": "#FCD34D",
                   "teal": "#5EEAD4", "violet": "#C4B5FD", "green": "#C6F36B", "sky": "#7DD3FC"}.get(tone, "#C6F36B")
    return (f"<div class='mp-kpi' style='--tone:{spark_color}'><div class='mp-kpi-top'>{chip}<div class='mp-kpi-label'>{esc(label)}{help_html}</div></div>"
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


# ---------------------------------------------------------------------------
# Ambient background: a very faint "digital marketing" layer behind every page.
# Two fixed layers on .stApp (so they never take clicks and never scroll):
#   * a network of connected nodes with small growth arrows, drifting slowly on a diagonal
#   * two soft rising "growth waves" with data points, sliding slowly sideways near the bottom
# Only transform/opacity are animated (GPU-friendly, no repaint, no lag on scroll).
# Static SVG tiles, made once here; "reduce motion" turns the movement off.
# ---------------------------------------------------------------------------
from urllib.parse import quote as _quote

_NODES = [(40, 60), (150, 30), (250, 110), (380, 50), (480, 140), (90, 200), (210, 260), (330, 210),
          (450, 300), (60, 360), (170, 420), (300, 380), (420, 450), (500, 400)]
_LINKS = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (2, 6), (6, 7), (7, 4), (7, 8), (5, 9), (9, 10),
          (6, 10), (10, 11), (11, 7), (11, 12), (12, 8), (12, 13), (8, 13)]
_ARROWS = [(120, 120), (400, 330), (250, 480)]  # little "trending up" marks between the nodes


def _network_svg(line: str, dot: str, accent: str, line_op: float, dot_op: float) -> str:
    lines = "".join(f"<line x1='{_NODES[a][0]}' y1='{_NODES[a][1]}' x2='{_NODES[b][0]}' y2='{_NODES[b][1]}'/>" for a, b in _LINKS)
    dots = "".join(f"<circle cx='{x}' cy='{y}' r='{3.2 if i % 3 else 4.6}'/>" for i, (x, y) in enumerate(_NODES))
    rings = "".join(f"<circle cx='{x}' cy='{y}' r='10'/>" for x, y in _NODES[::4])
    arrows = "".join(f"<path d='M{x} {y + 14} l9 -9 l6 6 l11 -12 M{x + 19} {y - 1} h7 v7'/>" for x, y in _ARROWS)
    return ("<svg xmlns='http://www.w3.org/2000/svg' width='520' height='520' viewBox='0 0 520 520'>"
            f"<g stroke='{line}' stroke-opacity='{line_op}' stroke-width='1'>{lines}</g>"
            f"<g fill='{dot}' fill-opacity='{dot_op}'>{dots}</g>"
            f"<g fill='none' stroke='{accent}' stroke-opacity='{dot_op}' stroke-width='1.2'>{rings}</g>"
            f"<g fill='none' stroke='{accent}' stroke-opacity='{dot_op * 1.3:.2f}' stroke-width='2' stroke-linecap='round' "
            f"stroke-linejoin='round'>{arrows}</g></svg>")


def _waves_svg(c1: str, c2: str, op: float) -> str:
    # one 1200px tile that starts and ends at the same height, so it repeats with no seam
    w1 = "M0 300 C 150 300, 200 220, 320 230 S 480 160, 600 170 S 820 250, 900 230 S 1080 280, 1200 300"
    w2 = "M0 340 C 120 330, 260 290, 380 300 S 560 230, 700 240 S 920 320, 1040 300 S 1150 330, 1200 340"
    pts = "".join(f"<circle cx='{x}' cy='{y}' r='3.5'/>" for x, y in [(320, 230), (600, 170), (900, 230)])
    return ("<svg xmlns='http://www.w3.org/2000/svg' width='1200' height='400' viewBox='0 0 1200 400'>"
            f"<path d='{w1}' fill='none' stroke='{c1}' stroke-opacity='{op}' stroke-width='2'/>"
            f"<path d='{w2}' fill='none' stroke='{c2}' stroke-opacity='{op * .8:.2f}' stroke-width='1.5' stroke-dasharray='2 7' stroke-linecap='round'/>"
            f"<g fill='{c1}' fill-opacity='{op * 1.4:.2f}'>{pts}</g></svg>")


def _url(svg: str) -> str:
    return f'url("data:image/svg+xml,{_quote(svg)}")'


# light pages: deep green lines, lime/green dots, kept very faint
_NET_LIGHT = _url(_network_svg("#0F5C52", "#0F5C52", "#7A9E00", .10, .16))
_WAVE_LIGHT = _url(_waves_svg("#0F5C52", "#7C6CF0", .12))
# dark login screen: soft white lines, lime dots
NET_DARK = _url(_network_svg("#FFFFFF", "#C6F36B", "#C6F36B", .07, .22))
WAVE_DARK = _url(_waves_svg("#C6F36B", "#D9D3FF", .16))

AMBIENT_CSS = f"""
<style>
.stApp::before, .stApp::after {{content: ""; position: fixed; z-index: 0; pointer-events: none; will-change: transform;}}
.stApp::before {{top: 0; left: 0; width: calc(100% + 520px); height: calc(100% + 520px);
  background: {_NET_LIGHT} repeat; animation: mpNetDrift 140s linear infinite, mpBreathe 12s ease-in-out infinite alternate;}}
.stApp::after {{left: 0; bottom: 0; width: calc(100% + 1200px); height: 400px;
  background: {_WAVE_LIGHT} repeat-x; animation: mpWaveSlide 90s linear infinite;}}
@keyframes mpNetDrift {{to {{transform: translate3d(-520px, -520px, 0);}}}}
@keyframes mpWaveSlide {{to {{transform: translate3d(-1200px, 0, 0);}}}}
@keyframes mpBreathe {{from {{opacity: .55;}} to {{opacity: 1;}}}}
@media (prefers-reduced-motion: reduce) {{.stApp::before, .stApp::after {{animation: none !important;}}}}
/* the moving layer stays at the very back; every box with information sits above it on a solid background,
   so the animation only shows in the empty space between and around the boxes (text inside stays clean) */
[data-testid="stAppViewContainer"] {{z-index: 1;}}
[class*="st-key-card"], .mp-kpi, .mp-band, .mp-stat, .mp-note, .mp-result-head, .mp-unsaved,
[data-testid="stExpander"] details, [data-testid="stDataFrame"], [data-testid="stTable"], [data-testid="stAlert"],
[data-testid="stForm"], [data-testid="stVegaLiteChart"], [data-testid="stPlotlyChart"], [data-baseweb="tab-list"] {{
  position: relative; z-index: 2;}}
/* alerts and forms are see-through by default: give them a solid white base under their soft color */
[data-testid="stAlert"] {{background: var(--mp-surface); border-radius: var(--mp-radius-sm);}}
.stMain [data-testid="stForm"] {{background: var(--mp-surface);}}
.stMain [data-testid="stButtonGroup"] button[aria-checked="false"] {{background: var(--mp-surface);}}
</style>
"""
