import os
import json
import re
import streamlit as st
from datetime import datetime
from openai import OpenAI

# -----------------------------
# Page
# -----------------------------
st.set_page_config(page_title="AI Studio", page_icon="🧪", layout="wide")
st.title("🧪 AI Studio")
st.caption("v0.5 - prompts + files + system + save/load + export (Responses API)")

# -----------------------------
# Helpers
# -----------------------------
def now_ts():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def safe_json_dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)

def init_state():
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "system_prompt" not in st.session_state:
        st.session_state.system_prompt = ""
    if "draft" not in st.session_state:
        st.session_state.draft = ""
    if "prompt_output" not in st.session_state:
        st.session_state.prompt_output = ""

init_state()

# -----------------------------
# Key sanity (no key printing)
# -----------------------------
api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
if not api_key:
    st.error("OPENAI_API_KEY가 비어있습니다. CMD에서 setx로 키를 저장하고, 새 CMD로 서버를 실행하세요.")
    st.stop()
if any(ord(c) > 127 for c in api_key):
    st.error("OPENAI_API_KEY에 한글/비ASCII 문자가 포함되어 있습니다.")
    st.stop()
if not re.fullmatch(r"sk-[A-Za-z0-9_-]{20,}", api_key):
    st.error("OPENAI_API_KEY 형식이 올바르지 않습니다. (sk- + 영문/숫자/[-_])")
    st.stop()

client = OpenAI()  # uses OPENAI_API_KEY

# -----------------------------
# Sidebar
# -----------------------------
with st.sidebar:
    st.header("Settings")
    model = st.selectbox("Model", ["gpt-4o-mini", "gpt-4.1-mini", "gpt-4o"], index=0)
    temperature = st.slider("Temperature", 0.0, 1.0, 0.3, 0.05)
    max_tokens = st.slider("Max output tokens", 128, 4096, 800, 64)

    st.divider()
    st.subheader("System prompt (고정 역할)")
    st.session_state.system_prompt = st.text_area(
        "예) 너는 Midjourney 프롬프트 생성기다. 항상 한 줄로만 출력.",
        value=st.session_state.system_prompt,
        height=140
    )

    st.divider()
    st.subheader("Save / Load")

    # Save current state into a json file for download
    save_payload = {
        "saved_at": now_ts(),
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "system_prompt": st.session_state.system_prompt,
        "messages": st.session_state.messages,
    }
    st.download_button(
        "Download session JSON",
        data=safe_json_dumps(save_payload),
        file_name="ai_studio_session.json",
        mime="application/json",
    )

    # Load session json
    uploaded_session = st.file_uploader("Load session JSON", type=["json"], key="session_uploader")
    if uploaded_session is not None:
        try:
            loaded = json.loads(uploaded_session.read().decode("utf-8"))
            st.session_state.system_prompt = loaded.get("system_prompt", "")
            st.session_state.messages = loaded.get("messages", [])
            st.success("세션을 불러왔습니다. (화면이 유지되면 새로고침/F5)")
        except Exception as e:
            st.error("세션 JSON을 읽을 수 없습니다.")
            st.exception(e)

    st.divider()
    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("Reset chat"):
            st.session_state.messages = []
            st.rerun()
    with col_b:
        if st.button("Clear draft"):
            st.session_state.draft = ""
            st.session_state.prompt_output = ""
            st.rerun()

# -----------------------------
# Main layout (2 tabs)
# -----------------------------
tab_chat, tab_prompts = st.tabs(["💬 Chat", "🧩 Prompt Studio"])

# -----------------------------
# Chat tab
# -----------------------------
with tab_chat:
    # File upload (for chat context)
    st.subheader("File upload (텍스트/자막/메모/기사 붙여넣기용)")
    up = st.file_uploader("TXT/MD/JSON 업로드", type=["txt", "md", "json"], key="chat_file")
    file_text = ""
    if up is not None:
        try:
            raw = up.read()
            file_text = raw.decode("utf-8", errors="replace")
            st.success(f"업로드됨: {up.name} ({len(file_text)} chars)")
            with st.expander("미리보기"):
                st.text(file_text[:5000])
        except Exception as e:
            st.error("파일을 읽을 수 없습니다.")
            st.exception(e)

    st.divider()

    # Show history
    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

    user_text = st.chat_input("메시지를 입력하세요 (파일을 올렸으면 요약/변환 요청 가능)")
    if user_text:
        # build input with optional file text
        combined_user = user_text
        if file_text:
            combined_user += "\n\n[첨부파일 내용]\n" + file_text

        st.session_state.messages.append({"role": "user", "content": combined_user})
        with st.chat_message("user"):
            st.markdown(user_text if not file_text else f"{user_text}\n\n(첨부파일 포함)")

        # Build responses input: system + conversation
        sys = st.session_state.system_prompt.strip()
        input_items = []
        if sys:
            input_items.append({"role": "system", "content": sys})

        # Recent messages (keep it simple)
        for mm in st.session_state.messages[-30:]:
            input_items.append({"role": mm["role"], "content": mm["content"]})

        try:
            resp = client.responses.create(
                model=model,
                input=input_items,
                temperature=temperature,
                max_output_tokens=max_tokens,
            )
            assistant_text = resp.output_text

            st.session_state.messages.append({"role": "assistant", "content": assistant_text})
            with st.chat_message("assistant"):
                st.markdown(assistant_text)

        except Exception as e:
            st.error("API 호출 중 에러가 발생했습니다.")
            st.exception(e)

# -----------------------------
# Prompt Studio tab
# -----------------------------
with tab_prompts:
    st.subheader("프롬프트 버튼 (원클릭 템플릿)")
    st.caption("버튼을 누르면 아래 Draft에 템플릿이 들어가고, Run을 누르면 결과가 나옵니다.")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        if st.button("Midjourney 1-line"):
            st.session_state.draft = (
                "너는 Midjourney 프롬프트 생성기다. 사용자가 준 아이디어를 한 줄 프롬프트로 변환해라.\n"
                "포함: subject, appearance/clothing, composition(static), environment, lighting, style tags.\n"
                "금지: 서사/스토리, 동작/움직임 단어, 영상/애니/시퀀스.\n"
                "출력: 오직 한 줄 프롬프트만.\n\n"
                "아이디어: "
            )
    with col2:
        if st.button("YouTube Shorts Script"):
            st.session_state.draft = (
                "너는 유튜브 쇼츠 스크립트 작가다.\n"
                "주제 1개를 10~15초 분량으로: 훅(1문장) + 핵심 2~3문장 + 마무리 1문장.\n"
                "자막용으로 줄바꿈을 짧게.\n\n"
                "주제: "
            )
    with col3:
        if st.button("Music (Suno) Prompt"):
            st.session_state.draft = (
                "너는 음악 생성 프롬프트 작가다.\n"
                "장르/템포/무드/보컬/악기/구성/레퍼런스 느낌을 간결히.\n\n"
                "곡 아이디어: "
            )
    with col4:
        if st.button("Video Prompt (1 scene)"):
            st.session_state.draft = (
                "너는 1장면 영상 프롬프트 작가다.\n"
                "카메라: 고정 구도, 인물/오브젝트, 배경, 조명, 스타일, 텍스트 없음.\n\n"
                "장면 아이디어: "
            )

    st.divider()
    st.text_area("Draft", key="draft", height=220)

    run = st.button("Run Prompt")
    if run and st.session_state.draft.strip():
        sys = st.session_state.system_prompt.strip()
        input_items = []
        if sys:
            input_items.append({"role": "system", "content": sys})
        input_items.append({"role": "user", "content": st.session_state.draft})

        try:
            resp = client.responses.create(
                model=model,
                input=input_items,
                temperature=temperature,
                max_output_tokens=max_tokens,
            )
            st.session_state.prompt_output = resp.output_text
        except Exception as e:
            st.session_state.prompt_output = ""
            st.error("프롬프트 실행 중 에러")
            st.exception(e)

    if st.session_state.prompt_output:
        st.subheader("Output")
        st.code(st.session_state.prompt_output, language=None)
        st.download_button(
            "Download output TXT",
            data=st.session_state.prompt_output,
            file_name="prompt_output.txt",
            mime="text/plain",
        )
