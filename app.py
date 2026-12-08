import time
import os

import streamlit as st

from core.answer import prepare_answer, stream_answer
from core.data import classrooms_db, curriculum_stats, offices_db
from core.retrieval import get_retriever, rebuild_index
from core.suggestions import SUGGESTIONS, parse_options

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

    /* typing animation */
    .typing { display: inline-flex; gap: 5px; padding: 8px 2px; }
    .typing span {
        width: 8px; height: 8px; border-radius: 50%;
        background: #9ca3af;
        animation: askdept-blink 1.2s infinite ease-in-out;
    }
    .typing span:nth-child(2) { animation-delay: 0.2s; }
    .typing span:nth-child(3) { animation-delay: 0.4s; }
    @keyframes askdept-blink {
        0%, 80%, 100% { opacity: 0.25; transform: translateY(0); }
        40% { opacity: 1; transform: translateY(-3px); }
    }
</style>
""", unsafe_allow_html=True)

TYPING_HTML = '<div class="typing"><span></span><span></span><span></span></div>'
# Keep the typing dots visible at least this long (seconds); set to 0 to disable
MIN_TYPING_SECONDS = float(os.getenv("ASKDEPT_MIN_TYPING_SECONDS", "1.5") or 0)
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

with st.spinner("Loading handbook index..."):
    get_retriever()


def _ask(question: str) -> None:
    """Button callback: queue a question; it is answered on the rerun that follows."""
    st.session_state.pending_question = question


# =====================================================
# DISPLAY CHAT HISTORY
# =====================================================
for msg in st.session_state.chat_history:
    with st.chat_message("user"):
        st.markdown(msg["user"])
    with st.chat_message("assistant"):
        st.markdown(msg["assistant"])

# =====================================================
# CLICKABLE SUGGESTIONS / OPTIONS
# =====================================================
if st.session_state.get("pending_question") is None:
    if all(m.get("intent") == "greeting" for m in st.session_state.chat_history):
        st.markdown("**Try asking:**")
        cols = st.columns(2)
        for i, (sid, label, desc, q) in enumerate(SUGGESTIONS):
            cols[i % 2].button(label, key=f"sg_{sid}", help=desc, on_click=_ask, args=(q,))
    else:
        options = parse_options(st.session_state.chat_history[-1]["assistant"])
        if options:
            cols = st.columns(len(options))
            turn = len(st.session_state.chat_history)
            for col, opt in zip(cols, options):
                col.button(opt, key=f"opt_{turn}_{opt}", on_click=_ask, args=(opt,))

# =====================================================
# MAIN CHAT LOOP
# =====================================================
typed = st.chat_input("🔍 Ask anything about the Computer Engineering Department...")
question = st.session_state.pop("pending_question", None) or typed

if question:
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        placeholder = st.empty()
        placeholder.markdown(TYPING_HTML, unsafe_allow_html=True)   # typing animation

        started = time.monotonic()
        prepared = prepare_answer(question, st.session_state.chat_history)
        remaining = MIN_TYPING_SECONDS - (time.monotonic() - started)
        if remaining > 0:
            time.sleep(remaining)          # the typing dots stay visible meanwhile

        answer_text = ""
        for piece in stream_answer(prepared):
            answer_text += piece
            placeholder.markdown(answer_text)

        if not answer_text:
            answer_text = "Sorry, I couldn't produce an answer. Please try again."
            placeholder.markdown(answer_text)

    st.session_state.chat_history.append(
        {"user": question, "assistant": answer_text, "intent": prepared.intent}
    )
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