"""Give structured answers a natural voice without letting the model touch the facts.

The exact answer block (tables, details) is built in code. The model only writes a short
lead-in and an optional follow-up line around it, and both are checked before use.
No Streamlit imports here."""
import hashlib
import logging
import os
import re

from langchain_core.messages import HumanMessage, SystemMessage

from core.llm import llm_voice
from core.render import CLARIFY_PREFIX, LEVEL_PREFIX

log = logging.getLogger("askdept.voice")

# "llm": the model writes the lead-in | "templates": varied fixed phrases, no model call | "off"
VOICE_MODE = os.getenv("ASKDEPT_VOICE", "llm").strip().lower()

VOICE_SYSTEM = """You are AskDept, the AI assistant of the Computer Engineering Department at ABU Zaria, chatting with a student on their phone.

You will be told what the student asked and what an exact answer block contains. The block is shown to the student right after your lead-in. You write two short pieces of text around it.

LEAD: one or two short sentences that respond to what they asked. Natural, warm, plain English.
NEXT: one short sentence offering a helpful next step, or leave it empty.

Rules:
- You are an AI assistant, not a student. Never claim personal experience, never say we or a lot of us, and never give opinions or rankings (hardest, easiest, best).
- Never write course codes, course titles, credit units, scores, names or room numbers. The block carries every fact.
- Do not describe or summarise the block, and do not answer yes/no questions yourself. The block does that.
- Do not repeat the question word for word.
- No lists, no markdown, no greetings such as Hello or Hi. At most one emoji, and only if it fits.
- Reply in exactly this format and nothing else:
LEAD: ...
NEXT: ..."""

_CODE = re.compile(r"\b[A-Z]{3,4}\s?-?\d{3}[A-Za-z]?\b")
_CLAIMS = re.compile(
    r"\b(hardest|toughest|easiest|most|least|best|worst|difficult|tough|easy|hard|usually|"
    r"typically|generally|many students|most students|a lot of us|we|us|our|my|i think|"
    r"i feel|i find|personally|in my experience|everyone|always|never|"
    r"all|every|each|only|both|that|which|with|without|including|includes|contains?|lists?)\b",
    re.I,
)

_LEADS = {
    "course list": [
        "Sure, here's what I have.",
        "Got it. This is what's on the list.",
        "Here you go.",
    ],
    "electives": [
        "Sure, here are the electives you can pick from.",
        "Here are your elective options.",
    ],
    "grading": [
        "Happy to help with that. Here's the grading scale.",
        "Here's how scores turn into grades.",
    ],
    "course": [
        "Here's what I have on that course.",
        "Sure, here are the details.",
    ],
    "dependents": [
        "Good thing to check early. Here's what I found.",
        "Let's look at what it leads to.",
    ],
    "options": [
        "Sure, here's how the options work.",
        "Here are the options.",
    ],
    "answer": ["Here's what I found."],
}

_NEXTS = {
    "course list": ["Anything else you'd like to check?", "Just ask if you need another level or semester.", ""],
    "electives": ["Anything else you'd like to check?", ""],
    "grading": ["Ask me if you want to see how CGPA is worked out.", ""],
    "course": ["Want to look up another course?", ""],
    "dependents": ["Anything else you'd like to check?", ""],
    "options": ["Tell me an option and a level and I'll show you its courses.", ""],
    "answer": [""],
}


def _pick(options: list[str], question: str) -> str:
    """Same question, same phrase: stable for tests, varied across questions."""
    if not options:
        return ""
    idx = int(hashlib.md5(question.lower().encode()).hexdigest(), 16) % len(options)
    return options[idx]


def describe_scope(qi: dict) -> tuple[str, str]:
    """What the exact block contains, in words the model may use (never the facts themselves)."""
    intent = qi.get("intent")
    if intent == "list_courses":
        bits = [f"{qi.get('level')}-level courses"]
        bits.append(f"{qi['semester']} semester" if qi.get("semester") else "both semesters")
        if qi.get("option"):
            bits.append(f"{qi['option']} option")
        if qi.get("only_prereq"):
            bits.append("only the courses that have prerequisites")
        return "course list", ", ".join(bits)
    if intent == "list_electives":
        return "electives", "the 500-level restricted electives"
    if intent == "grading":
        return "grading", "the grading scale and degree classes"
    if intent == "find_course":
        return "course", "details of one specific course"
    if intent == "dependents":
        return "dependents", "which courses depend on the course the student asked about"
    if intent == "list_options":
        return "options", "the department's options and where they start"
    return "answer", "the requested information"


def _ok(text: str, question: str) -> bool:
    """Is this model-written line safe to show?"""
    if not text or len(text) > 240 or "\n" in text:
        return False
    if re.search(r"[*_|#`>\[\]]", text):                 # markdown or table characters
        return False
    if _CODE.search(text):                                # a course code
        return False
    if _CLAIMS.search(text):                              # opinions, rankings, human experience
        return False
    allowed = set(re.findall(r"\d+", question))           # only numbers the student typed
    if any(n not in allowed for n in re.findall(r"\d+", text)):
        return False
    if text.strip().lower().startswith(("yes", "no ", "no,", "no.", "not ", "hello", "hi ", "hi,", "hey")):
        return False
    return True


def _llm_pieces(question: str, kind: str, scope: str, history: list[dict] | None):
    last = ((history[-1].get("user") if history else "") or "")[:150]
    human = (
        f"Student asked: {question}\n"
        f"Block type: {kind}\n"
        f"Block covers: {scope}\n"
        f"Their previous message: {last or '(none)'}"
    )
    try:
        out = llm_voice.invoke([SystemMessage(content=VOICE_SYSTEM), HumanMessage(content=human)])
        text = (out.content or "").strip()
    except Exception as e:
        log.warning("voice call failed: %s: %s", type(e).__name__, e)
        return None
    lead = re.search(r"^\s*LEAD:[ \t]*(.+)$", text, flags=re.M | re.I)
    nxt = re.search(r"^\s*NEXT:[ \t]*(.*)$", text, flags=re.M | re.I)
    return (lead.group(1).strip() if lead else ""), (nxt.group(1).strip() if nxt else "")


def add_voice(question: str, qi: dict, block: str, history: list[dict] | None = None) -> str:
    """Wrap an exact answer block in a natural lead-in and follow-up. The block is never changed."""
    if (
        VOICE_MODE == "off"
        or not block
        or block.startswith((CLARIFY_PREFIX, LEVEL_PREFIX))
        or qi.get("intent") == "opinion"            # a refusal reads best on its own
    ):
        return block

    kind, scope = describe_scope(qi)
    lead, tail, from_llm = "", "", False

    if VOICE_MODE == "llm":
        pieces = _llm_pieces(question, kind, scope, history)
        if pieces:
            lead, tail = pieces
            from_llm = True

    if not _ok(lead, question):
        lead = _pick(_LEADS.get(kind, _LEADS["answer"]), question)
    if from_llm:
        if tail and not _ok(tail, question):
            tail = ""
    else:
        tail = _pick(_NEXTS.get(kind, _NEXTS["answer"]), question)

    return "\n\n".join(p for p in (lead, block, tail) if p)