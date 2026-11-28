import os
import time

import streamlit as st
from langchain_community.document_loaders import PyPDFLoader
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_text_splitters import RecursiveCharacterTextSplitter

from core.config import PERSIST_DIR, RAG_DOCS_DIR
from core.context import build_history_text, build_structured_context, is_empty_context
from core.data import classrooms_db, curriculum_stats, offices_db
from core.llm import safe_stream
from core.routing import analyze_query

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
    .block-container {
        padding-top: 1.2rem !important;
        padding-bottom: 1rem;
    }
    h1 {
        font-size: 1.85rem !important;
        margin-top: 0.3rem !important;
        margin-bottom: 0.4rem !important;
        font-weight: 700;
        text-align: center;
    }
    @media (max-width: 768px) {
        h1 {
            font-size: 1.65rem !important;
            margin-top: 0.5rem !important;
        }
        .block-container {
            padding-top: 1rem !important;
        }
    }
    .stChatInput {
        padding-bottom: 0.8rem;
    }
</style>
""", unsafe_allow_html=True)

# =====================================================
# SPLASH SCREEN (2 seconds)
# =====================================================
if "splash_shown" not in st.session_state:
    st.markdown("""
    <style>
    .splash {
        position: fixed;
        top: 0;
        left: 0;
        width: 100%;
        height: 100vh;
        background: linear-gradient(135deg, #1e40af, #3b82f6);
        display: flex;
        align-items: center;
        justify-content: center;
        z-index: 9999;
        color: white;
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
# HEADER
# =====================================================
st.markdown("<h1>AskDept 🏫</h1>", unsafe_allow_html=True)
st.markdown(
    "<p style='text-align: center; color: #555; margin-top: -8px;'>"
    "Computer Engineering • ABU Zaria</p>",
    unsafe_allow_html=True,
)
st.markdown("---")

# =====================================================
# SESSION STATE
# =====================================================
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "eval_log" not in st.session_state:
    st.session_state.eval_log = []
if "splash_shown" not in st.session_state:
    st.session_state.splash_shown = False

# =====================================================
# VECTOR STORE (handbook search)
# =====================================================
@st.cache_resource
def get_embeddings():
    return HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")


@st.cache_resource
def load_or_create_vectorstore():
    embeddings = get_embeddings()

    if os.path.exists(PERSIST_DIR) and os.listdir(PERSIST_DIR):
        return FAISS.load_local(
            PERSIST_DIR, embeddings, allow_dangerous_deserialization=True
        )

    all_docs = []
    if os.path.exists(RAG_DOCS_DIR):
        for fname in os.listdir(RAG_DOCS_DIR):
            if fname.lower().endswith(".pdf"):
                try:
                    loader = PyPDFLoader(os.path.join(RAG_DOCS_DIR, fname))
                    docs = loader.load()
                    for d in docs:
                        d.metadata["source"] = fname
                        d.metadata["type"] = "pdf"
                    all_docs.extend(docs)
                except Exception as e:
                    st.warning(f"Could not load {fname}: {e}")

    if not all_docs:
        from langchain_core.documents import Document
        all_docs = [Document(page_content="placeholder", metadata={})]

    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    splits = splitter.split_documents(all_docs)
    db = FAISS.from_documents(splits, embeddings)

    os.makedirs(PERSIST_DIR, exist_ok=True)
    db.save_local(PERSIST_DIR)
    return db


vector_db = load_or_create_vectorstore()
retriever = vector_db.as_retriever(
    search_type="mmr",
    search_kwargs={"k": 8, "fetch_k": 20},
)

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
        qi = analyze_query(question)

    intent     = qi.get("intent", "general_info")
    semantic_q = qi.get("semantic_query", question)

    if intent == "greeting":
        reply = (
            "Hello! 👋 I'm **AskDept**, your Computer Engineering department assistant at ABU Zaria.\n\n"
            "You can ask me about courses, lecturers' offices, labs, or department information."
        )
        with st.chat_message("assistant"):
            st.markdown(reply)
        st.session_state.chat_history.append({"user": question, "assistant": reply})

    else:
        # 1) structured lookup (courses, rooms, offices, electives)
        context, strategy = build_structured_context(qi, question)

        # 2) fall back to handbook search when structured data has nothing
        if is_empty_context(context) or intent in ("general_info", "other"):
            vector_docs = retriever.invoke(semantic_q)
            vec_context = "\n\n".join(d.page_content for d in vector_docs)

            if not is_empty_context(context):
                context = context + "\n\n--- Additional information from handbook ---\n\n" + vec_context
            else:
                context = vec_context
            strategy = "vector search"

        history_text = build_history_text(st.session_state.chat_history)

        system_prompt = f"""You are AskDept, a friendly and knowledgeable assistant for the Computer Engineering Department at Ahmadu Bello University (ABU) Zaria.

Answer using ONLY the provided context. Be clear, helpful and direct.

Guidelines:
- Never make up information. Use only facts that appear in the context.
- Answer only what was asked. Do not add extra courses, offices, rooms or topics the user did not ask about.
- If the answer is not in the context, say clearly that you don't have that information, then stop. Do not offer unrelated alternatives from the context. You may suggest one short way to rephrase, or tell them to contact the department office.
- When the context lists several options, never merge them into a single table without saying which option each course belongs to. Either add an "Option(s)" column or show a separate table per option, and say which courses are common to all options.
- If the user asks about a specific course code, lecturer or room that does not appear in the context, say it is not in your records. Do not substitute a different one.
- For yes/no questions, begin with the exact distinction the data supports. For electives: no single elective is compulsory, but students must take the required number of units from the list.
- Use markdown tables for course lists. For single facts (a credit total, an office location) answer in one or two sentences.
- Keep answers concise and friendly.
Chat History:
{history_text}

--- Context ---
{context}
--- End of Context ---"""

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=question),
        ]

        with st.chat_message("assistant"):
            placeholder = st.empty()
            answer_text = ""
            for chunk in safe_stream(messages):
                if chunk.content:
                    answer_text += chunk.content
                    placeholder.markdown(answer_text)

        st.session_state.chat_history.append({"user": question, "assistant": answer_text})
        st.session_state.eval_log.append({
            "question": question,
            "intent": intent,
            "strategy": strategy,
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
    import shutil
    if os.path.exists(PERSIST_DIR):
        shutil.rmtree(PERSIST_DIR)
    st.cache_resource.clear()
    st.sidebar.success("Vector DB cleared. Refresh the page.")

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