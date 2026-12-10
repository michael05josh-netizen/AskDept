"""Query analysis: decide what the user is asking. No Streamlit imports here."""
import difflib
import json
import re

from langchain_core.messages import HumanMessage, SystemMessage

from core.data import canonical_code, get_single_course, is_known_code
from core.llm import llm_sync


def is_electives_query(text: str) -> bool:
    return bool(re.search(r"\belectives?\b", text.lower()))


# -----------------------------------------------------
# LEVEL AND SEMESTER (tolerant of typos)
# -----------------------------------------------------
_LEVEL_SPELLINGS = ("level", "levels", "lvl", "lvls")
_COURSE_WORDS = {"course", "courses", "subject", "subjects"}
_SEM_SPELLINGS = ("semester", "semesters", "sem", "sems")


def _looks_like_level_word(word: str) -> bool:
    w = word.lower()
    if w == "l":
        return True
    return bool(difflib.get_close_matches(w, _LEVEL_SPELLINGS, n=1, cutoff=0.75))


def detect_level(text: str) -> str | None:
    """Find a level (100-500) even with typos: 400lvll, levle 400, 300 lvels, 400 courses."""
    q = text.lower()
    # number first: "400 level", "400lvl", "400lvll", "400-level", "400l", "400 courses"
    for m in re.finditer(r"\b([1-5]00)\s*[-\s]?([a-z]{1,8})\b", q):
        word = m.group(2)
        if word in _COURSE_WORDS or _looks_like_level_word(word):
            return m.group(1)
    # word first: "level 400", "lvl400", "L400", "levle 400"
    for m in re.finditer(r"\b([a-z]{1,8})\s*[-\s]?([1-5]00)\b", q):
        if _looks_like_level_word(m.group(1)):
            return m.group(2)
    return None


def detect_semester(text: str) -> str | None:
    """first / second semester, tolerant of typos such as 'first semster'."""
    q = text.lower()
    for m in re.finditer(r"\b(first|1st|second|2nd)\s+([a-z]{2,10})\b", q):
        if difflib.get_close_matches(m.group(2), _SEM_SPELLINGS, n=1, cutoff=0.7):
            return "first" if m.group(1) in ("first", "1st") else "second"
    return None


def detect_option(text: str) -> str | None:
    q = text.lower()
    if re.search(r'\b(ai|artificial intelligence)\b', q):
        return "AI"
    if re.search(r'\b(network(ing)?|computer systems?)\b', q):
        return "Computer Systems & Network"
    if re.search(r'\b(control|intelligent systems?|robotics)\b', q):
        return "Control & Intelligent Systems"
    return None


# -----------------------------------------------------
# QUESTION TYPES
# -----------------------------------------------------
_GRADING_RE = re.compile(
    r"\b(grading|grade scale|grading scale|scoring|grade points?|letter grades?|"
    r"degree classification|class of degree|first class|second class|third class)\b"
)
_CALC_RE = re.compile(r"\b(calculat\w*|comput(e|ed|es|ing|ation)|formula|work out)\b")

_DEPENDS_RE = re.compile(
    r"\b(fail(ed|ing|s)?|carry\s?-?over|carried over|affect\w*|depend\w*|unlock\w*|lead\s+to)\b"
    r"|\b(stop|block|prevent|hold)\w*\s+(me|us)\b"
)
_OPINION_RE = re.compile(
    r"\b(hardest|toughest|easiest|most\s+difficult|least\s+difficult|most\s+stressful|worst|"
    r"most\s+boring|best\s+(course|lecturer|option)|(easy|hard|tough)\s+(course|one|option))\b"
)
_OPTIONS_RE = re.compile(r"\b(options?|streams?|speciali[sz]ations?|tracks?)\b")


def is_grading_query(text: str) -> bool:
    """Questions about the grading scale. 'How is GPA calculated' goes to the handbook instead."""
    q = text.lower()
    return bool(_GRADING_RE.search(q)) and not _CALC_RE.search(q)


def is_dependents_query(text: str) -> bool:
    return bool(_DEPENDS_RE.search(text.lower()))


def is_opinion_query(text: str) -> bool:
    return bool(_OPINION_RE.search(text.lower()))


def is_options_query(text: str) -> bool:
    return bool(_OPTIONS_RE.search(text.lower()))

_PREREQ_WORD_RE = re.compile(r"\b(pre-?requisites?|pre-?reqs?)\b")
_COURSES_WORD_RE = re.compile(r"\b(courses|subjects)\b")


def is_prereq_list_query(text: str) -> bool:
    """'Which 300 level courses have prerequisites?' (a list question, not 'what if I fail one')."""
    q = text.lower()
    return bool(
        _PREREQ_WORD_RE.search(q) and _COURSES_WORD_RE.search(q) and not _DEPENDS_RE.search(q)
    )
_FAIL_RE = re.compile(
    r"\b(if|when|after|once)\b.{0,30}\bfail(ed|ing|s)?\b"
    r"|\b(i|we|students?|someone)\s+(fail|failed)\b"
    r"|\bfailing\s+(a|an|any|the|my)\b"
    r"|\bcarry\s?-?over\b|\bcarried over\b"
)
_FAIL_STATS_RE = re.compile(r"\b(most|often|usually|commonly|mostly)\b")
_OPTION_WORD_RE = re.compile(r"\b(option|stream|track)\b")


def is_fail_query(text: str) -> bool:
    q = text.lower()
    return bool(_FAIL_RE.search(q)) and not _FAIL_STATS_RE.search(q)

def _simple(intent: str, raw: str, **extra) -> dict:
    base = {
        "intent": intent, "level": None, "semester": None, "option": None,
        "course_code": None, "room_query": None, "person_query": None,
        "semantic_query": raw,
    }
    base.update(extra)
    return base


# -----------------------------------------------------
# ANALYSIS
# -----------------------------------------------------
def _pre_extract(raw: str) -> dict:
    q = raw.lower().strip()

    level = detect_level(raw)
    if level is None:
        for pattern, val in (
            (r'\bfirst[- ]year\b', "100"),
            (r'\bfreshm[ae]n\b', "100"),
            (r'\bpart\s*one\b', "100"),
            (r'\bpart\s*two\b', "200"),
            (r'\bpart\s*three\b', "300"),
            (r'\bpart\s*four\b', "400"),
            (r'\bpart\s*five\b', "500"),
        ):
            if re.search(pattern, q):
                level = val
                break

    semester = detect_semester(raw)

    course_code = None
    for m in re.finditer(r'\b([A-Za-z]{2,5})[\s\-]*(\d{3}[A-Za-z]?)\b', raw):
        candidate = canonical_code(m.group(1), m.group(2))
        if get_single_course(candidate) or is_known_code(candidate):
            course_code = candidate
            break

    option = detect_option(raw)

    is_greeting = bool(re.match(
        r'^(hi+|hello+|hey+|good\s+(morning|afternoon|evening)|howdy|sup|what.?s up)[!?,.\s]*$', q
    ))

    return {
        "level": level,
        "semester": semester,
        "course_code": course_code,
        "option": option,
        "is_greeting": is_greeting,
    }


def analyze_query(raw_query: str) -> dict:
    pre = _pre_extract(raw_query)
    q_lower = raw_query.lower().strip()

    is_location_query = bool(re.search(
        r'\b(where is|where are|location|classrooms?|venue|rooms?|lecture rooms?|theatre)\b', q_lower
    ))
    is_office_query = bool(re.search(
        r'\b(dr|prof|professor|lecturer|hod|engr)\b|office of', q_lower
    ))

    if pre["is_greeting"]:
        return _simple("greeting", raw_query)

    if is_opinion_query(raw_query):
        return _simple("opinion", raw_query, level=pre["level"])

    if is_office_query:
        return {
            "intent": "find_office",
            "level": pre["level"],
            "semester": pre["semester"],
            "option": pre.get("option"),
            "course_code": pre["course_code"],
            "room_query": None,
            "person_query": raw_query,
            "semantic_query": raw_query,
        }

    if is_electives_query(raw_query):
        return _simple("list_electives", raw_query, level="500", option=pre.get("option"))

    if is_grading_query(raw_query):
        return _simple("grading", raw_query)

    if pre["course_code"] and is_dependents_query(raw_query):
        said_option = pre["option"] if _OPTION_WORD_RE.search(q_lower) else None
        return _simple("dependents", raw_query, course_code=pre["course_code"],
                       level=pre["level"], option=said_option)

    if is_fail_query(raw_query) and not pre["course_code"]:
        return _simple("fail_general", raw_query)

    if is_prereq_list_query(raw_query) and not pre["course_code"]:
        if pre["level"]:
            return {
                "intent": "list_courses",
                "level": pre["level"],
                "semester": pre["semester"],
                "option": pre.get("option"),
                "course_code": None,
                "room_query": None,
                "person_query": None,
                "semantic_query": raw_query,
                "only_prereq": True,
            }
        return _simple("need_level", raw_query)

    if is_options_query(raw_query) and not (pre["level"] or pre["option"] or pre["course_code"]):
        return _simple("list_options", raw_query)

    if pre["level"] and is_location_query:
        return {
            "intent": "find_room",
            "level": pre["level"],
            "semester": pre["semester"],
            "option": pre.get("option"),
            "course_code": None,
            "room_query": f"{pre['level']} level classroom",
            "person_query": None,
            "semantic_query": f"{pre['level']} level lecture room",
        }

    if pre["course_code"]:
        return {
            "intent": "find_course",
            "level": pre["level"],
            "semester": pre["semester"],
            "option": pre.get("option"),
            "course_code": pre["course_code"],
            "room_query": None,
            "person_query": None,
            "semantic_query": raw_query,
        }

    if pre["level"] and not is_location_query:
        return {
            "intent": "list_courses",
            "level": pre["level"],
            "semester": pre["semester"],
            "option": pre.get("option"),
            "course_code": pre["course_code"],
            "room_query": None,
            "person_query": None,
            "semantic_query": f"{pre['level']} level courses",
        }


    # LLM fallback for everything the rules did not catch
    prompt = f"""Query: "{raw_query}"
Return ONLY valid JSON:
{{
  "intent": "find_room | find_office | list_courses | find_course | general_info",
  "room_query": null,
  "person_query": null,
  "semantic_query": "{raw_query}"
}}"""

    try:
        result = llm_sync.invoke([
            SystemMessage(content="Return only valid JSON."),
            HumanMessage(content=prompt),
        ])
        raw_text = result.content.strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.split("```")[1].replace("json", "").strip()
        llm_out = json.loads(raw_text)
    except Exception:
        llm_out = {"intent": "general_info", "room_query": None,
                   "person_query": None, "semantic_query": raw_query}

    return {
        "intent": llm_out.get("intent", "general_info"),
        "level": pre["level"],
        "semester": pre["semester"],
        "option": pre.get("option"),
        "course_code": pre["course_code"],
        "room_query": llm_out.get("room_query"),
        "person_query": llm_out.get("person_query"),
        "semantic_query": llm_out.get("semantic_query", raw_query),
    }