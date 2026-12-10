"""Deterministic answers for structured data: exact, instant, no LLM.
No Streamlit imports here."""
import re

from core.data import (
    curriculum_db, get_courses, get_dependents, get_failure_impacts, get_options,
    get_single_course, is_known_code, policies_db, slot_label,
)

COMMON_LABEL = "Common to all options"
_SEM_ORDER = {"first": 0, "second": 1}
OPTION_ORDER = ["AI", "Computer Systems & Network", "Control & Intelligent Systems"]
CLARIFY_PREFIX = "Which option"
LEVEL_PREFIX = "Which level"
LEVELS = ["100", "200", "300", "400", "500"]


def ask_which_level(levels: list[str] | None = None) -> str:
    levels = levels or LEVELS
    lines = [f"{LEVEL_PREFIX} are you asking about?", ""]
    lines += [f"{i}. {l} level" for i, l in enumerate(levels, 1)]
    lines += ["", "Reply with the number or the level."]
    return "\n".join(lines)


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
def render_courses(level: str, semester: str | None = None, option: str | None = None,
                   only_prereq: bool = False) -> str | None:
    courses = get_courses(level, semester, option, only_prereq)
    if not courses:
        if only_prereq and get_courses(level, semester, option):
            return f"None of the {level}-level courses list a prerequisite."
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

    title = f"{level}-level courses" + (" with prerequisites" if only_prereq else "")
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
        if total not in (None, "", "?") and not only_prereq:     # the unit total only fits a full list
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

def _grid(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    for r in rows:
        lines.append("| " + " | ".join(_cell(c) for c in r) + " |")
    return "\n".join(lines)


def _option_phrase(labels: list) -> str:
    names = [str(l) for l in labels if l]
    if len(names) <= 1:
        return f"{names[0]} option" if names else "programme"
    return ", ".join(names[:-1]) + " and " + names[-1] + " options"


def _impact_lines(imp: dict) -> list[str]:
    lines = []
    if imp["moved"]:
        rows = [
            [f"{m['code']} – {m['title']}".strip(" –"), slot_label(m["from"]), slot_label(m["to"])]
            for m in imp["moved"]
        ]
        lines += ["Courses that would be pushed back:\n", _grid(["Course", "Normally", "Earliest"], rows)]
    else:
        lines.append("No other course in my records depends on it, so only the retake is affected.")
    if imp["unplaced"]:
        lines.append("\nSome courses that list it as a prerequisite aren't in my current records: "
                     + ", ".join(imp["unplaced"]) + ".")

    last = imp["last"]
    if imp["past_end"]:
        verdict = ("**On course order alone, this pushes the last affected course past 500L, "
                   "so it could delay graduation.**")
    elif imp["moved"]:
        verdict = (f"**On course order alone, the last affected course lands in {slot_label(last)}, "
                   "which is still within the five years, so this wouldn't add a year by itself.**")
    else:
        verdict = (f"**On course order alone, the retake lands in {slot_label(last)}, "
                   "which is within the five years.**")
    return lines + ["", verdict]


def render_failure_impact(code: str, option: str | None = None) -> str | None:
    code = re.sub(r"[\s\-]", "", code).upper()
    groups = get_failure_impacts(code, option)
    if not groups:
        return None
    first = groups[0][1]
    own = get_single_course(code)
    name = f"{code} ({own['title']})" if own and own.get("title") else code

    if first.get("not_in_option"):
        return f"**{name}** isn't one of the courses for the {first['option']} option in my records."

    parts = [
        f"**If you fail {name}**\n",
        f"- **Normally taken:** {slot_label(first['start'])}",
        f"- **Retake (next time it runs):** {slot_label(first['retake'])}",
    ]
    show_headings = len(groups) > 1 or bool(option)
    for labels, imp in groups:
        parts.append(f"\n**For the {_option_phrase(labels)}**\n" if show_headings else "")
        parts += _impact_lines(imp)
    parts.append(
        "\nThis only uses the order of courses. The Handbook's carry-over rules, credit-unit limits "
        "per semester and any special arrangements aren't included, so please confirm with your "
        "level adviser or the Department office."
    )
    return "\n".join(parts)


def render_fail_general() -> str | None:
    p = policies_db.get("failed_course")
    if not p or not p.get("points"):
        return None
    lines = [f"**{p['title']}**\n"]
    for pt in p["points"]:
        src = f" ({pt['source']})" if pt.get("source") else ""
        lines.append(f"- {pt['text']}{src}")
    if p.get("closing"):
        lines.append(f"\n{p['closing']}")
    return "\n".join(lines)

def render_for_intent(qi: dict) -> str | None:
    """Return a ready-made answer for structured intents, or None to use the LLM."""
    intent = qi.get("intent")
    if intent == "list_courses" and qi.get("level"):
        return render_courses(qi["level"], qi.get("semester"), qi.get("option"),
                              qi.get("only_prereq", False))
    if intent == "need_level":
        return ask_which_level()
    if intent == "list_electives":
        return render_electives("500")
    if intent == "find_course" and qi.get("course_code"):
        return render_course(qi["course_code"])
    if intent == "grading":
        return render_grading()
    if intent == "dependents" and qi.get("course_code"):
        return (render_failure_impact(qi["course_code"], qi.get("option"))
                or render_dependents(qi["course_code"]))
    if intent == "fail_general":
        return render_fail_general()
    if intent == "list_options":
        return render_options()
    if intent == "opinion":
        return render_opinion(qi.get("level"))
    return None