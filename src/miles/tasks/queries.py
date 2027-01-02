"""The read side of the tasks service: the views, their counts and the tag names.

Every function takes the caller's session and writes nothing. Where dates matter
it takes ``today``; nothing here reads the time. Results are frozen dataclasses,
not table models.

A task with ``place`` of ``checklist`` is in no view and no count.

A parent's own due date, deadline type, rough length, tags and block are stored
and reported, but no view, filter, sort or count here uses them.

The number of queries never depends on the number of rows.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlmodel import Session, and_, col, or_, select

from miles.db.tasks import Tag, Task, TaskList, TaskPlace, TaskStatus, TaskTag
from miles.tasks.errors import TaskError


class StatusFilter(StrEnum):
    """Which tasks a list view shows, by status."""

    OPEN = "open"
    DONE = "done"
    ALL = "all"


class Sort(StrEnum):
    """The order of a list view."""

    MANUAL = "manual"
    DUE = "due"
    CREATED = "created"
    TITLE = "title"


class Source(StrEnum):
    """Where an item of the due view comes from."""

    INBOX = "inbox"
    RECURRING = "recurring"


@dataclass(frozen=True)
class TaskView:
    """A task as stored, with its tags and its subtasks in order."""

    id: int
    title: str
    notes: str
    status: str
    completed_at: datetime | None
    created_at: datetime
    place: str
    list_id: int | None
    parent_id: int | None
    position: int | None
    due_date: date | None
    deadline_type: str | None
    rough_minutes: int | None
    blocked_reason: str | None
    # The name of the unavailable tag, when that is the reason.
    blocked_tag: str | None
    recur_unit: str | None
    recur_interval: int | None
    recur_anchor: date | None
    overdue_policy: str | None
    overdue_gear_max: int | None
    tags: tuple[str, ...]
    subtasks: tuple[TaskView, ...]

    @property
    def is_unit(self) -> bool:
        """Whether the task is work of its own: it has no subtasks."""
        return not self.subtasks

    @property
    def is_blocked(self) -> bool:
        """Whether this is an open unit task with a stored block.

        A done task is never blocked and a parent's block is ignored, although
        ``blocked_reason`` and ``blocked_tag`` still report what is stored.
        """
        return (
            self.is_unit
            and self.status == TaskStatus.OPEN
            and self.blocked_reason is not None
        )

    @property
    def effective_due_date(self) -> date | None:
        """A unit task's due date, or a parent's earliest among open subtasks."""
        if self.is_unit:
            return self.due_date
        return min(
            (
                subtask.due_date
                for subtask in self.subtasks
                if subtask.status == TaskStatus.OPEN and subtask.due_date is not None
            ),
            default=None,
        )


@dataclass(frozen=True)
class DueItem:
    """One item of the due view. ``due_date`` is the effective one."""

    task: TaskView
    due_date: date
    source: Source


@dataclass(frozen=True)
class ListSummary:
    """A list with its counts of open top-level tasks and open unit tasks."""

    id: int
    name: str
    position: int
    open_count: int
    open_unit_count: int


@dataclass(frozen=True)
class Overview:
    """The counts of the Tasks section, with the lists in order."""

    inbox_open_count: int
    due_count: int
    recurring_count: int
    lists: tuple[ListSummary, ...]


def _view(
    task: Task, tags: dict[int, str], subtasks: Iterable[TaskView] = ()
) -> TaskView:
    """``task`` as plain data. ``tags`` are its own, by tag id, in name order."""
    return TaskView(
        id=task.id,
        title=task.title,
        notes=task.notes,
        status=task.status,
        completed_at=task.completed_at,
        created_at=task.created_at,
        place=task.place,
        list_id=task.list_id,
        parent_id=task.parent_id,
        position=task.position,
        due_date=task.due_date,
        deadline_type=task.deadline_type,
        rough_minutes=task.rough_minutes,
        blocked_reason=task.blocked_reason,
        blocked_tag=tags.get(task.blocked_tag_id),
        recur_unit=task.recur_unit,
        recur_interval=task.recur_interval,
        recur_anchor=task.recur_anchor,
        overdue_policy=task.overdue_policy,
        overdue_gear_max=task.overdue_gear_max,
        tags=tuple(tags.values()),
        subtasks=tuple(subtasks),
    )


def _load(session: Session, *conditions: Any) -> list[TaskView]:
    """The tasks matching ``conditions`` by position, with subtasks and tags.

    Three queries: the tasks, all their subtasks, and the tags of both.
    """
    order = (col(Task.position), col(Task.id))
    ids = select(Task.id).where(*conditions)
    rows = session.exec(select(Task).where(*conditions).order_by(*order)).all()
    children = select(Task).where(col(Task.parent_id).in_(ids)).order_by(*order)
    child_ids = select(Task.id).where(col(Task.parent_id).in_(ids))
    links = (
        select(TaskTag.task_id, Tag.id, Tag.name)
        .join(Tag)
        .where(or_(col(TaskTag.task_id).in_(ids), col(TaskTag.task_id).in_(child_ids)))
        .order_by(col(Tag.name))
    )
    tags: defaultdict[int, dict[int, str]] = defaultdict(dict)
    for task_id, tag_id, name in session.exec(links):
        tags[task_id][tag_id] = name
    subtasks: defaultdict[int, list[TaskView]] = defaultdict(list)
    for task in session.exec(children):
        subtasks[task.parent_id].append(_view(task, tags[task.id]))
    return [_view(task, tags[task.id], subtasks[task.id]) for task in rows]


def _units_of(task: TaskView) -> tuple[TaskView, ...]:
    """The task itself, or a parent's subtasks."""
    return (task,) if task.is_unit else task.subtasks


def _sorted(tasks: list[TaskView], sort: str) -> list[TaskView]:
    """``tasks``, which arrive in manual order, in the order ``sort`` asks for."""
    if sort == Sort.DUE:
        return sorted(
            tasks,
            key=lambda task: (
                task.effective_due_date is None,
                task.effective_due_date or date.max,
            ),
        )
    if sort == Sort.CREATED:
        return sorted(tasks, key=lambda task: (task.created_at, task.id), reverse=True)
    if sort == Sort.TITLE:
        return sorted(tasks, key=lambda task: task.title.casefold())
    return tasks


def _list_view(
    session: Session,
    conditions: tuple[Any, ...],
    status: str,
    tag: str | None,
    blocked: bool | None,
    sort: str,
) -> list[TaskView]:
    """The top-level tasks matching ``conditions``, filtered and sorted.

    A parent passes the tag or blocked filter when any of its subtasks does. With
    both filters, they need not be the same subtask.
    """
    if status not in [choice.value for choice in StatusFilter]:
        raise TaskError(422, "validation_failed", "A status is open, done or all.")
    if sort not in [choice.value for choice in Sort]:
        raise TaskError(
            422, "validation_failed", "Sort by manual, due, created or title."
        )
    if status != StatusFilter.ALL:
        conditions = (*conditions, col(Task.status) == str(status))
    tasks = _load(session, *conditions)
    if tag is not None:
        name = tag.strip().lower()
        tasks = [
            task for task in tasks if any(name in unit.tags for unit in _units_of(task))
        ]
    if blocked is not None:
        tasks = [
            task
            for task in tasks
            if any(unit.is_blocked == blocked for unit in _units_of(task))
        ]
    return _sorted(tasks, sort)


def _in_inbox() -> Any:
    return col(Task.place) == TaskPlace.INBOX.value


def _in_list(session: Session, list_id: int) -> Any:
    """The condition for the top-level tasks of a list that exists."""
    if session.get(TaskList, list_id) is None:
        raise TaskError(404, "not_found", "That list no longer exists.")
    # ``place`` is the first column of the index, so without it this is a scan.
    return and_(col(Task.place) == TaskPlace.LIST.value, col(Task.list_id) == list_id)


def inbox_tasks(
    session: Session,
    *,
    status: str = StatusFilter.OPEN,
    tag: str | None = None,
    blocked: bool | None = None,
    sort: str = Sort.MANUAL,
) -> list[TaskView]:
    """The inbox. The filters and sort apply to top-level tasks only."""
    return _list_view(session, (_in_inbox(),), status, tag, blocked, sort)


def list_tasks(
    session: Session,
    list_id: int,
    *,
    status: str = StatusFilter.OPEN,
    tag: str | None = None,
    blocked: bool | None = None,
    sort: str = Sort.MANUAL,
) -> list[TaskView]:
    """One list. The filters and sort apply to top-level tasks only."""
    condition = _in_list(session, list_id)
    return _list_view(session, (condition,), status, tag, blocked, sort)


def recurring_tasks(session: Session) -> list[TaskView]:
    """Every recurring task, by due date and then id."""
    tasks = _load(session, col(Task.place) == TaskPlace.RECURRING.value)
    return sorted(tasks, key=lambda task: (task.due_date, task.id))


def _due(
    inbox: list[TaskView], recurring: list[TaskView], today: date
) -> list[DueItem]:
    sources = ((Source.INBOX, inbox), (Source.RECURRING, recurring))
    items = [
        DueItem(task, task.effective_due_date, source)
        for source, tasks in sources
        for task in tasks
        if task.status == TaskStatus.OPEN
        and task.effective_due_date is not None
        and task.effective_due_date <= today
    ]
    return sorted(items, key=lambda item: (item.due_date, item.task.id))


def due_view(session: Session, today: date) -> list[DueItem]:
    """Open inbox and recurring items due on or before ``today``, oldest first.

    Blocked and "low gears" items are included. Tasks in named lists never are.
    """
    inbox = inbox_tasks(session)
    return _due(inbox, recurring_tasks(session), today)


def _open_units(tasks: Iterable[TaskView]) -> list[TaskView]:
    return [
        unit
        for task in tasks
        for unit in _units_of(task)
        if unit.status == TaskStatus.OPEN
    ]


def unit_tasks(session: Session, list_id: int) -> list[TaskView]:
    """A list's open unit tasks in waterfall order, blocked ones in their place.

    A parent gives its open subtasks and never itself.
    """
    return _open_units(_load(session, _in_list(session, list_id)))


def overview(session: Session, today: date) -> Overview:
    """The counts of the inbox, the due view, recurring tasks and each list."""
    inbox = inbox_tasks(session)
    recurring = recurring_tasks(session)
    listed: defaultdict[int, list[TaskView]] = defaultdict(list)
    for task in _load(
        session,
        col(Task.place) == TaskPlace.LIST.value,
        col(Task.status) == TaskStatus.OPEN.value,
    ):
        listed[task.list_id].append(task)
    lists = session.exec(
        select(TaskList).order_by(col(TaskList.position), col(TaskList.id))
    )
    return Overview(
        inbox_open_count=len(inbox),
        due_count=len(_due(inbox, recurring, today)),
        recurring_count=len(recurring),
        lists=tuple(
            ListSummary(
                id=task_list.id,
                name=task_list.name,
                position=task_list.position,
                open_count=len(listed[task_list.id]),
                open_unit_count=len(_open_units(listed[task_list.id])),
            )
            for task_list in lists
        ),
    )


def tag_names(session: Session) -> list[str]:
    """Every tag name, in order."""
    return list(session.exec(select(Tag.name).order_by(col(Tag.name))))
