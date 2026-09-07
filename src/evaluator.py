"""Grades a single answer against its rubric.

The model judges *whether each criterion was met* and supplies qualitative
feedback. Every number is then computed here in Python. That is deliberate:
asking an LLM for a score produces drift, flattery and irreproducibility, and
was the single biggest source of meaningless output in the earlier version.
"""
import logging
from typing import Any, Dict, List, Optional

from . import analysis, config, llm, prompts
from .schemas import (
    AnswerEvaluation, CriterionResult, DeliveryMetrics, PlannedQuestion, RoleSpec, Turn,
)

log = logging.getLogger("careerpilot.evaluator")

# Structure means different things for different question kinds.
BEHAVIORAL_KINDS = {"behavioral", "situational", "resume_deep_dive", "intro"}


def _rubric_block(question: PlannedQuestion) -> str:
    return "\n".join(f"{i + 1}. {c}" for i, c in enumerate(question.rubric.criteria))


def _context_block(history: List[Turn], limit: int = 4) -> str:
    """Recent Q&A so the evaluator can spot contradictions across turns."""
    answered = [t for t in history if t.transcript][-limit:]
    if not answered:
        return ""
    lines = ["EARLIER IN THIS INTERVIEW (for context and contradiction checking):"]
    for turn in answered:
        lines.append(f"Q: {turn.question.text}")
        lines.append(f"A: {turn.transcript[:600]}")
    return "\n".join(lines)


def evaluate_answer(
    question: PlannedQuestion,
    transcript: str,
    delivery: DeliveryMetrics,
    role: RoleSpec,
    history: Optional[List[Turn]] = None,
    want_model_answer: bool = True,
) -> AnswerEvaluation:
    """Grade one answer. Never raises."""
    criteria_list = question.rubric.criteria or ["Answers the question that was asked"]

    # A non-answer is handled without burning a model call.
    if delivery.words < config.MIN_ANSWER_WORDS:
        return _non_answer_evaluation(criteria_list, delivery)

    data = llm.complete_json(
        prompts.EVALUATE_ANSWER.format(
            persona=prompts.INTERVIEWER_PERSONA,
            seniority=role.seniority,
            role_title=role.title,
            kind=question.kind,
            question=question.text,
            rubric_block=_rubric_block(question),
            context_block=_context_block(history or []),
            transcript=transcript[:6000],
        ),
        system=prompts.JSON_SYSTEM,
        temperature=0.2,
        max_tokens=1400,
        fallback={},
    )

    results = _coerce_criteria(data.get("criteria"), criteria_list)
    if data.get("is_non_answer") is True:
        for r in results:
            r.met = False

    coverage = sum(1 for r in results if r.met) / max(1, len(results))
    content = round(coverage * 100.0, 1)

    structure_flags = _coerce_structure(data.get("structure"))
    structure = _structure_score(structure_flags, question.kind)
    delivery_pts = analysis.delivery_score(delivery)

    overall = (
        content * config.WEIGHT_CONTENT
        + structure * config.WEIGHT_STRUCTURE
        + delivery_pts * config.WEIGHT_DELIVERY
    )

    evaluation = AnswerEvaluation(
        criteria=results,
        coverage=round(coverage, 3),
        content_score=content,
        structure_score=round(structure, 1),
        delivery_score=delivery_pts,
        overall_score=round(overall, 1),
        star_breakdown=structure_flags,
        strengths=llm.as_list(data.get("strengths"), 4),
        gaps=llm.as_list(data.get("gaps"), 4),
        red_flags=llm.as_list(data.get("red_flags"), 4),
        feedback=str(data.get("feedback") or "").strip()[:800],
    )

    evaluation.gaps.extend(_delivery_gaps(delivery))
    evaluation.gaps = evaluation.gaps[:6]

    if not evaluation.feedback:
        evaluation.feedback = _synthesise_feedback(evaluation)

    # A model answer is only useful when there was something to improve.
    if want_model_answer and coverage < 0.85:
        evaluation.model_answer = generate_model_answer(question, role, evaluation.gaps)

    return evaluation


def _non_answer_evaluation(criteria: List[str], delivery: DeliveryMetrics) -> AnswerEvaluation:
    return AnswerEvaluation(
        criteria=[
            CriterionResult(criterion=c, met=False, evidence="No substantive answer given.")
            for c in criteria
        ],
        coverage=0.0,
        content_score=0.0,
        structure_score=0.0,
        delivery_score=analysis.delivery_score(delivery),
        overall_score=round(analysis.delivery_score(delivery) * config.WEIGHT_DELIVERY, 1),
        star_breakdown={"situation": False, "task": False, "action": False, "result": False},
        strengths=[],
        gaps=["The answer was too short to assess. Aim for 60-120 seconds of substance."],
        feedback=(
            "There was not enough here to evaluate. Even when a question catches you off guard, "
            "say what you do know, name a related example, and reason out loud."
        ),
    )


def _coerce_criteria(raw: Any, expected: List[str]) -> List[CriterionResult]:
    """Align the model's verdicts to our criteria list, positionally and by text."""
    results = [CriterionResult(criterion=c, met=False, evidence="") for c in expected]
    if not isinstance(raw, list):
        return results

    by_text = {c.lower().strip(): i for i, c in enumerate(expected)}
    for position, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        text = str(item.get("criterion", "")).lower().strip()
        index = by_text.get(text, position if position < len(results) else None)
        if index is None:
            continue
        results[index].met = bool(item.get("met"))
        results[index].evidence = str(item.get("evidence", ""))[:400]
    return results


def _coerce_structure(raw: Any) -> Dict[str, bool]:
    flags = {"situation": False, "task": False, "action": False, "result": False}
    if isinstance(raw, dict):
        for key in flags:
            value = raw.get(key)
            if isinstance(value, str):
                flags[key] = value.strip().lower() in {"true", "yes", "partial"}
            else:
                flags[key] = bool(value)
    return flags


def _structure_score(flags: Dict[str, bool], kind: str) -> float:
    """STAR completeness for behavioural work; action+result weighted for technical."""
    if kind in BEHAVIORAL_KINDS:
        weights = {"situation": 0.2, "task": 0.2, "action": 0.35, "result": 0.25}
    else:
        # For a technical answer, framing matters less than what they did and what happened.
        weights = {"situation": 0.15, "task": 0.15, "action": 0.4, "result": 0.3}
    return sum(w for key, w in weights.items() if flags.get(key)) * 100.0


def _delivery_gaps(delivery: DeliveryMetrics) -> List[str]:
    """Concrete, measured delivery notes -- no model call needed."""
    gaps: List[str] = []
    # Derive the label from the measured rate rather than trusting the stored
    # field, which callers can construct without it.
    label = analysis.pace_label(delivery.pace_wpm)
    if label in {"very fast", "fast"}:
        gaps.append(f"You spoke at {int(delivery.pace_wpm)} wpm. Slow down toward 130-150.")
    elif label in {"very slow", "slow"}:
        gaps.append(f"You spoke at {int(delivery.pace_wpm)} wpm. Lift the energy toward 130-150.")
    if delivery.filler_rate > config.FILLER_RATE_POOR:
        top = ", ".join(f'"{w}"' for w, _ in sorted(
            delivery.fillers.items(), key=lambda kv: -kv[1])[:2])
        gaps.append(f"Filler words ran at {delivery.filler_rate:.1f} per 100 words ({top}).")
    if delivery.longest_pause > 4.0:
        gaps.append(f"There was a {delivery.longest_pause:.0f}s silence. Narrate your thinking instead.")
    if delivery.eye_contact_pct is not None and delivery.eye_contact_pct < 40:
        gaps.append(f"Eye contact was {delivery.eye_contact_pct:.0f}% of the answer. Aim above 60%.")
    return gaps


def _synthesise_feedback(evaluation: AnswerEvaluation) -> str:
    if evaluation.gaps:
        return "Strengthen this by addressing: " + "; ".join(evaluation.gaps[:2]) + "."
    if evaluation.coverage >= 0.8:
        return "Solid, complete answer. Keep this level of specificity."
    return "Add more concrete detail so the answer is clearly yours."


def generate_model_answer(question: PlannedQuestion, role: RoleSpec, gaps: List[str]) -> str:
    data = llm.complete_json(
        prompts.MODEL_ANSWER.format(
            persona=prompts.INTERVIEWER_PERSONA,
            question=question.text,
            seniority=role.seniority,
            role_title=role.title,
            gaps="; ".join(gaps[:3]) or "more specificity and a measurable outcome",
        ),
        system=prompts.JSON_SYSTEM,
        model=config.FAST_MODEL,
        temperature=0.6,
        max_tokens=500,
        retries=1,
        fallback={},
    )
    return str(data.get("model_answer") or "").strip()[:1500]
