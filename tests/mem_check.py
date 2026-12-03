import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psutil
from core.retrieval import get_retriever

get_retriever().invoke("what is the grading method")
mb = psutil.Process(os.getpid()).memory_info().rss / 1024 / 1024
print(f"Memory after loading index and one search: {mb:.0f} MB")