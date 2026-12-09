"""Safety net for LLM-written answers: block course codes that are not in our data.
No UI imports here."""
import re

from core.data import curriculum_db

SAFE_REPLY = (
    "I'm not fully sure about that one, and I'd rather not guess. "
    "Try asking by level, for example **300 level courses**, "
    "or check with the Department office."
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