"""The only code that writes ``position``.

A position orders the rows of one container, densely from 0, with no unique
constraint behind it. Every change here renumbers each container it touches to
0..n-1, which also repairs a gap or a duplicate, and writes only the rows whose
number changes. ``tests/test_tasks_position_guard.py`` stops other code in
``src/`` from writing a position.

Every function takes the caller's session, flushes and never commits.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlmodel import Session, col, select

from miles.db.checklists import (
    ChecklistItem,
    ChecklistOccurrenceTask,
    ChecklistSection,
)
from miles.db.tasks import Task, TaskList, TaskPlace
from miles.tasks.errors import TaskError


@dataclass(frozen=True)
class Container:
    """The rows of ``model`` that are ordered together.

    ``values`` are the column values every member has. They select the members,
    and a row that joins the container is given them, so they must name every
    column that another container could have left set.
    """

    model: type[Any]
    values: Mapping[str, Any]


def all_lists() -> Container:
    """The lists themselves."""
    return Container(TaskList, {})


def inbox() -> Container:
    """The top-level tasks of the inbox."""
    return Container(
        Task, {"place": TaskPlace.INBOX.value, "list_id": None, "parent_id": None}
    )


def in_list(list_id: int) -> Container:
    """The top-level tasks of one list."""
    return Container(
        Task, {"place": TaskPlace.LIST.value, "list_id": list_id, "parent_id": None}
    )


def under_parent(parent_id: int) -> Container:
    """The subtasks of one parent."""
    return Container(
        Task,
        {"place": TaskPlace.SUBTASK.value, "list_id": None, "parent_id": parent_id},
    )


def sections_of(template_id: int) -> Container:
    """The sections of one checklist template."""
    return Container(ChecklistSection, {"template_id": template_id})


def items_of(section_id: int) -> Container:
    """The items of one checklist section."""
    return Container(ChecklistItem, {"section_id": section_id})


def links_of(occurrence_id: int) -> Container:
    """The task links of one checklist occurrence."""
    return Container(ChecklistOccurrenceTask, {"occurrence_id": occurrence_id})


def members(session: Session, container: Container) -> list[Any]:
    """The container's rows in order, as the database holds them."""
    model = container.model
    query = select(model).where(
        *(
            col(getattr(model, name)).is_(None)
            if value is None
            else col(getattr(model, name)) == value
            for name, value in container.values.items()
        )
    )
    query = query.order_by(col(model.position), col(model.id))
    return list(session.exec(query.execution_options(populate_existing=True)))


def _renumber(session: Session, rows: list[Any]) -> None:
    for position, row in enumerate(rows):
        if row.position != position:
            row.position = position
            session.add(row)


def _set(row: Any, values: Mapping[str, Any]) -> None:
    for name, value in values.items():
        setattr(row, name, value)


def append(
    session: Session,
    container: Container,
    row: Any,
    values: Mapping[str, Any] | None = None,
) -> None:
    """Add a row that is new, or has no position, at the end of ``container``.

    ``values`` are other columns to change in the same write.
    """
    rows = members(session, container)
    # Only now: reading the members flushes, and a half-changed row is refused.
    _set(row, {**container.values, **(values or {})})
    # A new row needs a number before its first flush.
    row.position = len(rows)
    session.add(row)
    _renumber(session, [*rows, row])
    session.flush()


def append_all(session: Session, container: Container, new: list[Any]) -> None:
    """Add rows that are new at the end of ``container``, in the order given."""
    rows = members(session, container)
    for row in new:
        _set(row, container.values)
    # Numbers every new row, which has no position yet.
    _renumber(session, [*rows, *new])
    session.flush()


def remove(session: Session, container: Container, row: Any) -> None:
    """Delete ``row`` from the database and close the gap it leaves."""
    session.delete(row)
    session.flush()
    _renumber(session, members(session, container))
    session.flush()


def detach(
    session: Session, source: Container, row: Any, values: Mapping[str, Any]
) -> None:
    """Take ``row`` out of ``source`` without deleting it, and close the gap.

    ``values`` are the columns that put the row where it has no position.
    """
    rows = members(session, source)
    _set(row, values)
    row.position = None
    session.add(row)
    _renumber(session, [other for other in rows if other.id != row.id])
    session.flush()


def move(
    session: Session,
    source: Container,
    destination: Container,
    row: Any,
    before_id: int | None,
) -> None:
    """Move ``row`` from ``source`` to directly before ``before_id``.

    ``None`` means the end. If ``before_id`` isn't in ``destination``, raises
    ``TaskError`` 409 ``stale_order`` and changes nothing.
    """
    old = members(session, source)
    new = old if source == destination else members(session, destination)
    others = [other for other in new if other.id != row.id]
    if before_id is None:
        index = len(others)
    elif before_id == row.id and source == destination:
        index = [other.id for other in new].index(row.id)
    else:
        ids = [other.id for other in others]
        if before_id not in ids:
            raise TaskError(
                409, "stale_order", "The order has changed. Reload and try again."
            )
        index = ids.index(before_id)
    if source != destination:
        _set(row, destination.values)
        session.add(row)
        _renumber(session, [other for other in old if other.id != row.id])
    _renumber(session, [*others[:index], row, *others[index:]])
    session.flush()
