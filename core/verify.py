"""Safety net for LLM-written answers: block course codes that are not in our data.
No UI imports here."""
import re

from core.data import curriculum_db

SAFE_REPLY = (
    "I couldn't confirm that from the department's records, so I'd rather not guess. "
    "You could ask about a specific course code, or check with the Department office."
)

LIST_REPLY = (
    "That looks like a list of courses, and I'd rather give you the exact list from the "
    "department's records. Ask me by level, for example **300 level courses**, "
    "or tell me an option and a level."
)

_CODE = re.compile(r"\b([A-Za-z]{3,4})[\s\-]?(\d{3})([A-Za-z]?)\b")


def _norm(prefix: str, digits: str, suffix: str) -> str:
    return (prefix + digits + suffix).upper()


def _known_codes() -> set[str]:
    codes = set()
    for data in curriculum_db.values():
        for c in data.get("courses", []):
            codes.add(re.sub(r"[\s\-]", "", str(c.get("code", ""))).upper())
            for m in _CODE.finditer(str(c.get("prerequisite", ""))):
                codes.add(_norm(*m.groups()))        # prerequisites count as known too
    return codes


KNOWN_CODES = _known_codes()


def unknown_codes(answer: str, question: str = "") -> list[str]:
    """Course codes in the answer that are in neither our data nor the user's question
    (a refusal like 'COEN301 is not in my records' must not be blocked)."""
    asked = {_norm(*m.groups()) for m in _CODE.finditer(question or "")}
    bad = []
    for m in _CODE.finditer(answer or ""):
        if not m.group(1).isupper():          # only UPPERCASE prefixes are treated as codes
            continue
        code = _norm(*m.groups())
        if code not in KNOWN_CODES and code not in asked and code not in bad:
            bad.append(code)
    return bad


def listed_codes(answer: str, question: str = "") -> list[str]:
    """Known course codes an answer mentions that the user did not mention themselves.
    Three or more means the model is listing courses from handbook text."""
    asked = {_norm(*m.groups()) for m in _CODE.finditer(question or "")}
    found = []
    for m in _CODE.finditer(answer or ""):
        if not m.group(1).isupper():
            continue
        code = _norm(*m.groups())
        if code in KNOWN_CODES and code not in asked and code not in found:
            found.append(code)
    return found