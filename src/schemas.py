"""Pydantic request/response schemas shared by the API and the interview engine."""
from typing import List, Dict, Any, Optional, Literal
from pydantic import BaseModel, Field

from . import config


# --- Role understanding ------------------------------------------------------
class SkillRequirement(BaseModel):
    name: str
    importance: int = Field(default=3, ge=1, le=5)
    category: Literal["technical", "domain", "soft", "tooling"] = "technical"


class RoleSpec(BaseModel):
    """Structured understanding of the job description, parsed once per session."""
    title: str = "the role"
    seniority: Literal["intern", "junior", "mid", "senior", "staff", "lead"] = "mid"
    domain: str = "general"
    skills: List[SkillRequirement] = Field(default_factory=list)
    responsibilities: List[str] = Field(default_factory=list)
    keywords: List[str] = Field(default_factory=list)


class ResumeClaim(BaseModel):
    """A specific, checkable assertion pulled out of the candidate's resume."""
    claim: str
    skill: str = ""
    is_quantified: bool = False


# --- Interview plan ----------------------------------------------------------
QuestionKind = Literal[
    "intro", "behavioral", "technical", "situational", "system_design", "resume_deep_dive"
]


class Rubric(BaseModel):
    """What a complete answer to this question must contain."""
    criteria: List[str] = Field(default_factory=list)

    def size(self) -> int:
        return max(1, len(self.criteria))


class PlannedQuestion(BaseModel):
    id: str
    kind: QuestionKind = "behavioral"
    topic: str = ""
    skill: str = ""
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    text: str = ""
    tips: str = ""
    rubric: Rubric = Field(default_factory=Rubric)


# --- Answer evaluation -------------------------------------------------------
class CriterionResult(BaseModel):
    criterion: str
    met: bool = False
    evidence: str = ""


class DeliveryMetrics(BaseModel):
    """Everything we know about *how* the answer was delivered."""
    words: int = 0
    speaking_seconds: float = 0.0
    total_seconds: float = 0.0
    pace_wpm: float = 0.0
    pace_label: str = "unknown"
    filler_count: int = 0
    fillers: Dict[str, int] = Field(default_factory=dict)
    filler_rate: float = 0.0
    pause_count: int = 0
    longest_pause: float = 0.0
    hesitation_ratio: float = 0.0
    vocabulary_richness: float = 0.0
    # Video, all optional — audio-only sessions leave these unset.
    eye_contact_pct: Optional[float] = None
    head_stability: Optional[float] = None
    smile_pct: Optional[float] = None
    face_present_pct: Optional[float] = None
    video_flags: List[str] = Field(default_factory=list)


class AnswerEvaluation(BaseModel):
    criteria: List[CriterionResult] = Field(default_factory=list)
    transcript_edited: bool = False
    coverage: float = 0.0
    content_score: float = 0.0
    structure_score: float = 0.0
    delivery_score: float = 0.0
    overall_score: float = 0.0
    star_breakdown: Optional[Dict[str, bool]] = None
    strengths: List[str] = Field(default_factory=list)
    gaps: List[str] = Field(default_factory=list)
    feedback: str = ""
    model_answer: str = ""
    red_flags: List[str] = Field(default_factory=list)


class Turn(BaseModel):
    """One question and (once answered) its evaluation."""
    question: PlannedQuestion
    is_followup: bool = False
    probe_kind: str = ""
    parent_id: Optional[str] = None
    depth: int = 0
    # `transcript` is what gets assessed (corrected by the candidate if they
    # fixed a mis-transcription). `spoken_transcript` is the raw ASR output and
    # is what delivery metrics are measured from, so edits cannot inflate them.
    transcript: str = ""
    spoken_transcript: str = ""
    transcript_edited: bool = False
    delivery: Optional[DeliveryMetrics] = None
    evaluation: Optional[AnswerEvaluation] = None


# --- API payloads ------------------------------------------------------------
class CreateSessionRequest(BaseModel):
    job_desc: str = ""
    resume_text: str = ""
    mode: str = "mixed"
    difficulty: str = "adaptive"
    num_questions: int = config.DEFAULT_QUESTION_COUNT
    enable_followups: bool = True
    candidate_name: str = ""


class VideoMetricsPayload(BaseModel):
    eye_contact_pct: Optional[float] = None
    head_stability: Optional[float] = None
    smile_pct: Optional[float] = None
    face_present_pct: Optional[float] = None
    flags: List[str] = Field(default_factory=list)


class SubmitAnswerRequest(BaseModel):
    transcript: str = ""
    # The unedited transcription, when the candidate corrected the text before
    # submitting. Delivery metrics are always measured from this.
    spoken_transcript: Optional[str] = None
    total_seconds: float = 0.0
    speaking_seconds: Optional[float] = None
    word_timings: List[Dict[str, Any]] = Field(default_factory=list)
    video: Optional[VideoMetricsPayload] = None


class NextTurn(BaseModel):
    question_id: str
    text: str
    tips: str = ""
    kind: str = "behavioral"
    is_followup: bool = False
    probe_kind: str = ""
    depth: int = 0
    topic: str = ""
    index: int = 1
    total: int = 5


class SubmitAnswerResponse(BaseModel):
    evaluation: AnswerEvaluation
    delivery: DeliveryMetrics
    next: Optional[NextTurn] = None
    finished: bool = False
    progress: Dict[str, int] = Field(default_factory=dict)


class SessionReport(BaseModel):
    overall_score: int = 0
    content_score: int = 0
    structure_score: int = 0
    delivery_score: int = 0
    hire_recommendation: str = "unknown"
    summary: str = ""
    strengths: List[str] = Field(default_factory=list)
    improvements: List[str] = Field(default_factory=list)
    skill_breakdown: List[Dict[str, Any]] = Field(default_factory=list)
    per_question: List[Dict[str, Any]] = Field(default_factory=list)
    metrics: Dict[str, Any] = Field(default_factory=dict)
    next_steps: List[str] = Field(default_factory=list)
