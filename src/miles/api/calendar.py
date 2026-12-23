"""``/api/calendar``: how the sources stand, pulling them and the Google sign-in.

Answers hold codes, fixed names, dates and times only: never event data, a
calendar's name, a setting or a provider's message. Routes only call the service.
"""

from dataclasses import asdict
from datetime import date, datetime

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlmodel import Session

from miles.api.deps import CalendarDep, SessionDep
from miles.api.errors import ErrorBody, error_response
from miles.calendar.model import Source
from miles.calendar.service import CalendarService, State
from miles.calendar.sources import Reason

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
