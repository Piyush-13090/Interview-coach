"""Turns a job description and resume into a structured interview plan.

This runs once when a session starts. Everything downstream -- question text,
rubrics, difficulty, follow-up decisions, the final report -- keys off the
RoleSpec and blueprint produced here.
"""
import logging
import uuid
from typing import Any, Dict, List, Optional

from . import config, llm, prompts
from .schemas import PlannedQuestion, ResumeClaim, RoleSpec, Rubric, SkillRequirement

log = logging.getLogger("careerpilot.planner")

VALID_KINDS = {
    "intro", "behavioral", "technical", "situational", "system_design", "resume_deep_dive",
}
VALID_SENIORITY = {"intern", "junior", "mid", "senior", "staff", "lead"}
VALID_DIFFICULTY = {"easy", "medium", "hard"}


def parse_role(job_desc: str) -> RoleSpec:
    """Extract structure from the job description. Falls back to a generic spec."""
    text = (job_desc or "").strip()[: config.MAX_JD_CHARS]
    if len(text) < 40:
        return RoleSpec(title="the role", seniority="mid", domain="general")

    data = llm.complete_json(
        prompts.PARSE_JD.format(job_desc=text),
        system=prompts.JSON_SYSTEM,
        temperature=0.1,
        max_tokens=900,
        fallback={},
    )

    skills: List[SkillRequirement] = []
    for raw in (data.get("skills") or [])[:10]:
        if isinstance(raw, str):
            skills.append(SkillRequirement(name=raw))
            continue
        if not isinstance(raw, dict) or not raw.get("name"):
            continue
        category = str(raw.get("category", "technical")).lower()
        if category not in {"technical", "domain", "soft", "tooling"}:
            category = "technical"
        try:
            importance = int(raw.get("importance", 3))
        except (TypeError, ValueError):
            importance = 3
        skills.append(SkillRequirement(
            name=str(raw["name"])[:80],
            importance=max(1, min(5, importance)),
            category=category,  # type: ignore[arg-type]
        ))
    skills.sort(key=lambda s: -s.importance)

    seniority = str(data.get("seniority", "mid")).lower().strip()
    if seniority not in VALID_SENIORITY:
        seniority = "mid"

    return RoleSpec(
        title=str(data.get("title") or "the role")[:120],
        seniority=seniority,  # type: ignore[arg-type]
        domain=str(data.get("domain") or "general")[:80],
        skills=skills,
        responsibilities=llm.as_list(data.get("responsibilities"), 8),
        keywords=llm.as_list(data.get("keywords"), 15),
    )


def parse_resume(resume_text: str, role: RoleSpec) -> Dict[str, Any]:
    """Pull checkable claims out of the resume so questions can challenge them."""
    text = (resume_text or "").strip()[: config.MAX_RESUME_CHARS]
    if len(text) < 60:
        return {"claims": [], "gaps": [], "years_experience": 0}

    data = llm.complete_json(
        prompts.PARSE_RESUME.format(
            resume_text=text, role_title=role.title, seniority=role.seniority
        ),
        system=prompts.JSON_SYSTEM,
        temperature=0.1,
        max_tokens=900,
        fallback={},
    )

    claims: List[ResumeClaim] = []
    for raw in (data.get("claims") or [])[:10]:
        if isinstance(raw, str):
            claims.append(ResumeClaim(claim=raw[:300]))
        elif isinstance(raw, dict) and raw.get("claim"):
            claims.append(ResumeClaim(
                claim=str(raw["claim"])[:300],
                skill=str(raw.get("skill", ""))[:80],
                is_quantified=bool(raw.get("is_quantified", False)),
            ))

    try:
        years = int(data.get("years_experience", 0))
    except (TypeError, ValueError):
        years = 0

    return {
        "claims": claims,
        "gaps": llm.as_list(data.get("gaps"), 6),
        "years_experience": max(0, min(50, years)),
    }


def _skills_block(role: RoleSpec) -> str:
    if not role.skills:
        return "- (none extracted; infer sensible skills for this role)"
    return "\n".join(
        f"- {s.name} (importance {s.importance}/5, {s.category})" for s in role.skills
    )


def _claims_block(claims: List[ResumeClaim]) -> str:
    if not claims:
        return "- (no resume provided; do not fabricate claims about the candidate)"
    return "\n".join(
        f'- "{c.claim}"' + ("" if c.is_quantified else "  [unquantified -- worth pressing on]")
        for c in claims
    )


def _estimate_duration(n: int) -> str:
    return f"{max(10, n * 6)}-minute"


def build_blueprint(
    role: RoleSpec,
    claims: List[ResumeClaim],
    mode: str = "mixed",
    difficulty: str = "adaptive",
    n: int = config.DEFAULT_QUESTION_COUNT,
) -> List[PlannedQuestion]:
    """Plan the whole interview up front so skill coverage is deliberate."""
    n = max(1, min(config.MAX_QUESTION_COUNT, n))
    mode_description = config.INTERVIEW_MODES.get(mode, config.INTERVIEW_MODES["mixed"])

    difficulty_note = {
        "easy": "Keep questions approachable. This candidate is warming up.",
        "medium": "Standard interview difficulty for this seniority.",
        "hard": "Push hard. This is a bar-raiser loop.",
        "adaptive": "Start easy and escalate; the system adjusts as it goes.",
    }.get(difficulty, "Standard interview difficulty for this seniority.")

    data = llm.complete_json(
        prompts.BUILD_BLUEPRINT.format(
            persona=prompts.INTERVIEWER_PERSONA,
            duration=_estimate_duration(n),
            role_title=role.title,
            seniority=role.seniority,
            domain=role.domain,
            mode_description=mode_description,
            difficulty=difficulty_note,
            skills_block=_skills_block(role),
            claims_block=_claims_block(claims),
            n=n,
        ),
        system=prompts.JSON_SYSTEM,
        temperature=0.7,  # some variety so repeat sessions differ
        max_tokens=2600,
        fallback={},
    )

    planned = _coerce_questions(data.get("questions"), n)
    if not planned:
        log.warning("Blueprint generation returned nothing usable; using fallbacks.")
        planned = _fallback_questions(n)

    # Top up if the model returned fewer than asked for.
    if len(planned) < n:
        planned.extend(_fallback_questions(n - len(planned), offset=len(planned)))

    return planned[:n]


def _coerce_questions(raw: Any, limit: int) -> List[PlannedQuestion]:
    out: List[PlannedQuestion] = []
    if not isinstance(raw, list):
        return out

    for item in raw[:limit]:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if len(text) < 12:
            continue

        kind = str(item.get("kind", "behavioral")).lower().strip()
        if kind not in VALID_KINDS:
            kind = "behavioral"
        diff = str(item.get("difficulty", "medium")).lower().strip()
        if diff not in VALID_DIFFICULTY:
            diff = "medium"

        criteria = llm.as_list(item.get("rubric"), 6)
        if not criteria:
            criteria = [
                "Gives a concrete, specific example rather than a generality",
                "Explains their own reasoning or actions",
                "States a clear outcome or conclusion",
            ]

        out.append(PlannedQuestion(
            id=uuid.uuid4().hex[:12],
            kind=kind,  # type: ignore[arg-type]
            topic=str(item.get("topic", ""))[:80],
            skill=str(item.get("skill", ""))[:80],
            difficulty=diff,  # type: ignore[arg-type]
            text=text[:600],
            tips=str(item.get("tips", ""))[:300],
            rubric=Rubric(criteria=criteria),
        ))
    return out


def _fallback_questions(n: int, offset: int = 0) -> List[PlannedQuestion]:
    """Used when the model is unreachable so a session can still run."""
    out: List[PlannedQuestion] = []
    pool = prompts.FALLBACK_QUESTIONS
    for i in range(n):
        template = pool[(offset + i) % len(pool)]
        out.append(PlannedQuestion(
            id=uuid.uuid4().hex[:12],
            kind=template["kind"],  # type: ignore[arg-type]
            topic=template["topic"],
            skill=template["topic"],
            difficulty=template["difficulty"],  # type: ignore[arg-type]
            text=template["text"],
            tips=template["tips"],
            rubric=Rubric(criteria=list(template["rubric"])),
        ))
    return out


def refine_question(
    question: PlannedQuestion, role: RoleSpec, alternatives: Optional[List[str]] = None
) -> PlannedQuestion:
    """Optional quality gate: rank variants of a question and keep the sharpest.

    Costs one extra call, so it is applied only where it pays off (see engine).
    """
    options = [question.text] + [a for a in (alternatives or []) if a]
    if len(options) < 2:
        return question

    options_block = "\n".join(f"{i + 1}. {opt}" for i, opt in enumerate(options))
    data = llm.complete_json(
        prompts.REFINE_QUESTION.format(
            persona=prompts.INTERVIEWER_PERSONA,
            count=len(options),
            skill=question.skill or question.topic or "the role",
            seniority=role.seniority,
            role_title=role.title,
            options_block=options_block,
        ),
        system=prompts.JSON_SYSTEM,
        temperature=0.3,
        max_tokens=700,
        fallback={},
    )

    text = str(data.get("text") or "").strip()
    if len(text) < 12:
        return question

    criteria = llm.as_list(data.get("rubric"), 6)
    return question.model_copy(update={
        "text": text[:600],
        "tips": str(data.get("tips") or question.tips)[:300],
        "rubric": Rubric(criteria=criteria) if criteria else question.rubric,
    })
