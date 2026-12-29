from datetime import datetime, timezone
from sqlalchemy import Column, Integer, BigInteger, String, DateTime, ForeignKey, LargeBinary
from app.db.base import Base


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CameraSession(Base):
    """Camera monitoring state of one exam attempt. Kept on the server so a page refresh can't reset it."""
    __tablename__ = "camera_sessions"

    attempt_id = Column(BigInteger, ForeignKey("exam_attempts.id", ondelete="CASCADE"), primary_key=True, autoincrement=False)
    warnings = Column(Integer, default=0, nullable=False)
    last_warning_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)


class CameraAlert(Base):
    """A camera warning or alert, with the photo taken at that moment. Deleted after CAMERA_PHOTO_RETENTION_DAYS."""
    __tablename__ = "camera_alerts"

    id = Column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, index=True, autoincrement=True)
    attempt_id = Column(BigInteger, ForeignKey("exam_attempts.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(20), nullable=False)  # 'no_face' | 'camera_off' | 'multiple_faces'
    warning_number = Column(Integer, nullable=True)  # only for alerts that count towards the limit
    photo = Column(LargeBinary, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False, index=True)
