"""Where does the grade scale live in the handbook, does search find it,
and does the model actually receive it?     python tests/find_in_handbook.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langchain_community.document_loaders import PyPDFLoader

from core.answer import prepare_answer
from core.config import RAG_DOCS_DIR
from core.retrieval import get_retriever

TERMS = ["70 - 100", "70-100", "70 – 100", "first class", "grade point"]


def has_scale(text: str) -> bool:
    t = text.lower()
    return ("first class" in t) or ("grade point" in t and "70" in t)


print("=== 1. Is the scale in the PDF text? ===")
shown = 0
for pdf in sorted(Path(RAG_DOCS_DIR).glob("*.pdf")):
    pages = PyPDFLoader(str(pdf)).load()
    print(f"{pdf.name}: {len(pages)} pages")
    for p in pages:
        low = p.page_content.lower()
        hit = next((t for t in TERMS if t in low), None)
        if hit and shown < 4:
            shown += 1
            i = low.find(hit)
            print(f"\n--- page {p.metadata.get('page')} (matched {hit!r}) ---")
            print(p.page_content[max(0, i - 150): i + 450].replace("\n", " "))
if shown == 0:
    print("NOT FOUND in any page.")

print("\n=== 2. Does search return it? ===")
retriever = get_retriever()
for q in [
    "what is the grading method",
    "grading system letter grades grade points CGPA degree classification first class",
]:
    print(f"\nquery: {q}")
    for i, d in enumerate(retriever.invoke(q), 1):
        flag = "  <-- HAS THE SCALE" if has_scale(d.page_content) else ""
        print(f"  {i}. page {d.metadata.get('page')}{flag}")

print("\n=== 3. What the model actually receives for the real question ===")
prepared = prepare_answer("what is the grading method")
print("intent:", prepared.intent, "| strategy:", prepared.strategy)
print("context contains the scale:", has_scale(prepared.context))