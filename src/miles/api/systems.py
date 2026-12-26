"""``/api/systems``, ``/api/primitives`` and ``/api/active-system``.

Names, descriptions, notes and definitions are personal. They travel only in JSON
bodies, and a URL carries only ids and ``include_archived``. Routes only call the
service and commit; a refusal is a ``SystemsError``, answered by
:mod:`miles.api.errors`.
"""

from typing import Annotated

from fastapi import APIRouter, Path
from pydantic import BaseModel, ConfigDict, Field

from miles.api.commit import guarded_commit
from miles.api.deps import SessionDep
from miles.systems import rotation, service
from miles.systems.kinds import AnyDefinition
from miles.systems.models import Primitive, System

MAX_ID = 2**63 - 1
"""The largest integer SQLite can store."""

router = APIRouter()


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


Id = Annotated[int, Field(strict=True, ge=1, le=MAX_ID)]
SystemId = Annotated[int, Path(ge=1, le=MAX_ID)]
PrimitiveId = Annotated[int, Path(ge=1, le=MAX_ID)]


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


class CreatePrimitiveBody(_Body):
    name: str
    notes: str = ""
    definition: AnyDefinition


class UpdatePrimitiveBody(_Body):
    expected_definition_version: Id
    name: str
    notes: str
    definition: AnyDefinition


class PrimitiveVersionBody(_Body):
    expected_definition_version: Id


class StateVersionBody(_Body):
    expected_state_version: Id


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
    primitives: list[Primitive]
    """Oldest first."""


class AdvanceResponse(BaseModel):
    primitive: Primitive
    result: rotation.Advanced


class SkipResponse(BaseModel):
    primitive: Primitive
    result: rotation.Skipped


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
    primitives = service.list_primitives(
        session, system_id, include_archived=include_archived
    )
    return SystemResponse(system=system, sub_systems=sub_systems, primitives=primitives)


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


@router.post("/systems/{system_id}/primitives", status_code=201)
def post_primitive(
    system_id: SystemId, body: CreatePrimitiveBody, session: SessionDep
) -> Primitive:
    primitive = service.create_primitive(
        session, system_id, body.name, body.definition, body.notes
    )
    guarded_commit(session)
    return primitive


@router.get("/primitives/{primitive_id}")
def get_primitive(primitive_id: PrimitiveId, session: SessionDep) -> Primitive:
    return service.get_primitive(session, primitive_id)


@router.put("/primitives/{primitive_id}")
def put_primitive(
    primitive_id: PrimitiveId, body: UpdatePrimitiveBody, session: SessionDep
) -> Primitive:
    primitive = service.update_primitive(
        session,
        primitive_id,
        body.expected_definition_version,
        body.name,
        body.notes,
        body.definition,
    )
    guarded_commit(session)
    return primitive


@router.post("/primitives/{primitive_id}/archive")
def post_primitive_archive(
    primitive_id: PrimitiveId, body: PrimitiveVersionBody, session: SessionDep
) -> Primitive:
    primitive = service.archive_primitive(
        session, primitive_id, body.expected_definition_version
    )
    guarded_commit(session)
    return primitive


@router.post("/primitives/{primitive_id}/unarchive")
def post_primitive_unarchive(
    primitive_id: PrimitiveId, body: PrimitiveVersionBody, session: SessionDep
) -> Primitive:
    primitive = service.unarchive_primitive(
        session, primitive_id, body.expected_definition_version
    )
    guarded_commit(session)
    return primitive


@router.post("/primitives/{primitive_id}/rotation/advance")
def post_rotation_advance(
    primitive_id: PrimitiveId, body: StateVersionBody, session: SessionDep
) -> AdvanceResponse:
    primitive, result = service.advance_rotation(
        session, primitive_id, body.expected_state_version
    )
    guarded_commit(session)
    return AdvanceResponse(primitive=primitive, result=result)


@router.post("/primitives/{primitive_id}/rotation/skip")
def post_rotation_skip(
    primitive_id: PrimitiveId, body: StateVersionBody, session: SessionDep
) -> SkipResponse:
    primitive, result = service.skip_rotation(
        session, primitive_id, body.expected_state_version
    )
    guarded_commit(session)
    return SkipResponse(primitive=primitive, result=result)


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
