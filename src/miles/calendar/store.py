"""One pull of one calendar source, written to the calendar tables.

A pull has two phases: the provider is asked with no database transaction open,
then one short transaction makes the tables match its answer and records how it
went. Only a calendar that was read in full can lose events, and a row that is
still there is updated in place, so its id never changes.

Nothing here logs or raises a database error's text, which can hold event text.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, time, tzinfo

from sqlalchemy import Engine
from sqlmodel import Session, select

from miles.calendar.localtime import to_instant
from miles.calendar.model import (
    CalendarProvider,
    ProviderError,
    PulledCalendar,
    PulledEvent,
    Source,
    Window,
)
from miles.db import base
from miles.db.calendar import Calendar, CalendarEvent, CalendarSource

_LOG = logging.getLogger(__name__)

WORKSPACE_BY_SOURCE: dict[Source, str] = {"google": "work", "icloud": "personal"}


@dataclass(frozen=True)
class PullResult:
    """How one pull went: an outcome code, and the class name of any error."""

    outcome: str
    error_class: str | None = None
    # The provider refused the sign-in, even if storing that then failed.
    sign_in_refused: bool = field(default=False, compare=False)


def pull_source(
    engine: Engine,
    provider: CalendarProvider,
    window: Window,
    zone: tzinfo | None,
    *,
    stopped: Callable[[], bool] = lambda: False,
) -> PullResult | None:
    """Pull ``provider`` for ``window`` and store the answer.

    ``zone`` is the owner's zone, in which the window's dates are read
    (``None`` means the computer's). A provider's failure and a failed write
    are both returned, not raised.

    ``stopped`` is asked once the provider has answered. If it says yes,
    nothing is written and the result is ``None``.
    """
    source = provider.source
    started = base.utc_now()
    refused = False
    try:
        answer = provider.pull(window)
    except ProviderError as error:
        answer = None
        refused = error.category in ("needs_sign_in", "auth_failed")
        result = PullResult(error.category, error.error_class, refused)
    if stopped():
        return None
    try:
        with Session(engine) as session:
            status = _status(session, source, started)
            if answer is not None:
                _reconcile(session, source, answer, window, zone, started)
                if all(calendar.complete for calendar in answer):
                    result = PullResult("ok")
                    status.last_success_at = started
                    status.covered_start = window.start
                    status.covered_end = window.end
                else:
                    result = PullResult("partial")
            status.last_outcome = result.outcome
            session.commit()
    except Exception as error:
        # The class name only: the message can hold the values being written.
        result = PullResult("storage_failed", type(error).__name__, refused)
        _LOG.warning("storing the %s pull failed: %s", source, result.error_class)
        record_failure(engine, source, started, "storage_failed")
    return result


def _status(session: Session, source: Source, attempted: datetime) -> CalendarSource:
    """The source's status row, created at its first attempt."""
    query = select(CalendarSource).where(CalendarSource.source == source)
    status = session.exec(query).first() or CalendarSource(source=source)
    status.last_attempt_at = attempted
    session.add(status)
    return status


def record_failure(
    engine: Engine, source: Source, attempted: datetime, outcome: str
) -> None:
    """Record a failed attempt and nothing else. It never raises."""
    try:
        with Session(engine) as session:
            _status(session, source, attempted).last_outcome = outcome
            session.commit()
    except Exception as error:
        _LOG.warning(
            "recording the %s failure failed: %s", source, type(error).__name__
        )


def _reconcile(
    session: Session,
    source: Source,
    answer: list[PulledCalendar],
    window: Window,
    zone: tzinfo | None,
    started: datetime,
) -> None:
    """Make the source's calendars and events match ``answer``.

    ``answer`` lists every calendar of the account, so a stored one that isn't
    in it is gone.
    """
    query = select(Calendar).where(Calendar.source == source)
    stored = {row.external_id: row for row in session.exec(query)}
    for pulled in answer:
        if not pulled.complete:
            continue
        row = stored.get(pulled.external_id)
        if row is None:
            row = Calendar(
                source=source,
                workspace=WORKSPACE_BY_SOURCE[source],
                external_id=pulled.external_id,
                name=pulled.name,
            )
            stored[pulled.external_id] = row
        row.name = pulled.name
        row.last_success_at = started
        session.add(row)
        session.flush()  # A new calendar needs its id.
        _reconcile_events(session, row, pulled.events, window, zone)

    listed = {pulled.external_id for pulled in answer}
    for external_id, row in stored.items():
        if external_id in listed:
            continue
        for event in _events_of(session, row):
            session.delete(event)
        session.flush()  # The events must go before their calendar.
        session.delete(row)


def _events_of(session: Session, calendar: Calendar) -> list[CalendarEvent]:
    query = select(CalendarEvent).where(CalendarEvent.calendar_id == calendar.id)
    return list(session.exec(query))


def _reconcile_events(
    session: Session,
    calendar: Calendar,
    events: tuple[PulledEvent, ...],
    window: Window,
    zone: tzinfo | None,
) -> None:
    stored = {row.external_key: row for row in _events_of(session, calendar)}
    returned = set()
    for event in events:
        row = stored.get(event.external_key)
        if row is None:
            row = CalendarEvent(
                calendar_id=calendar.id,
                external_key=event.external_key,
                title=event.title,
                all_day=event.all_day,
                shows_as=event.shows_as,
                response=event.response,
            )
            stored[event.external_key] = row
        _copy(event, row)
        session.add(row)
        returned.add(event.external_key)

    first = to_instant(datetime.combine(window.start, time()), zone=zone)
    after = to_instant(datetime.combine(window.end, time()), zone=zone)
    for key, row in stored.items():
        if key not in returned and _overlaps(row, window, first, after):
            session.delete(row)


def _copy(event: PulledEvent, row: CalendarEvent) -> None:
    row.series_key = event.series_key
    row.ical_uid = event.ical_uid
    row.title = event.title
    row.location = event.location
    row.description = event.description
    row.all_day = event.all_day
    row.starts_at = event.starts_at
    row.ends_at = event.ends_at
    row.start_date = event.start_date
    row.end_date = event.end_date
    row.shows_as = event.shows_as
    row.response = event.response


def _overlaps(
    row: CalendarEvent, window: Window, first: datetime, after: datetime
) -> bool:
    """Whether a stored event is inside the window, even partly.

    ``first`` and ``after`` are the window's two midnights as instants.
    """
    if row.all_day:
        return row.start_date < window.end and row.end_date > window.start
    # An event with no length at the first instant ends there, but is inside.
    return row.starts_at < after and (row.ends_at > first or row.starts_at >= first)
