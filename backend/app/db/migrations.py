from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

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
