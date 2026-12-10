"""Turn structured data into text context for the LLM. No Streamlit imports here."""
from collections import defaultdict

from core.render import render_grading
from core.data import (
    curriculum_db, get_courses, get_single_course, search_rooms, search_offices,
)

NOT_FOUND_MARKERS = (
    "not found",
    "no courses found",
    "no office information found",
    "couldn't find a specific room",
)


def is_empty_context(ctx: str) -> bool:
    c = (ctx or "").strip().lower()
    return (not c) or any(m in c for m in NOT_FOUND_MARKERS)


def build_history_text(history: list[dict]) -> str:
    if not history:
        return ""
    return "\n\n".join(
        f"User: {h['user']}\nAssistant: {h['assistant']}" for h in history[-4:]
    )


# -----------------------------------------------------
# COURSES
# -----------------------------------------------------
def build_courses_context(level: str, semester: str | None, option: str | None = None) -> str:
    courses = get_courses(level, semester, option)
    if not courses:
        return f"No courses found for {level} level{(' ' + semester + ' semester') if semester else ''}."

    is_option_level = level in ("400", "500")
    lines = []

    if not is_option_level:
        by_sem: dict = {}
        for c in courses:
            by_sem.setdefault(c["semester"], []).append(c)

        for sem in sorted(by_sem.keys()):
            sem_courses = by_sem[sem]
            total = sem_courses[0].get("total_credit_units", "?")
            lines.append(f"=== {level} Level — {sem.title()} Semester (Total: {total} units) ===")
            lines.append(f"{'Code':<12} {'Title':<45} {'Units':<6} {'Status':<20} {'Prerequisite'}")
            lines.append("-" * 100)
            for c in sem_courses:
                lines.append(
                    f"{c.get('code',''):<12} {c.get('title',''):<45} "
                    f"{c.get('unit',''):<6} {c.get('status',''):<20} {c.get('prerequisite','-')}"
                )
            lines.append("")
    else:
        by_opt_sem = defaultdict(lambda: defaultdict(list))
        for c in courses:
            opt = c.get("option") or "Common"
            by_opt_sem[opt][c["semester"]].append(c)

        for opt in sorted(by_opt_sem.keys()):
            if opt == "All":
                continue
            lines.append("=" * 60)
            lines.append(f"  OPTION: {opt}")
            lines.append("=" * 60)
            for sem in sorted(by_opt_sem[opt].keys()):
                sem_courses = by_opt_sem[opt][sem]
                total = sem_courses[0].get("total_credit_units", "?")
                lines.append(f"  --- {sem.title()} Semester (Total: {total} units) ---")
                lines.append(f"  {'Code':<12} {'Title':<45} {'Units':<6} {'Status':<20} {'Prerequisite'}")
                lines.append("  " + "-" * 96)
                for c in sem_courses:
                    lines.append(
                        f"  {c.get('code',''):<12} {c.get('title',''):<45} "
                        f"{c.get('unit',''):<6} {c.get('status',''):<20} {c.get('prerequisite','-')}"
                    )
                lines.append("")

    return "\n".join(lines)


def build_electives_context(level: str = "500") -> str:
    data = curriculum_db.get((level, "electives", "All"), {})
    courses = data.get("courses", [])
    if not courses:
        return f"No elective courses found for {level} level."

    lines = [f"=== {level} Level — Restricted Electives ==="]
    note = data.get("note")
    if note:
        lines.append(f"NOTE: {note}")
    lines.append("")
    lines.append(f"{'Code':<12} {'Title':<45} {'Units':<6} {'Status':<14} {'Prerequisite'}")
    lines.append("-" * 95)
    for c in courses:
        lines.append(
            f"{c.get('code',''):<12} {c.get('title',''):<45} "
            f"{c.get('unit',''):<6} {c.get('status',''):<14} {c.get('prerequisite','-')}"
        )
    return "\n".join(lines)


def build_course_context(code: str) -> str:
    course = get_single_course(code)
    if not course:
        return f"Course **{code}** not found in the curriculum database."

    opt_str = (
        f"\nOption     : {course.get('option')}"
        if course.get("option") and course.get("option") not in ("All", None)
        else ""
    )
    return f"""
**Course Details**
- **Code**          : {course.get('code')}
- **Title**         : {course.get('title')}
- **Units**         : {course.get('unit')}
- **Status**        : {course.get('status')}
- **Prerequisite**  : {course.get('prerequisite', '-')}
- **Level**         : {course.get('level')} Level
- **Semester**      : {str(course.get('semester','')).title()} Semester{opt_str}
""".strip()


# -----------------------------------------------------
# ROOMS / OFFICES
# -----------------------------------------------------
def build_room_context(query: str) -> str:
    rooms = search_rooms(query)

    if rooms:
        lines = ["**Classroom / Lecture Room Found:**\n"]
        for r in rooms:
            full_loc = r.get("full_location") or f"{r.get('floor','')} - {r.get('wing','')}"
            lines.append(f"**{r.get('name')}**")
            lines.append(f"Code: `{r.get('code')}`")
            lines.append(f"Floor: {r.get('floor')}")
            lines.append(f"Wing: {r.get('wing')}")
            lines.append(f"**Location:** {full_loc}")
            lines.append("")
        return "\n".join(lines)

    return """I couldn't find a specific room matching your query.

**Tip:** Try asking like this:
- "Where is 500L Lecture Room"
- "CO-B14 location"
- "500 level classroom"
"""


def build_office_context(query: str) -> str:
    offices = search_offices(query)
    if not offices:
        return (
            f"❌ No office information found for **'{query}'**.\n\n"
            "You may try searching with the full name (e.g., Dr. Ore-Ajayi)."
        )

    lines = ["**Office Found:**\n"]
    for o in offices:
        full_loc = o.get("full_location") or f"{o.get('floor','')} — {o.get('wing','')}".strip()
        lines.append(f"**{o.get('name')}**")
        lines.append(f"Code: `{o.get('code')}`")
        if o.get("role"):
            lines.append(f"Role: {o.get('role')}")
        if full_loc:
            lines.append(f"**Location:** {full_loc}")
        lines.append("")

    return "\n".join(lines)


# -----------------------------------------------------
# DISPATCH
# -----------------------------------------------------
def build_structured_context(qi: dict, question: str) -> tuple[str, str]:
    """Pick the right structured lookup for the analyzed query.
    Returns (context, strategy). Empty context means: fall back to vector search."""
    intent        = qi.get("intent", "general_info")
    level         = qi.get("level")
    semester      = qi.get("semester")
    option        = qi.get("option")
    course_code   = qi.get("course_code")
    room_query    = qi.get("room_query")
    person_query  = qi.get("person_query")
    semantic_q    = qi.get("semantic_query", question)

    if intent == "list_courses" and level:
        return build_courses_context(level, semester, option), f"structured → curriculum ({level}L)"

    if intent == "find_course" and course_code:
        return build_course_context(course_code), f"structured → single course ({course_code})"

    if intent == "find_room":
        q = room_query or semantic_q
        return build_room_context(q), f"structured → rooms ('{q}')"

    if intent == "grading":
        return render_grading() or "", "structured → grading"

    if intent == "list_electives":
        return build_electives_context("500"), "structured → electives"

    if intent == "find_office":
        q = person_query or semantic_q
        context = build_office_context(q)
        room_ctx = build_room_context(q)
        if not is_empty_context(room_ctx):
            context += "\n\n" + room_ctx
        return context, f"structured → offices ('{q}')"

    return "", "general_info (vector)"