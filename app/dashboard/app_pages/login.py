"""Login / Sign-up screen (shown before the app when nobody is logged in)."""

import streamlit as st

from data import users
from utils import art, i18n, state, ui
from utils.i18n import t

users.ensure_demo_user()

st.markdown("""
<style>
.stMain .block-container {max-width: 1180px; padding-top: 3rem;}
.st-key-card_auth {padding: 2rem 2.1rem 1.6rem !important; border-radius: 24px !important;}
.mp-brand {display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 1.15rem; color: #1E1B4B;}
.mp-brand svg {width: 38px; height: 38px;}
.mp-brand b {color: #6366F1;}
.mp-auth-h {font-size: 1.85rem; font-weight: 800; color: #1E1B4B; margin: 1.1rem 0 .2rem; line-height: 1.3;}
.mp-auth-p {color: #64748B; margin: 0 0 .4rem;}
.mp-demo {background: #F5F6FF; border: 1px dashed #C7D2FE; border-radius: 14px; padding: 10px 14px; font-size: .86rem; color: #3730A3; line-height: 1.9;}
.mp-demo code {background: #fff; color: #4338CA; border-radius: 6px; padding: 1px 6px; unicode-bidi: plaintext;}
.mp-auth-art {position: relative; overflow: hidden; border-radius: 28px; padding: 34px 34px 26px; color: #fff;
  background: radial-gradient(circle at 85% 8%, rgba(255,255,255,.22), transparent 35%),
              radial-gradient(circle at 0% 100%, rgba(249,115,22,.45), transparent 45%),
              linear-gradient(140deg, #312E81 0%, #4F46E5 50%, #7C3AED 100%);
  box-shadow: 0 30px 60px -30px rgba(79,70,229,.8);}
.mp-auth-badge {display: inline-flex; align-items: center; gap: 6px; background: rgba(255,255,255,.16); border-radius: 999px;
  padding: 5px 12px; font-size: .8rem; font-weight: 700;}
.mp-auth-title {font-size: 1.75rem; font-weight: 800; line-height: 1.35; margin: 14px 0 6px;}
.mp-auth-sub {color: rgba(255,255,255,.85); font-size: .98rem; line-height: 1.7; margin-bottom: 6px;}
.mp-feats {display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-top: 8px;}
.mp-feat {background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.16); border-radius: 16px; padding: 12px; font-size: .84rem; font-weight: 700;}
.mp-feat .mp-ico {display: block; font-size: 22px; margin-bottom: 6px; color: #FDBA74;}
@media (max-width: 1100px) {.mp-feats {grid-template-columns: 1fr;} .mp-auth-title {font-size: 1.4rem;} .mp-auth-art {padding: 26px 22px 20px;}}
</style>
""", unsafe_allow_html=True)

# ---------------- top row: language switch ----------------
_, lang_col = st.columns([4, 1.6])
with lang_col:
    i18n.language_toggle()

form_col, art_col = st.columns([1, 1.12], gap="large", vertical_alignment="center")

# ---------------- the form ----------------
with form_col:
    with st.container(key="card_auth"):
        st.markdown(f"<div class='mp-brand'>{art.LOGO_MARK}<span>MarketPilot <b>AI</b></span></div>", unsafe_allow_html=True)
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
                        st.session_state.user = user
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
                            st.session_state.user = user
                            state.flash(t("Account created. Welcome, {name}!", name=user["name"]), ":material/celebration:")
                            st.rerun()

# ---------------- the illustration panel ----------------
with art_col:
    feats = [("insights", t("Clear dashboards")), ("auto_awesome", t("Smart AI suggestions")), ("translate", t("Arabic & English"))]
    st.markdown(
        f"<div class='mp-auth-art'><div class='mp-auth-badge'>{ui.icon('rocket_launch', 16)} {ui.esc(t('Your AI marketing team'))}</div>"
        f"<div class='mp-auth-title'>{ui.esc(t('Grow your business with less effort'))}</div>"
        f"<div class='mp-auth-sub'>{ui.esc(t('Plan content, follow your results and approve what the agents suggest — all in one place.'))}</div>"
        f"{art.login_hero()}"
        "<div class='mp-feats'>" + "".join(f"<div class='mp-feat'>{ui.icon(i, 22)}{ui.esc(x)}</div>" for i, x in feats) + "</div></div>",
        unsafe_allow_html=True,
    )
