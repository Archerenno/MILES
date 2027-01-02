"""The productive hours over HTTP: ``/api/hours``.

``GET /api/hours`` gives the totals, and ``/api/hours/blocks`` the finished
blocks the owner can add or correct by hand. Run times are personal: no URL, log
line or error holds one.
"""

import re
from datetime import date, datetime, time, tzinfo
from typing import Annotated, Any

from fastapi import APIRouter, Path
from fastapi.responses import JSONResponse
from pydantic import BaseModel, BeforeValidator, ConfigDict, StrictInt
from pydantic_core import PydanticCustomError

from miles.activity.corrections import correct_work_run
from miles.activity.reads import MAX_ID
from miles.activity.recorder import record
from miles.api.activity import Day, ZoneDep
from miles.api.commit import guarded_commit
from miles.api.deps import EngineDep, SessionDep
from miles.api.errors import (
    VALIDATION_DETAIL,
    VALIDATION_FAILED,
    ErrorItem,
    error_response,
    not_found,
)
from miles.timer import manual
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


# [0-9], not \d, which also matches digits of other scripts.
_TIME = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")


def _parse_time(value: Any) -> time:
    match = _TIME.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise PydanticCustomError(
            "time_format", "This must be a 24-hour time, as HH:MM."
        )
    return time(int(match[1]), int(match[2]))


Time = Annotated[time, BeforeValidator(_parse_time)]


class _Body(BaseModel):
    # A misspelt field must not be left out in silence.
    model_config = ConfigDict(extra="forbid")


class MomentBody(_Body):
    day: Day
    time: Time


class NewBlock(_Body):
    minutes: StrictInt
    off_task_minutes: StrictInt = 0
    day: Day | None = None
    time: Time | None = None


class BlockChange(_Body):
    """Only what changes. What is left out stays as it is."""

    start: MomentBody | None = None
    end: MomentBody | None = None
    off_task_minutes: StrictInt | None = None


class BlockResponse(BaseModel):
    """One finished block, with its times also as the local day and time."""

    id: int
    start_day: date
    start_time: str
    end_day: date
    end_time: str
    on_task_seconds: int
    off_task_seconds: int
    by_hand: bool


class BlocksResponse(BaseModel):
    blocks: list[BlockResponse]
    """The one that ended last first."""


class StoredResponse(BaseModel):
    id: int


def _local(instant: datetime, zone: tzinfo | None) -> tuple[date, str]:
    local = instant.astimezone(zone)
    return local.date(), f"{local:%H:%M}"


def _refused(refused: manual.InvalidBlock) -> JSONResponse:
    # Its text is fixed and never holds a sent value.
    item = ErrorItem(loc=[], msg=str(refused), type="invalid_block")
    return error_response(422, VALIDATION_FAILED, VALIDATION_DETAIL, [item])


@router.get("/blocks")
def get_blocks(session: SessionDep, zone: ZoneDep) -> BlocksResponse:
    found = []
    for block in manual.recent_blocks(session):
        start_day, start_time = _local(block.started_at, zone)
        end_day, end_time = _local(block.ended_at, zone)
        found.append(
            BlockResponse(
                id=block.id,
                start_day=start_day,
                start_time=start_time,
                end_day=end_day,
                end_time=end_time,
                on_task_seconds=block.on_task_seconds,
                off_task_seconds=block.off_task_seconds,
                by_hand=block.by_hand,
            )
        )
    return BlocksResponse(blocks=found)


@router.post("/blocks", status_code=201, response_model=StoredResponse)
def post_block(
    body: NewBlock, session: SessionDep, engine: EngineDep, zone: ZoneDep
) -> StoredResponse | JSONResponse:
    try:
        stored = manual.add_block(
            session,
            body.minutes,
            off_task_minutes=body.off_task_minutes,
            day=body.day,
            end=body.time,
            zone=zone,
        )
    except manual.InvalidBlock as refused:
        # First: the refused write still holds the write lock.
        session.rollback()
        return _refused(refused)
    guarded_commit(session)
    # Recorded as a stop is: after the commit, and a lost entry fails nothing.
    record(
        engine,
        "work_run",
        occurred_at=stored.started_at,
        item=("work_run", str(stored.run_id)),
        duration_seconds=stored.recorded_seconds,
        zone=zone,
    )
    return StoredResponse(id=stored.run_id)


def _moment(body: MomentBody | None) -> manual.Moment | None:
    return None if body is None else manual.Moment(body.day, body.time)


@router.post("/blocks/{block_id}", response_model=StoredResponse)
def post_block_change(
    block_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    body: BlockChange,
    session: SessionDep,
    zone: ZoneDep,
) -> StoredResponse | JSONResponse:
    try:
        stored = manual.correct_block(
            session,
            block_id,
            start=_moment(body.start),
            end=_moment(body.end),
            off_task_minutes=body.off_task_minutes,
            zone=zone,
        )
    except manual.InvalidBlock as refused:
        session.rollback()
        return _refused(refused)
    except manual.BlockNotFound:
        session.rollback()
        return not_found("There is no such finished block.")
    if stored.changed:
        # In the same commit, so the history can't keep the old length.
        correct_work_run(
            session,
            stored.run_id,
            occurred_at=stored.started_at,
            duration_seconds=stored.recorded_seconds,
            zone=zone,
        )
    guarded_commit(session)
    return StoredResponse(id=stored.run_id)
