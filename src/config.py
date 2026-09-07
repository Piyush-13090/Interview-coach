"""Central configuration for CareerPilot.

Every tunable lives here so behaviour can be changed without hunting through
prompt strings and scoring functions.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# --- Providers ---------------------------------------------------------------
GROQ_API_KEY = os.getenv("CAREERPILOT_GROQ_KEY", "")

# Fast model for high-frequency, low-stakes calls (probe drafting, tips).
FAST_MODEL = os.getenv("CAREERPILOT_FAST_MODEL", "openai/gpt-oss-20b")
# Main reasoning model for planning, evaluation and reporting.
# Check https://console.groq.com/docs/models before changing -- Groq retires
# model ids, and a retired id fails as a 404 that degrades to generic questions.
MAIN_MODEL = os.getenv("CAREERPILOT_MODEL", "openai/gpt-oss-120b")

# --- Speech ------------------------------------------------------------------
# "base" mangles technical vocabulary; "small" is the sane default on CPU.
WHISPER_MODEL = os.getenv("CAREERPILOT_WHISPER_MODEL", "small")
WHISPER_DEVICE = os.getenv("CAREERPILOT_WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE = os.getenv("CAREERPILOT_WHISPER_COMPUTE", "int8")

# --- Interview mechanics -----------------------------------------------------
# How many follow-ups we allow on a single topic before moving on regardless.
MAX_PROBE_DEPTH = int(os.getenv("CAREERPILOT_MAX_PROBE_DEPTH", "2"))
# A rubric-coverage ratio at or above this counts the topic as satisfied.
SATISFACTION_THRESHOLD = float(os.getenv("CAREERPILOT_SATISFACTION", "0.75"))
# Answers shorter than this are treated as non-answers (no probing, just move on).
MIN_ANSWER_WORDS = 8

DEFAULT_QUESTION_COUNT = 5
MAX_QUESTION_COUNT = 20

# --- Scoring weights (must sum to 1.0) ---------------------------------------
# Content dominates. Delivery matters but never dominates substance.
WEIGHT_CONTENT = 0.55
WEIGHT_STRUCTURE = 0.25
WEIGHT_DELIVERY = 0.20

# Delivery sub-weights (renormalised when video is unavailable).
WEIGHT_PACE = 0.35
WEIGHT_FILLERS = 0.35
WEIGHT_FLUENCY = 0.15
WEIGHT_PRESENCE = 0.15

# --- Speech norms ------------------------------------------------------------
PACE_IDEAL_LOW = 120.0
PACE_IDEAL_HIGH = 160.0
PACE_ACCEPTABLE_LOW = 100.0
PACE_ACCEPTABLE_HIGH = 185.0

# Filler words per 100 spoken words.
FILLER_RATE_GOOD = 2.0
FILLER_RATE_POOR = 8.0

# --- Storage -----------------------------------------------------------------
DB_PATH = os.getenv("CAREERPILOT_DB", "careerpilot.db")

# --- Limits / safety ---------------------------------------------------------
MAX_UPLOAD_BYTES = int(os.getenv("CAREERPILOT_MAX_UPLOAD_MB", "25")) * 1024 * 1024
MAX_JD_CHARS = 20000
MAX_RESUME_CHARS = 30000
RATE_LIMIT_PER_MINUTE = int(os.getenv("CAREERPILOT_RATE_LIMIT", "60"))

ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CAREERPILOT_ALLOWED_ORIGINS",
        "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000",
    ).split(",")
    if o.strip()
]

INTERVIEW_MODES = {
    "screening": "A recruiter screening call. Motivation, background, communication, role fit.",
    "behavioral": "A behavioural interview. Past experience, conflict, ownership, failure, collaboration.",
    "technical": "A technical deep-dive. Concrete engineering knowledge and hands-on decisions.",
    "system_design": "A system design interview. Architecture, scale, trade-offs, failure modes.",
    "mixed": "A realistic full-loop interview mixing behavioural, technical and situational questions.",
    "stress": "A demanding interview. Push hard on every claim, challenge weak reasoning directly.",
}

DIFFICULTIES = ["easy", "medium", "hard", "adaptive"]
