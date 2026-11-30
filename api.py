"""HTTP API for AskDept.  Run:  uvicorn api:app"""
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from core.answer import answer_question
from core.data import classrooms_db, curriculum_stats, offices_db
from core.retrieval import get_retriever

# Read after the core imports, so .env has already been loaded
API_KEY = os.getenv("ASKDEPT_API_KEY", "")
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_retriever()          # load the handbook index once at startup, not on the first request
    yield


app = FastAPI(
    title="AskDept API",
    description="Question answering for the Computer Engineering Department, ABU Zaria.",
    version="1.0.0",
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


@app.post("/ask", response_model=AskResponse, dependencies=[Depends(check_key)])
def ask(req: AskRequest):
    history = [t.model_dump() for t in req.history]
    result = answer_question(req.question.strip(), history)
    return AskResponse(
        reply=result["reply"],
        intent=result["intent"],
        strategy=result["strategy"],
    )