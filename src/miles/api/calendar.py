"""``/api/calendar``: the stored events, how the sources stand, pulling now and the
Google sign-in.

Only ``/events`` returns personal data: event text and calendar names, as plain
strings, as stored. The other answers hold codes, fixed names, dates and times
only. No answer holds a setting or a provider's message. Routes only call the
service.
"""

import logging
from dataclasses import asdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlmodel import Session

from miles.api.activity import Day
from miles.api.deps import CalendarDep, SessionDep
from miles.api.errors import (
    VALIDATION_DETAIL,
    VALIDATION_FAILED,
    ErrorBody,
    ErrorItem,
    error_response,
)
from miles.calendar.events import Event, list_events
from miles.calendar.model import Source
from miles.calendar.service import CalendarService, State
from miles.calendar.sources import Reason

INTERNAL_ERROR = "internal_error"

MAX_RANGE = timedelta(days=62)
EARLIEST = date(1900, 1, 1)
LATEST = date(3000, 1, 1)
"""The bounds of a range. Near year 1 or 9999 a day has no instant."""

_logger = logging.getLogger(__name__)

router = APIRouter(prefix="/calendar")


class EmptyBody(BaseModel):
    """An empty object. Requiring JSON keeps a plain cross-site form post out."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class WindowResponse(BaseModel):
    start: date
    end: date
    """Exclusive."""


class SourceResponse(BaseModel):
    source: Source
    workspace: str
    state: State
    sign_in_failed: bool
    missing: list[str]
    reason: Reason | None
    last_attempt_at: datetime | None
    last_success_at: datetime | None
    covered_start: date | None
    covered_end: date | None
    """Exclusive."""


class StatusResponse(BaseModel):
    today: date
    pulling: bool
    window: WindowResponse
    sources: list[SourceResponse]
    """Every source, always in the same order."""


class RefreshResponse(StatusResponse):
    started: bool
    """``false`` when a pull was already running or no source is configured."""


class EventResponse(BaseModel):
    id: int
    source: str
    workspace: str
    calendar_name: str
    title: str
    location: str
    description: str
    all_day: bool
    start: str
    """Local time with its offset, or a plain date when ``all_day``."""

    end: str
    """As ``start``. An all-day event's is exclusive."""

    shows_as: str
    response: str


class EventsResponse(BaseModel):
    today: date
    start: date
    end: date
    """Exclusive."""

    events: list[EventResponse]


def _event(event: Event) -> EventResponse:
    # isoformat, because pydantic would write a zero offset as "Z".
    times = {"start": event.start.isoformat(), "end": event.end.isoformat()}
    return EventResponse(**(asdict(event) | times))


def _range_problem(start: date, end: date) -> tuple[str, str, str] | None:
    """The parameter, type and message of what is wrong with a range."""
    if start < EARLIEST:
        return ("start", "date_too_early", "This must be 1900-01-01 or later.")
    if end > LATEST:
        return ("end", "date_too_late", "This must be 3000-01-01 or earlier.")
    if end <= start:
        return ("end", "end_not_after_start", "This must be after start.")
    if end - start > MAX_RANGE:
        return ("end", "range_too_long", "This must be at most 62 days after start.")
    return None


@router.get("/events", response_model=EventsResponse)
def get_events(
    start: Day, end: Day, session: SessionDep
) -> EventsResponse | JSONResponse:
    problem = _range_problem(start, end)
    if problem is not None:
        name, error_type, msg = problem
        item = ErrorItem(loc=["query", name], msg=msg, type=error_type)
        return error_response(422, VALIDATION_FAILED, VALIDATION_DETAIL, [item])
    try:
        found = list_events(session, start, end, zone=None)
        return EventsResponse(
            today=found.today,
            start=found.start,
            end=found.end,
            events=[_event(event) for event in found.events],
        )
    except Exception as error:
        failure = type(error).__name__
    # Logged outside the except block: there, a failing log handler would print
    # the exception too, and it can quote a stored value.
    _logger.warning("get_events failed: %s", failure)
    return error_response(500, INTERNAL_ERROR, "Something went wrong. Try again.")


def _status(calendar: CalendarService, session: Session) -> StatusResponse:
    status = calendar.status(session, zone=None)
    return StatusResponse.model_validate(asdict(status))


@router.get("/status")
def get_status(calendar: CalendarDep, session: SessionDep) -> StatusResponse:
    return _status(calendar, session)


@router.post("/refresh", status_code=202)
def post_refresh(
    body: EmptyBody, calendar: CalendarDep, session: SessionDep
) -> RefreshResponse:
    # Start first, so the status that follows already says it is pulling.
    started = calendar.refresh()
    status = _status(calendar, session)
    return RefreshResponse(**status.model_dump(), started=started)


@router.post(
    "/google/sign-in",
    status_code=202,
    response_model=StatusResponse,
    responses={409: {"model": ErrorBody}},
)
def post_google_sign_in(
    body: EmptyBody, calendar: CalendarDep, session: SessionDep
) -> StatusResponse | JSONResponse:
    """Open the browser for Google's consent, unless a sign-in is already waiting."""
    if not calendar.sign_in_to_google():
        return error_response(
            409, "calendar_not_configured", "Google Calendar isn't set up."
        )
    return _status(calendar, session)
