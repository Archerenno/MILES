"""``/api/parking``: parking a task and the flow block.

A task's name and reason are personal. They travel only in JSON bodies, never in
a URL, log line or error. The rules are in ``miles.timer.parking``; the routes
commit, then record what happened.
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine

from miles.activity.recorder import record
from miles.api.activity import ZoneDep
from miles.api.commit import guarded_commit
from miles.api.deps import EngineDep, SessionDep, SettingsDep
from miles.api.errors import (
    VALIDATION_DETAIL,
    VALIDATION_FAILED,
    ErrorItem,
    error_response,
)
from miles.api.timer import EmptyBody, TimerResponse
from miles.timer import parking

router = APIRouter(prefix="/parking")

_REFUSALS = {
    parking.CODE_NEEDS_CHANGE: "You've parked this before. Say what changed.",
    parking.CODE_UNKNOWN_TASK: "That task hasn't been parked, so it can't be dropped.",
    parking.CODE_FLOW_LIMIT: "No flow blocks are left today.",
    parking.CODE_FLOW_RUNNING: "A flow block is already under way.",
    parking.CODE_TIMER_NEEDS_FIX: "The run was left going and must be fixed first.",
}


class ParkBody(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    name: str
    reason: str = ""
    change: str | None = None


class WaitingResponse(BaseModel):
    park_id: int
    name: str
    reason: str
    remaining_seconds: float


class FlowResponse(BaseModel):
    block_id: int
    remaining_seconds: float
    counting: bool


class ParkingResponse(BaseModel):
    debt_seconds: int
    price_seconds: int
    tasks: list[str]
    waiting: list[WaitingResponse]
    counting: bool
    flow: FlowResponse | None
    flow_refusal: str | None


def _record_returned(
    engine: Engine, returned: list[parking.Returned], zone: ZoneDep
) -> None:
    for done in returned:
        record(
            engine,
            "task_returned",
            occurred_at=done.returned_at,
            item=("park", str(done.park_id)),
            duration_seconds=done.seconds,
            zone=zone,
        )


@router.get("")
def get_parking(
    session: SessionDep, engine: EngineDep, settings: SettingsDep, zone: ZoneDep
) -> ParkingResponse:
    status, returned = parking.read_status(session, settings, zone=zone)
    response = ParkingResponse.model_validate(status, from_attributes=True)
    guarded_commit(session)
    _record_returned(engine, returned, zone)
    return response


@router.post("/parks", response_model=ParkingResponse)
def post_park(
    body: ParkBody,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
    zone: ZoneDep,
) -> ParkingResponse | JSONResponse:
    try:
        parked = parking.park(
            session, settings, body.name, body.reason, body.change, zone=zone
        )
    except parking.InvalidParkValue as invalid:
        item = ErrorItem(loc=[invalid.field], msg=str(invalid), type="invalid_park")
        return error_response(422, VALIDATION_FAILED, VALIDATION_DETAIL, [item])
    except parking.ParkingRefused as refused:
        session.rollback()
        return error_response(409, refused.code, _REFUSALS[refused.code])
    status, returned = parking.read_status(session, settings, zone=zone)
    response = ParkingResponse.model_validate(status, from_attributes=True)
    guarded_commit(session)
    _record_returned(engine, parked.returned + returned, zone)
    record(
        engine,
        "task_dropped" if parked.dropped else "task_parked",
        item=("park", str(parked.park_id)),
        zone=zone,
    )
    return response


@router.post("/flow-blocks", response_model=TimerResponse)
def post_flow_block(
    body: EmptyBody,
    session: SessionDep,
    engine: EngineDep,
    settings: SettingsDep,
    zone: ZoneDep,
) -> TimerResponse | JSONResponse:
    """Start a flow block, and the timer if it is idle. Answers with the timer."""
    try:
        state, block_id = parking.start_flow_block(session, settings, zone=zone)
    except parking.ParkingRefused as refused:
        session.rollback()
        return error_response(409, refused.code, _REFUSALS[refused.code])
    guarded_commit(session)
    record(
        engine,
        "flow_block",
        item=("flow_block", str(block_id)),
        duration_seconds=settings.flow_block_minutes * 60,
        zone=zone,
    )
    return TimerResponse.model_validate(state, from_attributes=True)
