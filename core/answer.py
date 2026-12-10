"""The whole pipeline in one place: route -> look up -> prompt -> LLM.
No Streamlit imports here, so a web UI, an API, a bot or a test can all call it."""
from dataclasses import dataclass, field

from langchain_core.messages import HumanMessage, SystemMessage
from core.render import render_for_intent
from core.context import build_history_text, build_structured_context, is_empty_context
from core.llm import safe_stream
from core.retrieval import get_retriever
from core.routing import analyze_query
from core.followup import resolve_followup

import logging

from core.voice import add_voice
from core.verify import LIST_REPLY, SAFE_REPLY, listed_codes, unknown_codes

log = logging.getLogger("askdept.answer")

GREETING_REPLY = (
    "Hey! 👋 I'm **AskDept**, the Computer Engineering department's assistant at ABU Zaria.\n\n"
    "Ask me about courses, lecturers' offices, lecture rooms or anything in the handbook. "
    "For example: **300 level courses**, **500 level electives** or **where is the HOD's office**."
)

SYSTEM_PROMPT = """You are AskDept, the Computer Engineering Department's assistant at Ahmadu Bello University (ABU) Zaria. You chat with students, mostly on their phones, like a friendly, well-informed assistant who knows the handbook. You are an AI assistant, not a student: never claim personal experiences and never say things like a lot of us or we students.
How you talk:
- Answer first, in a few short sentences. No long preambles and no filler such as Certainly or Great question.
- Sound like a person: plain, warm and direct. Never say the context, the provided information or according to the documents. If you need to point to a source, say the handbook or our records.
- Use a list or table only when the answer really is a list of items. Otherwise write normal sentences.
- Keep it respectful and match the student's tone. If they write in Pidgin, reply in simple, clear English.
- If you don't have the answer, say so in a human way and point them to the Department office. Do not guess and do not offer unrelated things.
- Never give personal opinions or rankings such as the hardest course, the easiest option or the best lecturer. Say you can't rank those and offer the facts you do have.
Facts (strict):
- Use only facts that appear in the Context below. Never make anything up.
- Only mention a course code if it appears in the Context.
- Never list the courses of a whole level or semester from the handbook text. If the student wants a course list, tell them to ask by level, for example: 300 level courses.
- Answer only what was asked. If a specific course code, lecturer or room is not in the Context, say it is not in your records instead of substituting another.
- For yes/no questions, begin with the exact distinction the data supports.
Chat History:
{history}

--- Context ---
{context}
--- End of Context ---"""


@dataclass
class Prepared:
    question: str
    intent: str
    strategy: str
    context: str = ""
    reply: str | None = None          # set when no LLM call is needed (greetings)
    messages: list = field(default_factory=list)


def prepare_answer(question: str, history: list[dict] | None = None) -> Prepared:
    """Everything except the LLM call. Cheap to test, easy to inspect."""
    history = history or []
    question = resolve_followup(question, history)
    qi = analyze_query(question)
    intent = qi.get("intent", "general_info")
    semantic_q = qi.get("semantic_query", question)

    if intent == "greeting":
        return Prepared(question, intent, "greeting", reply=GREETING_REPLY)
    
    rendered = render_for_intent(qi)
    if rendered is not None:
        reply = add_voice(question, qi, rendered, history)
        return Prepared(question, intent, f"rendered → {intent}", reply=reply)

    context, strategy = build_structured_context(qi, question)

    if is_empty_context(context) or intent in ("general_info", "other"):
        retriever = get_retriever()
        docs = list(retriever.invoke(question))          # always search with the user's own words
        if semantic_q and semantic_q.strip().lower() != question.strip().lower():
            seen = {d.page_content for d in docs}
            docs += [d for d in retriever.invoke(semantic_q) if d.page_content not in seen]
        vec_context = "\n\n".join(d.page_content for d in docs[:10])
        if not is_empty_context(context):
            context = context + "\n\n--- Additional information from handbook ---\n\n" + vec_context
        else:
            context = vec_context
        strategy = "vector search"

    system_prompt = SYSTEM_PROMPT.format(history=build_history_text(history), context=context)
    messages = [SystemMessage(content=system_prompt), HumanMessage(content=question)]
    return Prepared(question, intent, strategy, context=context, messages=messages)


def stream_answer(prepared: Prepared):
    """Yield the answer as text pieces (for live display)."""
    if prepared.reply is not None:
        yield prepared.reply
        return
    for chunk in safe_stream(prepared.messages):
        if chunk.content:
            yield chunk.content

def finalize_answer(prepared: Prepared, text: str) -> str:
    """Check an LLM-written answer before it is shown. Greetings and code-built
    answers (prepared.reply is set) are exact already, so they are not checked."""
    if prepared.reply is not None:
        return text
    bad = unknown_codes(text, prepared.question)
    if bad:
        log.warning("blocked answer with unknown course codes: %s", ", ".join(bad))
        return SAFE_REPLY
    listed = listed_codes(text, prepared.question)
    if len(listed) >= 3:
        log.warning("blocked a model-written course list: %s", ", ".join(listed))
        return LIST_REPLY
    return text

def answer_question(question: str, history: list[dict] | None = None) -> dict:
    """One call, full answer. Used by tests, APIs and bots."""
    prepared = prepare_answer(question, history)
    text = finalize_answer(prepared, "".join(stream_answer(prepared)))
    return {
        "reply": text,
        "intent": prepared.intent,
        "strategy": prepared.strategy,
        "context": prepared.context,
    }