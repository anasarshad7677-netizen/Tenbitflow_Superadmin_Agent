import json
import os
import uuid
from datetime import datetime, timedelta
from pathlib import Path
import requests
import streamlit as st
import streamlit.components.v1 as components

ENV_PATH = Path(__file__).resolve().parent / "config" / ".env"
if ENV_PATH.exists():
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

API_URL = os.getenv("SUPER_ADMIN_API_URL", "http://127.0.0.1:8001/api/super-admin/query").strip()
API_KEY = os.getenv("SUPER_ADMIN_API_KEY", "").strip()

st.set_page_config(
    page_title="TenBitFlow · AI Assistant",
    page_icon="💠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# TenBitFlow Light Ice-Blue & White Theme
# ---------------------------------------------------------------------------
st.markdown(
    """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    :root {
        --bg-canvas: #F0F6FC;
        --bg-surface: #FFFFFF;
        --bg-subtle: #E6EFF9;
        --sky: #0EA5E9;
        --sky-tint: #E0F2FE;
        --royal: #2563EB;
        --royal-hover: #1D4ED8;
        --pink-dot: #EC4899;
        --navy: #0F172A;
        --slate: #475569;
        --hairline: #E2E8F0;
    }

    html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
        background-color: var(--bg-canvas) !important;
        color: var(--navy) !important;
    }

    #MainMenu, footer {
        visibility: hidden;
    }
    header[data-testid="stHeader"] {
        background-color: var(--bg-canvas) !important;
    }

    .block-container {
        padding-top: 1.5rem !important;
        padding-bottom: 7.5rem !important;
        max-width: 900px !important;
    }

    /* ---------------- Sidebar ---------------- */
    section[data-testid="stSidebar"] {
        background-color: var(--bg-surface) !important;
        border-right: 1px solid var(--hairline) !important;
    }
    section[data-testid="stSidebar"] > div:first-child {
        padding: 1.2rem 0.85rem 1rem 0.85rem !important;
        background-color: var(--bg-surface) !important;
    }

    .brand-row {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 0 0.25rem 0.9rem 0.25rem;
        margin-bottom: 0.85rem;
        border-bottom: 1px solid var(--hairline);
    }
    .brand-mark {
        width: 28px;
        height: 28px;
        border-radius: 8px;
        background: var(--royal);
        color: #FFFFFF;
        font-size: 13px;
        font-weight: 700;
        display: flex;
        align-items: center;
        justify-content: center;
    }
    .brand-name {
        font-size: 14px;
        font-weight: 700;
        color: var(--navy);
    }
    .brand-tag {
        font-size: 11px;
        color: var(--slate);
    }

    .history-heading {
        font-size: 11px;
        font-weight: 600;
        color: var(--slate);
        letter-spacing: 0.04em;
        text-transform: uppercase;
        margin: 0.9rem 0 0.3rem 0.35rem;
    }

    section[data-testid="stSidebar"] .stButton > button {
        border-radius: 8px !important;
        border: 1px solid transparent !important;
        background-color: transparent !important;
        color: var(--navy) !important;
        font-size: 13px !important;
        font-weight: 400 !important;
        text-align: left !important;
        justify-content: flex-start !important;
        padding: 0.42rem 0.6rem !important;
    }
    section[data-testid="stSidebar"] .stButton > button:hover {
        background-color: var(--bg-subtle) !important;
        color: var(--navy) !important;
    }

    section[data-testid="stSidebar"] button[kind="primary"] {
        background-color: var(--royal) !important;
        color: #FFFFFF !important;
        font-weight: 500 !important;
        justify-content: center !important;
        border: none !important;
    }
    section[data-testid="stSidebar"] button[kind="primary"]:hover {
        background-color: var(--royal-hover) !important;
        color: #FFFFFF !important;
    }

    section[data-testid="stSidebar"] input {
        border-radius: 8px !important;
        background-color: var(--bg-canvas) !important;
        border: 1px solid #CBD5E1 !important;
        color: var(--navy) !important;
        font-size: 13px !important;
    }

    .sidebar-footer {
        margin-top: 1.4rem;
        padding: 0.7rem 0.75rem;
        background-color: var(--bg-canvas);
        border: 1px solid var(--hairline);
        border-radius: 10px;
        display: flex;
        align-items: center;
        gap: 9px;
    }
    .user-initials {
        width: 30px;
        height: 30px;
        border-radius: 999px;
        background: var(--sky-tint);
        color: var(--royal);
        font-size: 11px;
        font-weight: 700;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .user-title {
        font-size: 12.5px;
        font-weight: 600;
        color: var(--navy);
        line-height: 1.2;
    }
    .user-sub {
        font-size: 11px;
        color: var(--slate);
    }

    /* ---------------- Top Bar ---------------- */
    .topbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 0.75rem 1rem;
        margin-bottom: 1.4rem;
        background-color: var(--bg-surface);
        border: 1px solid var(--hairline);
        border-radius: 12px;
    }
    .agent-title {
        font-size: 15px;
        font-weight: 600;
        color: var(--navy);
        margin: 0;
    }
    .status-wrap {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        font-size: 12px;
        font-weight: 500;
        color: var(--slate);
    }
    .status-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background: #10B981;
    }
    .pink-accent {
        display: inline-block;
        width: 6px;
        height: 6px;
        border-radius: 50%;
        background: var(--pink-dot);
        margin-left: 6px;
        vertical-align: middle;
    }

    /* ---------------- Welcome & Suggested Cards ---------------- */
    .hero-block {
        padding: 1.4rem 0 1.2rem 0;
    }
    .hero-title {
        font-size: 28px;
        font-weight: 600;
        color: var(--navy);
        letter-spacing: -0.02em;
        margin: 0 0 0.35rem 0;
    }
    .hero-sub {
        font-size: 14px;
        color: var(--slate);
        margin: 0;
    }

    .suggest-grid .stButton > button {
        background-color: var(--bg-surface) !important;
        border: 1px solid #DCE5F0 !important;
        border-radius: 10px !important;
        color: var(--navy) !important;
        font-size: 13px !important;
        font-weight: 400 !important;
        line-height: 1.45 !important;
        padding: 0.8rem 0.95rem !important;
        text-align: left !important;
        white-space: normal !important;
        height: auto !important;
        min-height: 72px !important;
    }
    .suggest-grid .stButton > button p {
        color: var(--navy) !important;
        white-space: normal !important;
    }
    .suggest-grid .stButton > button:hover {
        border-color: var(--sky) !important;
        background-color: #FAFCFF !important;
    }

    /* ---------------- Messages ---------------- */
    .msg-user-wrap {
        display: flex;
        justify-content: flex-end;
        margin: 0.9rem 0;
    }
    .msg-user {
        background-color: var(--royal);
        color: #FFFFFF;
        font-size: 14px;
        line-height: 1.55;
        padding: 0.7rem 1rem;
        border-radius: 14px 14px 4px 14px;
        max-width: 75%;
    }
    .msg-ai-card {
        background-color: var(--bg-surface);
        border: 1px solid var(--hairline);
        border-radius: 14px 14px 14px 4px;
        padding: 1rem 1.2rem;
        margin: 0.5rem 0 0.25rem 0;
        max-width: 90%;
        color: var(--navy);
    }
    .msg-ai-meta {
        font-size: 11px;
        font-weight: 600;
        color: var(--sky);
        margin-bottom: 0.35rem;
    }

    /* ---------------- Action Strip (Unclipped, Subtle Buttons) ---------------- */
    .action-strip {
        margin: 0.25rem 0 1.1rem 0;
    }
    .action-strip [data-testid="stHorizontalBlock"] {
        gap: 6px !important;
        align-items: center !important;
    }
    .action-strip .stButton > button {
        background-color: var(--bg-surface) !important;
        border: 1px solid var(--hairline) !important;
        color: var(--slate) !important;
        font-size: 12px !important;
        font-weight: 500 !important;
        line-height: 1.2 !important;
        padding: 0.28rem 0.65rem !important;
        min-height: 30px !important;
        height: 30px !important;
        width: auto !important;
        min-width: fit-content !important;
        border-radius: 7px !important;
        white-space: nowrap !important;
        box-shadow: none !important;
    }
    .action-strip .stButton > button p {
        color: var(--slate) !important;
        font-size: 12px !important;
        white-space: nowrap !important;
        margin: 0 !important;
    }
    .action-strip .stButton > button:hover {
        background-color: var(--bg-subtle) !important;
        border-color: #CBD5E1 !important;
        color: var(--navy) !important;
    }
    .action-strip .stButton > button:hover p {
        color: var(--navy) !important;
    }

    /* ---------------- Bottom Input Bar (Force Light Theme) ---------------- */
    div[data-testid="stBottom"],
    div[data-testid="stBottom"] > div,
    div[data-testid="stBottom"] > div > div {
        background-color: var(--bg-canvas) !important;
        background: var(--bg-canvas) !important;
    }
    div[data-testid="stBottom"] > div > div {
        max-width: 900px !important;
        margin: 0 auto !important;
        padding-bottom: 0.85rem !important;
    }
    div[data-testid="stChatInput"],
    div[data-testid="stChatInput"] > div {
        background-color: var(--bg-surface) !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 24px !important;
        color: var(--navy) !important;
    }
    div[data-testid="stChatInput"] textarea {
        background-color: var(--bg-surface) !important;
        color: var(--navy) !important;
        caret-color: var(--royal) !important;
    }
    div[data-testid="stChatInput"] textarea::placeholder {
        color: #64748B !important;
        opacity: 1 !important;
    }
    div[data-testid="stChatInput"] button {
        background-color: var(--royal) !important;
        color: #FFFFFF !important;
        border-radius: 999px !important;
    }
    div[data-testid="stChatInput"] button:hover {
        background-color: var(--royal-hover) !important;
        color: #FFFFFF !important;
    }
    div[data-testid="stChatInput"] [data-testid="stChatInputFileUploadButton"] button {
        background-color: transparent !important;
        color: var(--slate) !important;
    }
    div[data-testid="stChatInput"] [data-testid="stChatInputFileUploadButton"] button:hover {
        background-color: var(--bg-subtle) !important;
        color: var(--navy) !important;
    }
</style>
""",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Backend Logic (With X-API-Key Auth Header)
# ---------------------------------------------------------------------------
def query_agent(prompt: str, chat_history: list[dict] | None = None) -> str:
    try:
        headers = {}
        if API_KEY:
            headers["X-API-Key"] = API_KEY

        payload = {
            "query": prompt,
            "chat_history": chat_history or [],
        }
        resp = requests.post(API_URL, json=payload, headers=headers, timeout=300)
        resp.raise_for_status()
        data = resp.json()
        return data.get("response") or data.get("answer") or str(data)
    except Exception as exc:
        return f"Error: {exc}"


# ---------------------------------------------------------------------------
# Session State
# ---------------------------------------------------------------------------
def _create_chat() -> str:
    cid = str(uuid.uuid4())[:8]
    st.session_state.conversations[cid] = {
        "title": "New conversation",
        "created_at": datetime.now(),
        "messages": [],
        "feedback": {},
    }
    st.session_state.active_chat_id = cid
    return cid


if "conversations" not in st.session_state:
    st.session_state.conversations = {}

if "active_chat_id" not in st.session_state or st.session_state.active_chat_id not in st.session_state.conversations:
    _create_chat()

if "pending_quick_query" not in st.session_state:
    st.session_state.pending_quick_query = None

if "show_settings" not in st.session_state:
    st.session_state.show_settings = False

active_chat = st.session_state.conversations[st.session_state.active_chat_id]
messages = active_chat["messages"]

SUGGESTED_CARDS = [
    "Show all departments, their managers, and employee headcount.",
    "Get the latest company-wide attendance summary.",
    "Show company payroll register summary.",
    "Which active projects have expired deadlines?",
    "Show all pending leave requests and who the current approver is.",
    "Give me the profile, joining history, payroll category, and OT rules for Mazhar Uddin Ansari.",
]


def _group_chats(convs: dict, search_q: str) -> dict[str, list[tuple[str, dict]]]:
    today = datetime.now().date()
    yesterday = today - timedelta(days=1)
    grouped = {"Today": [], "Yesterday": [], "Older": []}
    q = (search_q or "").strip().lower()

    for cid, conv in reversed(list(convs.items())):
        title = conv["title"]
        if q and q not in title.lower() and not any(q in m["content"].lower() for m in conv["messages"]):
            continue
        d = conv["created_at"].date()
        if d == today:
            grouped["Today"].append((cid, conv))
        elif d == yesterday:
            grouped["Yesterday"].append((cid, conv))
        else:
            grouped["Older"].append((cid, conv))
    return grouped


def _copy_text(text: str):
    components.html(
        f"<script>navigator.clipboard.writeText({json.dumps(text)});</script>",
        height=0,
        width=0,
    )


# ---------------------------------------------------------------------------
# 1. Left Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        """
        <div class="brand-row">
            <div class="brand-mark">T</div>
            <div>
                <div class="brand-name">TenBitFlow</div>
                <div class="brand-tag">AI Assistant</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("New chat", type="primary", use_container_width=True):
        _create_chat()
        st.session_state.pending_quick_query = None
        st.rerun()

    search_q = st.text_input(
        "Search chat history",
        placeholder="Search history...",
        label_visibility="collapsed",
    )

    for section, chats in _group_chats(st.session_state.conversations, search_q).items():
        if not chats:
            continue
        st.markdown(f'<div class="history-heading">{section}</div>', unsafe_allow_html=True)
        for cid, conv in chats:
            label = conv["title"] if len(conv["title"]) <= 30 else conv["title"][:29] + "…"
            if st.button(label, key=f"chat_{cid}", use_container_width=True):
                st.session_state.active_chat_id = cid
                st.rerun()

    if st.button("Settings", key="btn_settings", use_container_width=True):
        st.session_state.show_settings = not st.session_state.show_settings

    if st.session_state.show_settings:
        st.caption(f"Endpoint: `{API_URL}`")
        st.caption("Model: `qwen2.5:3b` · `4096` ctx")
        if st.button("Clear all conversations", key="btn_clear_all", use_container_width=True):
            st.session_state.conversations = {}
            _create_chat()
            st.rerun()

    st.markdown(
        """
        <div class="sidebar-footer">
            <div class="user-initials">SA</div>
            <div>
                <div class="user-title">Super Admin</div>
                <div class="user-sub">TenBitFlow Workspace</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# 2. Main Chat Area
# ---------------------------------------------------------------------------
st.markdown(
    """
    <div class="topbar">
        <p class="agent-title">TenBitFlow Agent <span class="pink-accent"></span></p>
        <div class="status-wrap"><span class="status-dot"></span> Online</div>
    </div>
    """,
    unsafe_allow_html=True,
)

if not messages:
    st.markdown(
        """
        <div class="hero-block">
            <h1 class="hero-title">How can I help you today?</h1>
            <p class="hero-sub">Select a prompt below or ask anything about HR, attendance, payroll, leaves, or projects.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown('<div class="suggest-grid">', unsafe_allow_html=True)
    cols = st.columns(3)
    for idx, q_text in enumerate(SUGGESTED_CARDS):
        with cols[idx % 3]:
            if st.button(q_text, key=f"card_{idx}", use_container_width=True):
                st.session_state.pending_quick_query = q_text
                st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

for idx, msg in enumerate(messages):
    if msg["role"] == "user":
        st.markdown(
            f'<div class="msg-user-wrap"><div class="msg-user">{msg["content"]}</div></div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown('<div class="msg-ai-card"><div class="msg-ai-meta">TenBitFlow Agent</div>', unsafe_allow_html=True)
        st.markdown(msg["content"])
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="action-strip">', unsafe_allow_html=True)
        c1, c2, c3, c4, _ = st.columns([1.0, 1.4, 1.1, 1.0, 6.0])
        key_base = f"{st.session_state.active_chat_id}_{idx}"
        fb = active_chat["feedback"].get(key_base)

        with c1:
            if st.button("Copy", key=f"copy_{key_base}"):
                _copy_text(msg["content"])
                st.toast("Copied to clipboard")
        with c2:
            if st.button("Regenerate", key=f"regen_{key_base}"):
                if idx > 0 and messages[idx - 1]["role"] == "user":
                    prev_q = messages[idx - 1]["content"]
                    prev_h = messages[: idx - 1][-6:]
                    with st.spinner("Regenerating..."):
                        messages[idx]["content"] = query_agent(prev_q, chat_history=prev_h)
                    st.rerun()
        with c3:
            up_txt = "Helpful ✓" if fb == "up" else "Helpful"
            if st.button(up_txt, key=f"up_{key_base}"):
                active_chat["feedback"][key_base] = "up"
                st.rerun()
        with c4:
            dn_txt = "Poor ✓" if fb == "down" else "Poor"
            if st.button(dn_txt, key=f"down_{key_base}"):
                active_chat["feedback"][key_base] = "down"
                st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# 3. Bottom Input Bar
# ---------------------------------------------------------------------------
chat_box = st.chat_input(
    "Ask me anything...",
    accept_file=True,
    file_type=["pdf", "csv", "txt", "xlsx"],
)

prompt_to_run = st.session_state.pending_quick_query
if not prompt_to_run and chat_box:
    if hasattr(chat_box, "text"):
        prompt_to_run = chat_box.text
        if chat_box.files:
            st.toast(f"Attached {chat_box.files[0].name}")
    else:
        prompt_to_run = str(chat_box)

if prompt_to_run:
    st.session_state.pending_quick_query = None
    history_slice = messages[-6:]

    if active_chat["title"] == "New conversation":
        active_chat["title"] = prompt_to_run.strip()[:34]

    messages.append({"role": "user", "content": prompt_to_run})
    st.markdown(
        f'<div class="msg-user-wrap"><div class="msg-user">{prompt_to_run}</div></div>',
        unsafe_allow_html=True,
    )

    with st.spinner("..."):
        response_text = query_agent(prompt_to_run, chat_history=history_slice)

    messages.append({"role": "assistant", "content": response_text})
    st.rerun()