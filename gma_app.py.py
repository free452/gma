
import streamlit as st
import requests
import pandas as pd
import json

from urllib.parse import quote
from geopy.geocoders import Nominatim
from google import genai
from supabase import create_client
import streamlit.components.v1 as components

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
    "voice_open": False,
    "last_map": None,
    "last_route": None,
    "search_region": "",
    "route_origin": ""
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value

# -------------------------
# AI設定
# -------------------------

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

# 元のモデル名を維持
CHAT_MODEL = "gemini-3.5-flash-lite"

# -------------------------
# GMA リアルタイム音声通話テスト版
# -------------------------

LIVE_MODEL = "gemini-3.8-live"


def create_live_token():
    api_key = st.secrets["GEMINI_API_KEY"]
    endpoint = "https://generativelanguage.googleapis.com/v1beta/auth_tokens"
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    payload = {
        "uses": 1,
        "expireTime": (now + timedelta(minutes=30)).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "newSessionExpireTime": (now + timedelta(minutes=1)).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "liveConnectConstraints": {
            "model": f"models/{LIVE_MODEL}",
            "config": {
                "responseModalities": ["AUDIO"],
                "systemInstruction": {
                    "parts": [{
                        "text": "あなたはGMAです。日本語で自然に、親しみやすく短めに会話してください。"
                    }]
                }
            }
        }
    }
    response = requests.post(
        endpoint,
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        json=payload,
        timeout=20
    )
    if not response.ok:
        # Google APIの返答本文を表示して、400の原因を特定できるようにする
        try:
            detail = response.json()
            detail_text = json.dumps(detail, ensure_ascii=False)
        except Exception:
            detail_text = response.text[:2000]
        raise RuntimeError(
            f"Gemini API HTTP {response.status_code}: {detail_text}"
        )

    token = response.json().get("name")
    if not token:
        raise RuntimeError("Geminiから一時トークンが返されませんでした。")
    return token


def render_live_voice(token):
    token_json = json.dumps(token)
    html = r'''<!doctype html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{margin:0;background:#0b1020;color:#f5f7ff;font-family:Arial,sans-serif}
.panel{padding:18px;border:1px solid #303b62;border-radius:16px;background:linear-gradient(135deg,#141d38,#211638);text-align:center}
h2{margin:4px 0 8px}#status{color:#aebcff;min-height:24px}
button{border:0;border-radius:12px;padding:13px 18px;margin:5px;color:white;font-size:15px;font-weight:600}
#start{background:#3867ff}#stop{background:#b83250}button:disabled{opacity:.45}
#error{color:#ff8b9b;white-space:pre-wrap;font-size:13px}
</style>
</head>
<body>
<div class="panel">
<h2>🎙️ GMA VOICE</h2><div id="status">通話開始を押してね</div>
<button id="start">📞 通話開始</button><button id="stop" disabled>通話終了</button>
<div id="error"></div>
</div>
<script type="module">
import { GoogleGenAI } from "https://esm.sh/@google/genai";
const token = TOKEN_PLACEHOLDER;
const model = "models/gemini-3.8-live";
const statusEl=document.getElementById("status"), errorEl=document.getElementById("error");
const startBtn=document.getElementById("start"), stopBtn=document.getElementById("stop");
let session=null, ctx=null, stream=null, source=null, processor=null, nextTime=0;
function status(s){statusEl.textContent=s}
function encodePcm(f){
 const pcm=new Int16Array(f.length);
 for(let i=0;i<f.length;i++){const x=Math.max(-1,Math.min(1,f[i]));pcm[i]=x<0?x*32768:x*32767}
 const b=new Uint8Array(pcm.buffer);let s="";
 for(let i=0;i<b.length;i+=0x8000)s+=String.fromCharCode(...b.subarray(i,i+0x8000));
 return btoa(s)
}
function downsample(input,rate){
 if(rate===16000)return input;
 const ratio=rate/16000,n=Math.floor(input.length/ratio),out=new Float32Array(n);
 for(let i=0;i<n;i++){let a=Math.floor(i*ratio),z=Math.min(Math.floor((i+1)*ratio),input.length),sum=0,c=0;for(let j=a;j<z;j++){sum+=input[j];c++}out[i]=c?sum/c:0}
 return out
}
function play(data){
 const bin=atob(data),bytes=new Uint8Array(bin.length);
 for(let i=0;i<bin.length;i++)bytes[i]=bin.charCodeAt(i);
 const pcm=new Int16Array(bytes.buffer,bytes.byteOffset,Math.floor(bytes.byteLength/2));
 const buf=ctx.createBuffer(1,pcm.length,24000),ch=buf.getChannelData(0);
 for(let i=0;i<pcm.length;i++)ch[i]=pcm[i]/32768;
 const node=ctx.createBufferSource();node.buffer=buf;node.connect(ctx.destination);
 const now=ctx.currentTime;if(nextTime<now)nextTime=now;node.start(nextTime);nextTime+=buf.duration
}
async function stop(){
 if(session){try{session.close()}catch(e){}session=null}
 if(processor){processor.disconnect();processor=null}
 if(source){source.disconnect();source=null}
 if(stream){stream.getTracks().forEach(t=>t.stop());stream=null}
 if(ctx){try{await ctx.close()}catch(e){}ctx=null}
 nextTime=0;stopBtn.disabled=true;status("通話終了")
}
async function start(){
 errorEl.textContent="";startBtn.disabled=true;status("マイクの許可を待っています…");
 try{
  if(!navigator.mediaDevices?.getUserMedia)throw new Error("このブラウザではマイクを利用できません。HTTPSで開いてください。");
  ctx=new AudioContext();await ctx.resume();
  stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
  status("GMAに接続中…");
  const ai=new GoogleGenAI({apiKey:token,httpOptions:{apiVersion:"v1beta"}});
  session=await ai.live.connect({model,config:{responseModalities:["AUDIO"]},callbacks:{
   onopen:()=>status("🟢 接続中！話しかけてね"),
   onmessage:m=>{for(const p of (m.serverContent?.modelTurn?.parts||[])){if(p.inlineData?.data&&ctx)play(p.inlineData.data)}},
   onerror:e=>{errorEl.textContent="接続エラー: "+(e.message||"不明");status("接続エラー")},
   onclose:()=>status("接続が終了しました")
  }});
  source=ctx.createMediaStreamSource(stream);processor=ctx.createScriptProcessor(4096,1,1);
  processor.onaudioprocess=e=>{if(!session||!ctx)return;const f=downsample(e.inputBuffer.getChannelData(0),ctx.sampleRate);session.sendRealtimeInput({audio:{data:encodePcm(f),mimeType:"audio/pcm;rate=16000"}})};
  source.connect(processor);processor.connect(ctx.destination);stopBtn.disabled=false;
 }catch(e){errorEl.textContent=e?.message||String(e);status("通話を開始できませんでした");await stop()}
 finally{startBtn.disabled=false}
}
startBtn.addEventListener("click",start);stopBtn.addEventListener("click",stop);
window.addEventListener("beforeunload",()=>{if(stream)stream.getTracks().forEach(t=>t.stop())});
</script></body></html>'''
    html = html.replace("TOKEN_PLACEHOLDER", token_json)
    components.html(html, height=245, scrolling=False)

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
    st.session_state.voice_open = False
    st.session_state.last_map = None
    st.session_state.last_route = None

# -------------------------
# 地図検索
# -------------------------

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

    start = geolocator.geocode(origin, timeout=10)
    end = geolocator.geocode(destination, timeout=10)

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

# -------------------------
# メッセージ送信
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

            response = client.models.generate_content(
                model=CHAT_MODEL,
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

        # 地図検索
        st.session_state.last_map = None
        st.session_state.last_route = None

        if is_map_request(prompt):

            region = st.session_state.search_region
            origin = st.session_state.route_origin

            with st.spinner("場所を検索中..."):

                places = search_places(prompt, region)

            if places:

                st.session_state.last_map = places

                if origin and any(
                    word in prompt
                    for word in ["ルート", "行き方", "道順"]
                ):

                    st.session_state.last_route = search_route(
                        origin,
                        places[0]["address"]
                    )

    except Exception as e:
        st.error(f"チャットエラー: {e}")

    st.rerun()

# -------------------------
# サイドバー
# -------------------------

st.sidebar.title("🎮 GMA")
st.sidebar.success("ログイン中")
st.sidebar.caption(user.email)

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

    # 履歴読み込み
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

    # 過去の会話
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

        for i, place in enumerate(places, start=1):

            st.markdown(f"**{i}. {place['name']}**")
            st.caption(place["address"])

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

    # -------------------------
    # 音声通話テスト画面
    # -------------------------

    st.divider()

    if not st.session_state.voice_open:
        if st.button("🎤 音声通話を開く", use_container_width=True):
            st.session_state.voice_open = True
            st.rerun()
    else:
        st.subheader("🎙️ GMA リアルタイム音声通話（テスト版）")
        if st.button("✖ 音声画面を閉じる"):
            st.session_state.voice_open = False
            st.session_state.pop("gma_live_token", None)
            st.rerun()

        if "gma_live_token" not in st.session_state:
            try:
                with st.spinner("通話用の一時トークンを準備中…"):
                    st.session_state.gma_live_token = create_live_token()
            except Exception as e:
                st.error(f"通話準備エラー: {e}")
                st.info("Gemini Live APIの利用可否・APIキー・モデル対応を確認してね。")
                st.stop()

        st.caption("通話開始を押してマイクを許可してね。終了するとマイクは停止するよ。")
        render_live_voice(st.session_state.gma_live_token)

    # -------------------------
    # テキストチャット
    # -------------------------

    prompt = st.chat_input("GMAに話しかけよう！")

    if prompt:
        send_message(prompt)
