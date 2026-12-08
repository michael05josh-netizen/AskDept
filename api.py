"""HTTP API for AskDept.  Run:  uvicorn api:app"""
import hmac
import json
import logging
import os
from contextlib import asynccontextmanager
import html

import time

from core.suggestions import SUGGESTIONS, parse_options, suggestion_question

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field

from core import whatsapp as wa
from core.answer import answer_question
from core.data import classrooms_db, curriculum_stats, offices_db
from core.retrieval import get_retriever

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("askdept.api")

# Read after the core imports, so .env has already been loaded
API_KEY = os.getenv("ASKDEPT_API_KEY", "")
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]
VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
APP_SECRET = os.getenv("WHATSAPP_APP_SECRET", "")

sessions = wa.SessionStore()
limiter = wa.RateLimiter(limit=20, window=3600)   # 20 messages per user per hour
seen = wa.SeenIds()

NOT_TEXT_REPLY = "I can only read text messages for now. Please type your question."
RATE_LIMIT_REPLY = "You're sending messages very quickly. Please wait a little and try again."
ERROR_REPLY = "Sorry, something went wrong on my side. Please try again in a moment."
MEDIA_TYPES = {"audio", "image", "video", "document", "sticker"}
# Optional: keep the "typing..." animation visible at least this long (seconds).
# Instant answers (course lists) would otherwise flash it for a split second.
MIN_TYPING_SECONDS = float(os.getenv("WHATSAPP_MIN_TYPING_SECONDS", "0") or 0)
MENU_WORDS = {"menu", "help", "start", "suggestions", "options"}
WELCOME_BODY = (
    "Hello! 👋 I'm *AskDept*, the Computer Engineering department assistant at ABU Zaria.\n\n"
    "Tap *Try a question* below, or just type what you want to know. You can ask about "
    "courses, lecturers' offices, lecture rooms and department information."
)
MENU_FALLBACK = (
    "Hello! 👋 I'm *AskDept*, the Computer Engineering department assistant at ABU Zaria.\n\n"
    "You can ask me about courses, lecturers' offices, lecture rooms and department information. "
    "For example: *300 level courses*, *500 level electives* or *graduation credits*."
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_retriever()          # load the handbook index once at startup
    yield


app = FastAPI(
    title="AskDept API",
    description="Question answering for the Computer Engineering Department, ABU Zaria.",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


class Turn(BaseModel):
    user: str
    assistant: str


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    history: list[Turn] = Field(default_factory=list, max_length=10)


class AskResponse(BaseModel):
    reply: str
    intent: str
    strategy: str


def check_key(x_api_key: str | None = Header(default=None)):
    """If ASKDEPT_API_KEY is set, every /ask call must send it as an X-API-Key header."""
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


@app.get("/")
def root():
    return {"name": "AskDept API", "status": "ok", "docs": "/docs", "health": "/health"}


@app.get("/health")
def health():
    n_files, n_courses = curriculum_stats()
    return {
        "status": "ok",
        "curriculum_files": n_files,
        "courses": n_courses,
        "classrooms": len(classrooms_db),
        "offices": len(offices_db),
    }


PRIVACY_CONTACT = os.getenv("PRIVACY_CONTACT", "the Department of Computer Engineering office")

PRIVACY_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AskDept Privacy Policy</title>
<style>
body{font-family:system-ui,sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem;line-height:1.6;color:#222}
h1{font-size:1.6rem} h2{font-size:1.15rem;margin-top:1.6rem}
</style></head><body>
<h1>AskDept Privacy Policy</h1>
<p><em>Last updated: 6 December 2026</em></p>

<p>AskDept is an automated assistant for the Department of Computer Engineering,
Ahmadu Bello University, Zaria. It answers questions about courses, lecturers' offices,
lecture rooms and the departmental handbook.</p>

<h2>What we receive</h2>
<p>When you message AskDept on WhatsApp, we receive your WhatsApp phone number and the
text of your message. We do not receive your contacts, photos or location.</p>

<h2>How we use it</h2>
<p>Only to reply to your question. To write an answer, your message text is sent to a
third-party AI service, which processes it under its own terms. We do not use your
messages for advertising and we do not sell them.</p>

<h2>What we keep</h2>
<p>To let you ask follow-up questions, the last few messages of your conversation are kept
in the server's memory for up to one hour, then discarded. They are also lost whenever the
service restarts. We do not save message text in a database or in our logs. Our technical
logs record only a scrambled user identifier, the type of question and timing, so we can
fix faults and count usage.</p>

<h2>WhatsApp</h2>
<p>WhatsApp and Meta process your messages according to their own privacy policy.</p>

<h2>Please don't send sensitive information</h2>
<p>Do not send passwords, ID numbers, financial details or health information.</p>

<h2>Accuracy</h2>
<p>AskDept can make mistakes. For anything important, confirm with the Department office.</p>

<h2>Questions or requests</h2>
<p>To ask about your data or request removal, contact [[CONTACT]].</p>
</body></html>"""


@app.get("/privacy", response_class=HTMLResponse)
def privacy():
    return PRIVACY_HTML.replace("[[CONTACT]]", html.escape(PRIVACY_CONTACT))

@app.post("/ask", response_model=AskResponse, dependencies=[Depends(check_key)])
def ask(req: AskRequest):
    history = [t.model_dump() for t in req.history]
    result = answer_question(req.question.strip(), history)
    return AskResponse(
        reply=result["reply"],
        intent=result["intent"],
        strategy=result["strategy"],
    )


# =====================================================
# WHATSAPP WEBHOOK
# =====================================================
@app.get("/webhook")
def verify_webhook(
    mode: str = Query("", alias="hub.mode"),
    token: str = Query("", alias="hub.verify_token"),
    challenge: str = Query("", alias="hub.challenge"),
):
    """Meta calls this once when you save the webhook in the developer dashboard."""
    if (
        VERIFY_TOKEN
        and mode == "subscribe"
        and hmac.compare_digest(token.encode(), VERIFY_TOKEN.encode())
    ):
        return PlainTextResponse(challenge)
    raise HTTPException(status_code=403, detail="Verification failed")

def _resolve_text(msg: dict) -> str:
    """Turn a typed message or a tapped button/row into the question to answer."""
    if msg.get("type") == "text":
        return (msg.get("text") or "").strip()[:1000]
    if msg.get("type") == "interactive":
        rid = msg.get("reply_id") or ""
        if rid.startswith("opt:"):
            return rid[4:][:200]
        question = suggestion_question(rid)
        if question:
            return question
        return (msg.get("reply_title") or "").strip()[:200]
    return ""


def _pace(started: float) -> None:
    if MIN_TYPING_SECONDS > 0:
        remaining = MIN_TYPING_SECONDS - (time.monotonic() - started)
        if remaining > 0:
            time.sleep(remaining)


def _send_menu(phone: str) -> None:
    rows = [
        {"id": sid, "title": label, "description": desc}
        for sid, label, desc, _question in SUGGESTIONS
    ]
    ok = wa.send_list(phone, WELCOME_BODY, "Try a question", rows, section_title="Popular questions")
    if not ok:
        wa.send_text(phone, MENU_FALLBACK)


def _send_options(phone: str, reply: str, options: list[str]) -> None:
    """Show 'Which option?' as tappable buttons (or a list if there are more than 3)."""
    intro = reply.split("\n", 1)[0].strip()
    body = f"{intro}\n\nTap an option below."
    if len(options) <= 3:
        ok = wa.send_buttons(phone, body, [(f"opt:{o}", wa.short_title(o, 20)) for o in options])
    else:
        rows = [{"id": f"opt:{o}", "title": wa.short_title(o, 24)} for o in options]
        ok = wa.send_list(phone, body, "Choose an option", rows)
    if not ok:
        wa.send_text(phone, wa.to_whatsapp(reply))   # numbered options; typing 1, 2 or 3 works too


def handle_message(msg: dict) -> None:
    """Runs in the background: answer one WhatsApp message."""
    phone = msg.get("from")
    if not phone:
        return

    mtype = msg.get("type")
    if mtype not in ("text", "interactive"):
        if mtype in MEDIA_TYPES:
            wa.send_text(phone, NOT_TEXT_REPLY)
        return

    question = _resolve_text(msg)
    if not question:
        return

    key = wa.SessionStore.key(phone)
    if not limiter.allow(key):
        wa.send_text(phone, RATE_LIMIT_REPLY)
        return

    wa.send_typing(msg.get("id"))          # blue ticks + "typing..." animation
    started = time.monotonic()

    if question.lower().strip(" !?.") in MENU_WORDS:
        _pace(started)
        _send_menu(phone)
        return

    try:
        result = answer_question(question, sessions.get(key))
    except Exception:
        log.exception("answer failed")
        wa.send_text(phone, ERROR_REPLY)
        return

    reply = result["reply"]
    sessions.add(key, question, reply)
    log.info("whatsapp user=%s intent=%s strategy=%s", key, result["intent"], result["strategy"])
    _pace(started)

    if result["intent"] == "greeting":
        _send_menu(phone)
        return

    options = parse_options(reply)
    if len(options) >= 2:
        _send_options(phone, reply, options)
        return

    for part in wa.split_message(wa.to_whatsapp(reply)):
        wa.send_text(phone, part)


@app.post("/webhook")
async def receive_webhook(request: Request, background: BackgroundTasks):
    """Meta calls this for every incoming message. Reply 200 fast, answer in the background."""
    raw = await request.body()
    if not wa.valid_signature(APP_SECRET, raw, request.headers.get("x-hub-signature-256")):
        raise HTTPException(status_code=403, detail="Bad signature")

    try:
        payload = json.loads(raw)
    except ValueError:
        return {"status": "ignored"}
    
    kinds = []
    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            v = change.get("value", {}) or {}
            kinds.append(
                f"{change.get('field')}: messages={len(v.get('messages', []) or [])}, "
                f"statuses={len(v.get('statuses', []) or [])}"
            )
    log.info("webhook event: %s", "; ".join(kinds) or "empty")

    for msg in wa.extract_messages(payload):
        if msg.get("id") and seen.check_and_add(msg["id"]):
            continue                       # duplicate delivery
        background.add_task(handle_message, msg)
    return {"status": "ok"}