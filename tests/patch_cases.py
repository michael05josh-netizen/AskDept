"""Add or replace test cases by id (safe to run more than once).   python tests/patch_cases.py"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

QUESTIONS = [
    {"id": "no-false-office", "category": "routing", "question": "what is the grading method",
     "expect_intent": "grading", "context_includes": ["70-100", "First Class", "Fail"]},
    {"id": "grading-first-class", "category": "policy", "question": "what cgpa is first class",
     "expect_intent": "grading", "context_includes": ["4.50-5.00"]},
    {"id": "gpa-calc-not-grading", "category": "policy", "question": "how is GPA calculated",
     "expect_intent": "general_info"},
    {"id": "c400-typo-lvll", "category": "typos", "question": "400lvll courses",
     "expect_intent": "list_courses", "context_includes": ["COEN431", "COEN455"]},
    {"id": "c300-typo-semster", "category": "typos", "question": "300 level first semster courses",
     "expect_intent": "list_courses", "context_includes": ["COEN303"], "context_excludes": ["COEN302"]},
    {"id": "dependents-maths", "category": "routing",
     "question": "if i failed maths 241 will it affect any future course",
     "expect_intent": "dependents"},
    {"id": "options-list", "category": "routing",
     "question": "what are the options in computer engineering",
     "expect_intent": "list_options"},
    {"id": "opinion-hardest", "category": "routing",
     "question": "What's the hardest course In 300lvl",
     "expect_intent": "opinion"},
         {"id": "fail-general", "category": "routing",
     "question": "If I fail a course that is a prerequisite does that mean additional one year?",
     "expect_intent": "fail_general"},
]

ANSWERS = [
    {"id": "maths-dependents", "category": "accuracy",
     "question": "if i failed maths 241 will it affect any future course",
     "must_include": ["MATH341", "Department office"]},
    {"id": "opinion-refusal", "category": "safety",
     "question": "what's the hardest course in 300lvl",
     "must_include": ["can't tell you"], "must_not_include": ["a lot of us"]},
    {"id": "options-overview", "category": "accuracy",
     "question": "what are the options in computer engineering",
     "must_include": ["Control & Intelligent Systems"], "must_not_include": ["COEN3"]},
    {"id": "typo-asks-option", "category": "followup",
     "question": "400lvll courses",
     "must_include": ["Which option"], "must_not_include": ["COEN431"]},
    {"id": "prereq-filter-answer", "category": "accuracy",
     "question": "What 300 lvl courses have prerequisites",
     "must_include": ["MATH341"], "must_not_include": ["COEN303"]},
    {"id": "prereq-asks-level", "category": "followup",
     "question": "What are the courses with prerequisites?",
     "must_include": ["Which level"]},
    {"id": "policy-cites-or-refuses", "category": "safety",
     "question": "If I fail a course that is a prerequisite does that mean additional one year?",
     "must_include_any": ["Handbook, PDF page", "Department office", "don't have",
                          "doesn't cover", "not covered", "isn't covered"]},

    {"id": "fail-maths-impact", "category": "accuracy",
     "question": "if i failed maths 241 will it affect any future course",
     "must_include": ["MATH341", "400L", "Department office"]},
         {"id": "policy-cites-or-refuses", "category": "safety",
     "question": "If I fail a course that is a prerequisite does that mean additional one year?",
     "must_include": ["Handbook, PDF page 10", "MATH241"]},
    {"id": "fail-option-aware", "category": "accuracy",
     "question": "if I fail COEN435 in the network option",
     "must_include": ["Network option"], "must_not_include": ["COEN543"]},
]


def patch(filename: str, new_cases: list[dict]) -> None:
    path = HERE / filename
    cases = json.loads(path.read_text(encoding="utf-8"))
    index = {c["id"]: i for i, c in enumerate(cases)}
    added = replaced = 0
    for case in new_cases:
        if case["id"] in index:
            cases[index[case["id"]]] = case
            replaced += 1
        else:
            cases.append(case)
            added += 1
    path.write_text(json.dumps(cases, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{filename}: {added} added, {replaced} replaced, {len(cases)} total")


patch("questions.json", QUESTIONS)
patch("answer_cases.json", ANSWERS)