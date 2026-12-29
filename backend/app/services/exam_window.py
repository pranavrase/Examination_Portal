"""When an exam may be taken. Times are stored as UTC without a timezone."""
from datetime import datetime, timezone
from typing import Optional, Tuple

from fastapi import HTTPException, status

NOT_OPEN_MESSAGE = "The test window has not opened yet"
ENDED_MESSAGE = "The test window has ended"


def to_utc_naive(value: Optional[datetime]) -> Optional[datetime]:
    if value is not None and value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def iso_utc(value: Optional[datetime]) -> Optional[str]:
    """ISO text marked as UTC, so browsers convert it to the reader's own time."""
    return value.isoformat() + "Z" if value else None


def get_window(exam, assignment=None) -> Tuple[Optional[datetime], Optional[datetime]]:
    """Start and end for a student. Their own assignment times can shorten the exam's window, never extend it."""
    sources = [exam, assignment] if assignment else [exam]
    starts = [s.scheduled_start for s in sources if s.scheduled_start]
    ends = [s.scheduled_end for s in sources if s.scheduled_end]
    return max(starts, default=None), min(ends, default=None)


def window_state(start: Optional[datetime], end: Optional[datetime], now: datetime) -> str:
    if end and now >= end:
        return "ended"
    if start and now < start:
        return "upcoming"
    return "open"


def ensure_window_open(exam, assignment, now: datetime) -> None:
    state = window_state(*get_window(exam, assignment), now)
    if state != "open":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=NOT_OPEN_MESSAGE if state == "upcoming" else ENDED_MESSAGE,
        )
