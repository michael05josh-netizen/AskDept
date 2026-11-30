"""
End-to-end eval: calls the real LLM and checks the written answers.
Needs internet and your GROQ_API_KEY. Answers vary between runs, so a
borderline test may flip; run it twice before trusting a failure.

    python tests/run_answer_eval.py
    python tests/run_answer_eval.py -v      # print every answer
"""
import re
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.answer import answer_question  # noqa: E402

PAUSE_SECONDS = 2   # stay under free-tier rate limits


def norm(s: str) -> str:
    s = s.lower()
    for ch in ("\u202f", "\u00a0", "\u2009"):      # odd space characters
        s = s.replace(ch, " ")
    for ch in ("\u2010", "\u2011", "\u2013", "\u2014"):   # odd dashes
        s = s.replace(ch, "-")
    s = s.replace("\u2019", "'")
    return re.sub(r"\s+", " ", s)


def check(case: dict, answer: str) -> list[str]:
    a = norm(answer)
    problems = []

    for s in case.get("must_include", []):
        if norm(s) not in a:
            problems.append(f"missing: {s!r}")

    any_of = case.get("must_include_any")
    if any_of and not any(norm(s) in a for s in any_of):
        problems.append(f"none of these appear: {any_of}")

    for s in case.get("must_not_include", []):
        if norm(s) in a:
            problems.append(f"should not contain: {s!r}")

    for s, n in case.get("count_max", {}).items():
        found = a.count(norm(s))
        if found > n:
            problems.append(f"{s!r} appears {found} times, max {n}")

    start = a.strip().lstrip("*_#> ").strip()
    for s in case.get("must_not_start_with", []):
        if start.startswith(norm(s)):
            problems.append(f"answer should not start with {s!r}")

    return problems


def main():
    verbose = "-v" in sys.argv
    cases = json.loads((ROOT / "tests" / "answer_cases.json").read_text(encoding="utf-8"))

    passed = failed = errors = gaps = fixed_gaps = 0
    by_cat = defaultdict(lambda: [0, 0])

    for i, case in enumerate(cases):
        if i:
            time.sleep(PAUSE_SECONDS)

        result = answer_question(case["question"], case.get("history"))
        answer = result["reply"]
        known_gap = case.get("known_gap", False)
        cat = case.get("category", "other")

        if "couldn't reach the ai service" in norm(answer):
            errors += 1
            print(f"[ERROR] {case['id']}: LLM unavailable (not counted)")
            continue

        problems = check(case, answer)

        if not problems:
            if known_gap:
                fixed_gaps += 1
                print(f"[NOW PASSING] {case['id']}: remove known_gap")
            else:
                passed += 1
                by_cat[cat][0] += 1
                by_cat[cat][1] += 1
                print(f"[PASS] {case['id']}")
        elif known_gap:
            gaps += 1
            print(f"[KNOWN GAP] {case['id']}")
        else:
            failed += 1
            by_cat[cat][1] += 1
            print(f"[FAIL] {case['id']}: {case['question']!r}")
            for p in problems:
                print(f"        - {p}")
            print("        --- answer ---")
            for line in answer.splitlines()[:12]:
                print("        " + line)

        if verbose and not problems:
            print("        --- answer ---")
            for line in answer.splitlines()[:12]:
                print("        " + line)

    total = passed + failed
    print("\n" + "=" * 50)
    for cat, (p, t) in sorted(by_cat.items()):
        print(f"  {cat:<12} {p}/{t}")
    rate = (100 * passed / total) if total else 0
    print(f"\nPassed {passed}/{total} ({rate:.0f}%)  |  known gaps: {gaps}  |  LLM errors: {errors}")
    if fixed_gaps:
        print(f"{fixed_gaps} known gap(s) now pass.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()