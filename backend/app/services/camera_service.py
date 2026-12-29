"""
Camera monitoring for exams that require a camera.

Face detection runs in the student's browser. The latest photo of each student is kept
in memory only; photos are stored in the database just for warnings and alerts.
"""
import base64
import binascii
from datetime import datetime, timedelta, timezone
from typing import Dict, List, NamedTuple, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.attempt import ExamAttempt
from app.models.camera import CameraAlert, CameraSession, utc_now
from app.models.exam import Exam
from app.models.user import User

WARNING_KINDS = {"no_face", "camera_off"}
# A repeat inside this time is the same warning sent twice, for example after a lost reply
DUPLICATE_WARNING_SECONDS = 4
MULTIPLE_FACES_ALERT_GAP_SECONDS = 60
OFFLINE_AFTER_SECONDS = 30


class LivePhoto(NamedTuple):
    photo: Optional[bytes]
    state: str
    seen_at: datetime


# The API runs as a single process, so one dictionary holds every student's latest photo
_live: Dict[int, LivePhoto] = {}


def _decode_photo(photo: Optional[str]) -> Optional[bytes]:
    if not photo:
        return None
    try:
        data = base64.b64decode(photo, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Photo is not valid")
    if len(data) > settings.CAMERA_PHOTO_MAX_BYTES or not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Photo must be a small JPEG")
    return data


def _data_url(photo: Optional[bytes]) -> Optional[str]:
    return "data:image/jpeg;base64," + base64.b64encode(photo).decode() if photo else None


def record_camera_check(
    db: Session,
    attempt_id: int,
    current_user: User,
    state: str,
    photo: Optional[str] = None,
    warning: bool = False,
) -> dict:
    """
    Store the student's latest camera state. A no-face warning is counted here, and the
    last allowed one submits the exam.
    """
    # Lock the attempt so two requests at once can't both count or submit
    attempt = db.query(ExamAttempt).filter(ExamAttempt.id == attempt_id).with_for_update().first()
    if not attempt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam attempt not found")
    if attempt.student_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This is not your exam attempt")

    limit = settings.CAMERA_MAX_WARNINGS
    session = db.query(CameraSession).filter(CameraSession.attempt_id == attempt_id).first()
    required = bool(attempt.exam and attempt.exam.settings and attempt.exam.settings.camera_required)
    ended = attempt.status != "in_progress"
    if ended or not required:
        _live.pop(attempt_id, None)
        return {
            "required": required,
            "warnings": session.warnings if session else 0,
            "max_warnings": limit,
            "ended": ended,
        }

    photo_bytes = _decode_photo(photo)
    now = utc_now()
    _live[attempt_id] = LivePhoto(photo_bytes, state, now)

    if not session:
        session = CameraSession(attempt_id=attempt_id, warnings=0)
        db.add(session)

    if warning and state in WARNING_KINDS:
        is_duplicate = session.last_warning_at and (
            now - session.last_warning_at < timedelta(seconds=DUPLICATE_WARNING_SECONDS)
        )
        if not is_duplicate:
            session.warnings += 1
            session.last_warning_at = now
            db.add(CameraAlert(
                attempt_id=attempt_id, kind=state, warning_number=session.warnings, photo=photo_bytes,
            ))
    elif state == "multiple_faces":
        recent = db.query(CameraAlert.id).filter(
            CameraAlert.attempt_id == attempt_id,
            CameraAlert.kind == "multiple_faces",
            CameraAlert.created_at > now - timedelta(seconds=MULTIPLE_FACES_ALERT_GAP_SECONDS),
        ).first()
        if not recent:
            db.add(CameraAlert(attempt_id=attempt_id, kind=state, photo=photo_bytes))

    warnings = session.warnings
    db.commit()

    if warnings >= limit:
        from app.services.exam_attempt_service import submit_attempt
        submit_attempt(
            db=db,
            attempt_id=attempt_id,
            current_user=current_user,
            auto_reason=f"camera warning limit reached ({warnings} of {limit})",
        )
        _live.pop(attempt_id, None)
        ended = True

    return {"required": True, "warnings": warnings, "max_warnings": limit, "ended": ended}


def monitoring_summary(db: Session, attempts: List[ExamAttempt]) -> Dict[int, dict]:
    """Camera details for the examiner's monitoring page, for attempts whose exam needs a camera."""
    attempts = [a for a in attempts if a.exam and a.exam.settings and a.exam.settings.camera_required]
    ids = [a.id for a in attempts]
    if not ids:
        return {}

    warnings = dict(
        db.query(CameraSession.attempt_id, CameraSession.warnings).filter(CameraSession.attempt_id.in_(ids)).all()
    )
    alerts: Dict[int, int] = {}
    for (attempt_id,) in db.query(CameraAlert.attempt_id).filter(CameraAlert.attempt_id.in_(ids)):
        alerts[attempt_id] = alerts.get(attempt_id, 0) + 1

    now = utc_now()
    summary = {}
    for attempt in attempts:
        live = _live.get(attempt.id) if attempt.status == "in_progress" else None
        if attempt.status != "in_progress":
            state = "ended"
        elif not live or now - live.seen_at > timedelta(seconds=OFFLINE_AFTER_SECONDS):
            state, live = "offline", None
        else:
            state = live.state
        summary[attempt.id] = {
            "state": state,
            "photo": _data_url(live.photo) if live else None,
            "seen_at": live.seen_at.isoformat() + "Z" if live else None,
            "warnings": warnings.get(attempt.id, 0),
            "max_warnings": settings.CAMERA_MAX_WARNINGS,
            "alert_count": alerts.get(attempt.id, 0),
        }
    return summary


def list_alerts(db: Session, attempt_id: int) -> List[dict]:
    alerts = (
        db.query(CameraAlert)
        .filter(CameraAlert.attempt_id == attempt_id)
        .order_by(CameraAlert.created_at.desc(), CameraAlert.id.desc())
        .limit(50)
        .all()
    )
    return [{
        "id": a.id,
        "kind": a.kind,
        "warning_number": a.warning_number,
        "created_at": a.created_at.isoformat() + "Z",
        "photo": _data_url(a.photo),
    } for a in alerts]


def purge_old_photos(db: Session) -> int:
    """Delete stored alerts past the retention time and forget live photos of finished exams."""
    now = utc_now()
    for attempt_id, live in list(_live.items()):
        if now - live.seen_at > timedelta(minutes=5):
            _live.pop(attempt_id, None)
    deleted = db.query(CameraAlert).filter(
        CameraAlert.created_at < now - timedelta(days=settings.CAMERA_PHOTO_RETENTION_DAYS)
    ).delete(synchronize_session=False)
    db.commit()
    return deleted


def _naive_utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value


def _filter_photos(query, student_id=None, exam_id=None, from_date=None, to_date=None):
    """Narrow a CameraAlert query that is joined to ExamAttempt."""
    if student_id is not None:
        query = query.filter(ExamAttempt.student_id == student_id)
    if exam_id is not None:
        query = query.filter(ExamAttempt.exam_id == exam_id)
    if from_date is not None:
        query = query.filter(CameraAlert.created_at >= _naive_utc(from_date))
    if to_date is not None:
        query = query.filter(CameraAlert.created_at < _naive_utc(to_date))
    return query


def list_photos(db: Session, page: int = 1, page_size: int = 12, **filters) -> dict:
    """Saved exam photos of all students, newest first, with the students and exams that have any."""
    base = (
        db.query(CameraAlert, User, Exam)
        .join(ExamAttempt, CameraAlert.attempt_id == ExamAttempt.id)
        .join(User, ExamAttempt.student_id == User.id)
        .join(Exam, ExamAttempt.exam_id == Exam.id)
    )
    matching = _filter_photos(base, **filters)
    rows = (
        matching.order_by(CameraAlert.created_at.desc(), CameraAlert.id.desc())
        .offset((page - 1) * page_size).limit(page_size).all()
    )
    students = base.with_entities(User.id, User.full_name, User.email).distinct().all()
    exams = base.with_entities(Exam.id, Exam.title).distinct().all()
    return {
        "items": [{
            "id": alert.id,
            "student_name": user.full_name or user.email,
            "exam_title": exam.title,
            "kind": alert.kind,
            "created_at": alert.created_at.isoformat() + "Z",
            "photo": _data_url(alert.photo),
        } for alert, user, exam in rows],
        "total": matching.count(),
        "page": page,
        "page_size": page_size,
        "students": sorted(
            ({"id": s.id, "name": s.full_name or s.email, "email": s.email} for s in students),
            key=lambda s: s["name"].lower(),
        ),
        "exams": sorted(({"id": e.id, "title": e.title} for e in exams), key=lambda e: e["title"].lower()),
    }


def delete_photos(db: Session, current_user: User, ids: Optional[List[int]] = None, **filters) -> int:
    """Delete the chosen photos, or all that match the filters. The warning count of the attempt stays."""
    if ids is None and all(value is None for value in filters.values()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Choose a candidate, an exam, a date or single photos to delete",
        )
    query = _filter_photos(
        db.query(CameraAlert.id).join(ExamAttempt, CameraAlert.attempt_id == ExamAttempt.id), **filters
    )
    if ids is not None:
        query = query.filter(CameraAlert.id.in_(ids))
    found = [alert_id for (alert_id,) in query]
    db.query(CameraAlert).filter(CameraAlert.id.in_(found)).delete(synchronize_session=False)
    db.commit()

    if found:
        from app.services.activity_log_service import log_activity
        log_activity(
            db=db, action="system", user_id=current_user.id, entity_type="camera_photo",
            description=f"Deleted {len(found)} exam photo{'' if len(found) == 1 else 's'}",
            metadata={"ids": ids, **{k: str(v) for k, v in filters.items() if v is not None}},
        )
    return len(found)
