import json

import httpx
import pytest

from app.core.config import settings
from app.core.security import create_access_token
from app.models.exam import Exam
from app.models.question import ExamQuestion, Question
from app.models.role import Role
from app.models.user import User
from app.services import ai_question_service
from app.services.role_service import seed_default_roles

MCQ = {
    "question_text": "What is 20% of 50?", "correct_answer": "10",
    "wrong_answers": ["5", "15", "20"], "explanation": "50 x 0.2 = 10",
}
CODING = {
    "title": "Double it", "problem_statement": "Read n and print 2n.", "constraints": "1 <= n <= 100",
    "test_cases": [{"input": "1", "expected_output": "2"}, {"input": "4", "expected_output": "8"}],
    "explanation": "Multiply by two.",
}


@pytest.fixture
def people(db_session):
    seed_default_roles(db_session)
    users = {}
    for name, role in (("owner", "examiner"), ("other", "examiner"), ("amy", "student")):
        user = User(email=f"{name}@example.com", full_name=name, password_hash="x", is_active=True)
        user.roles.append(db_session.query(Role).filter(Role.name == role).one())
        db_session.add(user)
        users[name] = user
    db_session.flush()
    users["exam"] = Exam(title="AI Exam", created_by=users["owner"].id, status="draft")
    db_session.add(users["exam"])
    db_session.commit()
    return users


def auth(user):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, email=user.email, role=user.role)}"}


@pytest.fixture
def gemini(monkeypatch):
    """Stands in for Google: records requests and replies with whatever the test sets."""
    state = {"items": [MCQ], "status": 200, "error": None, "text": None, "requests": []}

    def post(url, **kwargs):
        state["requests"].append({"url": url, **kwargs})
        if state["error"]:
            raise state["error"]
        text = state["text"] or json.dumps({"questions": state["items"]})
        return httpx.Response(state["status"], json={"status": "completed", "steps": [
            {"type": "thought", "content": [{"type": "text", "text": "thinking"}]},
            {"type": "model_output", "content": [{"type": "text", "text": text}]},
        ]})

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(ai_question_service.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(ai_question_service.httpx, "post", post)
    return state


def generate(client, user, **body):
    return client.post("/examiner/ai-questions", json={"kind": "aptitude", "count": 1, **body}, headers=auth(user))


def test_mcq_drafts_are_returned_but_not_saved(client, db_session, people, gemini):
    res = generate(client, people["owner"], topic="Percentages", difficulty="easy")
    draft = res.json()["questions"][0]
    assert draft["category"] == "aptitude" and draft["topic"] == "Percentages" and draft["marks"] == 1
    assert [o["option_text"] for o in draft["options"] if o["is_correct"]] == ["10"]
    assert len(draft["options"]) == 4 and draft["explanation"]
    assert db_session.query(Question).count() == 0

    request = gemini["requests"][0]
    assert request["headers"]["x-goog-api-key"] == "test-key" and "test-key" not in request["url"]
    assert "Percentages" in request["json"]["input"] and request["json"]["store"] is False


def test_unusable_and_repeated_questions_are_dropped(client, people, gemini):
    gemini["items"] = [MCQ, MCQ, {**MCQ, "question_text": "Bad", "wrong_answers": ["10", "1", "2"]}, {"x": 1}]
    assert len(generate(client, people["owner"], count=4).json()["questions"]) == 1
    gemini["items"] = [{"x": 1}]
    assert generate(client, people["owner"]).status_code == 502


@pytest.mark.parametrize("http_status,expected", [(429, 429), (403, 502), (500, 502), (503, 503)])
def test_google_errors_are_explained(client, people, gemini, http_status, expected):
    gemini["status"] = http_status
    res = generate(client, people["owner"])
    assert res.status_code == expected and res.json()["detail"]
    assert len(gemini["requests"]) == (2 if http_status == 503 else 1)  # only "busy" is tried again


def test_timeouts_and_cut_off_answers(client, people, gemini):
    gemini["text"] = '{"questions": [{"question_te'
    assert generate(client, people["owner"]).status_code == 502
    gemini["error"] = httpx.ReadTimeout("slow")
    assert generate(client, people["owner"]).status_code == 504


def test_missing_key_limits_and_students(client, people, gemini, monkeypatch):
    assert generate(client, people["owner"], count=26).status_code == 422
    assert generate(client, people["owner"], kind="coding", count=6).status_code == 422
    assert generate(client, people["amy"]).status_code == 403
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    assert generate(client, people["owner"]).status_code == 503
    assert gemini["requests"] == []


def test_reviewed_questions_become_the_paper(client, db_session, people, gemini):
    mcq = generate(client, people["owner"]).json()["questions"][0]
    gemini["items"] = [CODING]
    coding = generate(client, people["owner"], kind="coding").json()["questions"][0]
    assert [c["is_sample"] for c in coding["test_cases"]] == [True, False]

    url = f"/examiner/exams/{people['exam'].id}/reviewed-paper"
    assert client.post(url, json={"questions": [mcq]}, headers=auth(people["other"])).status_code == 403
    no_answer = {**mcq, "options": [{**o, "is_correct": False} for o in mcq["options"]]}
    assert client.post(url, json={"questions": [mcq, no_answer]}, headers=auth(people["owner"])).status_code == 422
    assert db_session.query(Question).count() == 0

    res = client.post(url, json={"questions": [mcq, coding]}, headers=auth(people["owner"]))
    assert res.status_code == 201 and res.json()["total_selected"] == 2
    paper = db_session.query(ExamQuestion).order_by(ExamQuestion.question_order).all()
    assert [eq.question.question_type for eq in paper] == ["mcq", "coding"]


def test_stored_paper_is_never_filled_with_another_type(client, db_session, people, gemini):
    draft = generate(client, people["owner"]).json()["questions"][0]
    exam_id = people["exam"].id
    client.post(f"/examiner/exams/{exam_id}/reviewed-paper", json={"questions": [draft]}, headers=auth(people["owner"]))

    res = client.post(
        f"/examiner/exams/{exam_id}/generate-paper",
        json={"aptitude_count": 2, "technical_count": 1}, headers=auth(people["owner"]),
    ).json()
    assert res["breakdown"] == {"aptitude": 1, "reasoning": 0, "technical": 0, "coding": 0}
    assert [(s["type"], s["requested"], s["available"]) for s in res["shortages"]] == [
        ("aptitude", 2, 1), ("technical", 1, 0),
    ]
