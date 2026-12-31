"""The time the logged lapses took, read from the activity history.

A lapse with a time and a length took from ``occurred_at``, its start, for
``duration_seconds``. One with no time or no length took no known time.
"""

from datetime import datetime, timedelta

from sqlmodel import Session, col, select

from miles.activity.lapses import LAPSE_MAX_MINUTES
from miles.db.activity import ActivityEntry
from miles.timer import rules


def lapse_spans(session: Session, since: datetime) -> list[rules.Span]:
    """The spans of the lapses that ended after ``since``. They can overlap."""
    earliest = since - timedelta(minutes=LAPSE_MAX_MINUTES)
    rows = session.exec(
        select(ActivityEntry.occurred_at, ActivityEntry.duration_seconds).where(
            ActivityEntry.kind == "lapse",
            col(ActivityEntry.duration_seconds).is_not(None),
            col(ActivityEntry.occurred_at) > earliest,
        )
    )
    spans = [(start, start + timedelta(seconds=seconds)) for start, seconds in rows]
    return [(start, end) for start, end in spans if end > since]
