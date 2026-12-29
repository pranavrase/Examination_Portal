import base64
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, inspect, text

from app.core.security import create_access_token
from app.db.migrations import add_missing_columns
from app.models.attempt import ExamAttempt
from app.models.camera import CameraAlert, CameraSession, utc_now
from app.models.exam import Exam, ExamAssignment, ExamSettings
from app.models.result import Result
from app.models.role import Role
from app.models.user import User
from app.services import camera_service
from app.services.role_service import seed_default_roles

PHOTO = base64.b64encode(b"\xff\xd8\xff" + b"0" * 200).decode()


@pytest.fixture
def world(db_session):
    """Two examiners, two students, and one exam that needs a camera with an attempt in progress."""
    camera_service._live.clear()
    seed_default_roles(db_session)
    users = {}
    for name, role in (("owner", "examiner"), ("other", "examiner"), ("amy", "student"), ("bob", "student")):
        user = User(email=f"{name}@example.com", full_name=name, password_hash="x", role=role, is_active=True)
        user.roles.append(db_session.query(Role).filter(Role.name == role).one())
        db_session.add(user)
        users[name] = user
    db_session.flush()
    exam = Exam(title="Camera Exam", created_by=users["owner"].id, status="published")
    db_session.add(exam)
    db_session.flush()
    db_session.add(ExamSettings(
        exam_id=exam.id, duration_minutes=60, total_marks=10, passing_percentage=40, camera_required=True,
    ))
    attempt = ExamAttempt(exam_id=exam.id, student_id=users["amy"].id, status="in_progress", started_at=utc_now())
    db_session.add(attempt)
    db_session.commit()
    return {**users, "exam": exam, "attempt": attempt}


def auth(user):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, email=user.email, role=user.role)}"}


def check(client, world, state="ok", warning=False, photo=PHOTO, user="amy"):
    return client.post(
        f"/exam-attempts/{world['attempt'].id}/camera",
        json={"state": state, "warning": warning, "photo": photo},
        headers=auth(world[user]),
    )


def pass_time(db_session, seconds=10):
    session = db_session.query(CameraSession).one()
    session.last_warning_at -= timedelta(seconds=seconds)
    db_session.commit()


def monitoring(client, user):
    return client.get("/examiner/monitoring", headers=auth(user)).json()["sessions"]


def test_third_warning_submits_the_exam(client, db_session, world):
    for number in (1, 2):
        data = check(client, world, "no_face", warning=True).json()
        assert data == {"required": True, "warnings": number, "max_warnings": 3, "ended": False}
        pass_time(db_session)

    assert check(client, world, "camera_off", warning=True, photo=None).json()["ended"] is True
    db_session.refresh(world["attempt"])
    assert world["attempt"].status == "auto_submitted"
    assert world["attempt"].submitted_at is not None
    assert db_session.query(Result).filter(Result.attempt_id == world["attempt"].id).count() == 1

    # Later requests change nothing
    after = check(client, world, "no_face", warning=True).json()
    assert after["ended"] is True and after["warnings"] == 3


def test_only_confirmed_no_face_counts(client, db_session, world):
    check(client, world, "ok", warning=True)
    check(client, world, "no_face")
    check(client, world, "multiple_faces", warning=True)
    assert check(client, world).json()["warnings"] == 0
    # Several faces raise one alert a minute, and never end the exam
    check(client, world, "multiple_faces")
    assert [a.kind for a in db_session.query(CameraAlert).all()] == ["multiple_faces"]


def test_same_warning_sent_twice_counts_once(client, db_session, world):
    check(client, world, "no_face", warning=True)
    assert check(client, world, "no_face", warning=True).json()["warnings"] == 1


def test_ordinary_photos_are_not_stored(client, db_session, world):
    check(client, world)
    assert db_session.query(CameraAlert).count() == 0


def test_bad_photos_and_other_students_are_rejected(client, db_session, world):
    assert check(client, world, user="bob").status_code == 403
    assert check(client, world, photo="not base64!").status_code == 400
    assert check(client, world, photo=base64.b64encode(b"<svg>").decode()).status_code == 400


def test_nothing_is_recorded_when_the_switch_is_off(client, db_session, world):
    world["exam"].settings.camera_required = False
    db_session.commit()
    data = check(client, world, "no_face", warning=True).json()
    assert data["required"] is False and data["warnings"] == 0
    assert db_session.query(CameraAlert).count() == 0
    assert monitoring(client, world["owner"])[0]["camera"] is None


def test_examiner_sees_live_photo_and_alerts(client, db_session, world):
    assert monitoring(client, world["owner"])[0]["camera"]["state"] == "offline"
    check(client, world, "no_face", warning=True)
    camera = monitoring(client, world["owner"])[0]["camera"]
    assert camera["state"] == "no_face" and camera["warnings"] == 1
    assert camera["photo"] == "data:image/jpeg;base64," + PHOTO

    url = f"/examiner/monitoring/{world['attempt'].id}/camera-alerts"
    alerts = client.get(url, headers=auth(world["owner"])).json()
    assert alerts[0]["warning_number"] == 1 and alerts[0]["photo"].endswith(PHOTO)

    # Other examiners too, but not students
    assert len(monitoring(client, world["other"])) == 1
    assert client.get(url, headers=auth(world["other"])).json() == alerts
    assert client.get(url, headers=auth(world["amy"])).status_code == 403


def test_old_alert_photos_are_deleted(client, db_session, world):
    check(client, world, "no_face", warning=True)
    assert camera_service.purge_old_photos(db_session) == 0
    db_session.query(CameraAlert).update({"created_at": utc_now() - timedelta(days=31)})
    db_session.commit()
    assert camera_service.purge_old_photos(db_session) == 1


def test_switch_is_saved_and_changed_on_its_own(client, db_session, world):
    payload = {"title": "New", "settings": {
        "duration_minutes": 30, "total_marks": 10, "passing_percentage": 40, "camera_required": True,
    }}
    exam_id = client.post("/examiner/exams", json=payload, headers=auth(world["owner"])).json()["id"]
    url = f"/examiner/exams/{exam_id}"
    assert client.get(url, headers=auth(world["owner"])).json()["settings"]["camera_required"] is True

    res = client.put(url, json={"settings": {"camera_required": False}}, headers=auth(world["owner"])).json()
    assert res["settings"]["camera_required"] is False
    assert res["title"] == "New" and res["settings"]["duration_minutes"] == 30


def test_students_cannot_read_each_others_results(client, db_session, world):
    for page in ("results", "exams"):
        url = f"/students/{world['amy'].id}/{page}"
        assert client.get(url, headers=auth(world["bob"])).status_code == 403
        assert client.get(url, headers=auth(world["amy"])).status_code == 200


def test_column_is_added_to_an_existing_database():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE exam_settings (id INTEGER PRIMARY KEY)"))
        conn.execute(text("INSERT INTO exam_settings (id) VALUES (1)"))
        conn.execute(text("CREATE TABLE exams (id INTEGER PRIMARY KEY)"))
    add_missing_columns(engine)
    add_missing_columns(engine)
    assert "camera_required" in {c["name"] for c in inspect(engine).get_columns("exam_settings")}
    assert {"scheduled_start", "scheduled_end"} <= {c["name"] for c in inspect(engine).get_columns("exams")}
    with engine.connect() as conn:
        assert not conn.execute(text("SELECT camera_required FROM exam_settings")).scalar()


def test_refresh_does_not_restart_the_exam_clock(client, db_session, world):
    db_session.add(ExamAssignment(exam_id=world["exam"].id, student_id=world["amy"].id))
    world["attempt"].started_at = utc_now() - timedelta(minutes=20)
    db_session.commit()
    data = client.get(f"/mcq/exams/{world['exam'].id}/questions", headers=auth(world["amy"])).json()
    assert 39 * 60 < data["remaining_seconds"] <= 40 * 60
