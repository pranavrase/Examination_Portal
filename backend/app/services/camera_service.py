"""
Camera monitoring for exams that require a camera.

Face detection runs in the student's browser. The latest photo of each student is kept
in memory only; photos are stored in the database just for warnings and alerts.
"""
import base64
import binascii
from datetime import datetime, timedelta
from typing import Dict, List, NamedTuple, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.attempt import ExamAttempt
from app.models.camera import CameraAlert, CameraSession, utc_now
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
