"""Systems, sub-systems, primitives, archiving and the active time system.

Every function takes the caller's session. A change sends its statements but never
commits; after an error the caller rolls back or closes the session at once,
because it may hold SQLite's write lock.

A change to a system is one conditional ``UPDATE`` on ``system.version``. A
change to a primitive is one on ``definition_version``, and a state action one on
``state_version``. Stored JSON is replaced, never changed in place. No row is ever
deleted.
"""

from collections.abc import Callable
from typing import Any

from pydantic import ValidationError
from sqlalchemy import ColumnElement, exists, update
from sqlalchemy.orm import aliased
from sqlmodel import Session, col, select

from miles.db import base
from miles.db.systems import ActiveSystem
from miles.db.systems import System as SystemRow
from miles.db.systems import SystemPrimitive as PrimitiveRow
from miles.systems import errors, rotation
from miles.systems.definitions import Definition, Strict
from miles.systems.errors import FieldError
from miles.systems.ids import new_uid
from miles.systems.kinds import KINDS, Kind
from miles.systems.models import Primitive, System

NAME_MAX = 120
DESCRIPTION_MAX = 2000
NOTES_MAX = 2000
# The table allows only this id, so the pointer's row is changed, never remade.
_POINTER_ID = 1


def list_systems(session: Session, *, include_archived: bool = False) -> list[System]:
    """Every system and sub-system, oldest first.

    Without ``include_archived``, an archived system is left out, and so are the
    sub-systems of an archived one.
    """
    active_id = get_active_system_id(session)
    query = select(SystemRow).order_by(col(SystemRow.id))
    rows = session.exec(query.execution_options(populate_existing=True)).all()
    if not include_archived:
        hidden = {row.id for row in rows if row.archived_at is not None}
        rows = [r for r in rows if r.id not in hidden and r.parent_id not in hidden]
    return [_system(row, active_id) for row in rows]


def get_system(session: Session, system_id: int) -> System:
    """One system or sub-system, archived or not."""
    return _system(_row(session, system_id), get_active_system_id(session))


def list_sub_systems(
    session: Session, system_id: int, *, include_archived: bool = False
) -> list[System]:
    """The sub-systems of a system, filtered as :func:`list_systems` does."""
    return [
        system
        for system in list_systems(session, include_archived=include_archived)
        if system.parent_id == system_id
    ]


def create_system(
    session: Session,
    name: str,
    description: str = "",
    parent_id: int | None = None,
) -> System:
    """Add a system, or a sub-system of a top-level one."""
    name, description = _clean(name, description)
    if parent_id is not None:
        _lock(session)
        parent = _row(session, parent_id)
        if parent.parent_id is not None:
            raise errors.not_top_level()
        if parent.archived_at is not None:
            raise errors.archived()
    row = SystemRow(
        uid=new_uid(), parent_id=parent_id, name=name, description=description
    )
    session.add(row)
    session.flush()
    return _system(row, get_active_system_id(session))


def update_system(
    session: Session,
    system_id: int,
    expected_version: int,
    name: str,
    description: str,
) -> System:
    """Replace a system's name and description. Its parent can't change."""
    name, description = _clean(name, description)
    return _compare_and_set(
        session,
        system_id,
        expected_version,
        {"name": name, "description": description},
        *_not_archived(),
    )


def archive_system(session: Session, system_id: int, expected_version: int) -> System:
    """Archive a system. Its sub-systems are hidden with it, and keep their own flag."""
    return _compare_and_set(
        session,
        system_id,
        expected_version,
        {"archived_at": base.utc_now()},
        *_not_archived(),
        ~exists().where(col(ActiveSystem.system_id) == system_id),
    )


def unarchive_system(session: Session, system_id: int, expected_version: int) -> System:
    """Clear a system's own archive time. An archived parent still hides it."""
    return _compare_and_set(session, system_id, expected_version, {"archived_at": None})


def get_active_system_id(session: Session) -> int | None:
    """The active time system's id, or ``None``."""
    pointer = session.get(ActiveSystem, _POINTER_ID, populate_existing=True)
    return None if pointer is None else pointer.system_id


def set_active_system(session: Session, system_id: int | None) -> int | None:
    """Point at a top-level system that isn't archived, or at nothing."""
    _lock(session)
    if system_id is not None:
        row = _row(session, system_id)
        if row.parent_id is not None:
            raise errors.not_top_level()
        if row.archived_at is not None:
            raise errors.archived()
    pointer = session.get(ActiveSystem, _POINTER_ID, populate_existing=True)
    if pointer is None:
        if system_id is None:
            return None
        pointer = ActiveSystem(id=_POINTER_ID)
    pointer.system_id = system_id
    session.add(pointer)
    session.flush()
    return system_id


def list_primitives(
    session: Session, system_id: int, *, include_archived: bool = False
) -> list[Primitive]:
    """A system's primitives, oldest first.

    Without ``include_archived``, an archived primitive is left out, and so is
    every primitive of an archived system.
    """
    _row(session, system_id)
    query = (
        select(PrimitiveRow)
        .where(col(PrimitiveRow.system_id) == system_id)
        .order_by(col(PrimitiveRow.id))
    )
    if not include_archived:
        query = query.where(col(PrimitiveRow.archived_at).is_(None), _system_is_live())
    rows = session.exec(query.execution_options(populate_existing=True)).all()
    return [_primitive(row) for row in rows]


def get_primitive(session: Session, primitive_id: int) -> Primitive:
    """One primitive, archived or not."""
    return _primitive(_primitive_row(session, primitive_id))


def create_primitive(
    session: Session,
    system_id: int,
    name: str,
    definition: Definition,
    notes: str = "",
) -> Primitive:
    """Add a primitive to a system or sub-system, with its kind's first state."""
    name, notes = _clean(name, notes, "notes", NOTES_MAX)
    _lock(session)
    system = _row(session, system_id)
    if system.archived_at is not None or (
        system.parent_id is not None
        and _row(session, system.parent_id).archived_at is not None
    ):
        raise errors.archived()
    kind = KINDS[definition.kind]
    row = PrimitiveRow(
        uid=new_uid(),
        system_id=system_id,
        kind=definition.kind,
        schema_version=definition.schema_version,
        name=name,
        notes=notes,
        definition=definition.model_dump(mode="json"),
        state=kind.initial_state(definition).model_dump(mode="json"),
    )
    session.add(row)
    session.flush()
    return _primitive(row)


def update_primitive(
    session: Session,
    primitive_id: int,
    expected_definition_version: int,
    name: str,
    notes: str,
    definition: Definition,
) -> Primitive:
    """Replace a primitive's name, notes and definition. Its kind can't change.

    If the new definition moves the state, the state is replaced in the same
    update and both versions are raised. Otherwise ``state_version`` stays, so a
    state change doesn't make an open edit stale.
    """
    name, notes = _clean(name, notes, "notes", NOTES_MAX)
    # Held from here, so the state read below is the one the update replaces.
    _lock(session)
    row = _primitive_row(session, primitive_id)
    values: dict[str, Any] = {
        "name": name,
        "notes": notes,
        "definition": definition.model_dump(mode="json"),
        "schema_version": definition.schema_version,
    }
    rules = [
        col(PrimitiveRow.archived_at).is_(None),
        _system_is_live(),
        col(PrimitiveRow.kind) == definition.kind,
    ]
    # A stale or wrong-kind edit is refused by the update, whatever the state.
    if (
        row.definition_version == expected_definition_version
        and row.kind == definition.kind
    ):
        kind, old_definition, old_state = _stored(row)
        state = kind.adjust_state(old_definition, definition, old_state)
        if state != old_state:
            values["state"] = state.model_dump(mode="json")
            values["state_version"] = col(PrimitiveRow.state_version) + 1
            rules.append(col(PrimitiveRow.state_version) == row.state_version)
    return _set_primitive(
        session, primitive_id, expected_definition_version, values, *rules
    )


def archive_primitive(
    session: Session, primitive_id: int, expected_definition_version: int
) -> Primitive:
    """Archive a primitive."""
    return _set_primitive(
        session,
        primitive_id,
        expected_definition_version,
        {"archived_at": base.utc_now()},
        col(PrimitiveRow.archived_at).is_(None),
        _system_is_live(),
    )


def unarchive_primitive(
    session: Session, primitive_id: int, expected_definition_version: int
) -> Primitive:
    """Clear a primitive's own archive time. An archived system still hides it."""
    return _set_primitive(
        session,
        primitive_id,
        expected_definition_version,
        {"archived_at": None},
    )


def advance_rotation(
    session: Session, primitive_id: int, expected_state_version: int
) -> tuple[Primitive, rotation.Advanced]:
    """Record that a rotation's next item was done."""
    return _change_state(
        session, primitive_id, expected_state_version, "rotation", rotation.advance
    )


def skip_rotation(
    session: Session, primitive_id: int, expected_state_version: int
) -> tuple[Primitive, rotation.Skipped]:
    """Pass over the item at a rotation's cursor."""
    return _change_state(
        session, primitive_id, expected_state_version, "rotation", rotation.skip
    )


def _change_state[Result](
    session: Session,
    primitive_id: int,
    expected_state_version: int,
    kind_name: str,
    transition: Callable[[Any, Any], tuple[Strict, Result]],
) -> tuple[Primitive, Result]:
    """Apply one kind's pure ``transition``, only at ``expected_state_version``.

    The version is raised even when the state comes out the same, so a repeated
    request is refused. ``definition_version`` stays.
    """
    # Held from here: an edit can change the definition without the state version.
    _lock(session)
    row = _primitive_row(session, primitive_id)
    if row.state_version != expected_state_version:
        raise errors.stale_write()
    if _is_archived(session, row):
        raise errors.primitive_archived()
    if row.kind != kind_name:
        raise errors.wrong_kind_for_action()
    _, definition, old_state = _stored(row)
    state, outcome = transition(definition, old_state)
    result = session.exec(
        update(PrimitiveRow)
        .where(
            col(PrimitiveRow.id) == primitive_id,
            col(PrimitiveRow.state_version) == expected_state_version,
        )
        .values(
            state=state.model_dump(mode="json"),
            state_version=col(PrimitiveRow.state_version) + 1,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise errors.stale_write()
    return get_primitive(session, primitive_id), outcome


def _clean(
    name: str,
    text: str,
    text_field: str = "description",
    text_max: int = DESCRIPTION_MAX,
) -> tuple[str, str]:
    """The name trimmed, and the other text, if both can be stored."""
    name = name.strip()
    problems = []
    if not name:
        problems.append(FieldError(("name",), "Enter a name.", "name_empty"))
    for field, value, limit in (
        ("name", name, NAME_MAX),
        (text_field, text, text_max),
    ):
        if len(value) > limit:
            msg = f"Use {limit} characters or fewer."
            problems.append(FieldError((field,), msg, f"{field}_too_long"))
        # SQLite's length() stops at NUL, and half a surrogate pair can't be stored.
        if any(char == "\0" or "\ud800" <= char <= "\udfff" for char in value):
            msg = "The text holds a broken character."
            problems.append(FieldError((field,), msg, "broken_character"))
    if problems:
        raise errors.validation_failed(problems)
    return name, text


def _system(row: SystemRow, active_id: int | None) -> System:
    return System.model_validate(row.model_dump() | {"is_active": row.id == active_id})


def _row(session: Session, system_id: int) -> SystemRow:
    row = session.get(SystemRow, system_id, populate_existing=True)
    if row is None:
        raise errors.not_found()
    return row


def _lock(session: Session) -> None:
    # Changes nothing. SQLite takes the write lock even when no row matches, so
    # what is read next can't change before the caller commits.
    session.exec(
        update(ActiveSystem)
        .values(updated_at=col(ActiveSystem.updated_at))
        .execution_options(synchronize_session=False)
    )


def _not_archived() -> tuple[ColumnElement[bool], ...]:
    """Conditions that hold when neither a system nor its parent is archived."""
    parent = aliased(SystemRow)
    return (
        col(SystemRow.archived_at).is_(None),
        ~exists().where(
            col(parent.id) == col(SystemRow.parent_id),
            col(parent.archived_at).is_not(None),
        ),
    )


def _compare_and_set(
    session: Session,
    system_id: int,
    expected_version: int,
    values: dict[str, Any],
    *rules: ColumnElement[bool],
) -> System:
    """Change one system, only at ``expected_version`` and while ``rules`` hold."""
    result = session.exec(
        update(SystemRow)
        .where(
            col(SystemRow.id) == system_id,
            col(SystemRow.version) == expected_version,
            *rules,
        )
        .values(**values, version=col(SystemRow.version) + 1)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise _refusal(session, system_id, expected_version)
    return get_system(session, system_id)


def _refusal(
    session: Session, system_id: int, expected_version: int
) -> errors.SystemsError:
    """Why the update matched nothing. It still holds the write lock."""
    row = _row(session, system_id)
    if row.version != expected_version:
        return errors.stale_write()
    parent_id = row.parent_id
    if row.archived_at is not None or (
        parent_id is not None and _row(session, parent_id).archived_at is not None
    ):
        return errors.archived()
    return errors.system_is_active()


def _primitive_row(session: Session, primitive_id: int) -> PrimitiveRow:
    row = session.get(PrimitiveRow, primitive_id, populate_existing=True)
    if row is None:
        raise errors.primitive_not_found()
    return row


def _stored(row: PrimitiveRow) -> tuple[Kind, Definition, Strict]:
    """A row's kind, definition and state, checked as they are read."""
    kind = KINDS.get(row.kind)
    if kind is None:
        raise errors.stored_data_invalid()
    # ``from None``: a pydantic error must not travel with ours.
    try:
        definition = kind.definition.model_validate(row.definition)
        state = kind.state.model_validate(row.state)
    except ValidationError:
        raise errors.stored_data_invalid() from None
    if (
        definition.kind != row.kind
        or definition.schema_version != row.schema_version
        or not kind.fits(definition, state)
    ):
        raise errors.stored_data_invalid()
    return kind, definition, state


def _primitive(row: PrimitiveRow) -> Primitive:
    kind, definition, state = _stored(row)
    return Primitive.model_validate(
        row.model_dump(exclude={"schema_version", "definition", "state"})
        | {
            "definition": definition,
            "state": state.model_dump(mode="json"),
            "derived": kind.derived(definition, state),
        }
    )


def _system_is_live() -> ColumnElement[bool]:
    """Holds when neither a primitive's system nor that one's parent is archived."""
    live = select(col(SystemRow.id)).where(*_not_archived())
    return col(PrimitiveRow.system_id).in_(live)


def _set_primitive(
    session: Session,
    primitive_id: int,
    expected_definition_version: int,
    values: dict[str, Any],
    *rules: ColumnElement[bool],
) -> Primitive:
    """Change one primitive, only at the expected version and while ``rules`` hold."""
    result = session.exec(
        update(PrimitiveRow)
        .where(
            col(PrimitiveRow.id) == primitive_id,
            col(PrimitiveRow.definition_version) == expected_definition_version,
            *rules,
        )
        .values(**values, definition_version=col(PrimitiveRow.definition_version) + 1)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        row = _primitive_row(session, primitive_id)
        if row.definition_version != expected_definition_version:
            raise errors.stale_write()
        if _is_archived(session, row):
            raise errors.primitive_archived()
        raise errors.wrong_kind()
    return get_primitive(session, primitive_id)


def _is_archived(session: Session, row: PrimitiveRow) -> bool:
    """Whether a primitive, its system or that one's parent is archived."""
    system = _row(session, row.system_id)
    parent_id = system.parent_id
    return (
        row.archived_at is not None
        or system.archived_at is not None
        or (parent_id is not None and _row(session, parent_id).archived_at is not None)
    )
