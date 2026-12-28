import streamlit as st
import requests
import pandas as pd
import json
import base64
import hashlib
import streamlit.components.v1 as components
import extra_streamlit_components as stx
from gma_shield_mail import send_security_notifications

from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from geopy.geocoders import Nominatim
from google import genai
from google.genai import types
from supabase import create_client
from cryptography.fernet import Fernet, InvalidToken


# ==================================================
# ページ設定
# ==================================================

st.set_page_config(
    page_title="GMA - Game Master AI",
    page_icon="assets/gma_logo.svg",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==================================================
# Cookie
# ==================================================

import os

_cookie_password = os.environ.get("COOKIE_PASSWORD") or st.secrets["COOKIE_PASSWORD"]
_fernet_key = base64.urlsafe_b64encode(
    hashlib.sha256(_cookie_password.encode("utf-8")).digest()
)

_cookie_cipher = Fernet(_fernet_key)


@st.fragment
def get_cookie_manager():
    return stx.CookieManager(key="gma_cookie_manager")


cookie_manager = get_cookie_manager()

AUTH_COOKIE_NAME = "gma_auth_session"
AUTH_COOKIE_MAX_AGE = 30 * 24 * 60 * 60


def read_auth_cookie():
    all_cookies = cookie_manager.get_all(
        key="gma_auth_cookie_read"
    )

    encrypted_value = (
        all_cookies.get(AUTH_COOKIE_NAME)
        if all_cookies else None
    )

    if not encrypted_value:
        return None

    try:
        decrypted = _cookie_cipher.decrypt(
            encrypted_value.encode("utf-8")
        )
        return json.loads(decrypted.decode("utf-8"))

    except (
        InvalidToken,
        ValueError,
        TypeError,
        json.JSONDecodeError
    ):
        return None


def write_auth_cookie(session):
    if session is None:
        return

    payload = json.dumps({
        "access_token": session.access_token,
        "refresh_token": session.refresh_token
    }).encode("utf-8")

    encrypted_value = _cookie_cipher.encrypt(
        payload
    ).decode("utf-8")

    cookie_manager.set(
        AUTH_COOKIE_NAME,
        encrypted_value,
        key="gma_auth_cookie_set",
        max_age=AUTH_COOKIE_MAX_AGE,
        path="/",
        secure=True,
        same_site="lax"
    )


def delete_auth_cookie():
    cookie_manager.delete(
        AUTH_COOKIE_NAME,
        key="gma_auth_cookie_set"
    )


# ==================================================
# デザイン
# ==================================================

st.markdown("""
<style>
.stApp {
    background:
        radial-gradient(circle at 80% 10%, #18274c 0%, transparent 35%),
        linear-gradient(135deg, #080b16, #10172b);
    color: white;
}

[data-testid="stSidebar"] {
    background: #0b1020;
    border-right: 1px solid #26385f;
}

.hero {
    background: linear-gradient(120deg, #111d3b, #17264a, #251746);
    border: 1px solid #3156a0;
    border-radius: 24px;
    padding: 35px;
    margin-bottom: 25px;
}

.hero-logo {
    font-size: 64px;
    font-weight: 900;
    color: #70aaff;
    letter-spacing: 5px;
    text-shadow: 0 0 25px #287cff;
    margin: 0;
}

.hero-sub {
    color: #a9c9ff;
    letter-spacing: 4px;
    font-size: 13px;
}

.hero-text {
    color: #e1eaff;
    font-size: 19px;
    margin-top: 25px;
}

.feature {
    background: linear-gradient(145deg, #151f38, #202b49);
    border: 1px solid #344a78;
    border-radius: 18px;
    padding: 22px;
    min-height: 145px;
    margin-bottom: 10px;
}

.feature h3 {
    color: #75adff;
    margin-bottom: 10px;
}

.feature p {
    color: #c4cce0;
    font-size: 14px;
}

.banner {
    background: linear-gradient(110deg, #172e61, #30205a);
    border: 1px solid #536ec0;
    border-radius: 20px;
    padding: 25px;
    margin: 20px 0;
}

.banner h2 {
    color: #ffffff;
}

.banner p {
    color: #c5d8ff;
}

div.stButton > button {
    border-radius: 12px;
    border: 1px solid #4168b5;
    background: #172b55;
    color: white;
    font-weight: bold;
    min-height: 45px;
}

div.stButton > button:hover {
    border: 1px solid #80b5ff;
    background: #24447e;
    color: white;
}

h1, h2, h3 {
    color: white;
}

/* GMA Dark Indigo Theme */
html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    background: #080d1c !important;
    color: #f4f6ff !important;
}
[data-testid="stHeader"] { background: #080d1c !important; }
[data-testid="stSidebar"] {
    background: #0b1226 !important;
    color: #f4f6ff !important;
}
[data-testid="stWidgetLabel"], label, .stMarkdown, p, li, h1, h2, h3, h4 {
    color: #f4f6ff;
}
input, textarea, [data-baseweb="input"] input,
[data-baseweb="textarea"] textarea,
[data-testid="stChatInput"] textarea {
    background: #101a33 !important;
    color: #9bb8ff !important;
    -webkit-text-fill-color: #9bb8ff !important;
    caret-color: #b7caff !important;
    border-color: #354b7a !important;
}
input::placeholder, textarea::placeholder {
    color: #8394bb !important;
    -webkit-text-fill-color: #8394bb !important;
}
[data-baseweb="select"] > div, [data-baseweb="popover"] {
    background: #101a33 !important;
    color: #f4f6ff !important;
    border-color: #354b7a !important;
}
[data-testid="stChatMessage"] {
    background: #101a33 !important;
    border: 1px solid #263b68 !important;
}
[data-testid="stExpander"], [data-testid="stFileUploader"],
[data-testid="stDataFrame"], [data-testid="stAlert"] {
    background: #0e1730 !important;
    color: #f4f6ff !important;
    border-color: #2b406d !important;
}
div.stButton > button {
    background: #17264a !important;
    color: #f4f6ff !important;
    border: 1px solid #4566a5 !important;
}
div.stButton > button:hover {
    background: #223967 !important;
    color: #ffffff !important;
    border-color: #91adff !important;
}

/* GMA Christmas Edition 2026 */
:root {
    --gma-xmas-bg: #07121b;
    --gma-xmas-panel: #10232b;
    --gma-xmas-green: #174b3b;
    --gma-xmas-red: #8f2635;
    --gma-xmas-gold: #e8c878;
    --gma-xmas-ice: #b9e8f2;
}
.stApp,
html, body,
[data-testid="stAppViewContainer"],
[data-testid="stMain"] {
    background:
        radial-gradient(ellipse at 12% 0%, rgba(31,105,77,.24), transparent 38%),
        radial-gradient(ellipse at 92% 8%, rgba(143,38,53,.20), transparent 34%),
        linear-gradient(145deg, #061019 0%, #0a1c24 48%, #101827 100%) !important;
    color: #f5f7f4 !important;
}
[data-testid="stHeader"] {
    background: rgba(5,16,24,.88) !important;
}
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0b201d, #101827) !important;
    border-right: 1px solid rgba(232,200,120,.30) !important;
}
.hero {
    background:
        radial-gradient(circle at 90% 10%, rgba(232,200,120,.18), transparent 26%),
        linear-gradient(120deg, #103b31, #142b35 58%, #4a1d2a) !important;
    border: 1px solid rgba(232,200,120,.62) !important;
    box-shadow: 0 14px 42px rgba(0,0,0,.28), inset 0 0 35px rgba(232,200,120,.05);
}
.hero-logo {
    color: #f0d58d !important;
    text-shadow: 0 0 18px rgba(232,200,120,.45) !important;
}
.hero-sub { color: #c8e9d9 !important; }
.hero-text { color: #f4eee0 !important; }
.feature {
    background: linear-gradient(145deg, #102d2a, #182838) !important;
    border: 1px solid rgba(104,173,137,.48) !important;
}
.feature h3 { color: #b9dfbd !important; }
.feature p { color: #d5e3dd !important; }
.banner {
    background: linear-gradient(110deg, #174b3b, #4b202d) !important;
    border: 1px solid rgba(232,200,120,.58) !important;
}
.banner h2 { color: #ffe7a9 !important; }
.banner p { color: #f1e8d7 !important; }
div.stButton > button,
button[kind="primary"] {
    background: linear-gradient(110deg, #1b684b, #174a40) !important;
    color: #fffdf5 !important;
    border: 1px solid #d4b76e !important;
    border-radius: 12px !important;
    box-shadow: 0 4px 15px rgba(0,0,0,.18);
}
div.stButton > button:hover,
button[kind="primary"]:hover {
    background: linear-gradient(110deg, #8f2635, #6f2433) !important;
    border-color: #f1d48a !important;
    color: white !important;
}
input, textarea, [data-baseweb="input"] input,
[data-baseweb="textarea"] textarea,
[data-testid="stChatInput"] textarea {
    background: #10242b !important;
    color: #d7f0e4 !important;
    -webkit-text-fill-color: #d7f0e4 !important;
    border-color: #47745f !important;
}
input::placeholder, textarea::placeholder {
    color: #9eb9ad !important;
    -webkit-text-fill-color: #9eb9ad !important;
}
[data-baseweb="select"] > div,
[data-baseweb="popover"] {
    background: #10242b !important;
    border-color: #47745f !important;
}
[data-testid="stChatMessage"] {
    background: rgba(16,36,43,.94) !important;
    border: 1px solid rgba(185,232,242,.22) !important;
    border-radius: 16px !important;
}
[data-testid="stExpander"], [data-testid="stFileUploader"],
[data-testid="stDataFrame"], [data-testid="stAlert"] {
    background: #10232b !important;
    border-color: rgba(232,200,120,.28) !important;
}
/* Subtle animated snowfall across the app */
[data-testid="stAppViewContainer"]::before {
    content: "";
    position: fixed;
    inset: 0;
    pointer-events: none;
    z-index: 999;
    opacity: .38;
    background-image:
        radial-gradient(2px 2px at 18px 32px, #fff 98%, transparent),
        radial-gradient(1.5px 1.5px at 88px 118px, #d9f4ff 98%, transparent),
        radial-gradient(2px 2px at 148px 68px, #fff 98%, transparent),
        radial-gradient(1px 1px at 218px 178px, #fff 98%, transparent),
        radial-gradient(1.5px 1.5px at 278px 28px, #d9f4ff 98%, transparent);
    background-size: 320px 220px;
    animation: gmaSnowfall 18s linear infinite;
}
@keyframes gmaSnowfall {
    from { background-position: 0 -220px; }
    to { background-position: 0 440px; }
}

/* ==================================================
   GMA PREMIUM WHITE UI — 2026 refresh
   ================================================== */
:root {
    --gma-bg: #0b0c0f;
    --gma-surface: #14161b;
    --gma-surface-2: #1b1e24;
    --gma-border: #30343c;
    --gma-text: #f5f6f8;
    --gma-muted: #a4a9b3;
    --gma-accent: #f4f5f7;
}
.stApp,
html, body,
[data-testid="stAppViewContainer"],
[data-testid="stMain"] {
    background: radial-gradient(ellipse at 50% -20%, #252932 0%, transparent 48%), var(--gma-bg) !important;
    color: var(--gma-text) !important;
}
[data-testid="stHeader"] {
    background: rgba(11,12,15,.92) !important;
    border-bottom: 1px solid rgba(255,255,255,.06);
}
[data-testid="stSidebar"] {
    background: #101216 !important;
    border-right: 1px solid var(--gma-border) !important;
}
[data-testid="stSidebar"] > div:first-child {
    background: #101216 !important;
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] label {
    color: #d9dce2 !important;
}
/* Streamlit's built-in sidebar toggle remains visible and provides collapse/expand. */
[data-testid="stSidebarCollapsedControl"] button,
[data-testid="stSidebarCollapseButton"] button {
    color: #f4f5f7 !important;
    border: 1px solid #3b4049 !important;
    background: #171a20 !important;
    border-radius: 10px !important;
}
.hero {
    background: linear-gradient(135deg, #191c22, #111318 72%) !important;
    border: 1px solid #3a3f49 !important;
    border-radius: 24px !important;
    box-shadow: 0 18px 55px rgba(0,0,0,.28) !important;
}
.hero-logo {
    color: #ffffff !important;
    text-shadow: 0 0 24px rgba(255,255,255,.14) !important;
}
.hero-sub { color: #c5c9d1 !important; }
.hero-text { color: #f0f1f3 !important; }
.feature {
    background: linear-gradient(145deg, #181b21, #121419) !important;
    border: 1px solid #343943 !important;
    border-radius: 18px !important;
    box-shadow: 0 8px 26px rgba(0,0,0,.16) !important;
}
.feature h3 { color: #f4f5f7 !important; }
.feature p { color: #aeb3bd !important; }
.banner {
    background: linear-gradient(110deg, #20242c, #15181e) !important;
    border: 1px solid #454b56 !important;
    border-radius: 20px !important;
}
.banner h2, .banner p { color: #f5f6f8 !important; }
[data-testid="stChatMessage"] {
    background: #15181e !important;
    border: 1px solid #30353e !important;
    border-radius: 18px !important;
    padding: 14px 16px !important;
}
[data-testid="stChatInput"] textarea,
input, textarea,
[data-baseweb="input"] input,
[data-baseweb="textarea"] textarea {
    background: #171a20 !important;
    color: #f5f6f8 !important;
    -webkit-text-fill-color: #f5f6f8 !important;
    border: 1px solid #3b414c !important;
    border-radius: 14px !important;
}
input::placeholder, textarea::placeholder {
    color: #858c98 !important;
    -webkit-text-fill-color: #858c98 !important;
}
[data-baseweb="select"] > div,
[data-baseweb="popover"] {
    background: #171a20 !important;
    color: #f5f6f8 !important;
    border-color: #3b414c !important;
}
div.stButton > button,
button[kind="primary"] {
    background: #f2f3f5 !important;
    color: #111318 !important;
    border: 1px solid #ffffff !important;
    border-radius: 12px !important;
    font-weight: 650 !important;
    transition: all .18s ease !important;
}
div.stButton > button:hover,
button[kind="primary"]:hover {
    background: #d9dce2 !important;
    border-color: #ffffff !important;
    color: #08090b !important;
    transform: translateY(-1px);
}
[data-testid="stExpander"],
[data-testid="stFileUploader"],
[data-testid="stDataFrame"],
[data-testid="stAlert"] {
    background: #14171d !important;
    border: 1px solid #343943 !important;
    border-radius: 14px !important;
}
[data-testid="stAppViewContainer"]::before { content: none !important; }


/* GMA ChatGPT-style composer */
[data-testid="stAppViewContainer"],
[data-testid="stMain"],
.stApp {
    background: #ffffff !important;
    color: #202123 !important;
}
[data-testid="stHeader"] {
    background: rgba(255,255,255,.92) !important;
}
[data-testid="stSidebar"] {
    background: #f7f7f8 !important;
    border-right: 1px solid #e5e5e5 !important;
}
[data-testid="stSidebar"] *,
[data-testid="stMain"] h1,
[data-testid="stMain"] h2,
[data-testid="stMain"] h3,
[data-testid="stMain"] p,
[data-testid="stMain"] label,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] {
    color: #202123 !important;
}
[data-testid="stChatInput"] {
    background: #202123 !important;
    border: 1px solid #343541 !important;
    border-radius: 30px !important;
    padding: 7px 12px !important;
    box-shadow: 0 3px 14px rgba(0,0,0,.12) !important;
}
[data-testid="stChatInput"] > div {
    background: transparent !important;
    border: 0 !important;
    box-shadow: none !important;
}
[data-testid="stChatInput"] textarea {
    background: transparent !important;
    color: #ffffff !important;
    -webkit-text-fill-color: #ffffff !important;
    border: 0 !important;
    box-shadow: none !important;
    min-height: 42px !important;
}
[data-testid="stChatInput"] textarea::placeholder {
    color: #c5c5c5 !important;
    -webkit-text-fill-color: #c5c5c5 !important;
}
[data-testid="stChatInput"] button {
    border-radius: 50% !important;
}
[data-testid="stChatMessage"] {
    background: transparent !important;
    border: 0 !important;
    color: #202123 !important;
}
[data-testid="stExpander"] {
    background: #f7f7f8 !important;
    border: 1px solid #e5e5e5 !important;
    border-radius: 16px !important;
}
[data-testid="stExpander"] summary,
[data-testid="stExpander"] summary p {
    color: #202123 !important;
}
div.stButton > button,
button[kind="primary"] {
    background: #202123 !important;
    color: #ffffff !important;
    border: 1px solid #202123 !important;
    border-radius: 22px !important;
}


/* GMA unified white theme: final overrides */

/* Chat composer inspired by the supplied reference */
[data-testid="stChatInput"] {
    background: #171717 !important;
    border: 1px solid #303030 !important;
    border-radius: 999px !important;
    padding: 7px 10px 7px 18px !important;
    min-height: 58px !important;
    box-shadow: 0 2px 10px rgba(0,0,0,.12) !important;
}
[data-testid="stChatInput"] > div,
[data-testid="stChatInput"] [data-baseweb="textarea"] {
    background: transparent !important;
    border: 0 !important;
    box-shadow: none !important;
}
[data-testid="stChatInput"] textarea {
    background: transparent !important;
    color: #f5f5f5 !important;
    -webkit-text-fill-color: #f5f5f5 !important;
    border: 0 !important;
    box-shadow: none !important;
    font-size: 16px !important;
    padding-top: 10px !important;
}
[data-testid="stChatInput"] textarea::placeholder {
    color: #b8b8b8 !important;
    -webkit-text-fill-color: #b8b8b8 !important;
    opacity: 1 !important;
}
[data-testid="stChatInput"] button {
    background: #2878e8 !important;
    color: #ffffff !important;
    border: 0 !important;
    border-radius: 50% !important;
    width: 42px !important;
    height: 42px !important;
    min-width: 42px !important;
    box-shadow: none !important;
}
[data-testid="stChatInput"] button:hover {
    background: #1d68d2 !important;
}

:root {
    color-scheme: light !important;
}
html, body, .stApp,
[data-testid="stAppViewContainer"],
[data-testid="stMain"],
[data-testid="stMainBlockContainer"],
[data-testid="stHeader"],
[data-testid="stToolbar"] {
    background: #ffffff !important;
    color: #111111 !important;
}
[data-testid="stHeader"] {
    border-bottom: 1px solid #eeeeee !important;
}
[data-testid="stSidebar"],
[data-testid="stSidebar"] > div:first-child,
[data-testid="stSidebarContent"] {
    background: #ffffff !important;
    color: #111111 !important;
    border-right: 1px solid #eeeeee !important;
}
.stApp, .stApp *:not(svg):not(path):not(img) {
    color: #111111 !important;
}
[data-testid="stMarkdownContainer"],
[data-testid="stMarkdownContainer"] *,
[data-testid="stWidgetLabel"],
label, p, span, small, h1, h2, h3, h4, li,
[data-testid="stCaptionContainer"] {
    color: #111111 !important;
}
[data-testid="stChatMessage"],
[data-testid="stChatMessage"] > div {
    background: #ffffff !important;
    color: #111111 !important;
    border: 0 !important;
    box-shadow: none !important;
}
[data-testid="stChatInput"],
[data-testid="stChatInput"] > div,
[data-testid="stChatInput"] textarea,
[data-testid="stChatInput"] [data-baseweb="textarea"] {
    background: #ffffff !important;
    color: #111111 !important;
    -webkit-text-fill-color: #111111 !important;
    border: 1px solid #d9d9d9 !important;
    border-radius: 28px !important;
    box-shadow: none !important;
}
[data-testid="stChatInput"] textarea::placeholder,
input::placeholder, textarea::placeholder {
    color: #777777 !important;
    -webkit-text-fill-color: #777777 !important;
}
input, textarea, [data-baseweb="input"] input,
[data-baseweb="textarea"] textarea,
[data-baseweb="select"] > div {
    background: #ffffff !important;
    color: #111111 !important;
    -webkit-text-fill-color: #111111 !important;
    border: 1px solid #d9d9d9 !important;
}
[data-testid="stExpander"],
[data-testid="stFileUploader"],
[data-testid="stDataFrame"],
[data-testid="stAlert"],
[data-testid="stVerticalBlockBorderWrapper"] {
    background: #ffffff !important;
    color: #111111 !important;
    border-color: #e5e5e5 !important;
    box-shadow: none !important;
}
.hero, .feature, .banner {
    background: #ffffff !important;
    color: #111111 !important;
    border: 1px solid #eeeeee !important;
    box-shadow: none !important;
    text-shadow: none !important;
}
.hero-logo, .hero-sub, .hero-text,
.feature h3, .feature p, .banner h2, .banner p {
    color: #111111 !important;
    text-shadow: none !important;
}
div.stButton > button,
button[kind="primary"],
[data-testid="stSidebar"] button {
    background: #ffffff !important;
    color: #111111 !important;
    border: 1px solid #d9d9d9 !important;
    border-radius: 12px !important;
    box-shadow: none !important;
}
div.stButton > button:hover,
button[kind="primary"]:hover {
    background: #f5f5f5 !important;
    color: #111111 !important;
    border-color: #bdbdbd !important;
}
[data-testid="stAppViewContainer"]::before {
    content: none !important;
    display: none !important;
}

</style>
""", unsafe_allow_html=True)


# ==================================================
# Supabase
# ==================================================

if "sb" not in st.session_state:
    st.session_state.sb = create_client(
        os.environ["SUPABASE_URL"],
        os.environ["SUPABASE_KEY"]
    )

sb = st.session_state.sb
# ==================================================
# セッション初期化
# ==================================================

DEFAULT_SETTINGS = {
    "theme": "ダーク",
    "language": "日本語",
    "notifications": True,
    "echo_cancellation": True,
    "noise_suppression": True,
    "auto_gain_control": True,
    "response_style": "標準"
}

defaults = {
    "user": None,
    "messages": [],
    "active_conversation_id": None,
    "history_loaded": False,
    "voice_open": False,
    "last_map": None,
    "last_route": None,
    "search_region": "",
    "route_origin": "",
    "pending_prompt": None,
    "settings_open": False,
    "admin_menu_open": False,
    "settings_loaded": False,
    "settings": DEFAULT_SETTINGS.copy(),
    "shield_failed_logins": 0
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ==================================================
# ログイン状態の保存・復元
# ==================================================

def save_auth_cookies(session):
    write_auth_cookie(session)


def clear_auth_cookies():
    delete_auth_cookie()


if st.session_state.user is None:
    saved_auth = read_auth_cookie()

    if saved_auth:
        saved_access_token = saved_auth.get("access_token")
        saved_refresh_token = saved_auth.get("refresh_token")

        if saved_access_token and saved_refresh_token:
            try:
                restored = sb.auth.set_session(
                    saved_access_token,
                    saved_refresh_token
                )

                st.session_state.user = restored.user
                save_auth_cookies(restored.session)

            except Exception:
                clear_auth_cookies()


# ==================================================
# AI設定
# ==================================================

SYSTEM_PROMPT = """
あなたはGMAという万能AIアシスタントです。

ユーザーの話題に合わせて自動的に対応してください。

対応分野：
・ゲーム制作
・Roblox開発
・Pythonプログラミング
・エラー修正
・恋愛相談
・人間関係
・勉強
・日常会話
・アイデア出し
・旅行や場所探し

ルール：
1. モード選択をユーザーに求めない。
2. 初心者にも分かりやすく説明する。
3. 必要なら一つずつ手順を教える。
4. 恋愛相談では相手の気持ちを決めつけない。
5. 分からないことは正直に伝える。
6. 日本語で親しみやすく話す。
7. 実際に検索していない場所や情報を作らない。
"""

CHAT_MODEL = "gemini-3.5-flash-lite"
LIVE_MODEL = "gemini-3.8-live"


# ==================================================
# Gemini Live API
# ==================================================

def create_live_token():

    api_key = st.secrets["GEMINI_API_KEY"]
    now = datetime.now(timezone.utc)

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            api_version="v1beta"
        )
    )

    token = client.auth_tokens.create(
        config={
            "uses": 1,
            "expire_time": now + timedelta(minutes=30),
            "new_session_expire_time": now + timedelta(minutes=1),
            "live_connect_constraints": {
                "model": LIVE_MODEL,
                "config": {
                    "response_modalities": ["AUDIO"],
                    "session_resumption": {},
                    "system_instruction": (
                        "あなたはGMAです。日本語で自然に、"
                        "親しみやすく短めに会話してください。"
                    )
                }
            }
        }
    )

    token_name = getattr(token, "name", None)

    if not token_name:
        raise RuntimeError(
            "Geminiから一時トークンが返されませんでした。"
        )

    return token_name


def render_live_voice(token, mic_settings=None):

    if mic_settings is None:
        mic_settings = DEFAULT_SETTINGS

    token_json = json.dumps(token)

    html = r'''
<!doctype html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">

<style>
body {
    margin: 0;
    background: #0b1020;
    color: #f5f7ff;
    font-family: Arial, sans-serif;
}

.panel {
    padding: 18px;
    border: 1px solid #303b62;
    border-radius: 16px;
    background: linear-gradient(135deg,#141d38,#211638);
    text-align: center;
}

h2 {
    margin: 4px 0 8px;
}

#status {
    color: #aebcff;
    min-height: 24px;
}

button {
    border: 0;
    border-radius: 12px;
    padding: 13px 18px;
    margin: 5px;
    color: white;
    font-size: 15px;
    font-weight: 600;
}

#start {
    background: #3867ff;
}

#stop {
    background: #b83250;
}

button:disabled {
    opacity: .45;
}

#error {
    color: #ff8b9b;
    white-space: pre-wrap;
    font-size: 13px;
}
</style>
</head>

<body>

<div class="panel">
    <h2>🎙️ GMA VOICE</h2>
    <div id="status">通話開始を押してね</div>

    <button id="start">📞 通話開始</button>
    <button id="stop" disabled>通話終了</button>

    <div id="error"></div>
</div>

<script type="module">

import { GoogleGenAI } from "https://esm.sh/@google/genai";

const token = TOKEN_PLACEHOLDER;
const model = "gemini-3.8-live";

const statusEl = document.getElementById("status");
const errorEl = document.getElementById("error");
const startBtn = document.getElementById("start");
const stopBtn = document.getElementById("stop");

let session = null;
let ctx = null;
let stream = null;
let source = null;
let processor = null;
let nextTime = 0;

function status(s) {
    statusEl.textContent = s;
}

function encodePcm(f) {

    const pcm = new Int16Array(f.length);

    for (let i = 0; i < f.length; i++) {
        const x = Math.max(-1, Math.min(1, f[i]));
        pcm[i] = x < 0 ? x * 32768 : x * 32767;
    }

    const b = new Uint8Array(pcm.buffer);
    let s = "";

    for (let i = 0; i < b.length; i += 0x8000) {
        s += String.fromCharCode(
            ...b.subarray(i, i + 0x8000)
        );
    }

    return btoa(s);
}

function downsample(input, rate) {

    if (rate === 16000) return input;

    const ratio = rate / 16000;
    const n = Math.floor(input.length / ratio);
    const out = new Float32Array(n);

    for (let i = 0; i < n; i++) {

        let a = Math.floor(i * ratio);
        let z = Math.min(
            Math.floor((i + 1) * ratio),
            input.length
        );

        let sum = 0;
        let c = 0;

        for (let j = a; j < z; j++) {
            sum += input[j];
            c++;
        }

        out[i] = c ? sum / c : 0;
    }

    return out;
}

function play(data) {

    const bin = atob(data);
    const bytes = new Uint8Array(bin.length);

    for (let i = 0; i < bin.length; i++) {
        bytes[i] = bin.charCodeAt(i);
    }

    const pcm = new Int16Array(
        bytes.buffer,
        bytes.byteOffset,
        Math.floor(bytes.byteLength / 2)
    );

    const buf = ctx.createBuffer(
        1,
        pcm.length,
        24000
    );

    const ch = buf.getChannelData(0);

    for (let i = 0; i < pcm.length; i++) {
        ch[i] = pcm[i] / 32768;
    }

    const node = ctx.createBufferSource();
    node.buffer = buf;
    node.connect(ctx.destination);

    const now = ctx.currentTime;

    if (nextTime < now) {
        nextTime = now;
    }

    node.start(nextTime);
    nextTime += buf.duration;
}

async function stop() {

    if (session) {
        try {
            session.close();
        } catch (e) {}

        session = null;
    }

    if (processor) {
        processor.disconnect();
        processor = null;
    }

    if (source) {
        source.disconnect();
        source = null;
    }

    if (stream) {
        stream.getTracks().forEach(t => t.stop());
        stream = null;
    }

    if (ctx) {
        try {
            await ctx.close();
        } catch (e) {}

        ctx = null;
    }

    nextTime = 0;
    stopBtn.disabled = true;

    status("通話終了");
}

async function start() {

    errorEl.textContent = "";
    startBtn.disabled = true;

    status("マイクの許可を待っています…");

    try {

        if (!navigator.mediaDevices?.getUserMedia) {
            throw new Error(
                "このブラウザではマイクを利用できません。HTTPSで開いてください。"
            );
        }

        ctx = new AudioContext();
        await ctx.resume();

        stream = await navigator.mediaDevices.getUserMedia({
            audio: {
                channelCount: 1,
                echoCancellation: ECHO_CANCELLATION,
                noiseSuppression: NOISE_SUPPRESSION,
                autoGainControl: AUTO_GAIN_CONTROL
            }
        });

        status("GMAに接続中…");

        const ai = new GoogleGenAI({
            apiKey: token,
            httpOptions: {
                apiVersion: "v1beta"
            }
        });

        session = await ai.live.connect({
            model,
            config: {
                responseModalities: ["AUDIO"]
            },
            callbacks: {

                onopen: () => {
                    status("🟢 接続中！話しかけてね");
                },

                onmessage: m => {

                    for (
                        const p of (
                            m.serverContent?.modelTurn?.parts || []
                        )
                    ) {

                        if (p.inlineData?.data && ctx) {
                            play(p.inlineData.data);
                        }
                    }
                },

                onerror: e => {
                    errorEl.textContent =
                        "接続エラー: " + (e.message || "不明");

                    status("接続エラー");
                },

                onclose: () => {
                    status("接続が終了しました");
                }
            }
        });

        source = ctx.createMediaStreamSource(stream);

        processor = ctx.createScriptProcessor(
            4096,
            1,
            1
        );

        processor.onaudioprocess = e => {

            if (!session || !ctx) return;

            const f = downsample(
                e.inputBuffer.getChannelData(0),
                ctx.sampleRate
            );

            session.sendRealtimeInput({
                audio: {
                    data: encodePcm(f),
                    mimeType: "audio/pcm;rate=16000"
                }
            });
        };

        source.connect(processor);
        processor.connect(ctx.destination);

        stopBtn.disabled = false;

    } catch (e) {

        errorEl.textContent = e?.message || String(e);
        status("通話を開始できませんでした");

        await stop();

    } finally {
        startBtn.disabled = false;
    }
}

startBtn.addEventListener("click", start);
stopBtn.addEventListener("click", stop);

window.addEventListener("beforeunload", () => {

    if (stream) {
        stream.getTracks().forEach(t => t.stop());
    }

});

</script>
</body>
</html>'''

    html = html.replace(
        "TOKEN_PLACEHOLDER",
        token_json
    )

    html = html.replace(
        "ECHO_CANCELLATION",
        json.dumps(bool(mic_settings["echo_cancellation"]))
    )

    html = html.replace(
        "NOISE_SUPPRESSION",
        json.dumps(bool(mic_settings["noise_suppression"]))
    )

    html = html.replace(
        "AUTO_GAIN_CONTROL",
        json.dumps(bool(mic_settings["auto_gain_control"]))
    )

    components.html(
        html,
        height=245,
        scrolling=False
    )


# ==================================================
# ログイン画面
# ==================================================

if st.session_state.user is None:

    st.image("assets/gma_logo.svg", width=190)
    st.title("GMA")
    st.caption("Your Game Master AI")

    st.markdown("""
    <div class="hero">
        <h1 class="hero-logo">GMA</h1>
        <p class="hero-sub">GAME MASTER AI</p>
        <p class="hero-text">
            あなた専用のAIアシスタント
        </p>
    </div>
    """, unsafe_allow_html=True)

    tab1, tab2 = st.tabs([
        "ログイン",
        "新規登録"
    ])

    with tab1:

        email = st.text_input("メールアドレス")

        password = st.text_input(
            "パスワード",
            type="password"
        )

        if st.button(
            "ログイン",
            use_container_width=True
        ):

            try:

                result = sb.auth.sign_in_with_password({
                    "email": email,
                    "password": password
                })

                # 有効な一時制限がある場合はGMAへのアクセスを止める。
                try:
                    account_restricted = bool(
                        sb.rpc("gma_is_account_restricted", {}).execute().data
                    )
                except Exception:
                    account_restricted = False

                if account_restricted:
                    sb.auth.sign_out()
                    st.error("このアカウントは一時的に利用制限されています。管理者に確認してください。")
                    st.stop()

                st.session_state.user = result.user
                save_auth_cookies(result.session)

                # 認証済みユーザーのセキュリティイベントを記録する。
                failed_logins = st.session_state.get("shield_failed_logins", 0)
                try:
                    sb.table("gma_security_events").insert({
                        "user_id": str(result.user.id),
                        "event_type": "login_success",
                        "severity": "info",
                        "description": "ログインに成功しました。",
                        "metadata": {"failed_attempts_in_session": int(failed_logins)}
                    }).execute()
                except Exception:
                    pass

                # 同じブラウザーセッション内で5回以上失敗した後の成功は通知する。
                if failed_logins >= 5 and result.user and result.user.email:
                    reason = f"同じブラウザーセッション内でログイン失敗が{failed_logins}回検知された後、ログインが成功しました。"
                    try:
                        sb.table("gma_security_events").insert({
                            "user_id": str(result.user.id),
                            "event_type": "repeated_login_failures",
                            "severity": "warning",
                            "description": reason,
                            "metadata": {"failed_attempts_in_session": int(failed_logins)}
                        }).execute()
                    except Exception:
                        pass
                    try:
                        mail_sent = send_security_notifications(
                            target_email=result.user.email,
                            reason=reason,
                            restriction_status="アカウント制限なし（通知のみ）",
                            source_ip="取得できませんでした"
                        )
                        st.session_state["gma_mail_last_result"] = bool(mail_sent)
                    except Exception:
                        pass

                st.session_state.shield_failed_logins = 0

                st.session_state.messages = []
                st.session_state.active_conversation_id = None
                st.session_state.history_loaded = False
                st.session_state.settings_loaded = False
                st.session_state.settings_open = False
                st.session_state.login_pending_continue = True

            except Exception:
                st.session_state.shield_failed_logins = (
                    st.session_state.get("shield_failed_logins", 0) + 1
                )
                st.error("ログインできませんでした。メールアドレスとパスワードを確認してね。")

    with tab2:

        new_email = st.text_input(
            "メールアドレス",
            key="signup_email"
        )

        new_password = st.text_input(
            "パスワード（6文字以上）",
            type="password",
            key="signup_password"
        )

        if st.button(
            "アカウント作成",
            use_container_width=True
        ):

            if len(new_password) < 6:
                st.error("パスワードは6文字以上にしてください。")

            elif not new_email or "@" not in new_email:
                st.error("正しいメールアドレスを入力してください。")

            else:

                try:

                    result = sb.auth.sign_up({
                        "email": new_email,
                        "password": new_password
                    })

                    if result.session:

                        st.session_state.user = result.user
                        save_auth_cookies(result.session)
                        st.session_state.settings_loaded = False
                        st.session_state.login_pending_continue = True

                    else:
                        st.success(
                            "登録完了！メール認証が必要な場合は確認してね。"
                        )

                except Exception as e:
                    st.error(f"登録エラー: {e}")

    if st.session_state.get("login_pending_continue"):

        st.success("ログインできたよ！Cookieの保存処理を進めています。")

        if st.button("GMAを開く", use_container_width=True):
            st.session_state.login_pending_continue = False
            st.rerun()

    st.stop()


# ==================================================
# ログイン中
# ==================================================

user = st.session_state.user

# ログイン後も各アクセス時に一時制限を確認する。
try:
    if bool(sb.rpc("gma_is_account_restricted", {}).execute().data):
        try:
            sb.auth.sign_out()
        finally:
            clear_auth_cookies()
            st.session_state.user = None
            st.session_state.messages = []
            st.session_state.active_conversation_id = None
        st.error("このアカウントは一時的に利用制限されています。管理者に確認してください。")
        st.stop()
except Exception:
    # 追加SQLが未適用の場合でも通常利用を妨げず、管理画面に設定案内を表示する。
    pass

# Supabase上の管理者登録を毎回サーバー側で確認する（失敗時は権限なし）。
try:
    admin_rows = (
        sb.table("gma_admins")
        .select("user_id")
        .eq("user_id", str(user.id))
        .limit(1)
        .execute()
    ).data
    is_gma_admin = bool(admin_rows)
except Exception:
    is_gma_admin = False


# ==================================================
# GMA Image Studio 利用制限
# ==================================================

def get_image_usage():
    """日本時間の日次利用状況をSupabaseから取得する。"""
    result = sb.rpc("gma_get_image_usage", {}).execute()
    data = result.data
    if isinstance(data, list) and data:
        data = data[0]
    if not isinstance(data, dict):
        raise RuntimeError("利用状況を取得できませんでした。")
    return data


def reserve_image_generation():
    """画像生成・編集の直前にサーバー側で1回分を確保する。"""
    result = sb.rpc("gma_reserve_image_generation", {}).execute()
    data = result.data
    if isinstance(data, list) and data:
        data = data[0]
    if not isinstance(data, dict):
        raise RuntimeError("利用回数を確認できませんでした。")
    return data


def refund_image_generation():
    """画像生成・編集に失敗した場合、確保した1回分を返却する。"""
    sb.rpc("gma_refund_image_generation", {}).execute()


def get_chat_usage():
    result = sb.rpc("gma_get_chat_usage", {}).execute()
    data = result.data
    if isinstance(data, list) and data:
        data = data[0]
    if not isinstance(data, dict):
        raise RuntimeError("チャット利用状況を取得できませんでした。")
    return data


def reserve_chat_message():
    result = sb.rpc("gma_reserve_chat_message", {}).execute()
    data = result.data
    if isinstance(data, list) and data:
        data = data[0]
    if not isinstance(data, dict):
        raise RuntimeError("チャット利用回数を確認できませんでした。")
    return data


def refund_chat_message():
    sb.rpc("gma_refund_chat_message", {}).execute()


# ==================================================
# 設定読み込み
# ==================================================

def load_settings():

    metadata = getattr(user, "user_metadata", {}) or {}

    saved_settings = metadata.get("gma_settings", {})

    settings = DEFAULT_SETTINGS.copy()

    if isinstance(saved_settings, dict):
        settings.update(saved_settings)

    st.session_state.settings = settings

    for key, value in settings.items():
        widget_key = "setting_" + key

        if widget_key not in st.session_state:
            st.session_state[widget_key] = value

    st.session_state.settings_loaded = True


if not st.session_state.settings_loaded:
    load_settings()


settings = st.session_state.settings


# ==================================================
# ライトテーマ
# ==================================================

if settings["theme"] == "ライト":

    st.markdown("""
    <style>
    .stApp {
        background: #f1f5fc !important;
        color: #172033 !important;
    }

    [data-testid="stSidebar"] {
        background: #e1e9f7 !important;
    }

    h1, h2, h3, p, label, .stMarkdown {
        color: #172033 !important;
    }

    .hero {
        background: linear-gradient(120deg, #dceaff, #e9e1ff) !important;
        border-color: #9bb9ed !important;
    }

    .hero-logo {
        color: #2864c5 !important;
        text-shadow: none !important;
    }

    .hero-sub, .hero-text {
        color: #344b70 !important;
    }

    .feature {
        background: #ffffff !important;
        border-color: #c5d5ef !important;
    }

    .feature h3 {
        color: #2864c5 !important;
    }

    .feature p {
        color: #42516b !important;
    }

    .banner {
        background: #dce8ff !important;
        border-color: #a9c2ed !important;
    }

    .banner h2, .banner p {
        color: #172033 !important;
    }

    div.stButton > button {
        background: #dce8ff !important;
        color: #172033 !important;
        border-color: #9bb9ed !important;
    }
    </style>
    """, unsafe_allow_html=True)


# ==================================================
# 設定保存
# ==================================================

def save_settings():

    new_settings = {
        "theme": st.session_state.setting_theme,
        "language": st.session_state.setting_language,
        "notifications": st.session_state.setting_notifications,
        "echo_cancellation": st.session_state.setting_echo_cancellation,
        "noise_suppression": st.session_state.setting_noise_suppression,
        "auto_gain_control": st.session_state.setting_auto_gain_control,
        "response_style": st.session_state.setting_response_style
    }

    try:

        result = sb.auth.update_user({
            "data": {
                "gma_settings": new_settings
            }
        })

        if getattr(result, "user", None):
            st.session_state.user = result.user

        st.session_state.settings = new_settings

        st.success("設定を保存したよ！")
        st.rerun()

    except Exception as e:
        st.error(f"設定保存エラー: {e}")


# ==================================================
# 設定画面
# ==================================================

def render_settings():

    st.title("⚙️ GMA 設定")
    st.caption("GMAの動作や表示をカスタマイズできます。")

    if st.button("← 戻る", use_container_width=True):
        st.session_state.settings_open = False
        st.rerun()

    st.divider()

    st.subheader("🎨 デザイン")

    st.selectbox(
        "テーマ",
        ["ダーク", "ライト"],
        key="setting_theme"
    )

    st.divider()

    st.subheader("🌐 言語")

    st.selectbox(
        "AIの回答言語",
        ["日本語", "英語"],
        key="setting_language"
    )

    st.caption("画面のメニュー表示は日本語のままです。")

    st.divider()

    st.subheader("🔔 通知")

    st.toggle(
        "通知を有効にする",
        key="setting_notifications"
    )

    st.caption(
        "現在はアプリ内の通知設定として保存されます。"
        "プッシュ通知はまだ実装されていません。"
    )

    st.divider()

    st.subheader("🎤 マイク設定")

    st.toggle(
        "エコーキャンセル",
        key="setting_echo_cancellation"
    )

    st.toggle(
        "ノイズ抑制",
        key="setting_noise_suppression"
    )

    st.toggle(
        "自動音量調整",
        key="setting_auto_gain_control"
    )

    st.divider()

    st.subheader("🤖 AIの回答スタイル")

    st.selectbox(
        "回答の詳しさ",
        ["標準", "簡潔", "詳しい"],
        key="setting_response_style"
    )

    st.divider()

    st.subheader("👤 アカウント情報")

    st.text_input(
        "メールアドレス",
        value=user.email or "",
        disabled=True
    )

    st.caption("ログイン中のアカウント情報です。")

    st.divider()

    if st.button(
        "💾 設定を保存",
        type="primary",
        use_container_width=True
    ):
        save_settings()


# ==================================================
# 会話作成
# ==================================================

def create_conversation():

    result = (
        sb.table("gma_conversations")
        .insert({
            "user_id": user.id,
            "title": "新しい会話"
        })
        .select("id")
        .single()
        .execute()
    )

    st.session_state.active_conversation_id = str(
        result.data["id"]
    )

    st.session_state.messages = []
    st.session_state.history_loaded = True
    st.session_state.voice_open = False
    st.session_state.last_map = None
    st.session_state.last_route = None


# ==================================================
# 地図検索
# ==================================================

def is_map_request(text):

    keywords = [
        "近く", "場所", "地図", "カフェ",
        "レストラン", "店を探", "お店を探",
        "観光", "ホテル", "駅", "住所",
        "ルート", "行き方", "道順"
    ]

    return any(word in text for word in keywords)


def search_places(query, region=""):

    geolocator = Nominatim(
        user_agent="GMA_Game_Master_AI"
    )

    search_query = query

    if region:
        search_query += " " + region

    results = geolocator.geocode(
        search_query,
        exactly_one=False,
        limit=5,
        country_codes="jp",
        timeout=10
    )

    if not results:
        return []

    places = []

    for place in results:

        places.append({
            "name": place.address.split(",")[0],
            "address": place.address,
            "lat": place.latitude,
            "lon": place.longitude
        })

    return places


def search_route(origin, destination):

    geolocator = Nominatim(
        user_agent="GMA_Game_Master_AI"
    )

    start = geolocator.geocode(
        origin,
        timeout=10
    )

    end = geolocator.geocode(
        destination,
        timeout=10
    )

    if not start or not end:
        return None

    url = (
        "https://router.project-osrm.org/route/v1/driving/"
        f"{start.longitude},{start.latitude};"
        f"{end.longitude},{end.latitude}"
    )

    response = requests.get(
        url,
        params={"overview": "false"},
        timeout=15
    )

    response.raise_for_status()

    data = response.json()

    if data.get("code") != "Ok":
        return None

    route = data["routes"][0]

    return {
        "distance": route["distance"] / 1000,
        "duration": route["duration"] / 60,
        "start": origin,
        "destination": destination
    }


# ==================================================
# メッセージ送信
# ==================================================

def send_message(prompt, image_bytes=None, image_mime=None):

    conversation_id = st.session_state.active_conversation_id

    if not conversation_id:
        st.error("先に新しい会話を作成してください。")
        return

    # FREEは1日1,000通、PROは無制限。DB側で原子的に確認・確保する。
    try:
        quota = reserve_chat_message()
    except Exception as e:
        st.error(f"チャット利用制限を確認できません。管理者に連絡してください。 ({e})")
        return

    if not quota.get("allowed", False):
        st.warning("本日の無料チャット上限（1,000通）に達しました。PROでは無制限で利用できます。")
        return

    quota_committed = False
    previous_count = len(
        st.session_state.messages
    )

    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })

    try:

        sb.table("gma_chat_history").insert({
            "user_id": user.id,
            "conversation_id": conversation_id,
            "role": "user",
            "content": prompt
        }).execute()

        if previous_count == 0:

            title = prompt.replace(
                "\n", " "
            )[:30]

            sb.table("gma_conversations").update({
                "title": title
            }).eq(
                "id", conversation_id
            ).eq(
                "user_id", user.id
            ).execute()

        history = "\n".join(
            f'{m["role"]}: {m["content"]}'
            for m in st.session_state.messages
        )

        language_instruction = (
            "回答は英語にしてください。"
            if settings["language"] == "英語"
            else "回答は日本語にしてください。"
        )

        style_instructions = {
            "標準": "回答は分かりやすく、適度な詳しさにしてください。",
            "簡潔": "回答は短く、要点を中心にしてください。",
            "詳しい": "回答は詳しく、理由や具体例も含めて説明してください。"
        }
        prompt_settings = (
            language_instruction
            + "\n"
            + style_instructions[settings["response_style"]]
        )

        with st.spinner("GMAが考え中..."):
            if image_bytes and image_mime:
                image_client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
                answer_response = image_client.models.generate_content(
                    model=CHAT_MODEL,
                    contents=[
                        SYSTEM_PROMPT + "\n" + prompt_settings + "\n会話履歴:\n" + history,
                        types.Part.from_bytes(data=image_bytes, mime_type=image_mime)
                    ]
                )
                answer = answer_response.text or "画像を読み取れませんでした。"
            else:
                api_response = requests.post(
                    "https://gma-api-3oq8.onrender.com/v1/chat",
                    headers={
                        "X-GMA-API-Key": st.secrets["GMA_API_KEY"]
                    },
                    json={
                        "message": (
                            SYSTEM_PROMPT
                            + "\n\n"
                            + prompt_settings
                            + "\n\n"
                            + history
                        )
                    },
                    timeout=120
                )

                api_response.raise_for_status()

                answer = api_response.json().get(
                    "reply",
                    "回答を取得できませんでした。"
                )
        

        sb.table("gma_chat_history").insert({
            "user_id": user.id,
            "conversation_id": conversation_id,
            "role": "assistant",
            "content": answer
        }).execute()

        quota_committed = True

        st.session_state.messages.append({
            "role": "assistant",
            "content": answer
        })

        st.session_state.last_map = None
        st.session_state.last_route = None

        if is_map_request(prompt):

            region = st.session_state.search_region
            origin = st.session_state.route_origin

            with st.spinner("場所を検索中..."):

                places = search_places(
                    prompt,
                    region
                )

            if places:

                st.session_state.last_map = places

                if origin and any(
                    word in prompt
                    for word in [
                        "ルート",
                        "行き方",
                        "道順"
                    ]
                ):

                    st.session_state.last_route = search_route(
                        origin,
                        places[0]["address"]
                    )

    except Exception as e:
        if not quota_committed:
            try:
                refund_chat_message()
            except Exception:
                pass
        st.error(f"チャットエラー: {e}")

    st.rerun()


# ==================================================
# サイドバー
# ==================================================

st.sidebar.title("🎮 GMA")
st.sidebar.caption("GAME MASTER AI")

st.sidebar.success("ログイン中")
st.sidebar.caption(user.email)

# チャットの日次利用状況
try:
    chat_usage = get_chat_usage()
    st.sidebar.markdown("### 💬 チャット利用状況")
    if chat_usage.get("plan") == "pro":
        st.sidebar.caption("PRO：無制限")
    else:
        st.sidebar.progress(
            min(chat_usage.get("used", 0) / 1000, 1.0)
        )
        st.sidebar.caption(
            f'FREE：残り {chat_usage.get("remaining", 0):,} / 1,000 通'
        )
except Exception:
    st.sidebar.caption("チャット利用状況：SQL設定後に表示")

# Image Studioの日次利用状況（SQL適用後に表示）
try:
    image_usage = get_image_usage()
    st.sidebar.markdown("### 🖼️ Image Studio")
    st.sidebar.progress(
        min(
            image_usage.get("used", 0) / max(image_usage.get("limit", 1), 1),
            1.0
        )
    )
    st.sidebar.caption(
        f'{str(image_usage.get("plan", "free")).upper()}  '
        f'残り {image_usage.get("remaining", 0)} / {image_usage.get("limit", 5)} 回'
    )
except Exception:
    st.sidebar.caption("Image Studioの利用状況：SQL設定後に表示")

if st.session_state.get("gma_mail_last_result") is True:
    st.sidebar.success("GMA Shieldのメール通知を送信しました。")
    st.session_state["gma_mail_last_result"] = None
elif st.session_state.get("gma_mail_last_result") is False:
    st.sidebar.error("GMA Shieldのメール通知に失敗しました。エラー: " + st.session_state.get("gma_mail_last_error", "原因不明"))
    st.session_state["gma_mail_last_result"] = None

st.sidebar.divider()

if st.sidebar.button(
    "🏠 ホーム",
    use_container_width=True
):

    st.session_state.active_conversation_id = None
    st.session_state.messages = []
    st.session_state.history_loaded = False
    st.session_state.voice_open = False
    st.session_state.settings_open = False

    st.rerun()


if st.sidebar.button(
    "⚙️ 設定",
    use_container_width=True
):

    st.session_state.settings_open = True
    st.rerun()

if is_gma_admin:
    if st.sidebar.button(
        "🛡️ 管理者メニュー",
        use_container_width=True,
        key="open_gma_admin_menu"
    ):
        st.session_state.admin_menu_open = True
        st.rerun()


st.sidebar.divider()
st.sidebar.subheader("🗺️ 地図設定")

st.sidebar.text_input(
    "検索する地域",
    placeholder="例：出雲市",
    key="search_region"
)

st.sidebar.text_input(
    "ルートの出発地",
    placeholder="例：出雲市駅",
    key="route_origin"
)

st.sidebar.divider()

if st.sidebar.button(
    "＋ 新しい会話",
    use_container_width=True
):

    try:
        create_conversation()
        st.rerun()

    except Exception as e:
        st.sidebar.error(f"作成エラー: {e}")


st.sidebar.divider()
st.sidebar.subheader("💬 会話一覧")

try:

    conversations = (
        sb.table("gma_conversations")
        .select("id, title, created_at")
        .eq("user_id", user.id)
        .order("created_at", desc=True)
        .execute()
    ).data

    for conv in conversations:

        conv_id = str(conv["id"])

        if st.sidebar.button(
            conv["title"],
            key=f"conversation_{conv_id}",
            use_container_width=True
        ):

            st.session_state.active_conversation_id = conv_id
            st.session_state.messages = []
            st.session_state.history_loaded = False
            st.session_state.voice_open = False
            st.session_state.last_map = None
            st.session_state.last_route = None

            st.rerun()

except Exception as e:
    st.sidebar.error(f"会話一覧エラー: {e}")


st.sidebar.divider()

if st.sidebar.button(
    "ログアウト",
    use_container_width=True
):

    try:
        sb.auth.sign_out()

    finally:

        clear_auth_cookies()

        st.session_state.user = None
        st.session_state.messages = []
        st.session_state.active_conversation_id = None
        st.session_state.history_loaded = False
        st.session_state.settings_loaded = False
        st.session_state.settings_open = False

        st.session_state.pop("sb", None)

        st.rerun()


# ==================================================
# 設定画面を表示
# ==================================================

if st.session_state.settings_open:
    render_settings()
    st.stop()

if st.session_state.get("admin_menu_open"):
    if not is_gma_admin:
        st.session_state.admin_menu_open = False
        st.error("管理者権限を確認できませんでした。")
        st.stop()

    st.title("🛡️ GMA 管理者ダッシュボード")
    st.caption("Supabaseで管理者として確認されたアカウント")
    st.success("管理者認証 OK")

    overview_tab, users_tab, security_tab = st.tabs([
        "📊 概要", "👥 管理者", "🛡️ セキュリティ"
    ])

    with overview_tab:
        st.subheader("GMA 利用状況")
        metric_cols = st.columns(3)
        for col, table_name, label in [
            (metric_cols[0], "gma_conversations", "会話数"),
            (metric_cols[1], "gma_chat_history", "メッセージ数"),
            (metric_cols[2], "gma_admins", "管理者数")
        ]:
            try:
                result = sb.table(table_name).select("*", count="exact").limit(1).execute()
                col.metric(label, result.count if result.count is not None else "取得不可")
            except Exception:
                col.metric(label, "取得不可")

        st.divider()
        st.subheader("最近の会話")
        try:
            recent_conversations = (
                sb.table("gma_conversations")
                .select("title, created_at")
                .order("created_at", desc=True)
                .limit(10)
                .execute()
            ).data or []
            if recent_conversations:
                st.dataframe(pd.DataFrame(recent_conversations), use_container_width=True, hide_index=True)
            else:
                st.info("まだ会話データはありません。")
        except Exception:
            st.warning("会話データを取得できません。テーブル権限を確認してください。")

    with users_tab:
        st.subheader("管理者アカウント")
        st.caption("ここには管理者として登録されたアカウントのみ表示します。")
        try:
            admin_list = (
                sb.table("gma_admins")
                .select("user_id, created_at")
                .order("created_at", desc=True)
                .execute()
            ).data or []
            if admin_list:
                st.dataframe(pd.DataFrame(admin_list), use_container_width=True, hide_index=True)
            else:
                st.info("管理者はまだ登録されていません。")
        except Exception:
            st.warning("管理者一覧を取得できません。")

    with security_tab:
        st.subheader("GMA Shield")
        st.metric("セキュリティイベント記録", "有効")
        st.metric("メール通知", "5回以上の失敗後にログイン成功した場合")
        st.metric("管理者による一時アカウント制限", "利用可能（追加SQL実行後）")
        st.metric("IP制限", "未設定：信頼できる接続元IPの取得が必要")
        st.caption("パスワード・認証トークン・IPアドレスはこの画面に表示しません。")

        st.subheader("アカウントの一時制限")
        st.caption("対象ユーザーのSupabase UIDを入力してください。自分自身への制限はできません。")
        restriction_uid = st.text_input("対象ユーザー UID", key="shield_restriction_uid")
        restriction_minutes = st.number_input("制限時間（分）", min_value=1, max_value=1440, value=30, step=5, key="shield_restriction_minutes")
        restriction_reason = st.text_input("制限理由", key="shield_restriction_reason")
        if st.button("⛔ 一時制限を設定", key="shield_set_restriction"):
            try:
                import uuid
                uuid.UUID(restriction_uid.strip())
                sb.rpc("gma_admin_set_restriction", {
                    "p_user_id": restriction_uid.strip(),
                    "p_minutes": int(restriction_minutes),
                    "p_reason": restriction_reason.strip()
                }).execute()
                st.success("一時制限を設定しました。")
                st.rerun()
            except Exception as exc:
                st.error("設定できませんでした。UID・理由・追加SQLの実行状況を確認してください。（" + type(exc).__name__ + "）")

        st.subheader("現在の一時制限")
        try:
            restrictions = (
                sb.table("gma_account_restrictions")
                .select("user_id, reason, expires_at, created_at")
                .order("expires_at", desc=True)
                .limit(50)
                .execute()
            ).data or []
            if restrictions:
                st.dataframe(pd.DataFrame(restrictions), use_container_width=True, hide_index=True)
                clear_uid = st.text_input("解除するユーザー UID", key="shield_clear_uid")
                if st.button("🔓 一時制限を解除", key="shield_clear_restriction"):
                    import uuid
                    uuid.UUID(clear_uid.strip())
                    sb.rpc("gma_admin_clear_restriction", {
                        "p_user_id": clear_uid.strip()
                    }).execute()
                    st.success("一時制限を解除しました。")
                    st.rerun()
            else:
                st.info("現在、一時制限中のアカウントはありません。")
        except Exception as exc:
            st.warning("制限一覧を取得できません。追加SQLをSupabase SQL Editorで実行してください。（" + type(exc).__name__ + "）")

        st.subheader("最近のセキュリティイベント")
        try:
            events = (
                sb.table("gma_security_events")
                .select("created_at, event_type, severity, description, user_id")
                .order("created_at", desc=True)
                .limit(50)
                .execute()
            ).data or []
            if events:
                st.dataframe(pd.DataFrame(events), use_container_width=True, hide_index=True)
            else:
                st.info("まだイベントはありません。")
        except Exception:
            st.warning("イベント記録テーブルが未作成、または読み取り権限がありません。下のSQLをSupabase SQL Editorで実行してください。")

        st.warning(
            "IP制限はまだ有効ではありません。Streamlitの未検証ヘッダーをIPとして信用すると偽装や誤ブロックの危険があるため、"
            "Cloudflare等の信頼できるエッジでIPを検証する構成が必要です。"
            "また、アカウントの一時制限はGMAアプリへのアクセス制限であり、Supabase Auth自体の停止ではありません。"
        )

    if st.button("🏠 ホームに戻る", use_container_width=True):
        st.session_state.admin_menu_open = False
        st.rerun()
    st.stop()


# ==================================================
# ホーム画面
# ==================================================

conversation_id = st.session_state.active_conversation_id

if conversation_id is None:

    st.image("assets/gma_logo.svg", width=150)

    st.markdown("""
    <div class="hero">

        <h1 class="hero-logo">GMA</h1>

        <p class="hero-sub">
            GAME MASTER AI
        </p>

        <h2>
            こんにちは！
        </h2>

        <p class="hero-text">
            今日は何をしようかな？ 🚀
        </p>

        <p>
            ゲーム・勉強・開発・日常会話。
            GMAがあなたをサポートします。
        </p>

    </div>
    """, unsafe_allow_html=True)

    st.markdown("""
    <div class="banner">

        <h2>
            ✨ GMAと一緒に、もっと楽しい毎日を！
        </h2>

        <p>
            ゲーム制作も、プログラミングも、
            なんでもおまかせ！
        </p>

    </div>
    """, unsafe_allow_html=True)

    st.subheader("🚀 クイックスタート")

    col1, col2 = st.columns(2)

    with col1:

        st.markdown("""
        <div class="feature">
            <h3>💬 新しい会話</h3>
            <p>AIと自由に話そう</p>
        </div>
        """, unsafe_allow_html=True)

        if st.button(
            "チャットを始める",
            key="home_chat",
            use_container_width=True
        ):

            create_conversation()
            st.rerun()

        st.markdown("""
        <div class="feature">
            <h3>🕹️ コード作成</h3>
            <p>Python・Robloxなどの開発をサポート</p>
        </div>
        """, unsafe_allow_html=True)

        if st.button(
            "ゲーム制作を始める",
            key="home_game",
            use_container_width=True
        ):

            create_conversation()

            st.session_state.pending_prompt = (
                "ゲーム制作を始めたい！初心者にも分かりやすく手伝って！"
            )

            st.rerun()

        st.markdown("""
        <div class="feature">
            <h3>🗺️ マップ検索</h3>
            <p>場所やルートを探そう</p>
        </div>
        """, unsafe_allow_html=True)

        if st.button(
            "マップ検索を始める",
            key="home_map",
            use_container_width=True
        ):

            create_conversation()

            st.session_state.pending_prompt = (
                "場所やルートを検索したい。"
            )

            st.rerun()

    with col2:

        st.markdown("""
        <div class="feature">
            <h3>🎙️ 音声通話</h3>
            <p>GMAとリアルタイムで話そう</p>
        </div>
        """, unsafe_allow_html=True)

        if st.button(
            "音声通話を始める",
            key="home_voice",
            use_container_width=True
        ):

            create_conversation()
            st.session_state.voice_open = True
            st.rerun()

        st.markdown("""
        <div class="feature">
            <h3>🕘 最近の会話</h3>
            <p>過去の会話を確認しよう</p>
        </div>
        """, unsafe_allow_html=True)

        try:

            recent = (
                sb.table("gma_conversations")
                .select("id, title, created_at")
                .eq("user_id", user.id)
                .order("created_at", desc=True)
                .limit(5)
                .execute()
            ).data

            if recent:

                for conv in recent:

                    conv_id = str(conv["id"])

                    if st.button(
                        "💬 " + conv["title"],
                        key="home_recent_" + conv_id,
                        use_container_width=True
                    ):

                        st.session_state.active_conversation_id = conv_id
                        st.session_state.messages = []
                        st.session_state.history_loaded = False
                        st.session_state.voice_open = False

                        st.rerun()

            else:
                st.caption("まだ会話はありません。")

        except Exception as e:
            st.error(f"会話の読み込みエラー: {e}")

        st.markdown("""
        <div class="feature">
            <h3>⚙️ 設定</h3>
            <p>GMAの見た目やAIの動作を変更しよう</p>
        </div>
        """, unsafe_allow_html=True)

        if st.button(
            "設定を開く",
            key="home_settings",
            use_container_width=True
        ):

            st.session_state.settings_open = True
            st.rerun()

    st.divider()

    st.caption(
        "GMA - Your Game Creation & Life Partner"
    )


                    
# ==================================================
# チャット画面
# ==================================================

else:

    if not st.session_state.history_loaded:

        try:

            result = (
                sb.table("gma_chat_history")
                .select("role, content")
                .eq("user_id", user.id)
                .eq("conversation_id", conversation_id)
                .order("created_at")
                .execute()
            )

            st.session_state.messages = result.data
            st.session_state.history_loaded = True

        except Exception as e:

            st.error(f"履歴読み込みエラー: {e}")
            st.stop()

    st.image("assets/gma_logo.svg", width=110)
    st.title("GMA")
    st.caption("Your Game Creation & Life Partner")

    if st.button("🏠 ホームに戻る"):

        st.session_state.active_conversation_id = None
        st.session_state.messages = []
        st.session_state.history_loaded = False
        st.session_state.voice_open = False

        st.rerun()

    # メッセージ履歴

    for message in st.session_state.messages:

        with st.chat_message(message["role"]):
            st.write(message["content"])

    # 地図表示

    places = st.session_state.last_map

    if places:

        st.divider()
        st.subheader("🗺️ 検索した場所")

        map_data = pd.DataFrame([
            {
                "lat": p["lat"],
                "lon": p["lon"]
            }
            for p in places
        ])

        st.map(map_data)

        for i, place in enumerate(
            places,
            start=1
        ):

            st.markdown(
                f"**{i}. {place['name']}**"
            )

            st.caption(
                place["address"]
            )

        route = st.session_state.last_route

        if route:

            st.success(
                f"🚗 距離：約{route['distance']:.1f} km"
                f" / 所要時間：約{route['duration']:.0f} 分"
            )

            maps_url = (
                "https://www.google.com/maps/dir/"
                + quote(route["start"])
                + "/"
                + quote(route["destination"])
            )

            st.markdown(
                f"[Googleマップでルートを開く]({maps_url})"
            )

    # 音声通話

    st.divider()

    if not st.session_state.voice_open:

        if st.button(
            "🎤 音声通話を開く",
            use_container_width=True
        ):

            st.session_state.voice_open = True
            st.rerun()

    else:

        st.subheader(
            "🎙️ GMA リアルタイム音声通話"
        )

        if st.button("✖ 音声画面を閉じる"):

            st.session_state.voice_open = False

            st.session_state.pop(
                "gma_live_token",
                None
            )

            st.rerun()

        if "gma_live_token" not in st.session_state:

            try:

                with st.spinner(
                    "通話用の一時トークンを準備中..."
                ):

                    st.session_state.gma_live_token = (
                        create_live_token()
                    )

            except Exception as e:

                st.error(f"通話準備エラー: {e}")

                st.info(
                    "Gemini Live APIの利用可否・APIキー・モデル対応を確認してね。"
                )

                st.stop()

        st.caption(
            "通話開始を押してマイクを許可してね。"
        )

        render_live_voice(
            st.session_state.gma_live_token,
            st.session_state.settings
        )

    # ホームからの初回メッセージ

    pending = st.session_state.pop(
        "pending_prompt",
        None
    )

    if pending:
        send_message(pending)

    # ==================================================
    # 📎 添付パネル（入力欄の＋ボタンから開く）
    # ==================================================

    if st.session_state.get("gma_show_attach", False):
        with st.container(border=True):
            st.caption("画像を追加")
            if "gma_attach_mode" not in st.session_state:
                st.session_state["gma_attach_mode"] = None

            file_col, photo_col, camera_col = st.columns(3)
            with file_col:
                if st.button("📁 ファイル", key="gma_pick_file", use_container_width=True):
                    st.session_state["gma_attach_mode"] = "file"
                    st.rerun()
            with photo_col:
                if st.button("🖼️ 写真", key="gma_pick_photo", use_container_width=True):
                    st.session_state["gma_attach_mode"] = "photo"
                    st.rerun()
            with camera_col:
                if st.button("📷 カメラ", key="gma_open_camera", use_container_width=True):
                    st.session_state["gma_attach_mode"] = "camera"
                    st.rerun()

            selected_image = None
            if st.session_state.get("gma_attach_mode") in ("file", "photo"):
                picker_label = "ファイルを選択" if st.session_state["gma_attach_mode"] == "file" else "写真を選択"
                selected_image = st.file_uploader(
                    picker_label,
                    type=["png", "jpg", "jpeg", "webp"],
                    key="gma_image_upload"
                )
            elif st.session_state.get("gma_attach_mode") == "camera":
                selected_image = st.camera_input(
                    "カメラを起動（ブラウザからカメラの使用を許可してね）",
                    key="gma_camera"
                )

            if selected_image:
                st.session_state["gma_pending_image_bytes"] = selected_image.getvalue()
                st.session_state["gma_pending_image_mime"] = selected_image.type
                st.image(selected_image, caption="送信する画像", use_container_width=True)
                st.caption("画像を添付しました。下のいつもの入力欄に文章を入力して「↑」で送信できます。")

    # ==================================================
    # ChatGPT風コンポーザー：＋ / 入力 / マイク / 送信
    # ==================================================

    def _save_gma_draft():
        st.session_state["gma_pending_send"] = st.session_state.get("gma_chat_draft", "")
        st.session_state["gma_chat_draft"] = ""

    plus_col, input_col, mic_col, send_col = st.columns([0.07, 0.69, 0.11, 0.13], vertical_alignment="center")

    with plus_col:
        if st.button("＋", key="gma_composer_plus", help="画像を添付"):
            st.session_state["gma_show_attach"] = not st.session_state.get("gma_show_attach", False)
            st.rerun()

    with input_col:
        st.text_input(
            "メッセージ",
            placeholder="GMAにメッセージを送る",
            label_visibility="collapsed",
            key="gma_chat_draft"
        )

    with mic_col:
        if st.button("🎙️", key="gma_composer_mic", help="音声通話を開く"):
            st.session_state.voice_open = True
            st.rerun()

    with send_col:
        st.button("↑", key="gma_composer_send", help="送信", on_click=_save_gma_draft, use_container_width=True)

    pending_chat = st.session_state.pop("gma_pending_send", "")
    pending_image_bytes = st.session_state.pop("gma_pending_image_bytes", None)
    pending_image_mime = st.session_state.pop("gma_pending_image_mime", None)
    if (pending_chat and pending_chat.strip()) or pending_image_bytes:
        message_text = pending_chat.strip() or "この画像について教えて！"
        if pending_image_bytes:
            message_text += " [画像を添付]"
        send_message(message_text, pending_image_bytes, pending_image_mime)

    st.markdown("""
    <style>
    /* The plus, text field, microphone and send button share ONE capsule. */
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) {
        display: flex !important;
        align-items: center !important;
        flex-wrap: nowrap !important;
        gap: 4px !important;
        background: #ffffff !important;
        border: 1px solid #e5e5e5 !important;
        border-radius: 999px !important;
        padding: 6px 8px !important;
        min-height: 58px !important;
        box-sizing: border-box !important;
    }
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) [data-testid="column"] {
        min-width: 0 !important;
        display: flex !important;
        justify-content: center !important;
        align-items: center !important;
    }
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) [data-testid="stTextInput"] {
        width: 100% !important;
    }
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) [data-testid="column"],
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) [data-testid="column"] > div,
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) [data-testid="stTextInput"],
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) [data-testid="stTextInput"] > div,
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) [data-baseweb="input"],
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) [data-baseweb="input"] > div,
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) [data-testid="stTextInput"] input {
        background: #ffffff !important;
        color: #111111 !important;
        -webkit-text-fill-color: #111111 !important;
        border: 0 !important;
        box-shadow: none !important;
    }
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) input::placeholder {
        color: #777777 !important;
        -webkit-text-fill-color: #777777 !important;
    }
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) button {
        background: transparent !important;
        color: #111111 !important;
        border: 0 !important;
        box-shadow: none !important;
        min-height: 42px !important;
        width: 42px !important;
        min-width: 42px !important;
        height: 42px !important;
        padding: 0 !important;
        border-radius: 50% !important;
    }
    div[data-testid="stHorizontalBlock"]:has([data-testid="stTextInput"]) [data-testid="column"]:last-child button {
        background: #ffffff !important;
        color: #111111 !important;
    }
    </style>
    """, unsafe_allow_html=True)