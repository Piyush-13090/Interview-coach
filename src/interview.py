"""The interview engine: session state and the cross-questioning state machine.

Each topic runs as a loop rather than a single question:

    ASK -> EVALUATE -> { PROBE | CHALLENGE | ADVANCE }

The model proposes the next move; this module enforces the guard rails (depth
caps, satisfaction threshold, non-answer handling) so an interview can never
get stuck drilling one topic forever.
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from . import analysis, config, evaluator, llm, planner, prompts
from .schemas import (
    AnswerEvaluation, DeliveryMetrics, NextTurn, PlannedQuestion, ResumeClaim,
    RoleSpec, Rubric, Turn,
)

log = logging.getLogger("careerpilot.interview")

DIFFICULTY_LADDER = ["easy", "medium", "hard"]


class Session(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:16])
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    candidate_name: str = ""
    mode: str = "mixed"
    difficulty: str = "adaptive"
    enable_followups: bool = True
    num_questions: int = config.DEFAULT_QUESTION_COUNT

    role: RoleSpec = Field(default_factory=RoleSpec)
    resume_claims: List[ResumeClaim] = Field(default_factory=list)
    resume_gaps: List[str] = Field(default_factory=list)

    blueprint: List[PlannedQuestion] = Field(default_factory=list)
    turns: List[Turn] = Field(default_factory=list)

    cursor: int = 0          # index into blueprint of the topic in progress
    probe_depth: int = 0     # follow-ups asked on the current topic
    status: str = "active"   # active | finished
    report: Optional[Dict[str, Any]] = None

    # --- derived views -------------------------------------------------------
    def answered_turns(self) -> List[Turn]:
        return [t for t in self.turns if t.transcript]

    def pending_turn(self) -> Optional[Turn]:
        """The turn that has been asked but not yet answered."""
        return self.turns[-1] if self.turns and not self.turns[-1].transcript else None

    def root_turns(self) -> List[Turn]:
        return [t for t in self.turns if not t.is_followup]

    def running_score(self) -> float:
        scored = [t.evaluation.overall_score for t in self.turns if t.evaluation]
        return round(sum(scored) / len(scored), 1) if scored else 0.0

    def current_topic_turns(self) -> List[Turn]:
        """Every turn belonging to the topic currently under discussion."""
        if not self.turns:
            return []
        root_id = self.turns[-1].parent_id or self.turns[-1].question.id
        return [t for t in self.turns if t.question.id == root_id or t.parent_id == root_id]

    def progress(self) -> Dict[str, int]:
        return {
            "answered_topics": min(self.cursor, len(self.blueprint)),
            "total_topics": len(self.blueprint),
            "answered_turns": len(self.answered_turns()),
            "followups": len([t for t in self.turns if t.is_followup]),
        }


# --- Session creation --------------------------------------------------------
def create_session(
    job_desc: str,
    resume_text: str = "",
    mode: str = "mixed",
    difficulty: str = "adaptive",
    num_questions: int = config.DEFAULT_QUESTION_COUNT,
    enable_followups: bool = True,
    candidate_name: str = "",
) -> Session:
    """Parse the role, mine the resume, plan the questions, ask the first one."""
    if mode not in config.INTERVIEW_MODES:
        mode = "mixed"
    if difficulty not in config.DIFFICULTIES:
        difficulty = "adaptive"
    num_questions = max(1, min(config.MAX_QUESTION_COUNT, num_questions))

    role = planner.parse_role(job_desc)
    resume = planner.parse_resume(resume_text, role)
    blueprint = planner.build_blueprint(
        role, resume["claims"], mode=mode, difficulty=difficulty, n=num_questions
    )

    session = Session(
        candidate_name=candidate_name[:80],
        mode=mode,
        difficulty=difficulty,
        enable_followups=enable_followups,
        num_questions=num_questions,
        role=role,
        resume_claims=resume["claims"],
        resume_gaps=resume["gaps"],
        blueprint=blueprint,
    )

    session.turns.append(Turn(question=blueprint[0], depth=0))
    return session


# --- The turn loop -----------------------------------------------------------
def submit_answer(
    session: Session,
    transcript: str,
    total_seconds: float = 0.0,
    word_timings: Optional[List[Dict[str, Any]]] = None,
    speaking_seconds: Optional[float] = None,
    video: Optional[Dict[str, Any]] = None,
    spoken_transcript: Optional[str] = None,
) -> Tuple[AnswerEvaluation, DeliveryMetrics, Optional[NextTurn]]:
    """Record and grade an answer, then decide the interviewer's next move.

    When the candidate corrects a mis-transcription, `transcript` is the edited
    text and `spoken_transcript` is what the recogniser actually heard. Content
    is judged on the correction (that is the point of allowing edits) while pace,
    fillers and pauses are measured from the spoken text -- otherwise deleting
    your own "um"s would raise your delivery score.
    """
    turn = session.pending_turn()
    if turn is None:
        raise ValueError("There is no question awaiting an answer in this session.")

    spoken = spoken_transcript if spoken_transcript is not None else transcript
    edited = spoken.strip() != transcript.strip()

    delivery = analysis.analyse_delivery(
        spoken,
        total_seconds=total_seconds,
        word_timings=word_timings,
        speaking_seconds=speaking_seconds,
        video=video,
    )
    evaluation = evaluator.evaluate_answer(
        question=turn.question,
        transcript=transcript,
        delivery=delivery,
        role=session.role,
        history=[t for t in session.turns if t is not turn],
    )
    evaluation.transcript_edited = edited

    turn.transcript = transcript
    turn.spoken_transcript = spoken
    turn.transcript_edited = edited
    turn.delivery = delivery
    turn.evaluation = evaluation

    next_turn = _advance(session, turn, evaluation, delivery)
    return evaluation, delivery, next_turn


def _advance(
    session: Session, turn: Turn, evaluation: AnswerEvaluation, delivery: DeliveryMetrics
) -> Optional[NextTurn]:
    """Decide between probing the same topic and moving to the next one."""
    if _should_probe(session, turn, evaluation, delivery):
        followup = _build_followup(session, turn, evaluation)
        if followup is not None:
            session.turns.append(followup)
            session.probe_depth += 1
            return _to_next_turn(session, followup)

    # Topic complete -- move on.
    session.cursor += 1
    session.probe_depth = 0

    if session.cursor >= len(session.blueprint):
        session.status = "finished"
        return None

    question = session.blueprint[session.cursor]
    if session.difficulty == "adaptive":
        question = _adapt_difficulty(session, question)
        session.blueprint[session.cursor] = question

    new_turn = Turn(question=question, depth=0)
    session.turns.append(new_turn)
    return _to_next_turn(session, new_turn)


def _should_probe(
    session: Session, turn: Turn, evaluation: AnswerEvaluation, delivery: DeliveryMetrics
) -> bool:
    """Guard rails. The model only gets a vote once all of these pass."""
    if not session.enable_followups:
        return False
    if session.probe_depth >= config.MAX_PROBE_DEPTH:
        return False
    if delivery.words < config.MIN_ANSWER_WORDS:
        return False  # nothing to dig into; pressing a blank answer is not useful
    if evaluation.coverage >= config.SATISFACTION_THRESHOLD and not evaluation.red_flags:
        return False
    return True


def _build_followup(session: Session, turn: Turn, evaluation: AnswerEvaluation) -> Optional[Turn]:
    """Ask the model what to dig into, then turn its answer into a real turn."""
    unmet = [c.criterion for c in evaluation.criteria if not c.met]
    unmet_block = "\n".join(f"- {c}" for c in unmet) or "- (all criteria met)"

    topic_turns = session.current_topic_turns()
    history_lines = []
    for t in topic_turns:
        if t is turn or not t.transcript:
            continue
        history_lines.append(f"Already asked on this topic: {t.question.text}")
    history_block = "\n".join(history_lines)
    if evaluation.red_flags:
        history_block += "\nConcerns you noted: " + "; ".join(evaluation.red_flags)

    data = llm.complete_json(
        prompts.DECIDE_FOLLOWUP.format(
            persona=prompts.INTERVIEWER_PERSONA,
            question=turn.question.text,
            transcript=turn.transcript[:4000],
            unmet_block=unmet_block,
            history_block=history_block,
            depth=session.probe_depth,
            max_depth=config.MAX_PROBE_DEPTH,
        ),
        system=prompts.JSON_SYSTEM,
        temperature=0.5,
        max_tokens=700,
        fallback={},
    )

    action = str(data.get("action", "advance")).lower().strip()
    text = str(data.get("question") or "").strip()
    if action not in {"probe", "challenge"} or len(text) < 8:
        return None

    # Do not repeat a follow-up we already asked on this topic.
    asked = {t.question.text.strip().lower() for t in topic_turns}
    if text.strip().lower() in asked:
        return None

    root_id = turn.parent_id or turn.question.id
    criteria = llm.as_list(data.get("rubric"), 4) or [
        "Directly answers the specific thing that was asked",
        "Gives concrete detail rather than restating the previous answer",
    ]
    probe_kind = str(data.get("probe_kind", "depth")).lower().strip()[:24]

    question = PlannedQuestion(
        id=uuid.uuid4().hex[:12],
        kind=turn.question.kind,
        topic=turn.question.topic,
        skill=turn.question.skill,
        difficulty=turn.question.difficulty,
        text=text[:600],
        tips=str(data.get("tips") or "")[:300],
        rubric=Rubric(criteria=criteria),
    )

    return Turn(
        question=question,
        is_followup=True,
        probe_kind="challenge" if action == "challenge" else probe_kind,
        parent_id=root_id,
        depth=session.probe_depth + 1,
    )


def _adapt_difficulty(session: Session, question: PlannedQuestion) -> PlannedQuestion:
    """Nudge the next question up or down based on how the candidate is doing."""
    score = session.running_score()
    if score <= 0:
        return question

    current = question.difficulty
    index = DIFFICULTY_LADDER.index(current) if current in DIFFICULTY_LADDER else 1

    if score >= 78 and index < 2:
        target, trend = DIFFICULTY_LADDER[index + 1], "strongly"
    elif score <= 45 and index > 0:
        target, trend = DIFFICULTY_LADDER[index - 1], "poorly"
    else:
        return question  # no change, no extra model call

    data = llm.complete_json(
        prompts.ADAPT_QUESTION.format(
            persona=prompts.INTERVIEWER_PERSONA,
            seniority=session.role.seniority,
            role_title=session.role.title,
            question=question.text,
            trend=trend,
            score=int(score),
            target=target,
        ),
        system=prompts.JSON_SYSTEM,
        model=config.FAST_MODEL,
        temperature=0.5,
        max_tokens=600,
        retries=1,
        fallback={},
    )

    text = str(data.get("text") or "").strip()
    if len(text) < 12:
        return question

    criteria = llm.as_list(data.get("rubric"), 6)
    return question.model_copy(update={
        "text": text[:600],
        "tips": str(data.get("tips") or question.tips)[:300],
        "difficulty": target,
        "rubric": Rubric(criteria=criteria) if criteria else question.rubric,
    })


def _to_next_turn(session: Session, turn: Turn) -> NextTurn:
    return NextTurn(
        question_id=turn.question.id,
        text=turn.question.text,
        tips=turn.question.tips,
        kind=turn.question.kind,
        is_followup=turn.is_followup,
        probe_kind=turn.probe_kind,
        depth=turn.depth,
        topic=turn.question.topic,
        index=min(session.cursor + 1, len(session.blueprint)),
        total=len(session.blueprint),
    )


def current_next_turn(session: Session) -> Optional[NextTurn]:
    """The question the client should be showing right now, if any."""
    turn = session.pending_turn()
    return _to_next_turn(session, turn) if turn else None


def skip_question(session: Session) -> Optional[NextTurn]:
    """Abandon the current topic without answering it."""
    turn = session.pending_turn()
    if turn is None:
        return current_next_turn(session)

    turn.transcript = ""
    turn.evaluation = None
    session.turns = [t for t in session.turns if t is not turn]
    session.cursor += 1
    session.probe_depth = 0

    if session.cursor >= len(session.blueprint):
        session.status = "finished"
        return None

    new_turn = Turn(question=session.blueprint[session.cursor], depth=0)
    session.turns.append(new_turn)
    return _to_next_turn(session, new_turn)
