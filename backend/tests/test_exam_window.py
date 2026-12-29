from datetime import datetime, timedelta, timezone

import pytest

from app.core.security import create_access_token
from app.models.attempt import ExamAttempt
from app.models.exam import Exam, ExamAssignment
from app.models.role import Role
from app.models.user import User
from app.services.exam_attempt_service import auto_submit_expired_attempts
from app.services.role_service import seed_default_roles

SETTINGS = {"duration_minutes": 60, "total_marks": 10, "passing_percentage": 40}


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def iso(value):
    return value.isoformat() + "Z"


@pytest.fixture
def people(db_session):
    seed_default_roles(db_session)
    users = {}
    for name, role in (("owner", "examiner"), ("amy", "student")):
        user = User(email=f"{name}@example.com", full_name=name, password_hash="x", is_active=True)
        user.roles.append(db_session.query(Role).filter(Role.name == role).one())
        db_session.add(user)
        users[name] = user
    db_session.commit()
    return users


def auth(user):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, email=user.email, role=user.role)}"}


def create(client, people, **window):
    return client.post("/examiner/exams", headers=auth(people["owner"]), json={
        "title": "Timed", "status": "published", "assign_all_students": True, "settings": SETTINGS, **window,
    })


def set_window(db_session, exam_id, start=None, end=None):
    exam = db_session.get(Exam, exam_id)
    exam.scheduled_start, exam.scheduled_end = start, end
    db_session.commit()


def open_exam(client, people, exam_id):
    return client.get(f"/mcq/exams/{exam_id}/questions", headers=auth(people["amy"]))


def student_exam(client, people):
    return client.get(f"/students/{people['amy'].id}/exams", headers=auth(people["amy"])).json()[0]


def test_window_is_saved_in_utc_and_can_be_changed(client, people):
    # 10:00 in India is 04:30 UTC
    res = create(client, people, scheduled_start="2099-01-10T10:00:00+05:30", scheduled_end="2099-01-10T12:00:00+05:30")
    assert res.status_code == 201
    exam = res.json()
    assert exam["scheduled_start"] == "2099-01-10T04:30:00Z" and exam["scheduled_end"] == "2099-01-10T06:30:00Z"

    url, headers = f"/examiner/exams/{exam['id']}", auth(people["owner"])
    listed = client.get("/examiner/exams", headers=headers).json()["items"][0]
    assert listed["scheduled_end"] == "2099-01-10T06:30:00Z"
    # Saving something else keeps the window; null removes it
    assert client.put(url, json={"title": "X"}, headers=headers).json()["scheduled_start"] == "2099-01-10T04:30:00Z"
    assert client.put(url, json={"scheduled_start": None}, headers=headers).json()["scheduled_start"] is None
    assert client.put(url, json={"scheduled_start": "2099-02-01T00:00:00Z"}, headers=headers).status_code == 400


def test_impossible_windows_are_refused(client, people):
    assert create(client, people, scheduled_start=iso(now() + timedelta(days=2)), scheduled_end=iso(now() + timedelta(days=1))).status_code == 400
    assert create(client, people, scheduled_end=iso(now() - timedelta(minutes=1))).status_code == 400


def test_exam_only_opens_inside_the_window(client, db_session, people):
    exam_id = create(client, people).json()["id"]

    set_window(db_session, exam_id, start=now() + timedelta(hours=1))
    assert student_exam(client, people)["status"] == "upcoming"
    res = open_exam(client, people, exam_id)
    assert res.status_code == 400 and "not opened" in res.json()["detail"]

    set_window(db_session, exam_id, start=now() - timedelta(hours=2), end=now() - timedelta(hours=1))
    assert student_exam(client, people)["status"] == "expired"
    res = open_exam(client, people, exam_id)
    assert res.status_code == 400 and "ended" in res.json()["detail"]
    assert client.post(f"/exams/{exam_id}/start", headers=auth(people["amy"])).status_code in (400, 404)
    assert db_session.query(ExamAttempt).count() == 0

    set_window(db_session, exam_id, start=now() - timedelta(hours=1), end=now() + timedelta(hours=1))
    assert student_exam(client, people)["status"] == "available"
    assert open_exam(client, people, exam_id).status_code == 200


def test_time_is_cut_short_and_submitted_at_the_end(client, db_session, people):
    exam_id = create(client, people).json()["id"]
    set_window(db_session, exam_id, end=now() + timedelta(minutes=10))
    assert 0 < open_exam(client, people, exam_id).json()["remaining_seconds"] <= 600

    set_window(db_session, exam_id, end=now() - timedelta(seconds=5))
    assert auto_submit_expired_attempts(db_session) == 1
    assert db_session.query(ExamAttempt).one().status == "auto_submitted"
    assert student_exam(client, people)["status"] == "completed"


def test_a_students_own_times_only_shorten_the_window(client, db_session, people):
    exam_id = create(client, people).json()["id"]
    exam_end, assignment = now() + timedelta(hours=2), db_session.query(ExamAssignment).one()
    set_window(db_session, exam_id, end=exam_end)

    def shown_end():
        return client.get(f"/exams/{exam_id}/my-attempt", headers=auth(people["amy"])).json()["scheduled_end"]

    assignment.scheduled_end = exam_end - timedelta(hours=1)
    db_session.commit()
    assert shown_end() == iso(exam_end - timedelta(hours=1))
    assignment.scheduled_end = exam_end + timedelta(days=7)
    db_session.commit()
    assert shown_end() == iso(exam_end)

    set_window(db_session, exam_id, end=now() - timedelta(minutes=1))
    assert open_exam(client, people, exam_id).status_code == 400
