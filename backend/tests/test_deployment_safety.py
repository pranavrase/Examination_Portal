"""Ownership limits, code-runner outages, and production settings."""
import asyncio

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.models.attempt import CodingSubmission, ExamAttempt
from app.models.exam import Exam, ExamAssignment
from app.models.question import Question
from app.models.role import Role
from app.models.user import User
from app.services import judge0_service
from app.services.activity_log_service import log_activity
from app.services.execution_provider import ExecutionServiceUnavailable
from app.services.judge0_service import Judge0Service
from tests.test_coding_engine import get_auth_header, setup_coding_engine_fixtures  # noqa: F401 (autouse fixture)


@pytest.fixture
def ctx(db_session):
    role = db_session.query(Role).filter(Role.name == "examiner").first()
    other = User(email="other@example.com", full_name="Other", password_hash="x", role="examiner", is_active=True)
    other.roles.append(role)
    db_session.add(other)
    db_session.commit()
    attempt = db_session.query(ExamAttempt).first()
    owner = db_session.get(User, db_session.get(Exam, attempt.exam_id).created_by)
    return {
        "attempt": attempt,
        "owner": get_auth_header(owner.id, owner.email, "examiner"),
        "other": get_auth_header(other.id, other.email, "examiner"),
        "student": db_session.get(User, attempt.student_id),
        "question": db_session.query(Question).filter(Question.question_text == "Sum Two Numbers").first(),
    }


def test_other_examiner_can_view_but_not_change(client, db_session, ctx):
    exam_id, attempt_id = ctx["attempt"].exam_id, ctx["attempt"].id
    title = db_session.get(Exam, exam_id).title
    paths = [
        f"/exams/{exam_id}",
        f"/exams/{exam_id}/assignments",
        f"/examiner/exams/{exam_id}",
        f"/examiner/exams/{exam_id}/questions",
        f"/coding/questions/{exam_id}",
        f"/coding/attempts/{attempt_id}/submissions",
    ]
    for path in paths:
        assert client.get(path, headers=ctx["other"]).status_code == 200, path
        assert client.get(path, headers=ctx["owner"]).status_code == 200, path
    question = client.get(f"/examiner/exams/{exam_id}/questions", headers=ctx["owner"]).json()
    assert client.put(f"/exams/{exam_id}", json={"title": "Hacked"}, headers=ctx["other"]).status_code == 403
    assert client.delete(f"/exams/{exam_id}", headers=ctx["other"]).status_code == 403
    for method, path, body in (
        ("put", f"/examiner/exams/{exam_id}", {"scheduled_end": None}),
        ("delete", f"/examiner/exams/{exam_id}", None),
        ("patch", f"/examiner/exams/{exam_id}/publish", None),
        ("post", f"/examiner/exams/{exam_id}/generate-paper", {"aptitude_count": 1}),
        ("post", f"/examiner/exams/{exam_id}/assign", {"student_ids": [ctx["student"].id]}),
        ("delete", f"/examiner/exams/{exam_id}/questions/1", None),
    ):
        res = client.request(method, path, json=body, headers=ctx["other"])
        assert res.status_code == 403, (path, res.text)
    assert client.get(f"/examiner/exams/{exam_id}/questions", headers=ctx["other"]).json() == question
    listed = {k: client.get("/examiner/exams", headers=ctx[k]).json()["items"][0] for k in ("owner", "other")}
    assert listed["owner"]["can_manage"] and not listed["other"]["can_manage"]
    assert listed["other"]["created_by_name"]
    notice = {"title": "Hello", "message": "Hello", "target_exam_id": exam_id}
    assert client.post("/examiner/notifications", json=notice, headers=ctx["other"]).status_code == 403
    db_session.expire_all()
    assert db_session.get(Exam, exam_id).title == title


def test_dashboards_cover_every_examiners_exams(client, db_session, ctx):
    student = ctx["student"]
    if not db_session.query(ExamAssignment).filter_by(student_id=student.id).first():
        db_session.add(ExamAssignment(exam_id=ctx["attempt"].exam_id, student_id=student.id))
        db_session.commit()

    def view(headers):
        stats = client.get("/examiner/stats", headers=headers).json()
        candidates = client.get("/examiner/candidates", headers=headers).json()
        return (
            stats["total_exams"],
            len(stats["recent_activity"]),
            client.get("/examiner/exams", headers=headers).json()["total"],
            len(client.get("/examiner/monitoring", headers=headers).json()["sessions"]),
            sum(len(c["assigned_exams"]) for c in candidates),
        )

    assert view(ctx["other"]) == view(ctx["owner"])
    assert all(count >= 1 for count in view(ctx["owner"]))


def test_activity_logs_are_shared_between_examiners(client, db_session, ctx):
    log = log_activity(
        db=db_session, action="exam_submit", user_id=ctx["student"].id,
        entity_type="exam_attempt", entity_id=ctx["attempt"].id, description="submitted",
    )
    ids = lambda h: [i["id"] for i in client.get("/activity-logs", headers=h).json()["items"]]
    assert log.id in ids(ctx["owner"]) and log.id in ids(ctx["other"])
    assert client.get(f"/activity-logs/{log.id}", headers=ctx["owner"]).status_code == 200
    assert client.get(f"/activity-logs/{log.id}", headers=ctx["other"]).status_code == 200


class _DownProvider:
    async def execute(self, **kwargs):
        raise ExecutionServiceUnavailable("down")


def test_outage_is_not_graded(client, db_session, ctx, monkeypatch):
    monkeypatch.setattr("app.services.coding_service.get_execution_provider", _DownProvider)
    monkeypatch.setattr("app.routers.coding.get_execution_provider", _DownProvider)
    headers = get_auth_header(ctx["student"].id, ctx["student"].email, "student")
    qid, code = ctx["question"].id, "print(sum(map(int, input().split())))"
    submit = client.post(
        f"/coding/attempts/{ctx['attempt'].id}/questions/{qid}/submit",
        json={"language": "python", "source_code": code}, headers=headers,
    )
    run = client.post("/coding/run", json={"question_id": qid, "code": code, "language": "python"}, headers=headers)
    assert submit.status_code == run.status_code == 503
    assert "not graded" in submit.json()["detail"]
    assert db_session.query(CodingSubmission).count() == 0


def _judge0(monkeypatch, handler):
    real = httpx.AsyncClient
    monkeypatch.setattr(
        judge0_service.httpx, "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(handler), **kw),
    )
    service = Judge0Service(base_url="https://judge0.test", poll_interval=0.001, max_poll_attempts=2)
    return asyncio.run(service.execute_code("print(5)", "python", "2 3"))


def _raise_timeout(request):
    raise httpx.ReadTimeout("slow")


@pytest.mark.parametrize("handler", [
    lambda r: httpx.Response(502, text="Bad gateway"),
    lambda r: httpx.Response(429),
    lambda r: httpx.Response(201, text="<html>not json</html>"),
    lambda r: httpx.Response(201, json={"token": "t", "status": {"id": 13}}),
    lambda r: httpx.Response(200, json={"token": "t", "status": {"id": 1}}),
    _raise_timeout,
])
def test_judge0_failures_are_outages(monkeypatch, handler):
    with pytest.raises(ExecutionServiceUnavailable):
        _judge0(monkeypatch, handler)


@pytest.mark.parametrize("body,expected", [
    ({"status": {"id": 3}, "stdout": "NQo="}, "success"),
    ({"status": {"id": 5}}, "time_limit_exceeded"),
    ({"status": {"id": 6}, "compile_output": "ZXJyb3I="}, "compilation_error"),
    ({"status": {"id": 11}, "stderr": "Ym9vbQ=="}, "runtime_error"),
])
def test_judge0_verdicts(monkeypatch, body, expected):
    assert _judge0(monkeypatch, lambda r: httpx.Response(201, json=body)).status == expected


PROD = {
    "ENVIRONMENT": "production",
    "JWT_SECRET_KEY": "k" * 40,
    "ADMIN_PASSWORD": "a-long-test-value",
    "DATABASE_URL": "postgres://u:p@db.example.com/x",
    "FRONTEND_ORIGINS": "https://a.example.com/, https://b.example.com",
}


def test_production_settings():
    ok = Settings(_env_file=None, **PROD)
    assert ok.DATABASE_URL.startswith("postgresql://")
    assert ok.frontend_origins == ["https://a.example.com", "https://b.example.com"]


@pytest.mark.parametrize("key,bad", [
    ("JWT_SECRET_KEY", "super-secret-key-change-this-in-production-1234567890"),
    ("ADMIN_PASSWORD", "Pass@123"),
    ("ADMIN_PASSWORD", ""),
    ("DATABASE_URL", "postgresql://u:p@localhost/x"),
    ("FRONTEND_ORIGINS", ""),
])
def test_production_rejects_unsafe_settings(key, bad):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**PROD, key: bad})
