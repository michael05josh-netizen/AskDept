"""Handbook (PDF) vector search. No Streamlit imports here."""
import logging
import os
import shutil
from functools import lru_cache

from langchain_community.document_loaders import PyPDFLoader
from langchain_community.embeddings.fastembed import FastEmbedEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from core.config import PERSIST_DIR, RAG_DOCS_DIR

log = logging.getLogger("askdept.retrieval")


@lru_cache(maxsize=1)
def _embeddings():
    return FastEmbedEmbeddings(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        cache_dir=os.getenv("FASTEMBED_CACHE_PATH") or None,
    )

def _build_index(embeddings):
    docs = []
    if os.path.isdir(RAG_DOCS_DIR):
        for fname in sorted(os.listdir(RAG_DOCS_DIR)):
            if not fname.lower().endswith(".pdf"):
                continue
            try:
                pages = PyPDFLoader(os.path.join(RAG_DOCS_DIR, fname)).load()
                for p in pages:
                    p.metadata["source"] = fname
                    p.metadata["type"] = "pdf"
                docs.extend(pages)
            except Exception as e:
                log.warning("Could not load %s: %s", fname, e)

    if not docs:
        # Do NOT save this to disk, or a later run would load the empty index forever
        log.warning("No handbook PDFs found in %s", RAG_DOCS_DIR)
        return FAISS.from_documents(
            [Document(page_content="No handbook documents are loaded.", metadata={})],
            embeddings,
        )

    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    db = FAISS.from_documents(splitter.split_documents(docs), embeddings)
    os.makedirs(PERSIST_DIR, exist_ok=True)
    db.save_local(PERSIST_DIR)
    return db


@lru_cache(maxsize=1)
def get_retriever():
    embeddings = _embeddings()
    if os.path.isdir(PERSIST_DIR) and os.listdir(PERSIST_DIR):
        db = FAISS.load_local(PERSIST_DIR, embeddings, allow_dangerous_deserialization=True)
    else:
        db = _build_index(embeddings)
    return db.as_retriever(search_type="mmr", search_kwargs={"k": 8, "fetch_k": 20})


def rebuild_index():
    """Delete the saved index; it is rebuilt from the PDFs on the next search."""
    if os.path.isdir(PERSIST_DIR):
        shutil.rmtree(PERSIST_DIR)
    get_retriever.cache_clear()