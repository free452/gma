
import streamlit as st
import time
import re
import hashlib
import requests
import pandas as pd

from urllib.parse import quote
from geopy.geocoders import Nominatim
from google import genai
from google.genai import types
from supabase import create_client

# -------------------------
# ページ設定
# -------------------------

st.set_page_config(
    page_title="GMA - Game Master AI",
    page_icon="🎮",
    layout="wide"
)

# -------------------------
# Supabase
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
    "history_loaded": False,
    "last_audio_hash": None,
    "last_map": None,
    "last_speech": None
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value

# -------------------------
# AIクライアント
# -------------------------

def get_ai_client():
    return genai.Client(
        api_key=st.secrets["GEMINI_API_KEY"]
    )


MODEL = "gemini-3.8-flash"
TTS_MODEL = "gemini-3.8-flash-tts"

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
7. 実際に検索していない場所や情報を事実のように作らない。
8. 場所を探す場合、ユーザーの希望する地域を確認する。
"""

# -------------------------
# 地図検索
# OpenStreetMap Nominatim
# -------------------------

def is_map_request(text):
    keywords = [
        "近く", "場所", "地図", "カフェ",
        "レストラン", "店を探", "お店を探",
        "行きたい", "観光", "ホテル",
        "駅", "住所", "ルート", "行き方",
        "道順", "どこにある"
    ]

    return any(word in text for word in keywords)


def search_places(query, region=""):
    geolocator = Nominatim(
        user_agent="GMA_Game_Master_AI"
    )

    query = re.sub(
        r"近くの|周辺の|探して|教えて|行きたい|を探す|を教えて|までの行き方",
        "",
        query
    ).strip()

    if region:
        query = query + " " + region

    if not query:
        return []

    results = geolocator.geocode(
        query,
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
        params={
            "overview": "false",
            "steps": "false"
        },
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


# -------------------------
# 音声入力：文字起こし
# -------------------------

def transcribe_audio(audio_bytes):
    client = get_ai_client()

    response = client.models.generate_content(
        model=MODEL,
        contents=[
            types.Part.from_bytes(
                data=audio_bytes,
                mime_type="audio/wav"
            ),
            "この音声の内容を日本語で文字起こししてください。"
            "説明や補足は加えず、話した内容だけを返してください。"
        ]
    )

    return response.text.strip()


# -------------------------
# 音声出力：読み上げ
# -------------------------

def generate_speech(text):
    client = get_ai_client()

    response = client.models.generate_content(
        model=TTS_MODEL,
        contents=text,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name="Aoede"
                    )
                )
            )
        )
    )

    for part in response.parts:
        if part.inline_data:
            return part.inline_data.data

    return None


# -------------------------
# AIにメッセージを送信
# -------------------------

def send_message(prompt):

    conversation_id = st.session_state.active_conversation_id

    if not conversation_id:
        st.error("先に新しい会話を作成してください。")
        return

    previous_count = len(st.session_state.messages)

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

        client = get_ai_client()

        with st.spinner("GMAが考え中..."):
            response = client.models.generate_content(
                model=MODEL,
                contents=SYSTEM_PROMPT + "\n\n" + history
            )

        answer = response.text or "回答を取得できませんでした。"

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

        # -------------------------
        # 地図検索
        # -------------------------

        st.session_state.last_map = None

        if is_map_request(prompt):

            region = st.session_state.get("search_region", "")
            origin = st.session_state.get("route_origin", "")

            with st.spinner("場所を検索中..."):
                places = search_places(prompt, region)

            if places:
                st.session_state.last_map = places

                # ルート検索
                route_words = [
                    "ルート", "行き方", "道順",
                    "まで行きたい", "までの道"
                ]

                if any(word in prompt for word in route_words):
                    if origin:
                        route = search_route(
                            origin,
                            places[0]["address"]
                        )

                        if route:
                            st.session_state.last_route = route
                        else:
                            st.session_state.last_route = None
                    else:
                        st.session_state.last_route = None
                else:
                    st.session_state.last_route = None

            else:
                st.session_state.last_map = None

        # -------------------------
        # 音声読み上げ
        # -------------------------

        st.session_state.last_speech = None

        if st.session_state.get("voice_enabled", False):
            with st.spinner("GMAが音声を準備中..."):
                st.session_state.last_speech = generate_speech(answer)

    except Exception as e:
        st.error(f"チャットエラー: {e}")

    st.rerun()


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

st.sidebar.title("🎮 GMA")
st.sidebar.success("ログイン中")
st.sidebar.caption(user.email)

# -------------------------
# 地図設定
# -------------------------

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

# -------------------------
# 音声設定
# -------------------------

st.sidebar.divider()
st.sidebar.subheader("🎙️ 音声設定")

st.sidebar.checkbox(
    "返事を音声で読み上げる",
    value=False,
    key="voice_enabled"
)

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
    st.session_state.last_map = None
    st.session_state.last_speech = None


# -------------------------
# サイドバー：会話一覧
# -------------------------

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
            st.session_state.last_map = None
            st.session_state.last_speech = None
            st.rerun()

except Exception as e:
    st.sidebar.error(f"会話一覧エラー: {e}")


# -------------------------
# ログアウト
# -------------------------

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
    # 地図表示
    # -------------------------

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

        for i, place in enumerate(places, start=1):
            st.markdown(f"**{i}. {place['name']}**")
            st.caption(place["address"])

        # ルート案内
        route = st.session_state.get("last_route")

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

        else:
            st.caption(
                "ルート案内を使う場合は、左側に出発地を入力してね。"
            )

    # -------------------------
    # 音声再生
    # -------------------------

    if st.session_state.last_speech:
        st.divider()
        st.subheader("🔊 GMAの音声")
        st.audio(
            st.session_state.last_speech,
            format="audio/wav"
        )

    # -------------------------
    # テキスト入力
    # -------------------------

    prompt = st.chat_input("GMAに話しかけよう！")

    if prompt:
        send_message(prompt)

    # -------------------------
    # マイク入力
    # -------------------------

    st.divider()
    st.subheader("🎤 音声で話しかける")

    audio_value = st.audio_input(
        "マイクで録音する",
        sample_rate=16000,
        key="gma_audio_input"
    )

    if audio_value:

        audio_bytes = audio_value.getvalue()

        audio_hash = hashlib.sha256(
            audio_bytes
        ).hexdigest()

        if audio_hash != st.session_state.last_audio_hash:

            st.session_state.last_audio_hash = audio_hash

            try:
                with st.spinner("音声を文字に変換中..."):
                    recognized_text = transcribe_audio(
                        audio_bytes
                    )

                if recognized_text:
                    st.success("音声を認識したよ！")
                    st.write("認識した内容：", recognized_text)
                    send_message(recognized_text)
                else:
                    st.warning("音声を認識できなかったよ。")

            except Exception as e:
                st.error(f"音声認識エラー: {e}")
