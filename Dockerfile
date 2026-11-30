FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.hf_cache

WORKDIR /app

# CPU-only torch keeps the image far smaller than the default CUDA build
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY core ./core
COPY data ./data
COPY api.py .

# Fail the build loudly if the handbook is missing
RUN ls data/rag_docs/*.pdf

# Bake the embedding model and the handbook index into the image,
# so the first request does not wait on downloads or indexing
RUN python -c "from core.retrieval import get_retriever; get_retriever()"

ENV HF_HUB_OFFLINE=1
EXPOSE 7860

# Railway and similar hosts provide $PORT; default 7860 for Hugging Face Spaces
CMD ["sh", "-c", "uvicorn api:app --host 0.0.0.0 --port ${PORT:-7860}"]