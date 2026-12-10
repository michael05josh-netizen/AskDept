"""Resolve short replies that only make sense given the previous turn.
No Streamlit imports here."""
import re

from core.render import CLARIFY_PREFIX, LEVEL_PREFIX
from core.routing import detect_level, detect_option


def resolve_followup(question: str, history: list[dict] | None) -> str:
    """If the bot just asked 'Which option...?' or 'Which level...?' and the user gave a
    short answer, return the original question with the choice added. Otherwise return
    the question unchanged."""
    if not history:
        return question

    last = history[-1]
    prev = last.get("assistant", "") or ""
    is_option = prev.startswith(CLARIFY_PREFIX)
    is_level = prev.startswith(LEVEL_PREFIX)
    if not (is_option or is_level):
        return question
    if len(question.split()) > 4:            # a new, longer question: leave it alone
        return question

    numbered = dict(re.findall(r"^\s*(\d)\.\s+(.+?)\s*$", prev, flags=re.M))
    answer = question.strip().rstrip(".!?")
    choice = numbered.get(answer)

    if is_option:
        choice = choice or detect_option(question)
    else:
        level = detect_level(question) or (answer if re.fullmatch(r"[1-5]00", answer) else None)
        choice = choice or (f"{level} level" if level else None)

    if not choice:
        return question
    return f"{last.get('user', '')} {choice}".strip()