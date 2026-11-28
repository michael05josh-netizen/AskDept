"""Paths and environment settings. No Streamlit imports here."""
import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR       = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR       = os.path.join(BASE_DIR, "data")
CURRICULUM_DIR = os.path.join(DATA_DIR, "curriculum")
STRUCTURED_DIR = os.path.join(DATA_DIR, "structured")
RAG_DOCS_DIR   = os.path.join(DATA_DIR, "rag_docs")
PERSIST_DIR    = os.path.join(BASE_DIR, "vectorstore")

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL   = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

# LangSmith tracing only if a key is actually configured
LANGCHAIN_API_KEY = os.getenv("LANGCHAIN_API_KEY", "")
if LANGCHAIN_API_KEY:
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = LANGCHAIN_API_KEY