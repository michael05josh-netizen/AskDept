"""Deterministic answers for structured data: exact, instant, no LLM.
No Streamlit imports here."""
from core.data import curriculum_db, get_courses, get_single_course

COMMON_LABEL = "Common to all options"
_SEM_ORDER = {"first": 0, "second": 1}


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


def render_courses(level: str, semester: str | None = None, option: str | None = None) -> str | None:
    courses = get_courses(level, semester, option)
    if not courses:
        return None

    groups: dict = {}
    for c in courses:
        groups.setdefault((c["semester"], c.get("option") or ""), []).append(c)

    def sort_key(k):
        sem, opt = k
        return (_SEM_ORDER.get(sem, 9), opt == COMMON_LABEL, opt)

    scope = f"{level}-level"
    if semester:
        scope += f", {semester} semester"
    if option:
        scope += f", {option} option"
    parts = [f"Here are the **{scope}** courses:\n"]

    for sem, opt in sorted(groups, key=sort_key):
        group = groups[(sem, opt)]
        title = f"{sem.title()} Semester"
        if opt:
            title = f"{opt} — {title}"
        total = group[0].get("total_credit_units")
        if total not in (None, "", "?"):
            title += f" ({total} units)"
        parts.append(f"**{title}**\n\n{_table(group)}\n")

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


def render_for_intent(qi: dict) -> str | None:
    """Return a ready-made answer for structured intents, or None to use the LLM."""
    intent = qi.get("intent")
    if intent == "list_courses" and qi.get("level"):
        return render_courses(qi["level"], qi.get("semester"), qi.get("option"))
    if intent == "list_electives":
        return render_electives("500")
    if intent == "find_course" and qi.get("course_code"):
        return render_course(qi["course_code"])
    return None