import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.retrieval import get_retriever

q = " ".join(sys.argv[1:]) or "what is the grading method"
for i, d in enumerate(get_retriever().invoke(q), 1):
    print(f"--- chunk {i} (page {d.metadata.get('page')}) ---")
    print(d.page_content[:350].replace("\n", " "))