"""Dependencies shared by the API routes."""

from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from datetime import date
from typing import Annotated

import anyio
from fastapi import Depends, Request
from sqlalchemy import Engine
from sqlmodel import Session

from miles.ai.service import AIService
from miles.calendar.service import CalendarService
from miles.config import Settings
from miles.db import iter_session
from miles.tasks.catchup import catch_up
from miles.tasks.runtime import TasksRuntime


def get_engine(request: Request) -> Engine:
    """Return the app's one engine, created when the app started."""
    return request.app.state.engine


EngineDep = Annotated[Engine, Depends(get_engine)]


def get_settings(request: Request) -> Settings:
    """Return the settings the app was built with."""
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_ai_service(request: Request) -> AIService:
    """Return the app's one AI service, built when the app started."""
    return request.app.state.ai_service


AIServiceDep = Annotated[AIService, Depends(get_ai_service)]


def get_calendar_service(request: Request) -> CalendarService:
    """Return the app's one calendar service, built when the app started."""
    return request.app.state.calendar


CalendarDep = Annotated[CalendarService, Depends(get_calendar_service)]


def get_session(engine: EngineDep) -> Iterator[Session]:
    """Yield a session for one request. It never commits by itself."""
    yield from iter_session(engine)


SessionDep = Annotated[Session, Depends(get_session)]


def get_tasks_runtime(request: Request) -> TasksRuntime:
    """Return the app's one tasks runtime, created when the app started."""
    return request.app.state.tasks


TasksRuntimeDep = Annotated[TasksRuntime, Depends(get_tasks_runtime)]


async def hold_tasks_lock(
    runtime: TasksRuntimeDep, session: SessionDep
) -> AsyncIterator[None]:
    """Hold the tasks lock while one request runs.

    It waits on a thread outside the pool that runs routes. Waiting inside that
    pool would let the waiting requests take every thread, so that the request
    holding the lock could never run. What the route didn't commit is rolled
    back before the next request gets the lock.
    """
    held = []

    def take() -> None:
        runtime.lock.acquire()
        held.append(True)

    try:
        await anyio.to_thread.run_sync(take, limiter=anyio.CapacityLimiter(1))
        yield
    finally:
        if held:
            try:
                session.rollback()
            finally:
                runtime.lock.release()


@dataclass(frozen=True)
class TasksRequest:
    """What a tasks or checklists route works with."""

    session: Session
    today: date


def start_tasks_request(
    runtime: TasksRuntimeDep,
    session: SessionDep,
    # "function": released when the route returns, before the answer is sent.
    _lock: Annotated[None, Depends(hold_tasks_lock, scope="function")],
) -> TasksRequest:
    """Bring the tasks up to today and commit that, before the route's own work.

    Every tasks and checklists route takes :data:`TasksDep`, and commits once.
    """
    today = runtime.clock.today()
    catch_up(session, today)
    session.commit()
    return TasksRequest(session, today)


TasksDep = Annotated[TasksRequest, Depends(start_tasks_request)]
