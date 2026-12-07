"""Resolve short replies that only make sense given the previous turn.
No Streamlit imports here."""
import re

from core.render import CLARIFY_PREFIX
from core.routing import detect_option


def resolve_followup(question: str, history: list[dict] | None) -> str:
    """If the bot just asked 'Which option...?' and the user gave a short answer,
    return the original question with the chosen option added. Otherwise return
    the question unchanged."""
    if not history:
        return question

    last = history[-1]
    prev_reply = last.get("assistant", "") or ""
    if not prev_reply.startswith(CLARIFY_PREFIX):
        return question

    if len(question.split()) > 4:            # a new, longer question: leave it alone
        return question

    # Options as numbered in the question the bot asked ("1. AI", "2. ...")
    numbered = dict(re.findall(r"^\s*(\d)\.\s+(.+?)\s*$", prev_reply, flags=re.M))
    answer = question.strip().rstrip(".!?")
    option = numbered.get(answer) or detect_option(question)
    if not option:
        return question

    return f"{last.get('user', '')} {option}".strip()