"""Scoring must be computed in Python, not asked of the model."""
from src import config, evaluator
from src.schemas import DeliveryMetrics, PlannedQuestion, RoleSpec, Rubric

ROLE = RoleSpec(title="Backend Engineer", seniority="senior", domain="payments")
QUESTION = PlannedQuestion(
    id="q1", kind="behavioral", topic="ownership", skill="delivery",
    text="Tell me about a project you owned.",
    rubric=Rubric(criteria=["Names the project", "States their own decisions", "Gives an outcome"]),
)
GOOD_DELIVERY = DeliveryMetrics(words=180, speaking_seconds=75, pace_wpm=144, filler_rate=1.0)
ANSWER = "I owned the settlement rewrite and cut reconciliation time from six hours to twenty minutes. " * 4


def _register(fake_llm, met, **extra):
    payload = {
        "criteria": [
            {"criterion": c, "met": i < met, "evidence": "..."}
            for i, c in enumerate(QUESTION.rubric.criteria)
        ],
        "strengths": ["Concrete"], "gaps": ["More on trade-offs"], "red_flags": [],
        "feedback": "Good detail.",
        "structure": {"situation": True, "task": True, "action": True, "result": True},
        "is_non_answer": False,
    }
    payload.update(extra)
    fake_llm.register("You asked a senior", payload)


def test_coverage_drives_the_content_score(fake_llm):
    _register(fake_llm, met=2)
    fake_llm.register("Write the answer a strong candidate", {"model_answer": "..."})

    result = evaluator.evaluate_answer(QUESTION, ANSWER, GOOD_DELIVERY, ROLE)

    assert result.coverage == round(2 / 3, 3)
    assert result.content_score == round(2 / 3 * 100, 1)


def test_scores_are_reproducible_for_the_same_inputs(fake_llm):
    _register(fake_llm, met=3)
    first = evaluator.evaluate_answer(QUESTION, ANSWER, GOOD_DELIVERY, ROLE)
    second = evaluator.evaluate_answer(QUESTION, ANSWER, GOOD_DELIVERY, ROLE)
    assert first.overall_score == second.overall_score


def test_full_coverage_scores_far_above_zero_coverage(fake_llm):
    _register(fake_llm, met=3)
    strong = evaluator.evaluate_answer(QUESTION, ANSWER, GOOD_DELIVERY, ROLE)

    _register(fake_llm, met=0, structure={"situation": False, "task": False, "action": False, "result": False})
    fake_llm.register("Write the answer a strong candidate", {"model_answer": "A better answer."})
    weak = evaluator.evaluate_answer(QUESTION, ANSWER, GOOD_DELIVERY, ROLE)

    assert strong.overall_score > 90
    assert weak.overall_score < 30
    # Regression: the old prompt floored every answer at 8/10.
    assert weak.overall_score < strong.overall_score - 50


def test_overall_score_matches_the_configured_weights(fake_llm):
    _register(fake_llm, met=3)
    result = evaluator.evaluate_answer(QUESTION, ANSWER, GOOD_DELIVERY, ROLE)
    expected = (
        result.content_score * config.WEIGHT_CONTENT
        + result.structure_score * config.WEIGHT_STRUCTURE
        + result.delivery_score * config.WEIGHT_DELIVERY
    )
    assert result.overall_score == round(expected, 1)


def test_short_answers_short_circuit_without_a_model_call(fake_llm):
    result = evaluator.evaluate_answer(QUESTION, "I don't know.", DeliveryMetrics(words=3), ROLE)
    assert result.coverage == 0.0
    assert result.content_score == 0.0
    assert fake_llm.calls == []  # no tokens spent on a non-answer


def test_model_answer_is_skipped_when_the_answer_was_strong(fake_llm):
    _register(fake_llm, met=3)
    result = evaluator.evaluate_answer(QUESTION, ANSWER, GOOD_DELIVERY, ROLE)
    assert result.model_answer == ""


def test_model_answer_is_provided_when_there_are_gaps(fake_llm):
    _register(fake_llm, met=1)
    fake_llm.register("Write the answer a strong candidate", {"model_answer": "Here is a stronger version."})
    result = evaluator.evaluate_answer(QUESTION, ANSWER, GOOD_DELIVERY, ROLE)
    assert result.model_answer == "Here is a stronger version."


def test_measured_delivery_problems_are_added_to_the_gaps(fake_llm):
    _register(fake_llm, met=3)
    rushed = DeliveryMetrics(
        words=300, speaking_seconds=60, pace_wpm=300, filler_rate=14.0,
        fillers={"um": 20, "like": 10}, longest_pause=6.0,
    )
    result = evaluator.evaluate_answer(QUESTION, ANSWER, rushed, ROLE)
    joined = " ".join(result.gaps)
    assert "300 wpm" in joined
    assert "Filler words" in joined


def test_structure_weights_differ_for_technical_questions(fake_llm):
    action_only = {"situation": False, "task": False, "action": True, "result": True}
    behavioral = evaluator._structure_score(action_only, "behavioral")
    technical = evaluator._structure_score(action_only, "technical")
    # A technical answer is not penalised as hard for skipping the setup.
    assert technical > behavioral


def test_criteria_are_matched_by_text_not_only_position():
    expected = ["Alpha criterion", "Beta criterion"]
    raw = [
        {"criterion": "Beta criterion", "met": True, "evidence": "b"},
        {"criterion": "Alpha criterion", "met": False, "evidence": "a"},
    ]
    results = evaluator._coerce_criteria(raw, expected)
    assert results[0].criterion == "Alpha criterion" and results[0].met is False
    assert results[1].criterion == "Beta criterion" and results[1].met is True


def test_garbage_model_output_degrades_to_all_unmet():
    results = evaluator._coerce_criteria("not a list", ["A", "B"])
    assert [r.met for r in results] == [False, False]


def test_json_mode_rejection_retries_without_the_constraint(monkeypatch):
    """Some models intermittently fail their own strict JSON mode; that must not
    cost us the call."""
    from src import llm

    calls = []

    class FakeResponse:
        def __init__(self, text):
            self.choices = [type("C", (), {"message": type("M", (), {"content": text})()})()]

    class FakeClient:
        class chat:  # noqa: N801
            class completions:  # noqa: N801
                @staticmethod
                def create(**kwargs):
                    calls.append("response_format" in kwargs)
                    if "response_format" in kwargs:
                        raise RuntimeError("Error code: 400 - {'code': 'json_validate_failed'}")
                    return FakeResponse('Here you go: {"ok": true}')

    monkeypatch.setattr(llm, "get_client", lambda: FakeClient())
    result = llm.complete_json("prompt", retries=2)

    assert result == {"ok": True}
    assert calls == [True, False]  # strict mode first, then relaxed
