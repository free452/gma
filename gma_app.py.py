
import streamlit as st
import time
from google import genai
from supabase import create_client

st.set_page_config(
    page_title="GMA - Game Master AI",
    page_icon="🎮"
)

st.title("🎮 GMA - Game Master AI")
st.caption("Your Game Creation Partner")

# Supabase接続
@st.cache_resource
def get_supabase():
    return create_client(
        st.secrets["SUPABASE_URL"],
        st.secrets["SUPABASE_KEY"]
    )

try:
    sb = get_supabase()
except Exception as e:
    st.error(f"Supabase接続エラー: {e}")
    st.stop()

# セッション初期化
if "user" not in st.session_state:
    st.session_state.user = None

if "messages" not in st.session_state:
    st.session_state.messages = []

if "history_loaded" not in st.session_state:
    st.session_state.history_loaded = False

# ログイン画面
if st.session_state.user is None:
    st.subheader("🔐 GMAアカウント")

    tab1, tab2 = st.tabs(["ログイン", "新規登録"])

    with tab1:
        email = st.text_input("メールアドレス")
        password = st.text_input("パスワード", type="password")

        if st.button("ログイン", use_container_width=True):
            try:
                result = sb.auth.sign_in_with_password({
                    "email": email,
                    "password": password
                })

                st.session_state.user = result.user
                st.session_state.messages = []
                st.session_state.history_loaded = False
                st.rerun()

            except Exception as e:
                st.error(f"ログインエラー: {e}")

    with tab2:
        new_email = st.text_input("メールアドレス", key="signup_email")
        new_password = st.text_input(
            "パスワード（6文字以上）",
            type="password",
            key="signup_password"
        )

        if st.button("アカウント作成", use_container_width=True):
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
                        st.session_state.messages = []
                        st.session_state.history_loaded = False
                        st.rerun()
                    else:
                        st.success(
                            "登録しました！メールを確認して認証してね。"
                        )

                except Exception as e:
                    st.error(f"登録エラー: {e}")

    st.stop()

# ログイン中
user = st.session_state.user

st.sidebar.success("ログイン中")
st.sidebar.write(user.email)

if st.sidebar.button("ログアウト"):
    try:
        sb.auth.sign_out()
    finally:
        st.session_state.user = None
        st.session_state.messages = []
        st.session_state.history_loaded = False
        st.rerun()

# 履歴読み込み
if not st.session_state.history_loaded:
    try:
        result = (
            sb.table("gma_chat_history")
            .select("role, content")
            .eq("user_id", user.id)
            .order("created_at")
            .execute()
        )

        st.session_state.messages = result.data
        st.session_state.history_loaded = True

    except Exception as e:
        st.error(f"履歴読み込みエラー: {e}")
        st.stop()

# モード
mode = st.selectbox(
    "モードを選択",
    ["🎮 ゲーム制作", "💬 普通のチャット", "🤖 おまかせ"]
)

instructions = {
    "🎮 ゲーム制作":
        "あなたは優秀なゲーム制作AIです。初心者にも分かりやすく教えてください。",
    "💬 普通のチャット":
        "あなたは親切で賢い会話AIです。",
    "🤖 おまかせ":
        "質問に合わせて最適な回答をしてください。"
}

# 過去の会話
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.write(message["content"])

# チャット
prompt = st.chat_input("GMAに話しかけよう！")

if prompt:
    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })

    with st.chat_message("user"):
        st.write(prompt)

    try:
        sb.table("gma_chat_history").insert({
            "user_id": user.id,
            "role": "user",
            "content": prompt
        }).execute()

        history = "\n".join(
            f'{m["role"]}: {m["content"]}'
            for m in st.session_state.messages
        )

        client = genai.Client(
            api_key=st.secrets["GEMINI_API_KEY"]
        )

        with st.spinner("GMAが考え中..."):
            response = None

            for attempt in range(3):
                try:
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=instructions[mode] + "\n" + history
                    )
                    break
                except Exception:
                    if attempt == 2:
                        raise
                    time.sleep(2 * (attempt + 1))

        answer = response.text or "回答を取得できませんでした。"

        sb.table("gma_chat_history").insert({
            "user_id": user.id,
            "role": "assistant",
            "content": answer
        }).execute()

        st.session_state.messages.append({
            "role": "assistant",
            "content": answer
        })

        with st.chat_message("assistant"):
            st.write(answer)

    except Exception as e:
        st.error(f"チャットエラー: {e}")
