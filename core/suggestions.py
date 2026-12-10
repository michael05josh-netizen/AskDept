"""Suggested questions and clickable options shared by every channel.
No UI imports here."""
import re

from core.render import CLARIFY_PREFIX, LEVEL_PREFIX

# (id, button label <= 24 chars, description <= 72 chars, question that is actually asked)
SUGGESTIONS = [
    ("q:c100", "100 level courses", "First and second semester", "100 level courses"),
    ("q:c200", "200 level courses", "First and second semester", "200 level courses"),
    ("q:c300", "300 level courses", "First and second semester", "300 level courses"),
    ("q:c400", "400 level courses", "You'll choose an option next", "400 level courses"),
    ("q:c500", "500 level courses", "You'll choose an option next", "500 level courses"),
    ("q:electives", "500 level electives", "Restricted elective courses", "500 level electives"),
    ("q:grad", "Graduation credits", "Credit units needed to graduate",
     "how many credit units are required for graduation"),
    ("q:grading", "Grading system", "Scores, grade points and CGPA", "what is the grading method"),
]

_BY_ID = {sid: question for sid, _label, _desc, question in SUGGESTIONS}


def suggestion_question(suggestion_id: str) -> str | None:
    return _BY_ID.get(suggestion_id)


def parse_options(reply: str) -> list[str]:
    """If the reply is a 'Which option...?' question, return its numbered options."""
    if not (reply or "").startswith((CLARIFY_PREFIX, LEVEL_PREFIX)):
        return []
    return [o.strip() for _n, o in re.findall(r"^\s*(\d+)\.\s+(.+?)\s*$", reply, flags=re.M)]