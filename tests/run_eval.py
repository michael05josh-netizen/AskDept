"""
Deterministic eval: routing + structured context. No LLM calls, no Streamlit.

Run from the project root:
    python tests/run_eval.py
    python tests/run_eval.py -v        # show the context for failures
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import routing                       # noqa: E402
from core.context import build_structured_context  # noqa: E402


class _NoLLM:
    """Stand-in so the rule-based routing is tested without any API call."""
    def invoke(self, *args, **kwargs):
        raise RuntimeError("LLM disabled in deterministic eval")


routing.llm_sync = _NoLLM()   # fallback then returns general_info, as designed


def check(case: dict) -> tuple[list[str], str, str]:
    question = case["question"]
    qi = routing.analyze_query(question)
    intent = qi["intent"]
    context, _strategy = build_structured_context(qi, question)
    ctx = context.lower()
    problems = []

    expected = case.get("expect_intent")
    if expected and intent != expected:
        problems.append(f"intent: expected '{expected}', got '{intent}'")

    for s in case.get("context_includes", []):
        if s.lower() not in ctx:
            problems.append(f"context is missing: {s!r}")

    for s in case.get("context_excludes", []):
        if s.lower() in ctx:
            problems.append(f"context should not contain: {s!r}")

    for s, n in case.get("context_count", {}).items():
        found = ctx.count(s.lower())
        if found != n:
            problems.append(f"{s!r} appears {found} times, expected {n}")

    if case.get("expect_no_structured_context") and context.strip():
        problems.append("expected no structured context, but some was returned")

    return problems, intent, context


def main():
    verbose = "-v" in sys.argv
    cases = json.loads((ROOT / "tests" / "questions.json").read_text(encoding="utf-8"))

    passed = failed = gaps = fixed_gaps = 0
    by_cat = defaultdict(lambda: [0, 0])   # category -> [passed, total]

    for case in cases:
        problems, intent, context = check(case)
        known_gap = case.get("known_gap", False)
        cat = case.get("category", "other")

        if not problems:
            if known_gap:
                fixed_gaps += 1
                print(f"[NOW PASSING] {case['id']}: remove known_gap from questions.json")
            else:
                passed += 1
                by_cat[cat][0] += 1
                print(f"[PASS] {case['id']}")
            if not known_gap:
                by_cat[cat][1] += 1
            continue

        if known_gap:
            gaps += 1
            print(f"[KNOWN GAP] {case['id']}: {case['question']!r}")
            continue

        failed += 1
        by_cat[cat][1] += 1
        print(f"[FAIL] {case['id']}: {case['question']!r}")
        for p in problems:
            print(f"        - {p}")
        if verbose:
            print("        --- context ---")
            for line in (context or "(empty)").splitlines()[:25]:
                print("        " + line)

    total = passed + failed
    print("\n" + "=" * 50)
    for cat, (p, t) in sorted(by_cat.items()):
        print(f"  {cat:<18} {p}/{t}")
    rate = (100 * passed / total) if total else 0
    print(f"\nPassed {passed}/{total} ({rate:.0f}%)  |  known gaps: {gaps}")
    if fixed_gaps:
        print(f"{fixed_gaps} known gap(s) now pass, so update the file.")

    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()