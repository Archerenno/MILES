"""Reading stored events: those of a range of the owner's local days.

Whether a ``free`` event counts as busy time is the caller's rule, so free
events are returned like any other.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, tzinfo

from sqlmodel import Session, col, or_, select

from miles.calendar.localtime import to_instant, to_local, to_local_held
from miles.db import base
from miles.db.calendar import Calendar, CalendarEvent


@dataclass(frozen=True, kw_only=True)
class Event:
    """One stored occurrence, in the owner's local time.

    A timed event's ``start`` and ``end`` are aware local datetimes, held to the
    nearest convertible time when a stored one has no local time. An all-day
    event's are dates, and its ``end`` is exclusive.
    """

    id: int
    source: str
    workspace: str
    calendar_name: str
    title: str
    location: str
    description: str
    all_day: bool
    start: datetime | date
    end: datetime | date
    shows_as: str
    response: str


@dataclass(frozen=True, kw_only=True)
class EventRange:
    """The events of the local days from ``start`` up to but not ``end``."""

    today: date
    start: date
    end: date
    events: tuple[Event, ...]


def local_today(*, zone: tzinfo | None) -> date:
    """The current local date. ``None`` means the computer's zone."""
    return to_local(base.utc_now(), zone=zone).date()


def list_events(
    session: Session, start: date, end: date, *, zone: tzinfo | None
) -> EventRange:
    """The events that overlap the local days from ``start`` up to ``end``.

    ``end`` is exclusive. A timed event overlaps when it starts before the
    range ends and ends after it starts; one with no length belongs to the
    instant it starts. The order is by start, all-day events before timed ones
    on the same day, then by title and ``id``.
    """
    events: list[Event] = []
    if start < end:
        rows = [
            *_timed(session, start, end, zone=zone),
            *_all_day(session, start, end),
        ]
        rows.sort(key=lambda row: _order(*row, zone=zone))
        events = [_shape(event, calendar, zone=zone) for event, calendar in rows]
    return EventRange(
        today=local_today(zone=zone), start=start, end=end, events=tuple(events)
    )


def _timed(
    session: Session, start: date, end: date, *, zone: tzinfo | None
) -> list[tuple[CalendarEvent, Calendar]]:
    opens = to_instant(datetime.combine(start, time.min), zone=zone)
    closes = to_instant(datetime.combine(end, time.min), zone=zone)
    statement = (
        select(CalendarEvent, Calendar)
        .join(Calendar, col(CalendarEvent.calendar_id) == col(Calendar.id))
        .where(
            col(CalendarEvent.starts_at) < closes,
            or_(
                col(CalendarEvent.ends_at) > opens,
                # An event with no length, at the very start of the range.
                col(CalendarEvent.starts_at) >= opens,
            ),
        )
    )
    return list(session.exec(statement).all())


def _all_day(
    session: Session, start: date, end: date
) -> list[tuple[CalendarEvent, Calendar]]:
    statement = (
        select(CalendarEvent, Calendar)
        .join(Calendar, col(CalendarEvent.calendar_id) == col(Calendar.id))
        .where(
            col(CalendarEvent.start_date) < end,
            col(CalendarEvent.end_date) > start,
        )
    )
    return list(session.exec(statement).all())


def _order(
    event: CalendarEvent, calendar: Calendar, *, zone: tzinfo | None
) -> tuple[date, bool, datetime | date, str, int | None]:
    # The second item puts all-day first and keeps dates and instants from
    # being compared with each other.
    if event.all_day:
        return (event.start_date, False, event.start_date, event.title, event.id)
    day = to_local_held(event.starts_at, zone=zone).date()
    return (day, True, event.starts_at, event.title, event.id)


def _shape(event: CalendarEvent, calendar: Calendar, *, zone: tzinfo | None) -> Event:
    if event.all_day:
        start, end = event.start_date, event.end_date
    else:
        start = to_local_held(event.starts_at, zone=zone)
        end = to_local_held(event.ends_at, zone=zone)
    return Event(
        id=event.id,
        source=calendar.source,
        workspace=calendar.workspace,
        calendar_name=calendar.name,
        title=event.title,
        location=event.location,
        description=event.description,
        all_day=event.all_day,
        start=start,
        end=end,
        shows_as=event.shows_as,
        response=event.response,
    )
