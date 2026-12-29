"""Admin photo and account deletion, and activity logs by role."""
from datetime import datetime, timedelta, timezone

import pytest

from app.core.security import create_access_token
from app.db.migrations import name_old_logouts
from app.models.activity import LoginSession
from app.models.attempt import AttemptAnswer, ExamAttempt
from app.models.camera import CameraAlert, CameraSession, utc_now
from app.models.exam import Exam, ExamAssignment, ExamSettings
from app.models.log import ActivityLog
from app.models.question import ExamQuestion, McqOption, Question, QuestionCategory
from app.models.result import Ranking, Result
from app.models.role import Role
from app.models.user import User
from app.services.activity_log_service import log_activity, purge_old_logs
from app.services.role_service import seed_default_roles


@pytest.fixture
def world(db_session):
    seed_default_roles(db_session)
    w = {}
    for name, role in (("boss", "admin"), ("teacher", "examiner"), ("amy", "student"), ("bob", "student")):
        user = User(email=f"{name}@example.com", full_name=name.title(), password_hash="x", is_active=True)
        user.roles.append(db_session.query(Role).filter(Role.name == role).one())
        db_session.add(user)
        w[name] = user
    db_session.flush()
    now = utc_now()
    for number, exam_name in enumerate(("one", "two")):
        exam = Exam(title=exam_name, created_by=w["teacher"].id, status="published")
        db_session.add(exam)
        db_session.flush()
        db_session.add(ExamSettings(exam_id=exam.id, duration_minutes=60, total_marks=10, passing_percentage=40))
        w[exam_name] = exam
        for rank, name in enumerate(("amy", "bob"), start=1):
            attempt = ExamAttempt(
                exam_id=exam.id, student_id=w[name].id, status="submitted", started_at=now, submitted_at=now,
            )
            db_session.add(attempt)
            db_session.flush()
            db_session.add_all([
                CameraSession(attempt_id=attempt.id, warnings=1),
                CameraAlert(attempt_id=attempt.id, kind="no_face", warning_number=1, photo=b"\xff\xd8\xff",
                            created_at=now - timedelta(days=number * 5)),
                Result(attempt_id=attempt.id, total_marks_obtained=10 - rank, total_marks_possible=10,
                       percentage=(10 - rank) * 10, pass_fail=True),
                ExamAssignment(exam_id=exam.id, student_id=w[name].id),
                Ranking(exam_id=exam.id, student_id=w[name].id, rank=rank, score=10 - rank),
            ])
            w[f"{name}_{exam_name}"] = attempt
    db_session.commit()
    return w


def auth(user):
    return {"Authorization": f"Bearer {create_access_token(user_id=user.id, email=user.email, role=user.role)}"}


def photos(client, world, **params):
    return client.get("/admin/camera-photos", params=params, headers=auth(world["boss"])).json()


def delete_photos(client, world, user="boss", **body):
    return client.post("/admin/camera-photos/delete", json=body, headers=auth(world[user]))


def test_photo_list_filters(client, world):
    everything = photos(client, world)
    assert everything["total"] == 4
    assert [s["name"] for s in everything["students"]] == ["Amy", "Bob"]
    assert [e["title"] for e in everything["exams"]] == ["one", "two"]
    assert photos(client, world, student_id=world["amy"].id)["total"] == 2
    assert photos(client, world, exam_id=world["one"].id)["total"] == 2
    recent = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    assert {p["exam_title"] for p in photos(client, world, from_date=recent)["items"]} == {"one"}
    assert {p["exam_title"] for p in photos(client, world, to_date=recent)["items"]} == {"two"}


def test_delete_photos_by_candidate_exam_date_and_id(client, db_session, world):
    assert delete_photos(client, world, student_id=world["amy"].id, exam_id=world["one"].id).json() == {"deleted": 1}
    assert photos(client, world)["total"] == 3
    before = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    assert delete_photos(client, world, to_date=before).json() == {"deleted": 2}
    last = photos(client, world)["items"][0]["id"]
    assert delete_photos(client, world, ids=[last]).json() == {"deleted": 1}
    # The warnings themselves stay on record
    assert db_session.query(CameraSession).count() == 4


def test_delete_photos_needs_a_choice_and_an_admin(client, world):
    assert delete_photos(client, world).status_code == 400
    assert delete_photos(client, world, ids=[], student_id=world["amy"].id).json() == {"deleted": 0}
    assert delete_photos(client, world, user="teacher", exam_id=world["one"].id).status_code == 403
    assert client.get("/admin/camera-photos", headers=auth(world["teacher"])).status_code == 403
    assert photos(client, world)["total"] == 4


def test_delete_student_removes_their_records_only(client, db_session, world):
    amy, attempts = world["amy"].id, [world["amy_one"].id, world["amy_two"].id]
    log_activity(db=db_session, action="login_success", user_id=amy, entity_type="user")
    res = client.delete(f"/admin/users/{amy}", headers=auth(world["boss"]))
    assert res.status_code == 200
    db_session.expire_all()
    assert db_session.query(User).filter(User.id == amy).count() == 0
    for model in (ExamAttempt, ExamAssignment, Ranking):
        assert db_session.query(model).filter(model.student_id == amy).count() == 0
        assert db_session.query(model).count() == 2
    for model in (Result, CameraAlert, CameraSession, AttemptAnswer):
        assert db_session.query(model).filter(model.attempt_id.in_(attempts)).count() == 0
    assert db_session.query(ActivityLog).filter(ActivityLog.user_id == amy).count() == 0
    # Bob moves up from second place
    assert {r.rank for r in db_session.query(Ranking)} == {1}


def test_delete_examiner_keeps_their_exams(client, db_session, world):
    teacher, boss = world["teacher"].id, world["boss"].id
    category = QuestionCategory(name="General")
    db_session.add(category)
    db_session.flush()
    db_session.add(Question(
        category_id=category.id, question_text="Q", question_type="mcq", created_by=teacher, marks=1,
    ))
    db_session.commit()
    assert client.delete(f"/admin/users/{teacher}", headers=auth(world["boss"])).status_code == 200
    db_session.expire_all()
    assert {e.created_by for e in db_session.query(Exam)} == {boss}
    assert {q.created_by for q in db_session.query(Question)} == {boss}
    assert db_session.query(ExamAttempt).count() == 4


def test_who_can_delete_accounts(client, world):
    url = "/admin/users/{}".format
    assert client.delete(url(world["boss"].id), headers=auth(world["boss"])).status_code == 400
    assert client.delete(url(world["amy"].id), headers=auth(world["teacher"])).status_code == 403
    assert client.delete(url(99999), headers=auth(world["boss"])).status_code == 404


def test_examiners_do_not_see_admin_activity(client, db_session, world):
    def add(user, entity_type="user"):
        return log_activity(db=db_session, action="login_success", user_id=user, entity_type=entity_type).id

    admin_log, teacher_log, student_log = (add(world[n].id) for n in ("boss", "teacher", "amy"))
    unknown_log, exam_log = add(None), add(None, "exam")

    for url in ("/activity-logs", "/examiner/activity-logs"):
        seen = client.get(url, headers=auth(world["teacher"])).json()
        seen = {log["id"] for log in (seen["items"] if isinstance(seen, dict) else seen)}
        assert seen == {teacher_log, student_log, exam_log}
    assert client.get(f"/activity-logs/{admin_log}", headers=auth(world["teacher"])).status_code == 403
    assert client.get(f"/activity-logs?user_id={world['boss'].id}", headers=auth(world["teacher"])).json()["total"] == 0

    logs = client.get("/activity-logs", headers=auth(world["boss"])).json()["items"]
    assert {log["id"] for log in logs} == {admin_log, teacher_log, student_log, unknown_log, exam_log}
    named = next(log for log in logs if log["id"] == student_log)
    assert (named["user_name"], named["user_role"]) == ("Amy", "student")
    assert named["created_at"].endswith("+00:00")


def test_logout_is_logged_with_the_user(client, db_session, world):
    from app.services.auth_service import create_user_tokens
    token = create_user_tokens(db=db_session, user=world["amy"]).refresh_token
    assert client.post("/auth/logout", json={"refresh_token": token}).status_code == 200
    assert client.post("/auth/logout", json={"refresh_token": "not-a-token"}).status_code == 200
    log = client.get("/examiner/activity-logs?action=logout", headers=auth(world["teacher"])).json()
    assert [entry["candidate_name"] for entry in log] == ["Amy"]
    assert log[0]["timestamp"].endswith("Z")


def test_old_logouts_get_their_user(db_session, world):
    now = utc_now()
    alone, crowded = now - timedelta(hours=2), now - timedelta(hours=1)
    for name, at in (("amy", alone), ("amy", crowded), ("bob", crowded)):
        db_session.add(LoginSession(
            user_id=world[name].id, session_token_id=f"{name}{at}", logout_at=at, is_active=False,
        ))
    logs = [ActivityLog(action_type="logout", entity_type="user", occurred_at=at + timedelta(milliseconds=50))
            for at in (alone, crowded)]
    db_session.add_all(logs)
    db_session.commit()
    name_old_logouts(db_session)
    assert [log.user_id for log in logs] == [world["amy"].id, None]


def test_exam_changes_are_logged(client, db_session, world):
    teacher = auth(world["teacher"])
    exam = client.post("/examiner/exams", headers=teacher, json={
        "title": "Maths", "description": "Sums", "instructions": "No calculators",
        "settings": {"duration_minutes": 30, "total_marks": 10, "passing_percentage": 40},
    }).json()
    url = f"/examiner/exams/{exam['id']}"
    assert client.put(url, headers=teacher, json={"title": "Maths 2"}).json()["instructions"] == "No calculators"
    assert client.put(url, headers=teacher, json={"scheduled_end": "2099-01-01T10:00:00Z"}).status_code == 200
    assert client.post(f"{url}/reviewed-paper", headers=teacher, json={"questions": [{
        "question_text": "What is 2 + 2?", "question_type": "mcq", "category": "Aptitude", "marks": 1,
        "options": [{"option_text": "4", "is_correct": True}, {"option_text": "5", "is_correct": False}],
    }]}).status_code == 201
    copy = client.post(f"{url}/duplicate", headers=teacher).json()
    assert client.get(f"/examiner/exams/{copy['id']}", headers=teacher).json()["instructions"] == "No calculators"
    for _ in range(3):  # published, closed, draft
        assert client.patch(f"{url}/publish", headers=teacher).status_code == 200
    assert client.delete(url, headers=teacher).status_code == 200

    logs = db_session.query(ActivityLog).filter(ActivityLog.entity_type == "exam").order_by(ActivityLog.id).all()
    assert [(log.action_type, log.description) for log in logs] == [
        ("exam_created", "Created exam 'Maths'"),
        ("exam_updated", "Edited exam 'Maths 2'"),
        ("exam_updated", "Changed the dates of exam 'Maths 2'"),
        ("exam_updated", "Set 1 question for exam 'Maths 2'"),
        ("exam_created", "Created exam 'Copy of Maths 2'"),
        ("exam_published", "Published exam 'Maths 2'"),
        ("exam_archived", "Closed exam 'Maths 2'"),
        ("exam_updated", "Moved back to draft: exam 'Maths 2'"),
        ("system", "Deleted exam 'Maths 2'"),
    ]
    assert {log.user_id for log in logs} == {world["teacher"].id}
    assert logs[4].entity_id == str(copy["id"])


def test_logs_older_than_60_days_are_deleted(db_session, world):
    now = utc_now()
    for days in (0, 59, 61, 200):
        db_session.add(ActivityLog(
            action_type="login", user_id=world["amy"].id, description=str(days), created_at=now - timedelta(days=days),
        ))
    db_session.commit()
    assert purge_old_logs(db_session) == 2
    assert {log.description for log in db_session.query(ActivityLog)} == {"0", "59"}


def test_exam_keeps_its_instructions(client, world):
    teacher = auth(world["teacher"])
    exam = client.post("/examiner/exams", headers=teacher, json={
        "title": "Maths", "description": "Sums", "instructions": "No calculators",
        "settings": {"duration_minutes": 30, "total_marks": 10, "passing_percentage": 40},
    }).json()
    url = f"/examiner/exams/{exam['id']}"

    def texts(response):
        assert response.status_code == 200
        saved = client.get(url, headers=teacher).json()
        for body in (response.json(), saved):
            assert (body["description"], body["instructions"]) == (saved["description"], saved["instructions"])
        return saved["description"], saved["instructions"]

    assert texts(client.put(url, headers=teacher, json={"scheduled_end": "2099-01-01T10:00:00Z"})) == ("Sums", "No calculators")
    assert texts(client.patch(f"{url}/publish", headers=teacher)) == ("Sums", "No calculators")
    assert texts(client.put(url, headers=teacher, json={"description": "New"})) == ("New", "No calculators")
    assert texts(client.put(url, headers=teacher, json={"instructions": ""})) == ("New", None)


def test_exam_list_gives_the_edit_form_clean_texts(client, world):
    teacher = auth(world["teacher"])
    client.post("/examiner/exams", headers=teacher, json={
        "title": "Maths", "description": "Sums", "instructions": "No calculators",
        "settings": {"duration_minutes": 30, "total_marks": 10, "passing_percentage": 40},
    })
    exam = client.get("/examiner/exams?search=Maths", headers=teacher).json()["items"][0]
    assert (exam["description"], exam["instructions"]) == ("Sums", "No calculators")


def test_admin_deletes_only_unused_questions(client, db_session, world):
    boss, teacher = auth(world["boss"]), auth(world["teacher"])

    def add():
        return client.post("/questions", headers=teacher, json={
            "question_text": "What is 2 + 2?", "question_type": "mcq", "category": "Aptitude", "marks": 1,
            "options": [{"option_text": "4", "is_correct": True}, {"option_text": "5", "is_correct": False}],
        }).json()["id"]

    free, also_free, in_exam, answered = (add() for _ in range(4))
    db_session.add_all([
        ExamQuestion(exam_id=world["one"].id, question_id=in_exam, question_order=1),
        AttemptAnswer(attempt_id=world["amy_one"].id, question_id=answered),
    ])
    db_session.commit()

    listed = {q["id"]: (q["exam_titles"], q["has_answers"]) for q in client.get("/questions", headers=boss).json()["items"]}
    assert listed == {free: ([], False), also_free: ([], False), in_exam: (["one"], False), answered: ([], True)}

    ids = {"ids": [free, also_free, in_exam, answered, 99999]}
    assert client.post("/questions/bulk-delete", json=ids, headers=teacher).status_code == 403
    result = client.post("/questions/bulk-delete", json=ids, headers=boss).json()
    assert (result["deleted"], sorted(result["skipped"])) == (2, [in_exam, answered])
    assert {q.id for q in db_session.query(Question)} == {in_exam, answered}
    assert db_session.query(McqOption).count() == 4
    assert client.delete(f"/questions/{answered}", headers=boss).status_code == 400
    log = db_session.query(ActivityLog).filter(ActivityLog.action_type == "question_deleted").one()
    assert (log.user_id, log.description) == (world["boss"].id, "Deleted 2 questions from the question bank")
