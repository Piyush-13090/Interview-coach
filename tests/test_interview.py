"""The cross-questioning state machine: probing, depth caps and advancement."""
import pytest

from src import config, interview


BLUEPRINT_RESPONSE = {
    "questions": [
        {
            "kind": "intro", "topic": "background", "skill": "communication",
            "difficulty": "easy", "text": "Walk me through your background.",
            "tips": "Keep it tight.",
            "rubric": ["Coherent narrative", "Ties to the role", "Clear motivation"],
        },
        {
            "kind": "technical", "topic": "scaling", "skill": "distributed systems",
            "difficulty": "medium", "text": "How did you scale that service?",
            "tips": "Name the bottleneck.",
            "rubric": ["Names the bottleneck", "Explains the fix", "States the trade-off"],
        },
    ]
}

JD_RESPONSE = {
    "title": "Backend Engineer", "seniority": "senior", "domain": "payments",
    "skills": [{"name": "distributed systems", "importance": 5, "category": "technical"}],
    "responsibilities": ["Own the payments pipeline"],
    "keywords": ["kafka", "postgres"],
}


def _evaluation(met_count, total=3, red_flags=None):
    return {
        "criteria": [
            {"criterion": f"c{i}", "met": i < met_count, "evidence": "..."}
            for i in range(total)
        ],
        "strengths": ["Clear delivery"],
        "gaps": ["No numbers"],
        "red_flags": red_flags or [],
        "feedback": "Add specifics.",
        "structure": {"situation": True, "task": True, "action": True, "result": False},
        "is_non_answer": False,
    }


@pytest.fixture
def session(fake_llm):
    fake_llm.register("Read this job description", JD_RESPONSE)
    fake_llm.register("Design the question plan", BLUEPRINT_RESPONSE)
    return interview.create_session("Senior backend engineer, payments, Kafka", num_questions=2)


ANSWER = "I rebuilt the ingestion path and moved it onto a partitioned queue " * 6


def test_session_starts_with_the_first_planned_question(session):
    assert session.role.title == "Backend Engineer"
    assert session.role.seniority == "senior"
    assert len(session.blueprint) == 2
    pending = session.pending_turn()
    assert pending is not None
    assert pending.question.text == "Walk me through your background."
    assert pending.is_followup is False


def test_weak_answer_triggers_a_followup_on_the_same_topic(session, fake_llm):
    fake_llm.register("You asked a senior", _evaluation(met_count=1))
    fake_llm.register("Decide your next move", {
        "action": "probe", "probe_kind": "quantify",
        "question": "What was the actual throughput before and after?",
        "tips": "Give numbers.", "rubric": ["States a before number", "States an after number"],
        "reason": "No numbers given.",
    })

    _, _, next_turn = interview.submit_answer(session, ANSWER, total_seconds=60)

    assert next_turn.is_followup is True
    assert next_turn.probe_kind == "quantify"
    assert next_turn.text.startswith("What was the actual throughput")
    # Still on topic one -- the cursor has not moved.
    assert session.cursor == 0
    assert session.probe_depth == 1


def test_strong_answer_advances_to_the_next_topic(session, fake_llm):
    fake_llm.register("You asked a senior", _evaluation(met_count=3))

    _, evaluation, = interview.submit_answer(session, ANSWER, total_seconds=60)[:2]
    next_turn = session.pending_turn()

    assert session.cursor == 1
    assert next_turn.is_followup is False
    assert next_turn.question.text == "How did you scale that service?"


def test_probe_depth_is_capped(session, fake_llm):
    fake_llm.register("You asked a senior", _evaluation(met_count=0))
    fake_llm.register("Decide your next move", lambda prompt: {
        "action": "probe", "probe_kind": "depth",
        # Unique text each time so the duplicate guard is not what stops us.
        "question": f"Say more about that. ({prompt.count('Already asked')})",
        "tips": "", "rubric": ["More detail"], "reason": "Still vague.",
    })

    for _ in range(config.MAX_PROBE_DEPTH):
        _, _, nxt = interview.submit_answer(session, ANSWER, total_seconds=60)
        assert nxt.is_followup is True

    # The next answer must move on regardless of how poor it was.
    _, _, nxt = interview.submit_answer(session, ANSWER, total_seconds=60)
    assert nxt.is_followup is False
    assert session.cursor == 1
    assert session.probe_depth == 0


def test_duplicate_followup_is_rejected(session, fake_llm):
    fake_llm.register("You asked a senior", _evaluation(met_count=0))
    fake_llm.register("Decide your next move", {
        "action": "probe", "probe_kind": "depth",
        "question": "Say more about that.", "tips": "", "rubric": [], "reason": "",
    })

    _, _, first = interview.submit_answer(session, ANSWER, total_seconds=60)
    assert first.is_followup is True

    # The model repeats itself; the engine must advance instead of looping.
    _, _, second = interview.submit_answer(session, ANSWER, total_seconds=60)
    assert second.is_followup is False


def test_non_answer_is_not_probed(session, fake_llm):
    fake_llm.register("Decide your next move", {
        "action": "probe", "question": "Say more.", "probe_kind": "depth",
    })
    evaluation, _, next_turn = interview.submit_answer(session, "I don't know.", total_seconds=4)

    assert evaluation.coverage == 0.0
    assert next_turn.is_followup is False  # pressing a blank answer teaches nothing


def test_red_flag_forces_a_probe_even_when_criteria_are_met(session, fake_llm):
    fake_llm.register("You asked a senior", _evaluation(met_count=3, red_flags=["Claims team work as their own"]))
    fake_llm.register("Decide your next move", {
        "action": "challenge", "probe_kind": "ownership",
        "question": "You said 'we' throughout. What did you personally build?",
        "tips": "", "rubric": ["Names their own contribution"], "reason": "Ownership unclear.",
    })

    _, _, next_turn = interview.submit_answer(session, ANSWER, total_seconds=60)
    assert next_turn.is_followup is True
    assert next_turn.probe_kind == "challenge"


def test_followups_can_be_disabled(fake_llm):
    fake_llm.register("Read this job description", JD_RESPONSE)
    fake_llm.register("Design the question plan", BLUEPRINT_RESPONSE)
    fake_llm.register("You asked a mid", _evaluation(met_count=0))
    fake_llm.register("You asked a senior", _evaluation(met_count=0))

    session = interview.create_session("Backend role", num_questions=2, enable_followups=False)
    _, _, next_turn = interview.submit_answer(session, ANSWER, total_seconds=60)
    assert next_turn.is_followup is False


def test_session_finishes_after_the_last_topic(session, fake_llm):
    fake_llm.register("You asked a senior", _evaluation(met_count=3))

    interview.submit_answer(session, ANSWER, total_seconds=60)
    _, _, next_turn = interview.submit_answer(session, ANSWER, total_seconds=60)

    assert next_turn is None
    assert session.status == "finished"
    with pytest.raises(ValueError):
        interview.submit_answer(session, ANSWER, total_seconds=60)


def test_skip_moves_on_without_recording_an_answer(session):
    next_turn = interview.skip_question(session)
    assert next_turn.text == "How did you scale that service?"
    assert session.answered_turns() == []


def test_progress_counts_topics_and_followups_separately(session, fake_llm):
    fake_llm.register("You asked a senior", _evaluation(met_count=1))
    fake_llm.register("Decide your next move", {
        "action": "probe", "probe_kind": "quantify",
        "question": "Which number moved?", "tips": "", "rubric": [],
    })

    interview.submit_answer(session, ANSWER, total_seconds=60)
    progress = session.progress()
    assert progress["followups"] == 1
    assert progress["answered_topics"] == 0
    assert progress["total_topics"] == 2


def test_planner_falls_back_when_the_model_returns_nothing(fake_llm):
    # No responses registered -- every call returns {}.
    session = interview.create_session("Some job description that is long enough to parse", num_questions=3)
    assert len(session.blueprint) == 3
    assert all(q.text for q in session.blueprint)
    assert all(q.rubric.criteria for q in session.blueprint)


def test_unconfigured_model_degrades_instead_of_raising(monkeypatch):
    """A missing key must not blow up mid-interview -- fall back to generic questions."""
    from src import config, llm

    monkeypatch.setattr(config, "GROQ_API_KEY", "")
    monkeypatch.setattr(llm, "_client", None)

    session = interview.create_session("A job description long enough to be parsed properly.", num_questions=2)
    assert len(session.blueprint) == 2
    assert session.pending_turn() is not None

    evaluation, delivery, next_turn = interview.submit_answer(session, ANSWER, total_seconds=60)
    assert evaluation.coverage == 0.0        # nothing could be verified
    assert delivery.pace_wpm > 0             # but measured delivery still works
    assert next_turn is not None


FILLER_HEAVY = (
    "Um so basically you know we um kind of built the Kafta pipeline and like "
    "it was you know basically fine I think um yeah so it worked out kind of well "
    "and um the team you know shipped it eventually"
)
CLEANED_UP = (
    "So we built the Kafka pipeline and it was fine. It worked out well "
    "and the team shipped it eventually."
)


def test_corrected_transcript_is_what_gets_assessed(session, fake_llm):
    """Fixing a mis-transcription must reach the evaluator."""
    seen = {}

    def capture(prompt):
        seen["prompt"] = prompt
        return _evaluation(met_count=3)

    fake_llm.register("You asked a senior", capture)

    interview.submit_answer(
        session, CLEANED_UP, total_seconds=60, spoken_transcript=FILLER_HEAVY
    )
    assert "Kafka" in seen["prompt"]      # the correction was graded
    assert "Kafta" not in seen["prompt"]  # the mis-hearing was not


def test_editing_out_fillers_cannot_inflate_the_delivery_score(session, fake_llm):
    """Delivery is measured from what was actually said, never from the edit."""
    fake_llm.register("You asked a senior", _evaluation(met_count=3))

    _, delivery, _ = interview.submit_answer(
        session, CLEANED_UP, total_seconds=60, spoken_transcript=FILLER_HEAVY
    )

    # Counted from the spoken text, not the tidied-up version.
    assert delivery.filler_count >= 8
    assert "um" in delivery.fillers
    assert delivery.words == len(FILLER_HEAVY.split())


def test_both_transcripts_are_stored_on_the_turn(session, fake_llm):
    fake_llm.register("You asked a senior", _evaluation(met_count=3))

    evaluation, _, _ = interview.submit_answer(
        session, CLEANED_UP, total_seconds=60, spoken_transcript=FILLER_HEAVY
    )
    turn = session.answered_turns()[0]

    assert turn.transcript == CLEANED_UP
    assert turn.spoken_transcript == FILLER_HEAVY
    assert turn.transcript_edited is True
    assert evaluation.transcript_edited is True


def test_an_unedited_answer_is_not_flagged_as_edited(session, fake_llm):
    fake_llm.register("You asked a senior", _evaluation(met_count=3))

    evaluation, _, _ = interview.submit_answer(
        session, ANSWER, total_seconds=60, spoken_transcript=ANSWER
    )
    assert evaluation.transcript_edited is False
    assert session.answered_turns()[0].spoken_transcript == ANSWER


def test_omitting_the_spoken_transcript_still_works(session, fake_llm):
    """Older clients that send only `transcript` must keep working."""
    fake_llm.register("You asked a senior", _evaluation(met_count=3))

    evaluation, delivery, _ = interview.submit_answer(session, ANSWER, total_seconds=60)
    assert evaluation.transcript_edited is False
    assert delivery.words > 0
    assert session.answered_turns()[0].spoken_transcript == ANSWER
