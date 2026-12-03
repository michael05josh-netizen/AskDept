FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FASTEMBED_CACHE_PATH=/app/.fastembed_cache

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY core ./core
COPY data ./data
COPY api.py .

# Fail the build loudly if the handbook is missing
RUN ls data/rag_docs/*.pdf

# Download the embedding model and build the handbook index at build time,
# so the container never does this work at startup
RUN python -c "from core.retrieval import get_retriever; get_retriever()"

EXPOSE 10000
CMD ["sh", "-c", "uvicorn api:app --host 0.0.0.0 --port ${PORT:-10000}"]