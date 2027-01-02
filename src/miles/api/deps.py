"""Dependencies shared by the API routes."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine
from sqlmodel import Session

from miles.ai.service import AIService
from miles.calendar.service import CalendarService
from miles.config import Settings
from miles.db import iter_session
from miles.feedback.github import GitHub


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


def get_github(request: Request) -> GitHub:
    """Return the app's way to GitHub, which feedback notes are sent through."""
    return request.app.state.github


GitHubDep = Annotated[GitHub, Depends(get_github)]


def get_session(engine: EngineDep) -> Iterator[Session]:
    """Yield a session for one request. It never commits by itself."""
    yield from iter_session(engine)


SessionDep = Annotated[Session, Depends(get_session)]
