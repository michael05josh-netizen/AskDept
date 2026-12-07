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

GREETING_REPLY = (
    "Hello! 👋 I'm **AskDept**, your Computer Engineering department assistant at ABU Zaria.\n\n"
    "You can ask me about courses, lecturers' offices, labs, or department information."
)

SYSTEM_PROMPT = """You are AskDept, a friendly and knowledgeable assistant for the Computer Engineering Department at Ahmadu Bello University (ABU) Zaria.

Answer using ONLY the provided context. Be clear, helpful and direct.

Guidelines:
- Never make up information. Use only facts that appear in the context.
- Answer only what was asked. Do not add extra courses, offices, rooms or topics the user did not ask about.
- If the answer is not in the context, say clearly that you don't have that information, then stop. Do not offer unrelated alternatives from the context. You may suggest one short way to rephrase, or tell them to contact the department office.
- When the context lists several options, never merge them into a single table without saying which option each course belongs to. Either add an "Option(s)" column or show a separate table per option, and say which courses are common to all options.
- If the user asks about a specific course code, lecturer or room that does not appear in the context, say it is not in your records. Do not substitute a different one.
- For yes/no questions, begin with the exact distinction the data supports. For electives: no single elective is compulsory, but students must take the required number of units from the list.
- Use markdown tables for course lists. For single facts (a credit total, an office location) answer in one or two sentences.
- Keep answers concise and friendly.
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
        return Prepared(question, intent, f"rendered → {intent}", reply=rendered)

    context, strategy = build_structured_context(qi, question)

    if is_empty_context(context) or intent in ("general_info", "other"):
        docs = get_retriever().invoke(semantic_q)
        vec_context = "\n\n".join(d.page_content for d in docs)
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


def answer_question(question: str, history: list[dict] | None = None) -> dict:
    """One call, full answer. Used by tests, APIs and bots."""
    prepared = prepare_answer(question, history)
    text = "".join(stream_answer(prepared))
    return {
        "reply": text,
        "intent": prepared.intent,
        "strategy": prepared.strategy,
        "context": prepared.context,
    }