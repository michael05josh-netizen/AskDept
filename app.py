import time

import streamlit as st

from core.answer import prepare_answer, stream_answer
from core.data import classrooms_db, curriculum_stats, offices_db
from core.retrieval import get_retriever, rebuild_index

# =====================================================
# STREAMLIT CONFIG + MOBILE UI IMPROVEMENTS
# =====================================================
st.set_page_config(
    page_title="AskDept",
    page_icon="",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
    .block-container { padding-top: 1.2rem !important; padding-bottom: 1rem; }
    h1 {
        font-size: 1.85rem !important;
        margin-top: 0.3rem !important;
        margin-bottom: 0.4rem !important;
        font-weight: 700;
        text-align: center;
    }
    @media (max-width: 768px) {
        h1 { font-size: 1.65rem !important; margin-top: 0.5rem !important; }
        .block-container { padding-top: 1rem !important; }
    }
    .stChatInput { padding-bottom: 0.8rem; }
</style>
""", unsafe_allow_html=True)

# =====================================================
# SPLASH SCREEN (2 seconds)
# =====================================================
if "splash_shown" not in st.session_state:
    st.markdown("""
    <style>
    .splash {
        position: fixed; top: 0; left: 0; width: 100%; height: 100vh;
        background: linear-gradient(135deg, #1e40af, #3b82f6);
        display: flex; align-items: center; justify-content: center;
        z-index: 9999; color: white;
    }
    .splash-content { text-align: center; }
    .splash h1 { font-size: 3.8rem; margin: 0 0 12px 0; font-weight: 700; }
    .splash p { font-size: 1.25rem; opacity: 0.95; }
    </style>

    <div class="splash">
        <div class="splash-content">
            <h1>AskDept</h1>
            <p>Computer Engineering Department</p>
            <p>AI Assistant</p>
        </div>
    </div>
    """, unsafe_allow_html=True)

    time.sleep(2)
    st.session_state.splash_shown = True
    st.rerun()

# =====================================================
# HEADER + SESSION STATE
# =====================================================
st.markdown("<h1>AskDept 🏫</h1>", unsafe_allow_html=True)
st.markdown(
    "<p style='text-align: center; color: #555; margin-top: -8px;'>"
    "Computer Engineering • ABU Zaria</p>",
    unsafe_allow_html=True,
)
st.markdown("---")

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "eval_log" not in st.session_state:
    st.session_state.eval_log = []

# Load the handbook index once at startup (cached after the first run)
with st.spinner("Loading handbook index..."):
    get_retriever()

# =====================================================
# DISPLAY CHAT HISTORY
# =====================================================
for msg in st.session_state.chat_history:
    with st.chat_message("user"):
        st.markdown(msg["user"])
    with st.chat_message("assistant"):
        st.markdown(msg["assistant"])

# =====================================================
# MAIN CHAT LOOP
# =====================================================
question = st.chat_input("🔍 Ask anything about the Computer Engineering Department...")

if question:
    with st.chat_message("user"):
        st.markdown(question)

    with st.spinner("Thinking..."):
        prepared = prepare_answer(question, st.session_state.chat_history)

    with st.chat_message("assistant"):
        placeholder = st.empty()
        answer_text = ""
        for piece in stream_answer(prepared):
            answer_text += piece
            placeholder.markdown(answer_text)

    st.session_state.chat_history.append({"user": question, "assistant": answer_text})
    st.session_state.eval_log.append({
        "question": question,
        "intent": prepared.intent,
        "strategy": prepared.strategy,
        "answer_length": len(answer_text),
    })

# =====================================================
# SIDEBAR
# =====================================================
st.sidebar.header("⚙️ Controls")

if st.sidebar.button("🧹 Clear Chat"):
    st.session_state.chat_history = []
    st.rerun()

if st.sidebar.button("♻️ Rebuild Vector Database"):
    rebuild_index()
    st.sidebar.success("Index cleared. It will rebuild on the next question or refresh.")

st.sidebar.markdown("---")
st.sidebar.subheader("📊 Database Info")
n_files, n_courses = curriculum_stats()
st.sidebar.write(f"**Curriculum files:** {n_files}")
st.sidebar.write(f"**Total courses:** {n_courses}")
st.sidebar.write(f"**Classrooms:** {len(classrooms_db)}")
st.sidebar.write(f"**Offices:** {len(offices_db)}")

st.sidebar.markdown("---")
if st.session_state.eval_log:
    last = st.session_state.eval_log[-1]
    st.sidebar.caption(f"Last Intent: **{last['intent']}**")