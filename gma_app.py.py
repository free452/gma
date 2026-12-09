
import streamlit as st
import time
from google import genai
from supabase import create_client

st.set_page_config(
    page_title="GMA - Game Master AI",
    page_icon="🎮",
    layout="wide"
)

# -------------------------
# Supabase（ユーザーごとのセッション）
# -------------------------

if "sb" not in st.session_state:
    st.session_state.sb = create_client(
        st.secrets["SUPABASE_URL"],
        st.secrets["SUPABASE_KEY"]
    )

sb = st.session_state.sb

# -------------------------
# セッション初期化
# -------------------------

defaults = {
    "user": None,
    "messages": [],
    "active_conversation_id": None,
    "history_loaded": False
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value

# -------------------------
# ログイン画面
# -------------------------

if st.session_state.user is None:

    st.title("🎮 GMA")
    st.caption("Your Game Master AI")

    tab1, tab2 = st.tabs(["ログイン", "新規登録"])

    with tab1:
        email = st.text_input("メールアドレス")
        password = st.text_input(
            "パスワード",
            type="password"
        )

        if st.button("ログイン", use_container_width=True):
            try:
                result = sb.auth.sign_in_with_password({
                    "email": email,
                    "password": password
                })

                st.session_state.user = result.user
                st.session_state.messages = []
                st.session_state.active_conversation_id = None
                st.session_state.history_loaded = False

                st.rerun()

            except Exception as e:
                st.error(f"ログインエラー: {e}")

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
                        st.rerun()
                    else:
                        st.success(
                            "登録完了！メール認証が必要な場合は確認してね。"
                        )

                except Exception as e:
                    st.error(f"登録エラー: {e}")

    st.stop()

# -------------------------
# ログイン中
# -------------------------

user = st.session_state.user

# -------------------------
# AIの基本設定
# -------------------------

SYSTEM_PROMPT = """
あなたはGMAという万能AIアシスタントです。

ユーザーの話題に合わせて、自動的に対応を変えてください。

対応できる分野：
・ゲーム制作
・Roblox開発
・Pythonプログラミング
・エラー修正
・恋愛相談
・人間関係の相談
・勉強
・日常会話
・アイデア出し

重要なルール：
1. ユーザーにモード選択をさせない。
2. 会話の内容から最適な専門性で回答する。
3. 初心者にも分かりやすく説明する。
4. 必要な場合は一つずつ手順を教える。
5. 恋愛相談では相手の気持ちを決めつけない。
6. 分からないことは正直に伝える。
7. 過去の会話内容を踏まえて自然に返答する。
8. 日本語で親しみやすく話す。
"""

# -------------------------
# 会話作成
# -------------------------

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

# -------------------------
# サイドバー
# -------------------------

st.sidebar.title("🎮 GMA")

st.sidebar.success("ログイン中")
st.sidebar.caption(user.email)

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
            st.rerun()

except Exception as e:
    st.sidebar.error(f"会話一覧エラー: {e}")

st.sidebar.divider()

if st.sidebar.button("ログアウト", use_container_width=True):
    try:
        sb.auth.sign_out()
    finally:
        st.session_state.user = None
        st.session_state.messages = []
        st.session_state.active_conversation_id = None
        st.session_state.history_loaded = False
        st.session_state.pop("sb", None)
        st.rerun()

# -------------------------
# メイン画面
# -------------------------

st.title("🎮 GMA")
st.caption("Your Game Creation & Life Partner")

conversation_id = st.session_state.active_conversation_id

if conversation_id is None:

    st.info("左側の「＋ 新しい会話」から始めよう！")

else:

    # -------------------------
    # 履歴読み込み
    # -------------------------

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

    # -------------------------
    # 過去の会話表示
    # -------------------------

    for message in st.session_state.messages:

        with st.chat_message(message["role"]):
            st.write(message["content"])

    # -------------------------
    # チャット
    # -------------------------

    prompt = st.chat_input("GMAに話しかけよう！")

    if prompt:

        previous_count = len(st.session_state.messages)

        st.session_state.messages.append({
            "role": "user",
            "content": prompt
        })

        with st.chat_message("user"):
            st.write(prompt)

        try:

            sb.table("gma_chat_history").insert({
                "user_id": user.id,
                "conversation_id": conversation_id,
                "role": "user",
                "content": prompt
            }).execute()

            # 最初のメッセージをタイトルにする
            if previous_count == 0:

                title = prompt.replace("\n", " ")[:30]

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

            client = genai.Client(
                api_key=st.secrets["GEMINI_API_KEY"]
            )

            with st.spinner("GMAが考え中..."):

                response = None

                for attempt in range(3):
                    try:
                        response = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=SYSTEM_PROMPT + "\n\n" + history
                        )
                        break

                    except Exception:
                        if attempt == 2:
                            raise

                        time.sleep(2 * (attempt + 1))

            answer = (
                response.text
                or "回答を取得できませんでした。"
            )

            sb.table("gma_chat_history").insert({
                "user_id": user.id,
                "conversation_id": conversation_id,
                "role": "assistant",
                "content": answer
            }).execute()

            st.session_state.messages.append({
                "role": "assistant",
                "content": answer
            })

            with st.chat_message("assistant"):
                st.write(answer)

            st.rerun()

        except Exception as e:
            st.error(f"チャットエラー: {e}")
