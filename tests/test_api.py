"""End-to-end flow through the HTTP layer with a stubbed LLM."""
import pytest
from fastapi.testclient import TestClient

import api
from src import config

JD_RESPONSE = {
    "title": "Backend Engineer", "seniority": "senior", "domain": "payments",
    "skills": [{"name": "distributed systems", "importance": 5, "category": "technical"}],
    "responsibilities": ["Own the payments pipeline"], "keywords": ["kafka"],
}
BLUEPRINT_RESPONSE = {
    "questions": [
        {"kind": "intro", "topic": "background", "skill": "communication", "difficulty": "easy",
         "text": "Walk me through your background.", "tips": "Keep it tight.",
         "rubric": ["Coherent narrative", "Ties to the role"]},
        {"kind": "technical", "topic": "scaling", "skill": "distributed systems",
         "difficulty": "medium", "text": "How did you scale that service?", "tips": "Name the bottleneck.",
         "rubric": ["Names the bottleneck", "States the trade-off"]},
    ]
}
STRONG_EVAL = {
    "criteria": [
        {"criterion": "Coherent narrative", "met": True, "evidence": "x"},
        {"criterion": "Ties to the role", "met": True, "evidence": "y"},
        {"criterion": "Names the bottleneck", "met": True, "evidence": "x"},
        {"criterion": "States the trade-off", "met": True, "evidence": "y"},
    ],
    "strengths": ["Specific"], "gaps": [], "red_flags": [], "feedback": "Strong answer.",
    "structure": {"situation": True, "task": True, "action": True, "result": True},
    "is_non_answer": False,
}
REPORT_RESPONSE = {
    "summary": "A credible senior backend candidate.",
    "hire_recommendation": "yes",
    "strengths": ["Owns outcomes", "Explains trade-offs"],
    "improvements": ["Quantify impact more often"],
    "skill_breakdown": [{"skill": "distributed systems", "rating": 4, "note": "Solid."}],
    "next_steps": ["Rehearse the scaling story with numbers"],
}

ANSWER = "I rebuilt the ingestion path onto a partitioned queue and halved p99 latency. " * 4


@pytest.fixture
def client(fake_llm, monkeypatch):
    monkeypatch.setattr(api.llm, "is_configured", lambda: True)
    fake_llm.register("Read this job description", JD_RESPONSE)
    fake_llm.register("Design the question plan", BLUEPRINT_RESPONSE)
    fake_llm.register("You asked a senior", STRONG_EVAL)
    fake_llm.register("You have finished interviewing", REPORT_RESPONSE)
    with TestClient(api.app) as c:
        c.headers.update({"X-Client-Id": "test-client"})
        yield c


def _start(client, **overrides):
    payload = {"job_desc": "Senior backend engineer working on payments with Kafka.",
               "num_questions": 2, "mode": "technical"}
    payload.update(overrides)
    response = client.post("/api/session", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_health_and_config(client):
    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert "mixed" in health["modes"]

    conf = client.get("/api/config").json()
    assert conf["max_probe_depth"] == config.MAX_PROBE_DEPTH
    assert any(m["id"] == "system_design" for m in conf["modes"])


def test_creating_a_session_returns_the_parsed_role_and_first_question(client):
    data = _start(client)
    assert data["role"]["title"] == "Backend Engineer"
    assert data["role"]["seniority"] == "senior"
    assert data["total_questions"] == 2
    assert data["question"]["text"] == "Walk me through your background."
    assert len(data["blueprint_preview"]) == 2


def test_session_requires_some_input(client):
    assert client.post("/api/session", json={"job_desc": "   "}).status_code == 400


def test_full_interview_flow_to_report(client):
    session_id = _start(client)["session_id"]

    first = client.post(f"/api/session/{session_id}/answer",
                        json={"transcript": ANSWER, "total_seconds": 70}).json()
    assert first["finished"] is False
    assert first["next"]["text"] == "How did you scale that service?"
    assert first["evaluation"]["overall_score"] > 80

    second = client.post(f"/api/session/{session_id}/answer",
                         json={"transcript": ANSWER, "total_seconds": 70}).json()
    assert second["finished"] is True
    assert second["next"] is None

    report = client.get(f"/api/session/{session_id}/report").json()
    assert report["hire_recommendation"] == "yes"
    assert report["overall_score"] > 0
    assert len(report["per_question"]) == 2
    assert report["metrics"]["total_words"] > 0
    # Regression: top_fillers must be [word, count] pairs, not bare strings.
    assert all(len(pair) == 2 for pair in report["metrics"]["top_fillers"])


def test_answering_a_finished_session_is_rejected(client):
    session_id = _start(client)["session_id"]
    for _ in range(2):
        client.post(f"/api/session/{session_id}/answer", json={"transcript": ANSWER, "total_seconds": 70})
    late = client.post(f"/api/session/{session_id}/answer", json={"transcript": ANSWER, "total_seconds": 70})
    assert late.status_code == 409


def test_session_survives_a_refresh(client):
    """The whole point of server-side state: reload and the interview is intact."""
    session_id = _start(client)["session_id"]
    client.post(f"/api/session/{session_id}/answer", json={"transcript": ANSWER, "total_seconds": 70})

    from src import store
    store._cache.clear()  # simulate a server restart, not just a browser refresh

    resumed = client.get(f"/api/session/{session_id}").json()
    assert resumed["status"] == "active"
    assert resumed["question"]["text"] == "How did you scale that service?"
    assert len(resumed["turns"]) == 2
    assert resumed["turns"][0]["transcript"] == ANSWER


def test_video_metrics_are_recorded_and_affect_delivery(client):
    session_id = _start(client)["session_id"]
    response = client.post(f"/api/session/{session_id}/answer", json={
        "transcript": ANSWER, "total_seconds": 70,
        "video": {"eye_contact_pct": 15.0, "head_stability": 30.0,
                  "face_present_pct": 80.0, "flags": ["looked away repeatedly"]},
    }).json()

    assert response["delivery"]["eye_contact_pct"] == 15.0
    assert response["delivery"]["video_flags"] == ["looked away repeatedly"]

    audio_only_id = _start(client)["session_id"]
    baseline = client.post(f"/api/session/{audio_only_id}/answer",
                           json={"transcript": ANSWER, "total_seconds": 70}).json()
    assert response["evaluation"]["delivery_score"] < baseline["evaluation"]["delivery_score"]


def test_word_timings_drive_the_pace_calculation(client):
    session_id = _start(client)["session_id"]
    words = [{"word": "w", "start": i * 0.3, "end": i * 0.3 + 0.25} for i in range(100)]
    response = client.post(f"/api/session/{session_id}/answer", json={
        "transcript": " ".join(["word"] * 100), "total_seconds": 120.0, "word_timings": words,
    }).json()
    # Wall clock says 50 wpm; the real speaking time says roughly 200.
    assert response["delivery"]["pace_wpm"] > 150


def test_skip_advances_without_scoring(client):
    session_id = _start(client)["session_id"]
    response = client.post(f"/api/session/{session_id}/skip").json()
    assert response["next"]["text"] == "How did you scale that service?"
    assert response["progress"]["answered_turns"] == 0


def test_finish_early_produces_a_report(client):
    session_id = _start(client)["session_id"]
    client.post(f"/api/session/{session_id}/answer", json={"transcript": ANSWER, "total_seconds": 70})
    report = client.post(f"/api/session/{session_id}/finish").json()
    assert len(report["per_question"]) == 1
    assert report["summary"]


def test_sessions_are_listed_and_scoped_to_the_client(client):
    _start(client)
    listed = client.get("/api/sessions").json()
    assert len(listed["sessions"]) == 1
    assert listed["sessions"][0]["role_title"] == "Backend Engineer"

    other = client.get("/api/sessions", headers={"X-Client-Id": "someone-else"}).json()
    assert other["sessions"] == []


def test_unknown_session_is_a_404(client):
    assert client.get("/api/session/does-not-exist").status_code == 404
    assert client.post("/api/session/nope/answer", json={"transcript": "hi"}).status_code == 404


def test_session_can_be_deleted(client):
    session_id = _start(client)["session_id"]
    assert client.delete(f"/api/session/{session_id}").json()["deleted"] is True
    assert client.get(f"/api/session/{session_id}").status_code == 404


def test_empty_audio_upload_is_rejected(client):
    response = client.post("/api/transcribe", files={"file": ("a.webm", b"", "audio/webm")})
    assert response.status_code == 400


def test_oversized_audio_upload_is_rejected(client, monkeypatch):
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 1024)
    response = client.post(
        "/api/transcribe", files={"file": ("a.webm", b"x" * 5000, "audio/webm")}
    )
    assert response.status_code == 413


def test_legacy_endpoints_still_respond(client):
    analyzed = client.post("/api/analyze", json={"transcript": "um I basically shipped it",
                                                 "duration_seconds": 10}).json()
    assert analyzed["filler_count"] == 2
    assert "delivery_score" in analyzed

    question = client.post("/api/question", json={"job_desc": "Senior backend engineer, payments."}).json()
    assert question["question"]
    assert question["rubric"]


def test_rate_limiter_returns_429(client, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MINUTE", 3)
    api._hits.clear()
    codes = [client.get("/api/config").status_code for _ in range(6)]
    assert 429 in codes
    api._hits.clear()


def test_missing_api_key_returns_a_clear_503(fake_llm, monkeypatch):
    """Without a key nothing can be graded, so say so rather than 500-ing."""
    monkeypatch.setattr(api.llm, "is_configured", lambda: False)
    with TestClient(api.app) as c:
        response = c.post("/api/session", json={"job_desc": "Senior backend engineer, payments."})
    assert response.status_code == 503
    assert "CAREERPILOT_GROQ_KEY" in response.json()["detail"]


def test_health_reports_whether_the_model_is_configured(fake_llm, monkeypatch):
    monkeypatch.setattr(api.llm, "is_configured", lambda: False)
    with TestClient(api.app) as c:
        assert c.get("/api/health").json()["llm_configured"] is False


def test_placeholder_api_key_counts_as_unconfigured(monkeypatch):
    """Copying .env.example leaves a placeholder; it must not pass the guard."""
    from src import config, llm

    for placeholder in ("", "  ", "your_groq_api_key_here", "changeme"):
        monkeypatch.setattr(config, "GROQ_API_KEY", placeholder)
        assert llm.is_configured() is False

    monkeypatch.setattr(config, "GROQ_API_KEY", "gsk_" + "a" * 48)
    assert llm.is_configured() is True


def test_edited_transcript_travels_through_the_api(client):
    """Content is graded on the correction; delivery on what was actually said."""
    session_id = _start(client)["session_id"]
    spoken = "Um so basically you know we um built the Kafta thing and like it was um fine you know"
    corrected = "So we built the Kafka pipeline and it was fine."

    response = client.post(f"/api/session/{session_id}/answer", json={
        "transcript": corrected,
        "spoken_transcript": spoken,
        "total_seconds": 30,
    }).json()

    assert response["evaluation"]["transcript_edited"] is True
    # Fillers counted from the spoken audio, not the tidied text.
    assert response["delivery"]["filler_count"] >= 5
    assert response["delivery"]["words"] == len(spoken.split())

    report = client.post(f"/api/session/{session_id}/finish").json()
    entry = report["per_question"][0]
    assert entry["transcript"] == corrected
    assert entry["transcript_edited"] is True
