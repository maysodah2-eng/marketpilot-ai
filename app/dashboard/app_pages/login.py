"""Login / Sign-up screen (shown before the app when nobody is logged in).

Layout (growth-landing style): one deep green hero with the brand, a big gradient headline, a lime
call-to-action and a rising "growth" line with the 4 agents on it; the white log-in card sits on the
hero's white corner. Under the hero: the channels MarketPilot works with.
"""

import streamlit as st

from data import users
from utils import art, i18n, session, state, ui
from utils.i18n import t

users.ensure_demo_user()

st.markdown("""
<style>
/* ---------- the whole screen is the green hero (no page margins, no top bar) ---------- */
.stApp {background: radial-gradient(900px 420px at 12% 0%, rgba(198,243,107,.10), transparent 60%),
  radial-gradient(700px 500px at 100% 100%, rgba(217,211,255,.08), transparent 60%),
  linear-gradient(135deg, #0B3B36 0%, #0E4A43 60%, #0B3B36 100%) #0B3B36;}
[data-testid="stHeader"] {display: none;}
.stMain .block-container {max-width: none; padding: 0 !important;}
.stMain .block-container > [data-testid="stVerticalBlock"] {gap: 0;}

.st-key-hero {position: relative; overflow: hidden; min-height: 100vh; padding: 18px 5vw 18px; gap: .5rem !important;
  justify-content: space-between; background: transparent;}
/* two soft light blobs that drift slowly in the background */
.st-key-hero::before, .st-key-hero::after {content: ""; position: absolute; z-index: 0; border-radius: 50%; filter: blur(60px);
  pointer-events: none; opacity: .55;}
.st-key-hero::before {width: 380px; height: 380px; top: 8%; inset-inline-start: 30%; background: rgba(198,243,107,.22);
  animation: mpDrift 16s ease-in-out infinite alternate;}
.st-key-hero::after {width: 420px; height: 420px; bottom: -6%; inset-inline-end: 8%; background: rgba(217,211,255,.18);
  animation: mpDrift 20s ease-in-out infinite alternate-reverse;}
.st-key-hero > * {position: relative; z-index: 1;}

.mp-brand {display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 1.25rem; color: #FFFFFF;
  animation: mpRise .7s var(--mp-ease) both;}
.mp-brand svg {width: 38px; height: 38px;}
.mp-brand b {color: #C6F36B;}
/* language switch on the dark hero */
[class*="st-key-lang_toggle"] button {background: #0E4A43 !important; border-color: rgba(255,255,255,.3) !important; color: #E8F0EE !important;}
[class*="st-key-lang_toggle"] button[aria-checked="true"] {background: #C6F36B !important; border-color: #C6F36B !important; color: #0B3B36 !important;}
[class*="st-key-lang_toggle"] button p {color: inherit !important; font-weight: 700;}

/* headline block: each line rises in, one after the other */
.mp-hero-eyebrow {position: relative; z-index: 2; display: inline-flex; align-items: center; gap: 6px; margin-top: 22px;
  background: #22604A; color: #C6F36B; border: 1px solid #4F8A45; border-radius: 999px; padding: 4px 12px; font-size: .82rem; font-weight: 700;
  animation: mpRise .7s .1s var(--mp-ease) both;}
.mp-hero-h {font-size: clamp(2.2rem, 3.6vw, 3.4rem); font-weight: 800; line-height: 1.16; margin: 16px 0 12px; letter-spacing: -.02em;
  background: linear-gradient(90deg, #FFFFFF 0%, #D9D3FF 55%, #C6F36B 100%); background-size: 200% 100%;
  -webkit-background-clip: text; background-clip: text; color: transparent;
  animation: mpRise .8s .2s var(--mp-ease) both, mpShine 8s 1.5s ease-in-out infinite;}
.mp-hero-p {color: #BCD3CD; font-size: 1.08rem; line-height: 1.75; margin: 0 0 8px; max-width: 34rem;
  animation: mpRise .8s .35s var(--mp-ease) both;}

/* lime call-to-action pill with a light sweep */
.st-key-hero_cta {animation: mpRise .8s .5s var(--mp-ease) both;}
.st-key-hero_cta button {position: relative; overflow: hidden; background: #C6F36B; border: 1px solid #C6F36B; color: #0B3B36;
  font-weight: 800; padding: .55rem 1.5rem; box-shadow: 0 10px 24px -12px rgba(198,243,107,.9); transition: transform .2s var(--mp-ease);}
.st-key-hero_cta button::after {content: ""; position: absolute; top: 0; bottom: 0; width: 40%; left: -60%;
  background: linear-gradient(100deg, transparent, rgba(255,255,255,.65), transparent); animation: mpSweep 3.8s 1.6s ease-in-out infinite;}
.st-key-hero_cta button:hover {background: #D4F78A; border-color: #D4F78A; color: #0B3B36; transform: translateY(-2px);}

/* growth line: it draws itself, then the agents pop onto it, then the globe lights up */
/* the box keeps the drawing's exact proportions (520 x 300), so % positions land ON the line */
.mp-growth {position: relative; z-index: 2; width: min(100%, 440px); aspect-ratio: 520 / 300; margin: 12px 0 2px; direction: ltr;}
.mp-growth .mp-draw {stroke-dasharray: 1; stroke-dashoffset: 1; animation: mpDraw 2.2s .5s cubic-bezier(.6,.1,.3,1) forwards;}
.mp-growth .mp-g-av {position: absolute; width: 44px; height: 44px; margin: -22px 0 0 -22px; border-radius: 50%;
  background: #FFFFFF; border: 3px solid #C6F36B; display: flex; align-items: center; justify-content: center; color: #0B3B36;
  box-shadow: 0 8px 18px -8px rgba(0,0,0,.6); animation: mpPop .55s var(--d, 1s) cubic-bezier(.3,1.6,.5,1) both;
  transition: transform .2s var(--mp-ease);}
.mp-growth .mp-g-av:hover {transform: scale(1.15);}
.mp-growth .mp-g-globe {position: absolute; width: 58px; height: 58px; margin: -29px 0 0 -29px; border-radius: 50%;
  background: #C6F36B; color: #0B3B36; display: flex; align-items: center; justify-content: center;
  animation: mpPop .6s 2.6s cubic-bezier(.3,1.6,.5,1) both, mpPulse 2.4s 3.2s ease-out infinite;}
.mp-growth .mp-g-globe .mp-ico {animation: mpSpin 14s 3.2s linear infinite;}
.mp-growth .mp-g-label {position: absolute; transform: translate(-50%, 0); margin-top: 38px; white-space: nowrap;
  background: #FFFFFF; color: #0B3B36; font-weight: 800; font-size: .8rem; border-radius: 999px; padding: 3px 11px;
  box-shadow: 0 8px 18px -8px rgba(0,0,0,.5); animation: mpFade .5s 3s ease both;}
.mp-agents-stat {position: relative; z-index: 2; display: inline-flex; align-items: center; gap: 14px; margin-top: 10px;
  background: linear-gradient(150deg, #125249, #0D453F); border: 1px solid #22665C; border-radius: 18px; padding: 10px 18px 10px 14px;
  box-shadow: 0 14px 30px -18px rgba(0,0,0,.7); animation: mpRise .8s 1s var(--mp-ease) both;}
.mp-av-stack {display: flex; direction: ltr;}
.mp-av-stack span {width: 38px; height: 38px; border-radius: 50%; border: 2px solid #125249; margin-left: -10px;
  display: inline-flex; align-items: center; justify-content: center; transition: transform .2s var(--mp-ease);}
.mp-av-stack span:first-child {margin-left: 0;}
.mp-av-stack span:hover {transform: translateY(-4px);}
.mp-agents-stat b {font-size: 2.1rem; font-weight: 800; color: #FFFFFF; line-height: 1;}
.mp-agents-stat small {display: block; color: #BCD3CD; font-size: .86rem;}

/* the white log-in card floats in */
.st-key-card_auth {padding: 1.8rem 2rem 1.5rem !important; border-radius: 24px !important; border: none !important;
  box-shadow: 0 40px 80px -30px rgba(0,0,0,.6), 0 0 0 1px rgba(198,243,107,.15) !important;
  animation: mpCard .9s .3s var(--mp-ease) both;}
.st-key-card_auth, .st-key-card_auth [data-testid="stForm"] > div {gap: .85rem !important;}
.mp-auth-h {font-size: 1.75rem; font-weight: 800; color: #0F2A27; margin: .7rem 0 .35rem; line-height: 1.45;}
.mp-auth-p {color: #5E716D; margin: 0 0 .2rem; line-height: 1.75;}
.st-key-card_auth label p {font-weight: 600; line-height: 1.6;}
.mp-demo {background: #F3F8E6; border: 1px dashed #A8CF4F; border-radius: 14px; padding: 10px 14px; font-size: .86rem; color: #3F6212; line-height: 1.9;}
.mp-demo code {background: #FFFFFF; color: #0F5C52; border-radius: 6px; padding: 1px 6px; unicode-bidi: plaintext;}

/* "works with your channels": inside the green, at the bottom, one glass tile per channel */
.mp-channels {margin-bottom: 1rem; padding-top: 14px; border-top: 1px solid rgba(255,255,255,.10);}
.mp-ch-head {display: flex; align-items: center; justify-content: center; gap: 14px; margin: 0 0 .75rem;
  animation: mpFade .8s 1.3s ease both;}
.mp-ch-head h4 {font-size: 1rem; font-weight: 800; color: #FFFFFF; margin: 0; padding: 0; letter-spacing: .01em;}
.mp-ch-head > span {height: 1px; width: 70px; background: linear-gradient(var(--mp-dir), transparent, #C6F36B);}
.mp-ch-head > span:last-child {background: linear-gradient(var(--mp-dir), #C6F36B, transparent);}
.mp-ch-row {display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; max-width: 1080px; margin: 0 auto;}
.mp-ch {position: relative; display: flex; align-items: center; gap: 12px; padding: 10px 14px; border-radius: 18px;
  background: linear-gradient(160deg, #175B52, #0F4A43); z-index: 2;
  border: 1px solid #24685E; overflow: hidden;
  animation: mpRise .7s calc(1.4s + var(--i) * .12s) var(--mp-ease) both;
  transition: transform .25s var(--mp-ease), border-color .25s, box-shadow .25s;}
.mp-ch::before {content: ""; position: absolute; inset: 0; background: radial-gradient(120px 60px at 15% 50%, var(--c), transparent 70%);
  opacity: .14; transition: opacity .25s; pointer-events: none;}
.mp-ch:hover {transform: translateY(-4px); border-color: color-mix(in srgb, var(--c) 70%, transparent);
  box-shadow: 0 14px 30px -16px var(--c);}
.mp-ch:hover::before {opacity: .3;}
.mp-ch-ic {flex: none; width: 38px; height: 38px; border-radius: 12px; display: flex; align-items: center; justify-content: center;
  background: var(--bg); color: var(--fg, #FFFFFF); box-shadow: 0 6px 14px -6px var(--c);}
.mp-ch-tx {display: flex; flex-direction: column; min-width: 0; line-height: 1.35;}
.mp-ch-tx b {color: #FFFFFF; font-size: .95rem; font-weight: 800; white-space: nowrap;}
.mp-ch-tx small {color: #A9C4BD; font-size: .78rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}

@keyframes mpRise {from {opacity: 0; transform: translateY(18px);} to {opacity: 1; transform: none;}}
@keyframes mpFade {from {opacity: 0;} to {opacity: 1;}}
@keyframes mpCard {from {opacity: 0; transform: translateY(30px) scale(.97);} to {opacity: 1; transform: none;}}
@keyframes mpDraw {to {stroke-dashoffset: 0;}}
@keyframes mpPop {from {opacity: 0; transform: scale(.2);} to {opacity: 1; transform: scale(1);}}
@keyframes mpPulse {0% {box-shadow: 0 0 0 0 rgba(198,243,107,.55), 0 0 26px 4px rgba(198,243,107,.45);}
                    100% {box-shadow: 0 0 0 22px rgba(198,243,107,0), 0 0 26px 4px rgba(198,243,107,.45);}}
@keyframes mpSpin {to {transform: rotate(360deg);}}
@keyframes mpSweep {0% {left: -60%;} 45%, 100% {left: 130%;}}
@keyframes mpShine {0%, 100% {background-position: 0% 0;} 50% {background-position: 100% 0;}}
@keyframes mpDrift {from {transform: translate(0, 0) scale(1);} to {transform: translate(60px, 40px) scale(1.15);}}
@media (prefers-reduced-motion: reduce) {.mp-growth .mp-draw {stroke-dashoffset: 0;}}

@media (max-width: 1000px) {
  .mp-ch-row {grid-template-columns: repeat(2, minmax(0, 1fr));}
  .st-key-hero {padding: 18px 18px 22px;}
  .mp-hero-h {font-size: 2.1rem;}
}
</style>
""", unsafe_allow_html=True)

# the moving background (network + growth waves) in light colors for the dark screen
st.markdown(f"<style>.stApp::before {{background-image: {ui.NET_DARK};}} .stApp::after {{background-image: {ui.WAVE_DARK};}}</style>",
            unsafe_allow_html=True)

if i18n.is_rtl():
    # headline gradient reads from the right in Arabic; Arabic letters are never spaced out
    st.markdown("<style>.mp-hero-h {background-image: linear-gradient(270deg, #FFFFFF 0%, #D9D3FF 55%, #C6F36B 100%);"
                " letter-spacing: 0;}</style>", unsafe_allow_html=True)

AGENTS = [("hub", "Main Agent"), ("campaign", "Marketing Agent"), ("support_agent", "Customer Service Agent"),
          ("travel_explore", "SEO / Reputation Agent")]
STACK_COLORS = ["#C6F36B", "#D9D3FF", "#A7E3D8", "#FDE68A"]


def go_signup() -> None:
    st.session_state["auth_mode"] = "signup"


@st.dialog(" ")
def recover_dialog() -> None:
    """Forgot your password? There is no e-mail sending yet, so we say so honestly and offer the two ways in."""
    st.markdown(f"<div class='mp-auth-h' style='margin-top:0'>{ui.esc(t('Recover your account'))}</div>"
                f"<p class='mp-auth-p'>{ui.esc(t('Password reset by e-mail will be turned on when MarketPilot goes live. For now, choose one of these:'))}</p>",
                unsafe_allow_html=True)
    st.markdown(f"<div class='mp-demo'>{ui.icon('science', 16)} <b>{ui.esc(t('Use the demo account'))}</b><br>"
                f"{ui.esc(t('Email'))}: <code>{users.DEMO_EMAIL}</code> &nbsp; {ui.esc(t('Password'))}: <code>{users.DEMO_PASSWORD}</code></div>",
                unsafe_allow_html=True)
    st.write("")
    if st.button(t("Create a new account"), type="primary", icon=":material/person_add:", width="stretch",
                 key="recover_signup", on_click=go_signup):
        st.rerun()


with st.container(key="hero"):
    # ---------------- top row: brand + language switch ----------------
    brand_col, lang_col = st.columns([4, 1.4], vertical_alignment="center")
    brand_col.markdown(f"<div class='mp-brand'>{art.LOGO_MARK}<span>MarketPilot <b>AI</b></span></div>", unsafe_allow_html=True)
    with lang_col:
        i18n.language_toggle()

    text_col, form_col = st.columns([1.2, 1], gap="large", vertical_alignment="center")

    # ---------------- headline, call-to-action, growth line ----------------
    with text_col:
        st.markdown(
            f"<div class='mp-hero-h'>{ui.esc(t('Grow your business with less effort'))}</div>"
            f"<p class='mp-hero-p'>{ui.esc(t('Plan content, follow your results and approve what the agents suggest — all in one place.'))}</p>",
            unsafe_allow_html=True)
        if st.button(t("Recover your account"), key="hero_cta", icon=":material/lock_reset:"):
            recover_dialog()
        avatars = "".join(
            f"<span class='mp-g-av' style='left:{x}%;top:{y}%;--d:{0.9 + i * 0.45:.2f}s' title='{ui.esc(t(name))}'>{ui.icon(ic, 22)}</span>"
            for i, ((x, y), (ic, name)) in enumerate(zip(art.GROWTH_POINTS, AGENTS)))
        stack = "".join(f"<span style='background:{c}'>{ui.icon(ic, 19, '#0B3B36')}</span>"
                        for c, (ic, _) in zip(STACK_COLORS, AGENTS))
        gx, gy = art.GROWTH_END_PCT
        globe = (f"<span class='mp-g-globe' style='left:{gx}%;top:{gy}%'>{ui.icon('public', 30)}</span>"
                 f"<span class='mp-g-label' style='left:{gx}%;top:{gy}%'>{ui.esc(t('Going global'))}</span>")
        st.markdown(
            f"<div class='mp-growth'>{art.growth_line()}{avatars}{globe}</div>"
            f"<div class='mp-agents-stat'><div class='mp-av-stack'>{stack}</div>"
            f"<div><b>4</b><small>{ui.esc(t('AI agents working for you'))}</small></div></div>",
            unsafe_allow_html=True)

    # ---------------- the log-in / sign-up card ----------------
    with form_col:
        with st.container(key="card_auth"):
            modes = {"login": t("Log in"), "signup": t("Sign up")}
            mode = st.segmented_control(t("Account"), list(modes), format_func=modes.get, default="login", required=True,
                                        key="auth_mode", label_visibility="collapsed")

            if mode == "login":
                st.markdown(f"<div class='mp-auth-h'>{ui.esc(t('Welcome back'))}</div>"
                            f"<p class='mp-auth-p'>{ui.esc(t('Log in to manage your marketing in one place.'))}</p>",
                            unsafe_allow_html=True)
                with st.form("login_form", border=False):
                    email = st.text_input(t("Email"), placeholder="name@example.com")
                    password = st.text_input(t("Password"), type="password")
                    if st.form_submit_button(t("Log in"), type="primary", icon=":material/login:", width="stretch"):
                        user = users.log_in(email, password)
                        if user:
                            session.start(user)  # logged in + a cookie, so a refresh keeps you in
                            state.flash(t("Welcome, {name}!", name=user["name"]), ":material/waving_hand:")
                            st.rerun()
                        else:
                            st.error(t("Wrong email or password. Please try again."), icon=":material/lock:")
                st.markdown(f"<div class='mp-demo'>{ui.icon('science', 16)} <b>{ui.esc(t('Demo account for testing'))}</b><br>"
                            f"{ui.esc(t('Email'))}: <code>{users.DEMO_EMAIL}</code> &nbsp; {ui.esc(t('Password'))}: <code>{users.DEMO_PASSWORD}</code></div>",
                            unsafe_allow_html=True)
            else:
                st.markdown(f"<div class='mp-auth-h'>{ui.esc(t('Create your account'))}</div>"
                            f"<p class='mp-auth-p'>{ui.esc(t('It takes less than a minute. No credit card needed.'))}</p>",
                            unsafe_allow_html=True)
                with st.form("signup_form", border=False):
                    name = st.text_input(t("Full name"))
                    email = st.text_input(t("Email"), placeholder="name@example.com")
                    c1, c2 = st.columns(2)
                    password = c1.text_input(t("Password"), type="password", help=t("At least 8 characters."))
                    confirm = c2.text_input(t("Confirm password"), type="password")
                    if st.form_submit_button(t("Create account"), type="primary", icon=":material/person_add:", width="stretch"):
                        if password != confirm:
                            st.error(t("The two passwords do not match."))
                        else:
                            user, error = users.sign_up(name, email, password)
                            if error:
                                st.error(t(error))
                            else:
                                session.start(user)
                                state.flash(t("Account created. Welcome, {name}!", name=user["name"]), ":material/celebration:")
                                st.rerun()

    # ---------------- bottom of the hero: the channels MarketPilot works with ----------------
    # (icon, name, short job, icon background, glow color, icon color)
    CHANNELS = [
        ("photo_camera", "Instagram", "Posts, Reels and Stories",
         "linear-gradient(45deg, #F58529, #DD2A7B 55%, #8134AF)", "#DD2A7B", "#FFFFFF"),
        ("chat", "WhatsApp", "Fast replies to customers", "#25D366", "#25D366", "#FFFFFF"),
        ("storefront", "Google Business", "Reviews and local search", "#4285F4", "#4285F4", "#FFFFFF"),
        ("language", "Website", "SEO and online visibility", "#C6F36B", "#C6F36B", "#0B3B36"),
    ]
    tiles = "".join(
        f"<div class='mp-ch' style='--i:{i};--c:{glow};--bg:{bg};--fg:{fg}'><span class='mp-ch-ic'>{ui.icon(ic, 22)}</span>"
        f"<span class='mp-ch-tx'><b>{ui.esc(t(name))}</b><small>{ui.esc(t(job))}</small></span></div>"
        for i, (ic, name, job, bg, glow, fg) in enumerate(CHANNELS))
    st.markdown(f"<div class='mp-channels'><div class='mp-ch-head'><span></span><h4>{ui.esc(t('Works with your channels'))}</h4>"
                f"<span></span></div><div class='mp-ch-row'>{tiles}</div></div>", unsafe_allow_html=True)
