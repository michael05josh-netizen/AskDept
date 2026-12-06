"""HTTP API for AskDept.  Run:  uvicorn api:app"""
import hmac
import json
import logging
import os
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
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
        "whatsapp": {
            "verify_token_set": bool(VERIFY_TOKEN),
            "app_secret_set": bool(APP_SECRET),
            "access_token_set": bool(os.getenv("WHATSAPP_ACCESS_TOKEN")),
            "phone_number_id_set": bool(os.getenv("WHATSAPP_PHONE_NUMBER_ID")),
        },
    }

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
    ok = (
        bool(VERIFY_TOKEN)
        and mode == "subscribe"
        and hmac.compare_digest(token.encode(), VERIFY_TOKEN.encode())
    )
    if ok:
        return PlainTextResponse(challenge)
    raise HTTPException(status_code=403, detail={
        "error": "Verification failed",
        "mode_received": mode,
        "received_length": len(token),
        "expected_length": len(VERIFY_TOKEN),
    })


def handle_message(msg: dict) -> None:
    """Runs in the background: answer one WhatsApp message."""
    phone = msg.get("from")
    if not phone:
        return

    if msg.get("type") != "text":
        if msg.get("type") in MEDIA_TYPES:
            wa.send_text(phone, NOT_TEXT_REPLY)
        return

    question = (msg.get("text") or "").strip()[:1000]
    if not question:
        return

    key = wa.SessionStore.key(phone)
    if not limiter.allow(key):
        wa.send_text(phone, RATE_LIMIT_REPLY)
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

    for msg in wa.extract_messages(payload):
        if msg.get("id") and seen.check_and_add(msg["id"]):
            continue                       # duplicate delivery
        background.add_task(handle_message, msg)
    return {"status": "ok"}