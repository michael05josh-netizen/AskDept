"""Query analysis: decide what the user is asking. No Streamlit imports here."""
import json
import re

from langchain_core.messages import HumanMessage, SystemMessage

from core.data import get_single_course
from core.llm import llm_sync


def is_electives_query(text: str) -> bool:
    return bool(re.search(r"\belectives?\b", text.lower()))

def detect_option(text: str) -> str | None:
    q = text.lower()
    if re.search(r'\b(ai|artificial intelligence)\b', q):
        return "AI"
    if re.search(r'\b(network(ing)?|computer systems?)\b', q):
        return "Computer Systems & Network"
    if re.search(r'\b(control|intelligent systems?|robotics)\b', q):
        return "Control & Intelligent Systems"
    return None

def _pre_extract(raw: str) -> dict:
    q = raw.lower().strip()

    level = None
    level_patterns = []
    for lvl in ("100", "200", "300", "400", "500"):
        # "300 level", "300L", "300lvl", "300-level"
        level_patterns.append((rf'\b{lvl}\s*[-\s]?l(vl|evel)?\b', lvl))
        # "level 300", "lvl 300", "L300", "level-300"
        level_patterns.append((rf'\b(level|lvl|l)\s*[-\s]?{lvl}\b', lvl))
    level_patterns += [
        (r'\bfirst[- ]year\b', "100"),
        (r'\bfreshm[ae]n\b', "100"),
        (r'\bpart\s*one\b', "100"),
        (r'\bpart\s*two\b', "200"),
        (r'\bpart\s*three\b', "300"),
        (r'\bpart\s*four\b', "400"),
        (r'\bpart\s*five\b', "500"),
    ]
    for pattern, val in level_patterns:
        if re.search(pattern, q):
            level = val
            break

    semester = None
    if re.search(r'\bfirst\s+sem(ester)?\b|1st\s+sem(ester)?\b', q):
        semester = "first"
    elif re.search(r'\bsecond\s+sem(ester)?\b|2nd\s+sem(ester)?\b', q):
        semester = "second"

    course_code = None
    for m in re.finditer(r'\b([A-Za-z]{2,5})[\s\-]*(\d{3}[A-Za-z]?)\b', raw):
        candidate = (m.group(1) + m.group(2)).upper()
        if get_single_course(candidate):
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
        return {"intent": "greeting", "level": None, "semester": None, "option": None,
                "course_code": None, "room_query": None, "person_query": None,
                "semantic_query": raw_query}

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
        return {
            "intent": "list_electives",
            "level": "500",
            "semester": None,
            "option": pre.get("option"),
            "course_code": None,
            "room_query": None,
            "person_query": None,
            "semantic_query": raw_query,
        }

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