"""``/api/systems`` and ``/api/active-system``.

Names and descriptions are personal. They travel only in JSON bodies, and a URL
carries only ids and ``include_archived``. Routes only call the service and
commit; a refusal is a ``SystemsError``, answered by :mod:`miles.api.errors`.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Path
from pydantic import BaseModel, ConfigDict, Field

from miles.api.commit import guarded_commit
from miles.api.deps import SessionDep
from miles.systems import service
from miles.systems.models import System

MAX_ID = 2**63 - 1
"""The largest integer SQLite can store."""

router = APIRouter()


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


Id = Annotated[int, Field(strict=True, ge=1, le=MAX_ID)]
SystemId = Annotated[int, Path(ge=1, le=MAX_ID)]


class CreateBody(_Body):
    name: str
    description: str = ""
    parent_id: Id | None = None


class UpdateBody(_Body):
    expected_version: Id
    name: str
    description: str


class VersionBody(_Body):
    expected_version: Id


class ActiveSystemBody(_Body):
    system_id: Id | None


class ActiveSystemResponse(BaseModel):
    system_id: int | None


class SystemsResponse(BaseModel):
    systems: list[System]
    """Every level, flat, oldest first."""


class SystemResponse(BaseModel):
    system: System
    sub_systems: list[System]
    primitives: list[Any]
    """Always empty until primitives exist."""


@router.get("/systems")
def get_systems(session: SessionDep, include_archived: bool = False) -> SystemsResponse:
    systems = service.list_systems(session, include_archived=include_archived)
    return SystemsResponse(systems=systems)


@router.post("/systems", status_code=201)
def post_system(body: CreateBody, session: SessionDep) -> System:
    system = service.create_system(session, body.name, body.description, body.parent_id)
    guarded_commit(session)
    return system


@router.get("/systems/{system_id}")
def get_system(
    system_id: SystemId, session: SessionDep, include_archived: bool = False
) -> SystemResponse:
    system = service.get_system(session, system_id)
    sub_systems = service.list_sub_systems(
        session, system_id, include_archived=include_archived
    )
    return SystemResponse(system=system, sub_systems=sub_systems, primitives=[])


@router.put("/systems/{system_id}")
def put_system(system_id: SystemId, body: UpdateBody, session: SessionDep) -> System:
    system = service.update_system(
        session, system_id, body.expected_version, body.name, body.description
    )
    guarded_commit(session)
    return system


@router.post("/systems/{system_id}/archive")
def post_archive(system_id: SystemId, body: VersionBody, session: SessionDep) -> System:
    system = service.archive_system(session, system_id, body.expected_version)
    guarded_commit(session)
    return system


@router.post("/systems/{system_id}/unarchive")
def post_unarchive(
    system_id: SystemId, body: VersionBody, session: SessionDep
) -> System:
    system = service.unarchive_system(session, system_id, body.expected_version)
    guarded_commit(session)
    return system


@router.get("/active-system")
def get_active_system(session: SessionDep) -> ActiveSystemResponse:
    return ActiveSystemResponse(system_id=service.get_active_system_id(session))


@router.put("/active-system")
def put_active_system(
    body: ActiveSystemBody, session: SessionDep
) -> ActiveSystemResponse:
    system_id = service.set_active_system(session, body.system_id)
    guarded_commit(session)
    return ActiveSystemResponse(system_id=system_id)
