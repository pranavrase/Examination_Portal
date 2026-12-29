from datetime import timedelta

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

# (table, column, type) added after databases were already in use
ADDED_COLUMNS = [
    ("exam_settings", "camera_required", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("exams", "scheduled_start", "TIMESTAMP"),
    ("exams", "scheduled_end", "TIMESTAMP"),
]


def add_missing_columns(engine: Engine) -> None:
    """Add columns introduced after a database was created, which create_all() does not do."""
    for table, column, column_type in ADDED_COLUMNS:
        if column not in {c["name"] for c in inspect(engine).get_columns(table)}:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}"))


def name_old_logouts(db: Session) -> None:
    """Older logout entries were saved without the user. Take it from the session closed at that moment."""
    from app.models.activity import LoginSession
    from app.models.log import ActivityLog

    logs = db.query(ActivityLog).filter(ActivityLog.action_type == "logout", ActivityLog.user_id.is_(None)).all()
    for log in logs:
        users = {user_id for (user_id,) in db.query(LoginSession.user_id).filter(
            LoginSession.logout_at.between(log.occurred_at - timedelta(seconds=3), log.occurred_at)
        )}
        if len(users) == 1:  # two people leaving at once can't be told apart
            log.user_id = users.pop()
    db.commit()
