"""Days off: the local days that aren't working days, one row for each.

Every function takes the caller's session. ``mark`` and ``unmark`` send their
changes but never commit. A range includes both its ends, and the caller bounds it.
"""

from datetime import date, timedelta, tzinfo

from sqlalchemy import delete
from sqlalchemy.dialects.sqlite import insert
from sqlmodel import Session, col, select

from miles.db import base
from miles.db.timer import DayOff


def local_today(zone: tzinfo | None) -> date:
    """Today in ``zone``, or in the computer's zone when it is ``None``."""
    return base.utc_now().astimezone(zone).date()


def mark(session: Session, start: date, end: date) -> None:
    """Mark every day from ``start`` to ``end``. A marked day stays as it is."""
    now = base.utc_now()
    rows = [
        {"day": start + timedelta(days=offset), "created_at": now, "updated_at": now}
        for offset in range((end - start).days + 1)
    ]
    # No read first: a request that loses a race waits, then skips the day.
    session.exec(insert(DayOff).values(rows).on_conflict_do_nothing())


def unmark(session: Session, start: date, end: date) -> None:
    """Unmark every marked day from ``start`` to ``end``."""
    session.exec(delete(DayOff).where(col(DayOff.day).between(start, end)))


def marked_between(session: Session, start: date, end: date) -> list[date]:
    """The marked days from ``start`` to ``end``, in order."""
    query = select(DayOff.day).where(col(DayOff.day).between(start, end))
    return list(session.exec(query.order_by(col(DayOff.day))))


def marked_from(session: Session, first: date) -> list[date]:
    """Every marked day from ``first`` onwards, in order."""
    query = select(DayOff.day).where(col(DayOff.day) >= first)
    return list(session.exec(query.order_by(col(DayOff.day))))
