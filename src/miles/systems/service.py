"""Systems, sub-systems, archiving and the active time system.

Every function takes the caller's session. A change sends its statements but never
commits; after an error the caller rolls back or closes the session at once,
because it may hold SQLite's write lock.

A change to a system is one conditional ``UPDATE`` on ``system.version``. No row
is ever deleted.
"""

from typing import Any

from sqlalchemy import ColumnElement, exists, update
from sqlalchemy.orm import aliased
from sqlmodel import Session, col, select

from miles.db import base
from miles.db.systems import ActiveSystem
from miles.db.systems import System as SystemRow
from miles.systems import errors
from miles.systems.errors import FieldError
from miles.systems.ids import new_uid
from miles.systems.models import System

NAME_MAX = 120
DESCRIPTION_MAX = 2000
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


def _clean(name: str, description: str) -> tuple[str, str]:
    """The name trimmed, and the description, if both can be stored."""
    name = name.strip()
    problems = []
    if not name:
        problems.append(FieldError(("name",), "Enter a name.", "name_empty"))
    for field, value, limit in (
        ("name", name, NAME_MAX),
        ("description", description, DESCRIPTION_MAX),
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
    return name, description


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
