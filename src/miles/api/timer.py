"""The focus timer over HTTP: ``/api/timer``.

Run times are personal. No URL, log line or error holds one; they travel only in
answer bodies.
"""

from collections.abc import Callable
from datetime import datetime, tzinfo
from typing import Annotated, Literal

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine
from sqlmodel import Session

from miles.activity.recorder import record
from miles.api.activity import ZoneDep
from miles.api.commit import guarded_commit
from miles.api.deps import EngineDep, SessionDep
from miles.api.errors import error_response
from miles.db import base
from miles.timer import rules, runs
from miles.timer.errors import (
    CODE_ALREADY_PAUSED,
    CODE_ALREADY_RUNNING,
    CODE_NEEDS_FIX,
    CODE_NOT_FLAGGED,
    CODE_NOT_PAUSED,
    CODE_NOT_RUNNING,
    TimerRefused,
)

router = APIRouter(prefix="/timer")

_REFUSALS = {
    CODE_NOT_RUNNING: "The timer isn't running.",
    CODE_ALREADY_RUNNING: "The timer is already running.",
    CODE_ALREADY_PAUSED: "The timer is already paused.",
    CODE_NOT_PAUSED: "The timer isn't paused.",
    CODE_NEEDS_FIX: "The run was left going and must be fixed first.",
    CODE_NOT_FLAGGED: "The run doesn't need fixing.",
}


class TimerResponse(BaseModel):
    """The timer as at ``as_of``, the server's time. Null where it doesn't apply."""

    state: str
    as_of: datetime
    run_id: int | None
    started_at: datetime | None
    pause_kind: str | None
    stretch_started_at: datetime | None
    on_task_seconds: int | None
    interval_seconds: int | None
    warn_in_seconds: float | None
    """Seconds from ``as_of`` until the warning is due, 0 or less once it is."""
    flag_in_seconds: float | None
    """Seconds from ``as_of`` until the run is flagged, which is below 0."""
    fix_max_minutes: int = rules.FIX_MAX_MINUTES
    """The most minutes a fix accepts, so that the UI holds no copy of it."""


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmptyBody(_Body):
    pass


class PauseBody(_Body):
    kind: Literal["needs", "off_task"]


class FixBody(_Body):
    minutes: Annotated[int, Field(strict=True, ge=0, le=rules.FIX_MAX_MINUTES)]


def _response(state: runs.TimerState) -> TimerResponse:
    return TimerResponse.model_validate(state, from_attributes=True)


def _refused(session: Session, refused: TimerRefused) -> JSONResponse:
    # First: the refused action still holds the write lock.
    session.rollback()
    return error_response(409, refused.code, _REFUSALS[refused.code])


def _change(
    session: Session, action: Callable[[Session], runs.TimerState]
) -> TimerResponse | JSONResponse:
    """Do an action that leaves the run open, and commit it."""
    try:
        state = action(session)
    except TimerRefused as refused:
        return _refused(session, refused)
    guarded_commit(session)
    return _response(state)


def _close(
    session: Session,
    engine: Engine,
    zone: tzinfo | None,
    action: Callable[[Session], runs.FinishedRun],
) -> TimerResponse | JSONResponse:
    """Do an action that ends the run, commit it, then record the run."""
    try:
        finished = action(session)
    except TimerRefused as refused:
        return _refused(session, refused)
    guarded_commit(session)
    # After the commit, and it never raises: a lost entry doesn't fail the action.
    record(
        engine,
        "work_run",
        occurred_at=finished.started_at,
        item=("work_run", str(finished.run_id)),
        duration_seconds=finished.on_task_seconds,
        zone=zone,
    )
    # Not read again: a failed read would report a stored action as failed.
    return _response(runs.TimerState(state=runs.IDLE, as_of=base.utc_now()))


@router.get("")
def get_timer(session: SessionDep) -> TimerResponse:
    return _response(runs.read_state(session))


@router.post("/start", response_model=TimerResponse)
def post_start(body: EmptyBody, session: SessionDep) -> TimerResponse | JSONResponse:
    return _change(session, runs.start)


@router.post("/pause", response_model=TimerResponse)
def post_pause(body: PauseBody, session: SessionDep) -> TimerResponse | JSONResponse:
    return _change(session, lambda s: runs.pause(s, body.kind))


@router.post("/resume", response_model=TimerResponse)
def post_resume(body: EmptyBody, session: SessionDep) -> TimerResponse | JSONResponse:
    return _change(session, runs.resume)


@router.post("/stop", response_model=TimerResponse)
def post_stop(
    body: EmptyBody, session: SessionDep, engine: EngineDep, zone: ZoneDep
) -> TimerResponse | JSONResponse:
    return _close(session, engine, zone, runs.stop)


@router.post("/fix", response_model=TimerResponse)
def post_fix(
    body: FixBody, session: SessionDep, engine: EngineDep, zone: ZoneDep
) -> TimerResponse | JSONResponse:
    return _close(session, engine, zone, lambda s: runs.fix(s, body.minutes))
