
import time
import streamlit as st
from google import genai

st.set_page_config(
    page_title="GMA - Game Master AI",
    page_icon="🎮"
)

st.title("🎮 GMA - Game Master AI")
st.caption("Your Game Creation Partner")

mode = st.selectbox(
    "モードを選択",
    ["🎮 ゲーム制作", "💬 普通のチャット", "🤖 おまかせ"]
)

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.write(message["content"])

prompt = st.chat_input("GMAに話しかけよう！")

if prompt:
    st.session_state.messages.append(
        {"role": "user", "content": prompt}
    )

    with st.chat_message("user"):
        st.write(prompt)

    instructions = {
        "🎮 ゲーム制作": "あなたは優秀なゲーム制作AIです。初心者にも分かりやすく教えてください。",
        "💬 普通のチャット": "あなたは親切で賢い会話AIです。",
        "🤖 おまかせ": "質問に合わせて最適な回答をしてください。"
    }

    history = "\n".join(
        f'{m["role"]}: {m["content"]}'
        for m in st.session_state.messages
    )

    try:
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

    except Exception as e:
        answer = f"エラーが発生したよ: {e}"

    with st.chat_message("assistant"):
        st.write(answer)

    st.session_state.messages.append(
        {"role": "assistant", "content": answer}
    )

