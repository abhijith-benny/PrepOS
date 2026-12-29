from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.deps import get_current_user
from app.main import app
from app.modules.interview.evaluator import InterviewRubricEvaluator
from app.modules.interview.generator import InterviewQuestionGenerator
from app.modules.interview.router import STORE
from app.shared.learner_model import EVENT_BUS, get_skill_vector


def test_question_generator_technical_and_hr() -> None:
    tech_q1 = InterviewQuestionGenerator.generate_question("technical", "Backend Engineer", 1)
    assert "question" in tech_q1
    assert "topic" in tech_q1
    assert tech_q1["model_answer"]

    tech_q2 = InterviewQuestionGenerator.generate_question("technical", "Backend Engineer", 2)
    assert tech_q2["question"] != tech_q1["question"]

    hr_q1 = InterviewQuestionGenerator.generate_question("hr", "Software Engineer", 1)
    assert "question" in hr_q1 and len(hr_q1["question"]) > 10


def test_rubric_evaluator_technical() -> None:
    good_answer = (
        "To find the median, I used a binary search on the partition cut of the smaller array. "
        "The time complexity is O(log(min(N, M))) and space complexity is O(1). "
        "The trade-off is ensuring the left partition maximums are less than right partition minimums."
    )
    res = InterviewRubricEvaluator.evaluate(
        round_type="technical",
        question="How to find median of two sorted arrays?",
        topic="DSA",
        answer_transcript=good_answer,
        model_answer="Binary search on partition cut with O(log(min(N, M))) time and O(1) space.",
        time_taken_s=30.0,
    )
    assert res["scores"].accuracy >= 6.0
    assert res["scores"].structure >= 6.0
    assert res["scores"].overall >= 60.0
    assert len(res["strengths"]) > 0


def test_rubric_evaluator_short_answer() -> None:
    short_answer = "Yes I know."
    res = InterviewRubricEvaluator.evaluate(
        round_type="technical",
        question="Explain CAP theorem",
        topic="System Design",
        answer_transcript=short_answer,
        model_answer="Consistency, Availability, Partition tolerance tradeoff.",
    )
    assert res["scores"].overall < 40.0
    assert "too brief" in res["feedback"].lower()


def test_interview_requires_auth() -> None:
    client = TestClient(app)
    resp = client.post("/interview/sessions", json={"round_type": "technical"})
    assert resp.status_code == 401


def test_interview_session_full_lifecycle() -> None:
    test_user_id = "test-interview-user-42"
    app.dependency_overrides[get_current_user] = lambda: {"id": test_user_id, "email": "test@prep.os"}

    try:
        STORE.sessions.clear()
        STORE.turns.clear()
        client = TestClient(app)

        # 1. Start session
        start_resp = client.post(
            "/interview/sessions",
            json={"round_type": "technical", "target_role": "Backend Engineer", "total_questions": 2},
        )
        assert start_resp.status_code == 201
        session_data = start_resp.json()
        session_id = session_data["id"]
        assert session_data["status"] == "in_progress"

        # 2. Fetch current question
        next_q = client.get(f"/interview/sessions/{session_id}/next")
        assert next_q.status_code == 200
        q_data = next_q.json()
        assert not q_data["is_complete"]
        assert q_data["turn_number"] == 1
        assert q_data["question"]["question"]

        # 3. Submit first answer
        ans1_resp = client.post(
            f"/interview/sessions/{session_id}/answer",
            json={
                "turn_number": 1,
                "answer_transcript": "I would use Floyd's cycle detection algorithm with slow and fast pointers. Time complexity is O(N) and space is O(1).",
                "time_taken_s": 25.0,
            },
        )
        assert ans1_resp.status_code == 200
        eval1 = ans1_resp.json()
        assert eval1["scores"]["overall"] > 0
        assert not eval1["is_complete"]
        assert eval1["next_turn_number"] == 2

        # 4. Submit second answer (completing questions)
        ans2_resp = client.post(
            f"/interview/sessions/{session_id}/answer",
            json={
                "turn_number": 2,
                "answer_transcript": "Binary search on the smaller array partition to achieve O(log(min(N,M))).",
                "time_taken_s": 20.0,
            },
        )
        assert ans2_resp.status_code == 200
        eval2 = ans2_resp.json()
        assert eval2["is_complete"]

        # 5. Complete session
        complete_resp = client.post(f"/interview/sessions/{session_id}/complete")
        assert complete_resp.status_code == 200
        summary = complete_resp.json()
        assert summary["status"] == "completed"
        assert summary["completed_turns"] == 2
        assert summary["overall_score"] > 0
        assert len(summary["strengths"]) > 0 or len(summary["improvements"]) > 0

        # Check event bus recorded InterviewScored event
        events = [e for e in EVENT_BUS.events if e.type == "InterviewScored" and e.user_id == test_user_id]
        assert len(events) >= 1
        assert events[-1].payload["session_id"] == session_id

        # Check skill state update
        skills = get_skill_vector(test_user_id)
        assert "System Design 1" in skills

    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_interview_audio_transcription_endpoint(monkeypatch) -> None:
    test_user_id = "test-audio-user"
    app.dependency_overrides[get_current_user] = lambda: {"id": test_user_id, "email": "audio@prep.os"}
    try:
        STORE.sessions.clear()
        client = TestClient(app)
        start_resp = client.post("/interview/sessions", json={"round_type": "technical"})
        session_id = start_resp.json()["id"]

        monkeypatch.setattr(
            "app.modules.interview.router.AudioTranscriptionService.transcribe",
            lambda file_content, filename: "I used dynamic programming to solve the knapsack problem.",
        )
        fake_wav = b"RIFF....WAVEfmt ...."
        resp = client.post(
            f"/interview/sessions/{session_id}/transcribe",
            files={"file": ("test.wav", fake_wav, "audio/wav")},
        )
        assert resp.status_code == 200
        assert resp.json()["transcript"] == "I used dynamic programming to solve the knapsack problem."
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_interview_next_idempotency_continuity_and_complete_idempotency() -> None:
    test_user_id = "test-interview-continuity"
    app.dependency_overrides[get_current_user] = lambda: {"id": test_user_id, "email": "cont@prep.os"}
    try:
        import app.modules.interview.router as interview_router

        client = TestClient(app)
        start_resp = client.post(
            "/interview/sessions",
            json={"round_type": "technical", "target_role": "Backend Engineer", "total_questions": 2},
        )
        assert start_resp.status_code == 201
        session_id = start_resp.json()["id"]

        # Calling /next twice returns the exact same question
        q1_first = client.get(f"/interview/sessions/{session_id}/next").json()
        q1_second = client.get(f"/interview/sessions/{session_id}/next").json()
        assert q1_first["question"]["question"] == q1_second["question"]["question"]

        # Submitting turn 1 returns next_question, and /next returns that exact question
        ans1 = client.post(
            f"/interview/sessions/{session_id}/answer",
            json={
                "turn_number": 1,
                "answer_transcript": "First I use a hash map and doubly linked list so get and put take O(1) time complexity.",
                "time_taken_s": 18.0,
            },
        )
        assert ans1.status_code == 200
        expected_q2 = ans1.json()["next_question"]
        assert expected_q2

        # Duplicate turn submission rejected with 409
        dup = client.post(
            f"/interview/sessions/{session_id}/answer",
            json={"turn_number": 1, "answer_transcript": "Duplicate answer attempt with enough words.", "time_taken_s": 5.0},
        )
        assert dup.status_code == 409

        q2 = client.get(f"/interview/sessions/{session_id}/next").json()
        assert q2["turn_number"] == 2
        assert q2["question"]["question"] == expected_q2

        ans2 = client.post(
            f"/interview/sessions/{session_id}/answer",
            json={
                "turn_number": 2,
                "answer_transcript": "For BFS vs DFS and Dijkstra, BFS uses a queue for unweighted shortest path and Dijkstra handles weights.",
                "time_taken_s": 22.0,
            },
        )
        assert ans2.status_code == 200
        assert ans2.json()["is_complete"]

        # Completing twice does not emit duplicate InterviewScored events
        comp1 = client.post(f"/interview/sessions/{session_id}/complete")
        comp2 = client.post(f"/interview/sessions/{session_id}/complete")
        assert comp1.status_code == 200
        assert comp2.status_code == 200
        events = [
            e for e in interview_router.EVENT_BUS.events
            if e.type == "InterviewScored" and e.user_id == test_user_id
        ]
        assert len(events) == 1

        # Listing sessions returns the completed session
        listed = client.get("/interview/sessions")
        assert listed.status_code == 200
        assert any(s["id"] == session_id and s["status"] == "completed" for s in listed.json())
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_evaluator_recognizes_short_acronyms() -> None:
    res = InterviewRubricEvaluator.evaluate(
        round_type="technical",
        question="Compare BFS and DFS and explain CAP or LRU.",
        topic="DSA",
        answer_transcript="First I compare BFS using a queue versus DFS using recursion and mention LRU cache with O(1) time.",
        model_answer="BFS uses a queue, DFS uses recursion/stack, and LRU uses a map and list.",
        time_taken_s=20.0,
    )
    assert res["scores"].overall >= 40.0
    assert "off-topic" not in res["feedback"].lower()


def test_interview_store_sqlite_persistence(tmp_path) -> None:
    from app.modules.interview.router import InterviewStore
    from app.shared.db import get_sqlite_client

    db = get_sqlite_client(tmp_path / "interview_persist.db")
    store = InterviewStore()
    store.supabase = db
    store.sessions.clear()
    store.turns.clear()

    sess = store.start(user_id="u-sqlite", round_type="hr", target_role="SWE", total_questions=2)
    q = {"turn_number": 1, "topic": "STAR", "question": "Tell me about a challenge.", "hint": "Use STAR", "model_answer": "STAR answer"}
    store.update_session(sess["id"], {"current_question": q, "current_question_index": 0})
    store.record_turn(
        sess["id"],
        {
            "id": "turn-1",
            "session_id": sess["id"],
            "turn_number": 1,
            "topic": "STAR",
            "question": "Tell me about a challenge.",
            "answer_transcript": "I led the migration project and reduced latency by 30 percent.",
            "accuracy_score": 8.0,
            "structure_score": 8.0,
            "communication_score": 8.0,
            "overall_turn_score": 80.0,
            "feedback": "Strong STAR structure.",
            "model_answer": "STAR answer",
            "time_taken_s": 30.0,
        },
    )

    # Clear in-memory caches and reload from SQLite
    store.sessions.clear()
    store.turns.clear()
    reloaded = store.get(sess["id"], "u-sqlite")
    assert reloaded["current_question"]["question"] == "Tell me about a challenge."
    turns = store.get_turns(sess["id"])
    assert len(turns) == 1
    assert turns[0]["overall_turn_score"] == 80.0
