"""LLM clients and a safe streaming wrapper. No Streamlit imports here."""
import logging

from langchain_core.messages import AIMessageChunk
from langchain_groq import ChatGroq

from core.config import GROQ_API_KEY, GROQ_MODEL

log = logging.getLogger("askdept.llm")

llm = ChatGroq(
    groq_api_key=GROQ_API_KEY,
    model=GROQ_MODEL,
    temperature=0.3,
    streaming=True,
    max_retries=3,
    request_timeout=30,
)

llm_sync = ChatGroq(
    groq_api_key=GROQ_API_KEY,
    model=GROQ_MODEL,
    temperature=0,
    streaming=False,
    max_retries=3,
    request_timeout=30,
)

llm_voice = ChatGroq(
    groq_api_key=GROQ_API_KEY,
    model=GROQ_MODEL,
    temperature=0.7,
    streaming=False,
    max_retries=1,
    request_timeout=12,
)

def safe_stream(messages):
    """Stream the answer; on failure yield a friendly message instead of crashing."""
    try:
        for chunk in llm.stream(messages):
            yield chunk
    except Exception as e:
        log.error("LLM error: %s: %s", type(e).__name__, e)
        yield AIMessageChunk(
            content="⚠️ I couldn't reach the AI service just now. Please try again in a moment."
        )