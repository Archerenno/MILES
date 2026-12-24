"""``/api/days-off``: the days marked as not working days.

The answers hold days only. A URL carries only days, because the access log
prints it, and no error repeats a sent value. Routes only call the service.
"""

from datetime import date

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from miles.api.activity import Day, ZoneDep
from miles.api.commit import guarded_commit
from miles.api.deps import SessionDep
from miles.api.errors import (
    VALIDATION_DETAIL,
    VALIDATION_FAILED,
    ErrorItem,
    error_response,
)
from miles.timer import days_off

MAX_DAYS = 62
EARLIEST = date(1900, 1, 1)
LATEST = date(3000, 1, 1)

router = APIRouter(prefix="/days-off")


class RangeBody(BaseModel):
    """A range of days. ``end`` is included."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    start: Day
    end: Day


class DaysResponse(BaseModel):
    days: list[date]
    """In order."""


def _refusal(start: date, end: date, *where: str) -> JSONResponse | None:
    """The 422 for a range that isn't accepted, or ``None``."""
    if start < EARLIEST:
        name, error_type = "start", "date_too_early"
        msg = "This must be 1900-01-01 or later."
    elif end > LATEST:
        name, error_type = "end", "date_too_late"
        msg = "This must be 3000-01-01 or earlier."
    elif end < start:
        name, error_type = "end", "end_before_start"
        msg = "This must be start or later."
    elif (end - start).days >= MAX_DAYS:
        name, error_type = "end", "range_too_long"
        msg = "A range can hold at most 62 days."
    else:
        return None
    item = ErrorItem(loc=[*where, name], msg=msg, type=error_type)
    return error_response(422, VALIDATION_FAILED, VALIDATION_DETAIL, [item])


@router.get("", response_model=DaysResponse)
def get_days_off(
    start: Day, session: SessionDep, end: Day | None = None
) -> DaysResponse | JSONResponse:
    """The marked days in the range, or from ``start`` onwards without an ``end``."""
    refused = _refusal(start, start if end is None else end, "query")
    if refused is not None:
        return refused
    if end is None:
        return DaysResponse(days=days_off.marked_from(session, start))
    return DaysResponse(days=days_off.marked_between(session, start, end))


@router.post("", response_model=DaysResponse)
def post_days_off(
    body: RangeBody, session: SessionDep, zone: ZoneDep
) -> DaysResponse | JSONResponse:
    """Mark the range. Answers with the marked days from today onwards."""
    refused = _refusal(body.start, body.end)
    if refused is not None:
        return refused
    days_off.mark(session, body.start, body.end)
    days = days_off.marked_from(session, days_off.local_today(zone))
    guarded_commit(session)
    return DaysResponse(days=days)


@router.post("/remove", response_model=DaysResponse)
def post_remove(
    body: RangeBody, session: SessionDep, zone: ZoneDep
) -> DaysResponse | JSONResponse:
    """Unmark the range. Answers with the marked days from today onwards."""
    refused = _refusal(body.start, body.end)
    if refused is not None:
        return refused
    days_off.unmark(session, body.start, body.end)
    days = days_off.marked_from(session, days_off.local_today(zone))
    guarded_commit(session)
    return DaysResponse(days=days)
