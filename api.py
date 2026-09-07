"""CareerPilot API.

The interview is now stateful on the server: the client posts an answer and
receives the interviewer's next move (a follow-up on the same topic, or the
next planned question). All interview logic lives in `src/`, not the browser.
"""
import logging
import os
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Any, Deque, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src import analysis, config, interview, llm, report as report_module, store, stt
from src.interview import Session
from src.schemas import (
    CreateSessionRequest, NextTurn, SubmitAnswerRequest, SubmitAnswerResponse,
)

logging.basicConfig(
    level=os.getenv("CAREERPILOT_LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("careerpilot.api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.init()
    if not llm.is_configured():
        log.warning(
            "CAREERPILOT_GROQ_KEY is not set. Interviews will fall back to generic "
            "questions and evaluation will be unavailable."
        )
    yield


app = FastAPI(
    title="CareerPilot API",
    version="2.0.0",
    description="Adaptive AI interview coach with cross-questioning and delivery analysis.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


# --- Rate limiting -----------------------------------------------------------
_hits: Dict[str, Deque[float]] = defaultdict(deque)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    """Sliding-window limiter. Cheap insurance for a public deployment."""
    if request.method == "OPTIONS" or request.url.path in {"/api/health", "/docs", "/openapi.json"}:
        return await call_next(request)

    client = request.client.host if request.client else "unknown"
    now = time.time()
    window = _hits[client]
    while window and now - window[0] > 60.0:
        window.popleft()

    if len(window) >= config.RATE_LIMIT_PER_MINUTE:
        return JSONResponse(
            status_code=429,
            content={"detail": "Too many requests. Please slow down and try again shortly."},
        )

    window.append(now)
    if len(_hits) > 5000:  # bound memory under scan traffic
        for key in [k for k, v in _hits.items() if not v][:1000]:
            _hits.pop(key, None)
    return await call_next(request)


# --- Helpers -----------------------------------------------------------------
def owner_id(x_client_id: Optional[str] = Header(default=None)) -> str:
    """Opaque per-browser identifier so history is scoped without real auth."""
    return (x_client_id or "")[:64]


def get_session(session_id: str) -> Session:
    session = store.load(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found or expired.")
    return session


# --- Session lifecycle -------------------------------------------------------
class CreateSessionResponse(BaseModel):
    session_id: str
    role: Dict[str, Any]
    resume_gaps: List[str] = []
    blueprint_preview: List[Dict[str, Any]] = []
    question: Optional[NextTurn] = None
    total_questions: int = 0


@app.post("/api/session", response_model=CreateSessionResponse)
async def create_session(req: CreateSessionRequest, owner: str = Depends(owner_id)):
    """Parse the role, plan the interview, and return the first question."""
    if not req.job_desc.strip() and not req.resume_text.strip():
        raise HTTPException(
            status_code=400,
            detail="Provide a job description (or at least a resume) to start an interview.",
        )

    if not llm.is_configured():
        # Without a key we could still serve generic questions, but nothing
        # could be graded -- so say so plainly rather than pretending.
        raise HTTPException(
            status_code=503,
            detail=(
                "No language model is configured, so questions cannot be tailored and "
                "answers cannot be assessed. Copy .env.example to .env and set "
                "CAREERPILOT_GROQ_KEY, then restart the API."
            ),
        )

    # Planning makes several blocking LLM calls; keep the event loop free.
    session = await run_in_threadpool(
        interview.create_session,
        job_desc=req.job_desc,
        resume_text=req.resume_text,
        mode=req.mode,
        difficulty=req.difficulty,
        num_questions=req.num_questions,
        enable_followups=req.enable_followups,
        candidate_name=req.candidate_name,
    )
    store.save(session, owner=owner)

    return CreateSessionResponse(
        session_id=session.id,
        role=session.role.model_dump(),
        resume_gaps=session.resume_gaps,
        blueprint_preview=[
            {"topic": q.topic, "kind": q.kind, "skill": q.skill, "difficulty": q.difficulty}
            for q in session.blueprint
        ],
        question=interview.current_next_turn(session),
        total_questions=len(session.blueprint),
    )


@app.get("/api/session/{session_id}")
async def read_session(session_id: str):
    """Rehydrate an in-progress interview after a refresh."""
    session = get_session(session_id)
    return {
        "session_id": session.id,
        "status": session.status,
        "role": session.role.model_dump(),
        "mode": session.mode,
        "difficulty": session.difficulty,
        "progress": session.progress(),
        "question": interview.current_next_turn(session),
        "total_questions": len(session.blueprint),
        "turns": [
            {
                "question": t.question.text,
                "kind": t.question.kind,
                "topic": t.question.topic,
                "is_followup": t.is_followup,
                "probe_kind": t.probe_kind,
                "depth": t.depth,
                "transcript": t.transcript,
                "evaluation": t.evaluation.model_dump() if t.evaluation else None,
                "delivery": t.delivery.model_dump() if t.delivery else None,
            }
            for t in session.turns
        ],
    }


@app.post("/api/session/{session_id}/answer", response_model=SubmitAnswerResponse)
async def submit_answer(
    session_id: str, req: SubmitAnswerRequest, owner: str = Depends(owner_id)
):
    """Grade an answer and return the interviewer's next move."""
    session = get_session(session_id)
    if session.status == "finished":
        raise HTTPException(status_code=409, detail="This interview is already finished.")

    try:
        evaluation, delivery, next_turn = await run_in_threadpool(
            interview.submit_answer,
            session,
            transcript=req.transcript,
            spoken_transcript=req.spoken_transcript,
            total_seconds=req.total_seconds,
            word_timings=req.word_timings,
            speaking_seconds=req.speaking_seconds,
            video=req.video.model_dump() if req.video else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    store.save(session, owner=owner)
    return SubmitAnswerResponse(
        evaluation=evaluation,
        delivery=delivery,
        next=next_turn,
        finished=session.status == "finished",
        progress=session.progress(),
    )


@app.post("/api/session/{session_id}/skip")
async def skip_question(session_id: str, owner: str = Depends(owner_id)):
    session = get_session(session_id)
    next_turn = await run_in_threadpool(interview.skip_question, session)
    store.save(session, owner=owner)
    return {
        "next": next_turn,
        "finished": session.status == "finished",
        "progress": session.progress(),
    }


@app.post("/api/session/{session_id}/finish")
async def finish_session(session_id: str, owner: str = Depends(owner_id)):
    """End early and generate the report on whatever has been answered."""
    session = get_session(session_id)
    session.status = "finished"
    store.save(session, owner=owner)
    return await session_report(session_id, owner)


@app.get("/api/session/{session_id}/report")
@app.post("/api/session/{session_id}/report")
async def session_report(session_id: str, owner: str = Depends(owner_id)):
    """Build (and cache) the end-of-session debrief."""
    session = get_session(session_id)
    if session.report:
        return session.report

    result = await run_in_threadpool(report_module.build_report, session)
    session.report = result.model_dump()
    session.status = "finished"
    store.save(session, owner=owner)
    return session.report


@app.delete("/api/session/{session_id}")
async def delete_session(session_id: str):
    return {"deleted": store.delete(session_id)}


@app.get("/api/sessions")
async def list_sessions(limit: int = 25, owner: str = Depends(owner_id)):
    return {
        "sessions": store.list_sessions(owner, limit=limit),
        "trend": store.progress_trend(owner),
    }


# --- Speech ------------------------------------------------------------------
@app.post("/api/transcribe")
async def transcribe(file: UploadFile = File(...)):
    """Transcribe an audio blob, returning text plus word-level timings."""
    suffix = os.path.splitext(file.filename or "")[1].lower()
    if suffix not in {".webm", ".wav", ".mp3", ".m4a", ".ogg", ".mp4"}:
        suffix = ".webm"

    temp_path = f"temp_audio_{uuid.uuid4().hex}{suffix}"
    written = 0
    try:
        with open(temp_path, "wb") as buffer:
            while chunk := await file.read(1024 * 1024):
                written += len(chunk)
                if written > config.MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Audio exceeds the {config.MAX_UPLOAD_BYTES // (1024 * 1024)}MB limit.",
                    )
                buffer.write(chunk)

        if written == 0:
            raise HTTPException(status_code=400, detail="Empty audio upload.")

        # Whisper is blocking and CPU-bound; never run it on the event loop.
        result = await run_in_threadpool(stt.transcribe_audio_file, temp_path)
        if result["error"]:
            raise HTTPException(status_code=503, detail=f"Transcription failed: {result['error']}")

        speaking = analysis.analyse_timings(result["words"])
        return {
            "transcript": result["transcript"],
            "words": result["words"],
            "duration": result["duration"],
            "language": result["language"],
            "speaking_seconds": speaking["speaking_seconds"],
        }
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


# --- Health ------------------------------------------------------------------
@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "llm_configured": llm.is_configured(),
        "whisper_model": config.WHISPER_MODEL,
        "modes": list(config.INTERVIEW_MODES.keys()),
        "difficulties": config.DIFFICULTIES,
    }


@app.get("/api/config")
async def read_config():
    """Options the UI renders in the setup panel."""
    return {
        "modes": [{"id": k, "description": v} for k, v in config.INTERVIEW_MODES.items()],
        "difficulties": config.DIFFICULTIES,
        "max_questions": config.MAX_QUESTION_COUNT,
        "default_questions": config.DEFAULT_QUESTION_COUNT,
        "max_probe_depth": config.MAX_PROBE_DEPTH,
    }


# --- Legacy compatibility ----------------------------------------------------
# The v1 stateless endpoints, kept so older clients keep working.
class LegacyAnalyzeRequest(BaseModel):
    text: Optional[str] = None
    transcript: Optional[str] = None
    duration_seconds: float = 60.0


@app.post("/api/analyze", deprecated=True)
async def legacy_analyze(req: LegacyAnalyzeRequest):
    text = req.transcript or req.text or ""
    return await run_in_threadpool(analysis.full_analysis, text, req.duration_seconds)


@app.post("/api/question", deprecated=True)
@app.post("/api/generate-question", deprecated=True)
async def legacy_question(payload: Dict[str, Any]):
    """Stateless single-question generation. Prefer POST /api/session."""
    session = await run_in_threadpool(
        interview.create_session,
        job_desc=str(payload.get("job_desc", "")),
        num_questions=1,
        enable_followups=False,
    )
    question = session.blueprint[0]
    return {"question": question.text, "tips": question.tips, "rubric": question.rubric.criteria}
