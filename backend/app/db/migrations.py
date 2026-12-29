from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def add_missing_columns(engine: Engine) -> None:
    """Add columns introduced after a database was created, which create_all() does not do."""
    columns = {column["name"] for column in inspect(engine).get_columns("exam_settings")}
    if "camera_required" not in columns:
        with engine.begin() as conn:
            conn.execute(text(
                "ALTER TABLE exam_settings ADD COLUMN camera_required BOOLEAN NOT NULL DEFAULT FALSE"
            ))
