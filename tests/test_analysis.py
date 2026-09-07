"""Delivery analysis is pure arithmetic, so it is fully testable offline."""
import pytest

from src import analysis
from src.schemas import DeliveryMetrics


def test_counts_multiword_fillers_without_double_counting():
    total, counts = analysis.count_fillers("So you know I basically um you know shipped it")
    assert counts["you know"] == 2
    assert counts["um"] == 1
    assert counts["basically"] == 1
    assert total == 4


def test_filler_matching_is_word_bounded():
    # "like" inside "likely" and "unlike" must not count.
    total, counts = analysis.count_fillers("It was likely unlike anything, like really")
    assert counts.get("like") == 1
    assert total == 1


def test_ownership_ratio_detects_team_deflection():
    mine = analysis.ownership_ratio("I designed it, I shipped it, my call")
    theirs = analysis.ownership_ratio("We designed it, we shipped it, the team decided")
    assert mine > 0.9
    assert theirs < 0.1
    assert analysis.ownership_ratio("") == 0.5


def test_speaking_time_excludes_long_pauses():
    # 10 words, but a 6-second think in the middle.
    timings = [{"word": f"w{i}", "start": i * 0.4, "end": i * 0.4 + 0.3} for i in range(5)]
    timings += [{"word": f"x{i}", "start": 8.0 + i * 0.4, "end": 8.0 + i * 0.4 + 0.3} for i in range(5)]

    result = analysis.analyse_timings(timings)
    assert result["longest_pause"] == pytest.approx(6.1, abs=0.05)
    assert result["pause_count"] == 1
    # Span is ~9.7s; speaking time must exclude the ~6.3s stall.
    assert 3.0 < result["speaking_seconds"] < 4.5


def test_analyse_timings_handles_missing_data():
    assert analysis.analyse_timings([])["speaking_seconds"] == 0.0
    assert analysis.analyse_timings([{"word": "hi"}])["pause_count"] == 0


def test_pace_uses_speaking_time_not_wall_clock():
    text = " ".join(["word"] * 100)
    timings = [{"word": "word", "start": i * 0.3, "end": i * 0.3 + 0.25} for i in range(100)]

    # 60s of wall clock, but only ~30s of actual speech.
    metrics = analysis.analyse_delivery(text, total_seconds=60.0, word_timings=timings)
    assert metrics.pace_wpm > 150  # would have read as a sluggish 100 wpm on wall clock
    assert metrics.speaking_seconds < 40


def test_delivery_score_renormalises_without_video():
    audio_only = DeliveryMetrics(words=150, speaking_seconds=60, pace_wpm=140, filler_rate=1.0)
    assert analysis.presence_score(audio_only) is None
    assert analysis.delivery_score(audio_only) > 90

    with_video = audio_only.model_copy(update={
        "eye_contact_pct": 10.0, "head_stability": 20.0, "face_present_pct": 50.0
    })
    assert analysis.delivery_score(with_video) < analysis.delivery_score(audio_only)


def test_pace_and_filler_scores_are_bounded():
    for wpm in (0, 40, 130, 400):
        assert 0 <= analysis.pace_score(wpm) <= 100
    for rate in (0, 2, 8, 40):
        assert 0 <= analysis.filler_score(rate) <= 100


def test_aggregate_returns_top_fillers_as_pairs():
    """Regression: the old code returned bare strings, and the report UI
    destructured them as [word, count] -- rendering '"u" x m'."""
    deliveries = [
        DeliveryMetrics(words=50, speaking_seconds=20, fillers={"um": 3, "like": 1}, filler_count=4),
        DeliveryMetrics(words=50, speaking_seconds=20, fillers={"um": 2}, filler_count=2),
    ]
    result = analysis.aggregate_session(deliveries)

    assert result["top_fillers"][0] == ["um", 5]
    assert all(isinstance(pair, list) and len(pair) == 2 for pair in result["top_fillers"])
    assert result["total_fillers"] == 6


def test_aggregate_weights_pace_by_words_not_by_answer():
    """A 3-word blurt must not swing the session average."""
    long_answer = DeliveryMetrics(words=300, speaking_seconds=120.0)   # 150 wpm
    short_blurt = DeliveryMetrics(words=3, speaking_seconds=6.0)       # 30 wpm
    result = analysis.aggregate_session([long_answer, short_blurt])
    assert result["avg_pace_wpm"] > 130  # a naive mean would give 90


def test_aggregate_of_empty_session_is_safe():
    result = analysis.aggregate_session([])
    assert result["top_fillers"] == []
    assert result["avg_eye_contact_pct"] is None
