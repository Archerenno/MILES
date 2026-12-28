"""Lists, tasks and tags: what can be done with them, and what is refused.

Table models don't validate, so every length, choice and range is checked here,
for callers with and without HTTP. Refusals are ``TaskError``, raised before
anything changes, with a fixed sentence that quotes no input.

Every function takes the caller's session, flushes and never commits. Positions
are written by ``miles.tasks.ordering`` alone.

A tag exists only while a task has it, and a task is blocked on a tag only while
it has that tag.
"""

from collections.abc import Iterable
from datetime import date
from typing import Any

from sqlmodel import Session, col, or_, select

from miles.db.tasks import (
    BlockedReason,
    DeadlineType,
    Tag,
    Task,
    TaskList,
    TaskPlace,
    TaskStatus,
    TaskTag,
)
from miles.tasks import ordering
from miles.tasks.clock import Clock
from miles.tasks.errors import TaskError

LIST_NAME_MAX = 80
TITLE_MAX = 200
NOTES_MAX = 10_000
ROUGH_MINUTES_MIN = 1
ROUGH_MINUTES_MAX = 1440
DUE_DATE_MIN = date(2000, 1, 1)
DUE_DATE_MAX = date(2100, 12, 31)
TAG_NAME_MAX = 40

# Tells a field that wasn't sent from one sent as ``None``, which clears it.
_UNSET: Any = object()


def _invalid(detail: str) -> TaskError:
    return TaskError(422, "validation_failed", detail)


def _trimmed(value: str, maximum: int, detail: str) -> str:
    value = value.strip()
    if not 1 <= len(value) <= maximum:
        raise _invalid(detail)
    return value


def _get_list(session: Session, list_id: int) -> TaskList:
    task_list = session.get(TaskList, list_id)
    if task_list is None:
        raise TaskError(404, "not_found", "That list no longer exists.")
    return task_list


def _get_task(session: Session, task_id: int) -> Task:
    task = session.get(Task, task_id)
    if task is None:
        raise TaskError(404, "not_found", "That task no longer exists.")
    return task


def _list_name(session: Session, name: str, list_id: int | None = None) -> str:
    """``name`` trimmed, if it is valid and no other list has it in any case."""
    name = _trimmed(name, LIST_NAME_MAX, "A list name needs 1 to 80 characters.")
    # In Python, because SQLite's lower() only folds ASCII.
    for other in session.exec(select(TaskList)):
        if other.id != list_id and other.name.casefold() == name.casefold():
            raise TaskError(
                409, "list_name_taken", "Another list already has that name."
            )
    return name


def _title(title: str | None) -> str:
    return _trimmed(title or "", TITLE_MAX, "A title needs 1 to 200 characters.")


def _notes(notes: str | None) -> str:
    """Notes as typed, with ``None`` as none."""
    notes = notes or ""
    if len(notes) > NOTES_MAX:
        raise _invalid("Notes can have at most 10,000 characters.")
    return notes


def _deadline(
    due_date: date | None, deadline_type: str | None
) -> tuple[date | None, str | None]:
    """The two columns to store. A date without a type is soft."""
    if due_date is None:
        if deadline_type is not None:
            raise _invalid("A deadline type needs a due date.")
        return None, None
    if not DUE_DATE_MIN <= due_date <= DUE_DATE_MAX:
        raise _invalid("A due date must be between 2000 and 2100.")
    if deadline_type is None:
        deadline_type = DeadlineType.SOFT.value
    if deadline_type not in [choice.value for choice in DeadlineType]:
        raise _invalid("A deadline type is hard or soft.")
    return due_date, deadline_type


def _rough_minutes(minutes: int | None) -> int | None:
    if minutes is not None:
        if not ROUGH_MINUTES_MIN <= minutes <= ROUGH_MINUTES_MAX:
            raise _invalid("A rough length is 1 to 1440 minutes.")
    return minutes


def _tag_name(name: str) -> str:
    """``name`` as it is stored: trimmed and in lower case."""
    return _trimmed(name.lower(), TAG_NAME_MAX, "A tag needs 1 to 40 characters.")


def _tag_names(names: Iterable[str] | None) -> set[str]:
    return {_tag_name(name) for name in names or ()}


def _task_tags(session: Session, task_id: int) -> list[tuple[TaskTag, Tag]]:
    query = select(TaskTag, Tag).join(Tag).where(TaskTag.task_id == task_id)
    return list(session.exec(query))


def _delete_unused_tags(session: Session) -> None:
    """Delete every tag that no task has.

    Call it after the tasks have been changed or deleted: the database refuses to
    delete a tag that a task is still blocked on.
    """
    session.flush()
    used = select(TaskTag.tag_id)
    for tag in session.exec(select(Tag).where(col(Tag.id).not_in(used))):
        session.delete(tag)
    session.flush()


def _set_tags(session: Session, task: Task, names: set[str]) -> None:
    """Make ``names``, as ``_tag_names`` returns them, the tags of ``task``."""
    kept = set()
    for link, tag in _task_tags(session, task.id):
        if tag.name in names:
            kept.add(tag.name)
            continue
        if task.blocked_tag_id == tag.id:
            _clear_block(session, task)
        session.delete(link)
    for name in sorted(names - kept):
        tag = session.exec(select(Tag).where(Tag.name == name)).first()
        if tag is None:
            tag = Tag(name=name)
            session.add(tag)
            session.flush()
        session.add(TaskTag(task_id=task.id, tag_id=tag.id))
    _delete_unused_tags(session)


def _clear_block(session: Session, task: Task) -> None:
    task.blocked_reason = None
    task.blocked_tag_id = None
    session.add(task)


def create_list(session: Session, name: str) -> TaskList:
    """A new list, after the others."""
    task_list = TaskList(name=_list_name(session, name))
    ordering.append(session, ordering.all_lists(), task_list)
    return task_list


def rename_list(session: Session, list_id: int, name: str) -> TaskList:
    task_list = _get_list(session, list_id)
    task_list.name = _list_name(session, name, list_id)
    session.add(task_list)
    session.flush()
    return task_list


def move_list(session: Session, list_id: int, before_id: int | None) -> TaskList:
    """Put a list directly before another, or last with ``None``."""
    task_list = _get_list(session, list_id)
    lists = ordering.all_lists()
    ordering.move(session, lists, lists, task_list, before_id)
    return task_list


def delete_list(session: Session, list_id: int) -> int:
    """Delete a list with no open task in it, and its done tasks.

    Returns how many tasks went with it, subtasks of its tasks included.
    """
    task_list = _get_list(session, list_id)
    listed = select(Task.id).where(Task.list_id == list_id)
    tasks = session.exec(
        select(Task).where(
            or_(col(Task.list_id) == list_id, col(Task.parent_id).in_(listed))
        )
    ).all()
    if any(task.status == TaskStatus.OPEN for task in tasks):
        raise TaskError(
            409, "list_not_empty", "Finish or move the list's open tasks first."
        )
    # Deleting a parent takes its subtasks with it, by the database's cascade.
    for task in tasks:
        if task.list_id == list_id:
            session.delete(task)
    # The tasks go first: the database refuses to delete a list that has any.
    session.flush()
    ordering.remove(session, ordering.all_lists(), task_list)
    _delete_unused_tags(session)
    return len(tasks)


def create_inbox_task(
    session: Session,
    title: str,
    *,
    notes: str = "",
    due_date: date | None = None,
    deadline_type: str | None = None,
    rough_minutes: int | None = None,
    tags: Iterable[str] = (),
) -> Task:
    """The one way a top-level task is made: at the end of the inbox."""
    title = _title(title)
    notes = _notes(notes)
    due_date, deadline_type = _deadline(due_date, deadline_type)
    rough_minutes = _rough_minutes(rough_minutes)
    names = _tag_names(tags)
    task = Task(
        title=title,
        notes=notes,
        place=TaskPlace.INBOX.value,
        due_date=due_date,
        deadline_type=deadline_type,
        rough_minutes=rough_minutes,
    )
    ordering.append(session, ordering.inbox(), task)
    _set_tags(session, task, names)
    return task


def update_task(
    session: Session,
    task_id: int,
    *,
    title: str | None = _UNSET,
    notes: str | None = _UNSET,
    due_date: date | None = _UNSET,
    deadline_type: str | None = _UNSET,
    rough_minutes: int | None = _UNSET,
    tags: Iterable[str] | None = _UNSET,
) -> Task:
    """Change the fields that are given. ``None`` clears a field.

    ``tags`` replaces the task's tags. Taking off the tag that the task is
    blocked on clears the block.
    """
    task = _get_task(session, task_id)
    changes: dict[str, Any] = {}
    if title is not _UNSET:
        changes["title"] = _title(title)
    if notes is not _UNSET:
        changes["notes"] = _notes(notes)
    if due_date is not _UNSET or deadline_type is not _UNSET:
        new_date = task.due_date if due_date is _UNSET else due_date
        new_type = deadline_type
        if new_type is _UNSET:
            new_type = None if new_date is None else task.deadline_type
        if new_date is None and task.place == TaskPlace.RECURRING:
            raise TaskError(
                409, "recurring_needs_due_date", "A repeating task needs a due date."
            )
        changes["due_date"], changes["deadline_type"] = _deadline(new_date, new_type)
    if rough_minutes is not _UNSET:
        changes["rough_minutes"] = _rough_minutes(rough_minutes)
    names = None if tags is _UNSET else _tag_names(tags)
    for field, value in changes.items():
        setattr(task, field, value)
    session.add(task)
    session.flush()
    if names is not None:
        _set_tags(session, task, names)
    return task


def _completable(session: Session, task_id: int) -> Task:
    task = _get_task(session, task_id)
    if task.place == TaskPlace.RECURRING:
        raise TaskError(
            409, "task_recurring", "A repeating task can't be completed this way."
        )
    return task


def complete_task(session: Session, task_id: int, *, clock: Clock) -> Task:
    """Mark a task done, where it is. A done task is left as it was.

    Completing a blocked task clears the block.
    """
    task = _completable(session, task_id)
    if task.status == TaskStatus.OPEN:
        task.status = TaskStatus.DONE.value
        task.completed_at = clock.now()
        _clear_block(session, task)
        session.flush()
    return task


def reopen_task(session: Session, task_id: int) -> Task:
    """Mark a done task open again, where it is. An open task is left as it was."""
    task = _completable(session, task_id)
    if task.status == TaskStatus.DONE:
        task.status = TaskStatus.OPEN.value
        task.completed_at = None
        session.add(task)
        session.flush()
    return task


def block_task(
    session: Session, task_id: int, reason: str, *, tag: str | None = None
) -> Task:
    """Mark an open task blocked. A blocked task's block is replaced.

    ``unavailable`` names one of the task's own tags; the other reasons take none.
    """
    task = _get_task(session, task_id)
    if reason not in [choice.value for choice in BlockedReason]:
        raise TaskError(
            422,
            "unknown_blocked_reason",
            "A task is blocked as unavailable, purchase or waiting.",
        )
    if (reason == BlockedReason.UNAVAILABLE) != (tag is not None):
        raise _invalid("Name a tag when, and only when, something is unavailable.")
    if task.status != TaskStatus.OPEN:
        raise TaskError(409, "task_done", "A done task can't be blocked.")
    tag_id = None
    if tag is not None:
        name = _tag_name(tag)
        tag_id = next(
            (own.id for _, own in _task_tags(session, task_id) if own.name == name),
            None,
        )
        if tag_id is None:
            raise TaskError(409, "tag_not_on_task", "The task doesn't have that tag.")
    task.blocked_reason = str(reason)
    task.blocked_tag_id = tag_id
    session.add(task)
    session.flush()
    return task


def unblock_task(session: Session, task_id: int) -> Task:
    """Clear a task's block, if it has one."""
    task = _get_task(session, task_id)
    _clear_block(session, task)
    session.flush()
    return task


def _container(task: Task) -> ordering.Container | None:
    """The container that orders ``task``, or ``None`` if it has no position."""
    if task.place == TaskPlace.INBOX:
        return ordering.inbox()
    if task.place == TaskPlace.LIST:
        return ordering.in_list(task.list_id)
    if task.place == TaskPlace.SUBTASK:
        return ordering.under_parent(task.parent_id)
    return None


def move_task(
    session: Session,
    task_id: int,
    *,
    place: str,
    list_id: int | None = None,
    before_id: int | None = None,
) -> Task:
    """Move a top-level task within or between the inbox and the lists.

    ``place`` is ``inbox``, or ``list`` with a ``list_id``. The task goes directly
    before ``before_id``, or to the end with ``None``. Moving from the inbox to a
    list is triage.
    """
    task = _get_task(session, task_id)
    if task.place not in (TaskPlace.INBOX, TaskPlace.LIST):
        raise TaskError(409, "task_not_movable", "That task can't be moved.")
    if place == TaskPlace.INBOX and list_id is None:
        destination = ordering.inbox()
    elif place == TaskPlace.LIST and list_id is not None:
        _get_list(session, list_id)
        destination = ordering.in_list(list_id)
    else:
        raise _invalid("Move a task to the inbox or to one list.")
    ordering.move(session, _container(task), destination, task, before_id)
    return task


def delete_task(session: Session, task_id: int) -> None:
    """Delete a task for good. Its subtasks go with it."""
    task = _get_task(session, task_id)
    container = _container(task)
    if container is None:
        session.delete(task)
    else:
        ordering.remove(session, container, task)
    _delete_unused_tags(session)
