"""End-of-session debrief.

Numbers come from the per-answer evaluations that were already computed; the
model contributes the qualitative narrative and the skill ratings only.
"""
import logging
from typing import Any, Dict, List

from . import analysis, config, llm, prompts
from .interview import Session
from .schemas import SessionReport, Turn

log = logging.getLogger("careerpilot.report")

HIRE_LEVELS = {"strong_yes", "yes", "leaning_yes", "leaning_no", "no"}


def _transcript_block(turns: List[Turn]) -> str:
    lines: List[str] = []
    for i, turn in enumerate(turns, 1):
        label = f"FOLLOW-UP ({turn.probe_kind})" if turn.is_followup else f"QUESTION {i}"
        lines.append(f"\n--- {label} [{turn.question.kind} / {turn.question.skill or turn.question.topic}] ---")
        lines.append(f"Q: {turn.question.text}")
        lines.append(f"A: {turn.transcript[:1200]}")
        if turn.evaluation:
            ev = turn.evaluation
            met = [c.criterion for c in ev.criteria if c.met]
            missed = [c.criterion for c in ev.criteria if not c.met]
            lines.append(f"Criteria met: {'; '.join(met) or 'none'}")
            lines.append(f"Criteria missed: {'; '.join(missed) or 'none'}")
            lines.append(f"Answer score: {ev.overall_score}/100")
            if ev.red_flags:
                lines.append(f"Red flags: {'; '.join(ev.red_flags)}")
    return "\n".join(lines)


def _metrics_block(metrics: Dict[str, Any]) -> str:
    lines = [
        f"- Speaking pace: {metrics['avg_pace_wpm']} wpm ({metrics['pace_label']})",
        f"- Filler words: {metrics['total_fillers']} total, {metrics['filler_rate']} per 100 words",
        f"- Total speaking time: {metrics['total_speaking_seconds']}s across {metrics['total_words']} words",
        f"- Vocabulary richness: {metrics['avg_vocabulary_richness']}",
    ]
    if metrics.get("avg_eye_contact_pct") is not None:
        lines.append(f"- Eye contact: {metrics['avg_eye_contact_pct']}% of speaking time")
    if metrics.get("avg_head_stability") is not None:
        lines.append(f"- Head stability: {metrics['avg_head_stability']}/100")
    if metrics.get("video_flags"):
        lines.append(f"- Video observations: {', '.join(metrics['video_flags'])}")
    return "\n".join(lines)


def build_report(session: Session) -> SessionReport:
    """Aggregate the session into a debrief. Cached on the session."""
    answered = session.answered_turns()
    if not answered:
        return SessionReport(
            summary="No answers were recorded, so there is nothing to assess yet.",
            hire_recommendation="unknown",
            improvements=["Complete at least one question to generate a report."],
        )

    deliveries = [t.delivery for t in answered if t.delivery]
    metrics = analysis.aggregate_session(deliveries)

    evaluations = [t.evaluation for t in answered if t.evaluation]
    content = _mean([e.content_score for e in evaluations])
    structure = _mean([e.structure_score for e in evaluations])
    delivery = _mean([e.delivery_score for e in evaluations])
    overall = (
        content * config.WEIGHT_CONTENT
        + structure * config.WEIGHT_STRUCTURE
        + delivery * config.WEIGHT_DELIVERY
    )

    data = llm.complete_json(
        prompts.SESSION_REPORT.format(
            persona=prompts.INTERVIEWER_PERSONA,
            role_title=session.role.title,
            seniority=session.role.seniority,
            domain=session.role.domain,
            mode=session.mode,
            transcript_block=_transcript_block(answered),
            metrics_block=_metrics_block(metrics),
        ),
        system=prompts.JSON_SYSTEM,
        temperature=0.3,
        max_tokens=1800,
        fallback={},
    )

    recommendation = str(data.get("hire_recommendation", "")).lower().strip()
    if recommendation not in HIRE_LEVELS:
        recommendation = _infer_recommendation(overall)

    report = SessionReport(
        overall_score=int(round(overall)),
        content_score=int(round(content)),
        structure_score=int(round(structure)),
        delivery_score=int(round(delivery)),
        hire_recommendation=recommendation,
        summary=str(data.get("summary") or "").strip()[:2000] or _fallback_summary(overall, len(answered)),
        strengths=llm.as_list(data.get("strengths"), 6),
        improvements=llm.as_list(data.get("improvements"), 6),
        skill_breakdown=_coerce_skills(data.get("skill_breakdown"), session),
        per_question=_per_question(answered),
        metrics=metrics,
        next_steps=llm.as_list(data.get("next_steps"), 5),
    )

    if not report.improvements:
        report.improvements = _fallback_improvements(metrics, evaluations)
    return report


def _mean(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _infer_recommendation(score: float) -> str:
    if score >= 85:
        return "strong_yes"
    if score >= 72:
        return "yes"
    if score >= 60:
        return "leaning_yes"
    if score >= 45:
        return "leaning_no"
    return "no"


def _fallback_summary(score: float, count: int) -> str:
    return (
        f"Across {count} answered question{'s' if count != 1 else ''} the candidate scored "
        f"{int(round(score))}/100 on the combined content, structure and delivery rubric."
    )


def _fallback_improvements(metrics: Dict[str, Any], evaluations: List[Any]) -> List[str]:
    out: List[str] = []
    if metrics["pace_label"] not in {"good", "unknown"}:
        out.append(f"Bring your speaking pace ({metrics['avg_pace_wpm']} wpm) toward 130-150 wpm.")
    if metrics["filler_rate"] > config.FILLER_RATE_GOOD:
        out.append(f"Cut filler words -- currently {metrics['filler_rate']} per 100 words.")
    for ev in evaluations:
        for gap in ev.gaps[:1]:
            if gap not in out:
                out.append(gap)
    return out[:5] or ["Keep practising -- add more measurable outcomes to your answers."]


def _coerce_skills(raw: Any, session: Session) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if isinstance(raw, list):
        for item in raw[:10]:
            if not isinstance(item, dict) or not item.get("skill"):
                continue
            try:
                rating = int(item.get("rating", 3))
            except (TypeError, ValueError):
                rating = 3
            out.append({
                "skill": str(item["skill"])[:80],
                "rating": max(1, min(5, rating)),
                "note": str(item.get("note", ""))[:300],
            })
    if out:
        return out

    # Derive from per-question scores when the model gave us nothing usable.
    by_skill: Dict[str, List[float]] = {}
    for turn in session.answered_turns():
        if not turn.evaluation:
            continue
        key = turn.question.skill or turn.question.topic or turn.question.kind
        by_skill.setdefault(key, []).append(turn.evaluation.overall_score)
    return [
        {
            "skill": skill,
            "rating": max(1, min(5, int(round(_mean(scores) / 20)))),
            "note": f"Average answer score {int(round(_mean(scores)))}/100.",
        }
        for skill, scores in by_skill.items()
    ]


def _per_question(turns: List[Turn]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for turn in turns:
        ev = turn.evaluation
        out.append({
            "question": turn.question.text,
            "kind": turn.question.kind,
            "topic": turn.question.topic,
            "skill": turn.question.skill,
            "is_followup": turn.is_followup,
            "probe_kind": turn.probe_kind,
            "transcript": turn.transcript,
            "transcript_edited": turn.transcript_edited,
            "score": round(ev.overall_score, 1) if ev else 0.0,
            "content_score": round(ev.content_score, 1) if ev else 0.0,
            "coverage": ev.coverage if ev else 0.0,
            "criteria": [c.model_dump() for c in ev.criteria] if ev else [],
            "strengths": ev.strengths if ev else [],
            "gaps": ev.gaps if ev else [],
            "feedback": ev.feedback if ev else "",
            "model_answer": ev.model_answer if ev else "",
            "red_flags": ev.red_flags if ev else [],
            "delivery": turn.delivery.model_dump() if turn.delivery else {},
        })
    return out
