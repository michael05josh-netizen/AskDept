"""Show how a question is handled, and what the handbook search returns for it.
    python tests/ask_debug.py "if I fail a prerequisite does that add a year"
    python tests/ask_debug.py "if I fail a prerequisite does that add a year" --find carry,repeat,extra year,re-sit
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.answer import prepare_answer
from core.retrieval import get_retriever

args = sys.argv[1:]
find = []
if "--find" in args:
    i = args.index("--find")
    find = [t.strip().lower() for t in " ".join(args[i + 1:]).split(",") if t.strip()]
    args = args[:i]
question = " ".join(args) or "if i fail a course that is a prerequisite does that add a year"

p = prepare_answer(question)
print("intent:", p.intent, "| strategy:", p.strategy)

print("\n--- handbook chunks the search returns ---")
for n, d in enumerate(get_retriever().invoke(question), 1):
    page = d.metadata.get("page")
    page_no = page + 1 if isinstance(page, int) else "?"          # PDF viewer page number
    text = " ".join(d.page_content.split())
    hits = [t for t in find if t in text.lower()]
    note = f"   <-- mentions: {', '.join(hits)}" if hits else ""
    print(f"\n{n}. PDF page {page_no}{note}")
    if hits:
        i = text.lower().find(hits[0])
        print("   ..." + text[max(0, i - 200): i + 300] + "...")
    else:
        print("   " + text[:300] + ("..." if len(text) > 300 else ""))