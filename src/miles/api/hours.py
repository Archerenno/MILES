"""The productive hours over HTTP: ``GET /api/hours``."""

from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from miles.api.activity import ZoneDep
from miles.api.deps import SessionDep
from miles.timer.totals import read_hours

router = APIRouter(prefix="/hours")


class HoursResponse(BaseModel):
    """The server's local today and its week. See ``HoursSummary``."""

    model_config = ConfigDict(from_attributes=True)

    day: date
    week_start: date
    today_seconds: int
    week_seconds: int
    working_days: int
    average_seconds: int | None
    off_task_today_seconds: int
    flagged: bool


@router.get("")
def get_hours(session: SessionDep, zone: ZoneDep) -> HoursResponse:
    return HoursResponse.model_validate(read_hours(session, zone=zone))
