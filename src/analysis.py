"""Deterministic delivery analysis.

Everything here is computed from the transcript and Whisper word timings -- no
model calls, no randomness, so the same answer always scores the same.

Deliberate design change from the earlier version: polarity "sentiment" was
dropped. A lexicon polarity score on an interview answer measures adjective
choice, not confidence, and it rewarded the wrong behaviour. It is replaced by
hedging density and delivery fluency, which are what interviewers actually react to.
"""
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from . import config
from .schemas import DeliveryMetrics

# Ordered longest-first so multi-word fillers are matched before their fragments.
FILLER_WORDS = [
    "you know", "i mean", "sort of", "kind of", "or something", "or whatever",
    "to be honest", "at the end of the day", "if that makes sense",
    "um", "uh", "erm", "hmm", "like", "actually", "basically", "literally",
    "obviously", "essentially", "right", "so yeah", "yeah so",
]

# Words that make a claim sound unowned. Interviewers hear these loudly.
HEDGE_WORDS = [
    "maybe", "probably", "i guess", "i think maybe", "sort of", "kind of",
    "i'm not sure", "im not sure", "not really sure", "possibly", "perhaps",
    "somewhat", "a little bit", "i would say", "more or less", "i suppose",
]

# Signals of personal ownership vs. deflection to the team.
FIRST_PERSON = ["i ", "i'm", "im ", "i've", "ive ", "my ", "myself"]
COLLECTIVE = ["we ", "we're", "were ", "we've", "the team", "our team", "they "]

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "if", "of", "to", "in", "on", "at", "for",
    "with", "is", "was", "are", "were", "be", "been", "it", "this", "that", "as",
    "i", "we", "you", "they", "he", "she", "my", "our", "their", "so", "then",
    "there", "here", "what", "which", "who", "when", "where", "how", "not", "no",
}


def _count_phrases(text_lower: str, phrases: List[str]) -> Tuple[int, Dict[str, int]]:
    """Count phrase occurrences, consuming matches so overlaps are not double-counted."""
    remaining = text_lower
    counts: Dict[str, int] = {}
    total = 0
    for phrase in phrases:
        pattern = r"\b" + re.escape(phrase).replace(r"\ ", r"\s+") + r"\b"
        matches = re.findall(pattern, remaining)
        if matches:
            counts[phrase] = len(matches)
            total += len(matches)
            remaining = re.sub(pattern, " ", remaining)
    return total, counts


def count_fillers(text: str) -> Tuple[int, Dict[str, int]]:
    return _count_phrases(text.lower(), FILLER_WORDS)


def count_hedges(text: str) -> Tuple[int, Dict[str, int]]:
    return _count_phrases(text.lower(), HEDGE_WORDS)


def ownership_ratio(text: str) -> float:
    """Share of person-references that are first-person singular. 0.5 is balanced."""
    lower = " " + text.lower() + " "
    first = sum(lower.count(token) for token in FIRST_PERSON)
    collective = sum(lower.count(token) for token in COLLECTIVE)
    if first + collective == 0:
        return 0.5
    return first / (first + collective)


def vocabulary_richness(text: str) -> float:
    """Type-token ratio over content words, normalised for length."""
    words = [w for w in re.findall(r"[a-z']+", text.lower()) if w not in STOPWORDS]
    if len(words) < 10:
        return 0.0
    return round(len(set(words)) / len(words), 3)


def pace_label(wpm: float) -> str:
    if wpm <= 0:
        return "unknown"
    if wpm < config.PACE_ACCEPTABLE_LOW:
        return "very slow"
    if wpm < config.PACE_IDEAL_LOW:
        return "slow"
    if wpm <= config.PACE_IDEAL_HIGH:
        return "good"
    if wpm <= config.PACE_ACCEPTABLE_HIGH:
        return "fast"
    return "very fast"


def analyse_timings(word_timings: List[Dict[str, Any]]) -> Dict[str, float]:
    """Derive speaking time and pause structure from Whisper word timestamps.

    Wall-clock recording length counts thinking silence as speech, which
    systematically understates pace. Word timings give the real thing.
    """
    usable = [
        w for w in word_timings
        if isinstance(w, dict) and w.get("start") is not None and w.get("end") is not None
    ]
    if len(usable) < 2:
        return {"speaking_seconds": 0.0, "pause_count": 0, "longest_pause": 0.0, "hesitation_ratio": 0.0}

    usable.sort(key=lambda w: float(w["start"]))
    speaking = 0.0
    pauses: List[float] = []
    prev_end: Optional[float] = None

    for word in usable:
        start, end = float(word["start"]), float(word["end"])
        speaking += max(0.0, end - start)
        if prev_end is not None:
            gap = start - prev_end
            if gap > 0.35:  # below this is normal inter-word spacing
                pauses.append(gap)
        prev_end = end

    span = float(usable[-1]["end"]) - float(usable[0]["start"])
    silence = sum(pauses)
    # Speaking time = the span from first to last word, minus the long pauses in
    # between. `speaking` (raw articulation time) is the floor when timings are sparse.
    speaking_seconds = max(speaking, span - silence)
    return {
        "speaking_seconds": round(speaking_seconds, 2),
        "pause_count": len([p for p in pauses if p > 0.7]),
        "longest_pause": round(max(pauses), 2) if pauses else 0.0,
        "hesitation_ratio": round(silence / span, 3) if span > 0 else 0.0,
    }


def analyse_delivery(
    transcript: str,
    total_seconds: float = 0.0,
    word_timings: Optional[List[Dict[str, Any]]] = None,
    speaking_seconds: Optional[float] = None,
    video: Optional[Dict[str, Any]] = None,
) -> DeliveryMetrics:
    """Full delivery profile for a single answer."""
    text = (transcript or "").strip()
    words = len(text.split())

    timing = analyse_timings(word_timings or [])
    # Prefer measured speaking time; fall back to the client's clock.
    effective = speaking_seconds or timing["speaking_seconds"] or total_seconds or 0.0
    if effective <= 0:
        effective = max(1.0, total_seconds)

    filler_count, fillers = count_fillers(text)
    pace = (words / effective) * 60.0 if effective > 0 else 0.0
    filler_rate = (filler_count / words * 100.0) if words else 0.0

    metrics = DeliveryMetrics(
        words=words,
        speaking_seconds=round(effective, 2),
        total_seconds=round(total_seconds, 2),
        pace_wpm=round(pace, 1),
        pace_label=pace_label(pace),
        filler_count=filler_count,
        fillers=fillers,
        filler_rate=round(filler_rate, 2),
        pause_count=int(timing["pause_count"]),
        longest_pause=timing["longest_pause"],
        hesitation_ratio=timing["hesitation_ratio"],
        vocabulary_richness=vocabulary_richness(text),
    )

    if video:
        metrics.eye_contact_pct = _opt_float(video.get("eye_contact_pct"))
        metrics.head_stability = _opt_float(video.get("head_stability"))
        metrics.smile_pct = _opt_float(video.get("smile_pct"))
        metrics.face_present_pct = _opt_float(video.get("face_present_pct"))
        metrics.video_flags = [str(f) for f in (video.get("flags") or [])][:6]

    return metrics


def _opt_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


# --- Sub-scores (0-100) ------------------------------------------------------
def pace_score(wpm: float) -> float:
    if wpm <= 0:
        return 60.0  # unknown: neutral, never punitive
    if config.PACE_IDEAL_LOW <= wpm <= config.PACE_IDEAL_HIGH:
        return 100.0
    if wpm < config.PACE_IDEAL_LOW:
        deficit = config.PACE_IDEAL_LOW - wpm
        return max(20.0, 100.0 - deficit * 1.4)
    excess = wpm - config.PACE_IDEAL_HIGH
    return max(20.0, 100.0 - excess * 1.4)


def filler_score(rate_per_100: float) -> float:
    if rate_per_100 <= config.FILLER_RATE_GOOD:
        return 100.0
    if rate_per_100 >= config.FILLER_RATE_POOR:
        return max(15.0, 40.0 - (rate_per_100 - config.FILLER_RATE_POOR) * 3.0)
    span = config.FILLER_RATE_POOR - config.FILLER_RATE_GOOD
    return 100.0 - ((rate_per_100 - config.FILLER_RATE_GOOD) / span) * 60.0


def fluency_score(metrics: DeliveryMetrics) -> float:
    """Penalises long stalls and heavy hesitation, not ordinary thinking pauses."""
    score = 100.0
    score -= min(30.0, metrics.hesitation_ratio * 100.0)
    if metrics.longest_pause > 3.0:
        score -= min(25.0, (metrics.longest_pause - 3.0) * 6.0)
    if metrics.words > 0 and metrics.pause_count > metrics.words / 25:
        score -= 10.0
    return max(10.0, score)


def presence_score(metrics: DeliveryMetrics) -> Optional[float]:
    """Video-derived composure. None when the session was audio-only."""
    if metrics.eye_contact_pct is None and metrics.face_present_pct is None:
        return None
    score = 0.0
    weight = 0.0
    if metrics.eye_contact_pct is not None:
        # 60%+ eye contact reads as engaged; below 30% reads as avoidant.
        eye = min(100.0, max(0.0, (metrics.eye_contact_pct - 20.0) / 0.45))
        score += eye * 0.55
        weight += 0.55
    if metrics.head_stability is not None:
        score += min(100.0, max(0.0, metrics.head_stability)) * 0.25
        weight += 0.25
    if metrics.face_present_pct is not None:
        score += min(100.0, max(0.0, metrics.face_present_pct)) * 0.20
        weight += 0.20
    return round(score / weight, 1) if weight else None


def delivery_score(metrics: DeliveryMetrics) -> float:
    """Weighted delivery score, renormalised when video is absent."""
    parts = [
        (pace_score(metrics.pace_wpm), config.WEIGHT_PACE),
        (filler_score(metrics.filler_rate), config.WEIGHT_FILLERS),
        (fluency_score(metrics), config.WEIGHT_FLUENCY),
    ]
    presence = presence_score(metrics)
    if presence is not None:
        parts.append((presence, config.WEIGHT_PRESENCE))

    total_weight = sum(w for _, w in parts)
    return round(sum(s * w for s, w in parts) / total_weight, 1)


# --- Session aggregation -----------------------------------------------------
def aggregate_session(deliveries: List[DeliveryMetrics]) -> Dict[str, Any]:
    """Roll delivery metrics up across every answered turn."""
    if not deliveries:
        return {
            "avg_pace_wpm": 0.0,
            "pace_label": "unknown",
            "total_fillers": 0,
            "filler_rate": 0.0,
            "top_fillers": [],
            "total_speaking_seconds": 0.0,
            "total_words": 0,
            "avg_vocabulary_richness": 0.0,
            "avg_eye_contact_pct": None,
            "avg_head_stability": None,
            "delivery_score": 0,
            "video_flags": [],
        }

    total_words = sum(d.words for d in deliveries)
    total_speaking = sum(d.speaking_seconds for d in deliveries)
    total_fillers = sum(d.filler_count for d in deliveries)

    filler_counter: Counter = Counter()
    for d in deliveries:
        filler_counter.update(d.fillers)

    # Weight pace by words so a 10-word answer does not swing the average.
    avg_pace = (total_words / total_speaking * 60.0) if total_speaking > 0 else 0.0

    eye = [d.eye_contact_pct for d in deliveries if d.eye_contact_pct is not None]
    head = [d.head_stability for d in deliveries if d.head_stability is not None]
    smile = [d.smile_pct for d in deliveries if d.smile_pct is not None]
    richness = [d.vocabulary_richness for d in deliveries if d.vocabulary_richness > 0]

    flags: Counter = Counter()
    for d in deliveries:
        flags.update(d.video_flags)

    return {
        "avg_pace_wpm": round(avg_pace, 1),
        "pace_label": pace_label(avg_pace),
        "total_fillers": total_fillers,
        "filler_rate": round(total_fillers / total_words * 100.0, 2) if total_words else 0.0,
        # List of [word, count] pairs -- the frontend destructures these.
        "top_fillers": [[word, count] for word, count in filler_counter.most_common(5)],
        "total_speaking_seconds": round(total_speaking, 1),
        "total_words": total_words,
        "avg_vocabulary_richness": round(sum(richness) / len(richness), 3) if richness else 0.0,
        "avg_eye_contact_pct": round(sum(eye) / len(eye), 1) if eye else None,
        "avg_head_stability": round(sum(head) / len(head), 1) if head else None,
        "avg_smile_pct": round(sum(smile) / len(smile), 1) if smile else None,
        "delivery_score": int(round(sum(delivery_score(d) for d in deliveries) / len(deliveries))),
        "video_flags": [f for f, _ in flags.most_common(5)],
    }


# --- Backwards compatibility -------------------------------------------------
def full_analysis(text: str, duration_seconds: float) -> Dict[str, Any]:
    """Legacy shape kept for the /api/analyze compatibility endpoint."""
    metrics = analyse_delivery(text, total_seconds=duration_seconds)
    return {
        **metrics.model_dump(),
        "delivery_score": delivery_score(metrics),
        "hedge_count": count_hedges(text)[0],
        "ownership_ratio": round(ownership_ratio(text), 3),
    }
