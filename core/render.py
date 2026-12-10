"""Deterministic answers for structured data: exact, instant, no LLM.
No Streamlit imports here."""
import re

from core.data import (
    curriculum_db, get_courses, get_dependents, get_options, get_single_course,
    is_known_code, policies_db,
)

COMMON_LABEL = "Common to all options"
_SEM_ORDER = {"first": 0, "second": 1}
OPTION_ORDER = ["AI", "Computer Systems & Network", "Control & Intelligent Systems"]
CLARIFY_PREFIX = "Which option"


def _ordered_options(labels) -> list[str]:
    known = [o for o in OPTION_ORDER if o in labels]
    extra = sorted(l for l in labels if l not in OPTION_ORDER)
    return known + extra


def ask_which_option(level: str, semester: str | None, options: list[str]) -> str:
    scope = f"{level}-level" + (f" {semester}-semester" if semester else "")
    lines = [f"{CLARIFY_PREFIX} do you mean for the {scope} courses?", ""]
    lines += [f"{i}. {o}" for i, o in enumerate(options, 1)]
    lines += ["", "Reply with the number or the option name."]
    return "\n".join(lines)


def _cell(v) -> str:
    s = str(v if v is not None else "").replace("|", "/").replace("\n", " ").strip()
    return "–" if s in ("", "-") else s


def _table(courses: list[dict]) -> str:
    lines = [
        "| Code | Title | Units | Status | Prerequisite |",
        "|------|-------|-------|--------|--------------|",
    ]
    for c in courses:
        lines.append(
            f"| {_cell(c.get('code'))} | {_cell(c.get('title'))} | {_cell(c.get('unit'))} "
            f"| {_cell(c.get('status'))} | {_cell(c.get('prerequisite'))} |"
        )
    return "\n".join(lines)


# -----------------------------------------------------
# COURSES
# -----------------------------------------------------
def render_courses(level: str, semester: str | None = None, option: str | None = None) -> str | None:
    courses = get_courses(level, semester, option)
    if not courses:
        return None

    if not option:
        labels = {
            c.get("option") for c in courses
            if c.get("option") and c.get("option") != COMMON_LABEL
        }
        if len(labels) > 1:
            return ask_which_option(level, semester, _ordered_options(labels))

    groups: dict = {}
    for c in courses:
        groups.setdefault((c["semester"], c.get("option") or ""), []).append(c)

    def sort_key(k):
        sem, opt = k
        return (_SEM_ORDER.get(sem, 9), opt == COMMON_LABEL, opt)

    title = f"{level}-level courses"
    if semester:
        title += f", {semester} semester"
    if option:
        title += f", {option} option"
    parts = [f"**{title}**\n"]

    for sem, opt in sorted(groups, key=sort_key):
        group = groups[(sem, opt)]
        heading = f"{sem.title()} Semester"
        if opt:
            heading = f"{opt} — {heading}"
        total = group[0].get("total_credit_units")
        if total not in (None, "", "?"):
            heading += f" ({total} units)"
        parts.append(f"**{heading}**\n\n{_table(group)}\n")

    return "\n".join(parts)


def render_electives(level: str = "500") -> str | None:
    data = curriculum_db.get((level, "electives", "All"), {})
    courses = data.get("courses", [])
    if not courses:
        return None
    parts = [f"**{level}-level restricted electives**\n"]
    if data.get("note"):
        parts.append(f"{data['note']}\n")
    parts.append(_table(courses))
    return "\n".join(parts)


def render_course(code: str) -> str | None:
    c = get_single_course(code)
    if not c:
        return None
    lines = [
        f"**{c.get('code')} — {c.get('title')}**\n",
        f"- **Units:** {c.get('unit')}",
        f"- **Status:** {c.get('status')}",
        f"- **Prerequisite:** {_cell(c.get('prerequisite'))}",
        f"- **Level:** {c.get('level')}",
        f"- **Semester:** {str(c.get('semester', '')).title()}",
    ]
    if c.get("option") and c["option"] != "All":
        lines.append(f"- **Option(s):** {c['option']}")
    return "\n".join(lines)


# -----------------------------------------------------
# POLICY, PREREQUISITES, OPTIONS, OPINIONS
# -----------------------------------------------------
def render_grading() -> str | None:
    g = policies_db.get("grading_scale")
    if not g or not g.get("rows"):
        return None
    cols = g["columns"]
    lines = [
        f"**{g['title']}**\n",
        "| " + " | ".join(cols) + " |",
        "|" + "|".join("---" for _ in cols) + "|",
    ]
    for row in g["rows"]:
        lines.append("| " + " | ".join(_cell(c) for c in row) + " |")
    if g.get("note"):
        lines.append(f"\n{g['note']}")
    return "\n".join(lines)


def render_dependents(code: str) -> str | None:
    code = re.sub(r"[\s\-]", "", code).upper()
    if not is_known_code(code):
        return None
    own = get_single_course(code)
    name = f"{code} ({own['title']})" if own and own.get("title") else code
    note = (
        "This only shows which courses list it as a prerequisite. The Handbook's rules on "
        "carry-overs and re-registration decide what happens next, so confirm with the Department office."
    )
    deps = get_dependents(code)
    if not deps:
        return f"**{name}**\n\nNo course in my records lists it as a prerequisite.\n\n{note}"

    def rows(items):
        out = []
        for c in items:
            row = dict(c)
            row["title"] = f"{c.get('title', '')} ({c.get('level', '?')}L, {c.get('semester', '?')} sem)"
            out.append(row)
        return out

    direct = [c for c in deps if c["depth"] == 1]
    later = [c for c in deps if c["depth"] > 1]
    parts = [f"**Courses that depend on {name}**\n", "Directly:\n", _table(rows(direct))]
    if later:
        parts += ["\nFurther down the chain:\n", _table(rows(later))]
    parts.append(f"\n{note}")
    return "\n".join(parts)


def render_options() -> str | None:
    info = get_options()
    if not info["options"]:
        return None
    names = _ordered_options(set(info["options"]))
    levels = " and ".join(f"{l} level" for l in info["levels"])
    lines = ["**Options in Computer Engineering**\n", f"At {levels}, you follow one of these options:\n"]
    lines += [f"{i}. {o}" for i, o in enumerate(names, 1)]
    lines.append("\nTell me an option and a level and I'll show you its courses.")
    return "\n".join(lines)


def render_opinion(level: str | None = None) -> str:
    target = f"**{level} level courses**" if level else "**300 level courses**"
    return (
        "I can't tell you which course is the hardest or the best. That's different for every student, "
        "and it isn't something I have data on. What I can show you is what each course involves: "
        "its units, status and prerequisites.\n\n"
        f"Want me to pull up {target}?"
    )


def render_for_intent(qi: dict) -> str | None:
    """Return a ready-made answer for structured intents, or None to use the LLM."""
    intent = qi.get("intent")
    if intent == "list_courses" and qi.get("level"):
        return render_courses(qi["level"], qi.get("semester"), qi.get("option"))
    if intent == "list_electives":
        return render_electives("500")
    if intent == "find_course" and qi.get("course_code"):
        return render_course(qi["course_code"])
    if intent == "grading":
        return render_grading()
    if intent == "dependents" and qi.get("course_code"):
        return render_dependents(qi["course_code"])
    if intent == "list_options":
        return render_options()
    if intent == "opinion":
        return render_opinion(qi.get("level"))
    return None