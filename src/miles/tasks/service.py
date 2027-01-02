"""Lists, tasks and tags: what can be done with them, and what is refused.

Table models don't validate, so every length, choice and range is checked here,
for callers with and without HTTP. Refusals are ``TaskError``, raised before
anything changes, with a fixed sentence that quotes no input.

A checklist task is a generated copy: it can be worked on, edited and deleted,
but stays where it is.

Every function takes the caller's session, flushes and never commits. Positions
are written by ``miles.tasks.ordering`` alone.

A tag exists only while a task has it, and a task is blocked on a tag only while
it has that tag.

A recurring task is in no list and has no position. It is always open, has a due
date, and that date is always on its schedule, which counts from its anchor.

Parents and subtasks are one level deep. A parent is a task with subtasks, in the
inbox or a list. It is done exactly when all of them are, which only this module
sets. Its own due date, deadline type, rough length, tags and block stay stored.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlmodel import Session, col, or_, select
from sqlmodel.sql.expression import Select

from miles.db.checklists import ChecklistOccurrenceTask
from miles.db.tasks import (
    BlockedReason,
    DeadlineType,
    OccurrenceOutcome,
    OverduePolicy,
    RecurUnit,
    Tag,
    Task,
    TaskList,
    TaskOccurrence,
    TaskPlace,
    TaskStatus,
    TaskTag,
)
from miles.tasks import catchup, ordering
from miles.tasks.clock import Clock
from miles.tasks.errors import TaskError
from miles.tasks.recurrence import MAX_INTERVAL

LIST_NAME_MAX = 80
TITLE_MAX = 200
NOTES_MAX = 10_000
ROUGH_MINUTES_MIN = 1
ROUGH_MINUTES_MAX = 1440
DUE_DATE_MIN = date(2000, 1, 1)
DUE_DATE_MAX = date(2100, 12, 31)
TAG_NAME_MAX = 40
GEAR_MIN = 0
GEAR_MAX = 99

# Tells a field that wasn't sent from one sent as ``None``, which clears it.
_UNSET: Any = object()

# The columns that only a recurring task has set.
_NOT_REPEATING: dict[str, Any] = {
    "recur_unit": None,
    "recur_interval": None,
    "recur_anchor": None,
    "overdue_policy": None,
    "overdue_gear_max": None,
}


@dataclass(frozen=True)
class Repeat:
    """Every ``interval`` days, months or years. ``unit`` is one of the three."""

    unit: str
    interval: int


def invalid(detail: str) -> TaskError:
    """The refusal of a value that isn't valid."""
    return TaskError(422, "validation_failed", detail)


def trimmed(value: str, maximum: int, detail: str) -> str:
    """``value`` trimmed, if 1 to ``maximum`` characters are left."""
    value = value.strip()
    if not 1 <= len(value) <= maximum:
        raise invalid(detail)
    return value


def check_repeat(unit: str, interval: int) -> None:
    """Refuse a repeat rule that can't be stored."""
    if unit not in [choice.value for choice in RecurUnit]:
        raise invalid("A task repeats in days, months or years.")
    if not 1 <= interval <= MAX_INTERVAL:
        raise invalid("A repeat interval is 1 to 999.")


def _checklist_fixed() -> TaskError:
    return TaskError(
        409,
        "checklist_task_fixed",
        "A checklist task can't be moved, repeat or have subtasks.",
    )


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
    name = trimmed(name, LIST_NAME_MAX, "A list name needs 1 to 80 characters.")
    # In Python, because SQLite's lower() only folds ASCII.
    for other in session.exec(select(TaskList)):
        if other.id != list_id and other.name.casefold() == name.casefold():
            raise TaskError(
                409, "list_name_taken", "Another list already has that name."
            )
    return name


def _title(title: str | None) -> str:
    return trimmed(title or "", TITLE_MAX, "A title needs 1 to 200 characters.")


def _notes(notes: str | None) -> str:
    """Notes as typed, with ``None`` as none."""
    notes = notes or ""
    if len(notes) > NOTES_MAX:
        raise invalid("Notes can have at most 10,000 characters.")
    return notes


def _deadline(
    due_date: date | None, deadline_type: str | None
) -> tuple[date | None, str | None]:
    """The two columns to store. A date without a type is soft."""
    if due_date is None:
        if deadline_type is not None:
            raise invalid("A deadline type needs a due date.")
        return None, None
    if not DUE_DATE_MIN <= due_date <= DUE_DATE_MAX:
        raise invalid("A due date must be between 2000 and 2100.")
    if deadline_type is None:
        deadline_type = DeadlineType.SOFT.value
    if deadline_type not in [choice.value for choice in DeadlineType]:
        raise invalid("A deadline type is hard or soft.")
    return due_date, deadline_type


def _rough_minutes(minutes: int | None) -> int | None:
    if minutes is not None:
        if not ROUGH_MINUTES_MIN <= minutes <= ROUGH_MINUTES_MAX:
            raise invalid("A rough length is 1 to 1440 minutes.")
    return minutes


def _tag_name(name: str) -> str:
    """``name`` as it is stored: trimmed and in lower case."""
    return trimmed(name.lower(), TAG_NAME_MAX, "A tag needs 1 to 40 characters.")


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


def _has_subtasks(session: Session, task_id: int) -> bool:
    query = select(Task.id).where(Task.parent_id == task_id).limit(1)
    return session.exec(query).first() is not None


def is_unit(session: Session, task_id: int) -> bool:
    """Whether a task is work of its own: it has no subtasks."""
    _get_task(session, task_id)
    return not _has_subtasks(session, task_id)


def _parent(session: Session, parent_id: int) -> Task:
    """The task ``parent_id``, if it can have subtasks."""
    parent = _get_task(session, parent_id)
    if parent.place == TaskPlace.SUBTASK:
        raise TaskError(409, "parent_is_subtask", "A subtask can't have subtasks.")
    if parent.place == TaskPlace.RECURRING:
        raise TaskError(
            409, "recurring_no_subtasks", "A repeating task can't have subtasks."
        )
    if parent.place == TaskPlace.CHECKLIST:
        raise _checklist_fixed()
    return parent


def _update_parent_status(session: Session, parent_id: int | None) -> None:
    """Make a parent done exactly when all its subtasks are.

    Call it after any change to a task's subtasks. A task left with none keeps
    its status, and ``None`` is no parent.
    """
    if parent_id is None:
        return
    subtasks = ordering.members(session, ordering.under_parent(parent_id))
    if not subtasks:
        return
    done = all(subtask.status == TaskStatus.DONE for subtask in subtasks)
    parent = _get_task(session, parent_id)
    if done == (parent.status == TaskStatus.DONE):
        return
    if done:
        parent.status = TaskStatus.DONE.value
        parent.completed_at = max(subtask.completed_at for subtask in subtasks)
    else:
        parent.status = TaskStatus.OPEN.value
        parent.completed_at = None
    session.add(parent)
    session.flush()


def _new_task(
    session: Session,
    container: ordering.Container,
    title: str,
    *,
    notes: str = "",
    due_date: date | None = None,
    deadline_type: str | None = None,
    rough_minutes: int | None = None,
    tags: Iterable[str] = (),
) -> Task:
    """Check the fields, then add a task at the end of ``container``."""
    title = _title(title)
    notes = _notes(notes)
    due_date, deadline_type = _deadline(due_date, deadline_type)
    rough_minutes = _rough_minutes(rough_minutes)
    names = _tag_names(tags)
    task = Task(
        title=title,
        notes=notes,
        due_date=due_date,
        deadline_type=deadline_type,
        rough_minutes=rough_minutes,
    )
    ordering.append(session, container, task)
    _set_tags(session, task, names)
    return task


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
    return _new_task(
        session,
        ordering.inbox(),
        title,
        notes=notes,
        due_date=due_date,
        deadline_type=deadline_type,
        rough_minutes=rough_minutes,
        tags=tags,
    )


def create_subtask(
    session: Session,
    parent_id: int,
    title: str,
    *,
    notes: str = "",
    due_date: date | None = None,
    deadline_type: str | None = None,
    rough_minutes: int | None = None,
    tags: Iterable[str] = (),
) -> Task:
    """A new task at the end of a parent's subtasks. A done parent reopens."""
    _parent(session, parent_id)
    task = _new_task(
        session,
        ordering.under_parent(parent_id),
        title,
        notes=notes,
        due_date=due_date,
        deadline_type=deadline_type,
        rough_minutes=rough_minutes,
        tags=tags,
    )
    _update_parent_status(session, parent_id)
    return task


def _check_can_repeat(session: Session, task: Task) -> None:
    """Refuse a task that can't be given a repeat rule."""
    if task.place == TaskPlace.SUBTASK:
        raise TaskError(409, "subtask_not_recurring", "A subtask can't repeat.")
    if task.place == TaskPlace.CHECKLIST:
        raise _checklist_fixed()
    if _has_subtasks(session, task.id):
        raise TaskError(
            409, "parent_not_recurring", "A task with subtasks can't repeat."
        )
    if task.status != TaskStatus.OPEN:
        raise TaskError(409, "task_done", "A done task can't be made to repeat.")


def _overdue(task: Task, policy: str | None, gear: int | None) -> dict[str, Any]:
    """The overdue columns of a task that repeats after the change."""
    if policy is _UNSET:
        policy = task.overdue_policy or OverduePolicy.MUST_DO.value
    if policy not in [choice.value for choice in OverduePolicy]:
        raise invalid("An overdue setting is must do, skip to next or low gears.")
    if policy == OverduePolicy.LOW_GEARS:
        if gear is _UNSET:
            gear = task.overdue_gear_max
        if gear is None or not GEAR_MIN <= gear <= GEAR_MAX:
            raise invalid("Low gears needs a gear level from 0 to 99.")
    elif gear is not _UNSET and gear is not None:
        raise invalid("Only low gears takes a gear level.")
    else:
        gear = None
    return {"overdue_policy": str(policy), "overdue_gear_max": gear}


def _repeat_changes(
    task: Task,
    recurrence: Repeat | None,
    policy: str | None,
    gear: int | None,
    due_date: date,
) -> dict[str, Any]:
    """The columns of a task that repeats after the change, due on ``due_date``.

    The schedule restarts from the due date when the date or the rule changes.
    """
    old = (task.recur_unit, task.recur_interval)
    unit, interval = old
    if recurrence is not _UNSET:
        unit, interval = recurrence.unit, recurrence.interval
        check_repeat(unit, interval)
    changes = _overdue(task, policy, gear)
    changes["recur_unit"], changes["recur_interval"] = str(unit), interval
    # A task that didn't repeat had no rule, so this covers it too.
    if (unit, interval) != old or due_date != task.due_date:
        changes["recur_anchor"] = due_date
    return changes


def update_task(
    session: Session,
    task_id: int,
    *,
    clock: Clock,
    title: str | None = _UNSET,
    notes: str | None = _UNSET,
    due_date: date | None = _UNSET,
    deadline_type: str | None = _UNSET,
    rough_minutes: int | None = _UNSET,
    tags: Iterable[str] | None = _UNSET,
    recurrence: Repeat | None = _UNSET,
    overdue_policy: str | None = _UNSET,
    overdue_gear_max: int | None = _UNSET,
) -> Task:
    """Change the fields that are given. ``None`` clears a field.

    ``tags`` replaces the task's tags. Taking off the tag that the task is
    blocked on clears the block.

    ``recurrence`` makes the task repeat, or with ``None`` stops it and puts it
    at the end of the inbox. Missed occurrences of the task are closed after a
    change to its date, rule or overdue setting.
    """
    task = _get_task(session, task_id)
    repeated = task.place == TaskPlace.RECURRING
    repeats = repeated if recurrence is _UNSET else recurrence is not None
    if repeats and not repeated:
        _check_can_repeat(session, task)
    changes: dict[str, Any] = {}
    if title is not _UNSET:
        changes["title"] = _title(title)
    if notes is not _UNSET:
        changes["notes"] = _notes(notes)
    new_date = task.due_date if due_date is _UNSET else due_date
    if repeats and new_date is None:
        raise TaskError(
            409, "recurring_needs_due_date", "A repeating task needs a due date."
        )
    if due_date is not _UNSET or deadline_type is not _UNSET:
        new_type = deadline_type
        if new_type is _UNSET:
            new_type = None if new_date is None else task.deadline_type
        changes["due_date"], changes["deadline_type"] = _deadline(new_date, new_type)
    if rough_minutes is not _UNSET:
        changes["rough_minutes"] = _rough_minutes(rough_minutes)
    names = None if tags is _UNSET else _tag_names(tags)
    if repeats:
        changes |= _repeat_changes(
            task, recurrence, overdue_policy, overdue_gear_max, new_date
        )
    elif any(
        value is not _UNSET and value is not None
        for value in (overdue_policy, overdue_gear_max)
    ):
        raise TaskError(
            409,
            "task_not_recurring",
            "Only a repeating task has an overdue setting.",
        )

    if repeats and not repeated:
        changes |= {"place": TaskPlace.RECURRING.value, "list_id": None}
        ordering.detach(session, _container(task), task, changes)
    elif repeated and not repeats:
        ordering.append(session, ordering.inbox(), task, changes | _NOT_REPEATING)
    else:
        for field, value in changes.items():
            setattr(task, field, value)
        session.add(task)
        session.flush()
    if names is not None:
        _set_tags(session, task, names)
    rescheduled = (due_date, recurrence, overdue_policy, overdue_gear_max)
    if any(value is not _UNSET for value in rescheduled):
        catchup.close_missed(session, task, clock.today())
    return task


def _check_not_parent(session: Session, task: Task) -> None:
    if _has_subtasks(session, task.id):
        raise TaskError(
            409, "parent_not_completable", "A parent is done when its subtasks are."
        )


def _occurrence(
    session: Session, task_id: int, due_date: date
) -> TaskOccurrence | None:
    query = select(TaskOccurrence).where(
        TaskOccurrence.task_id == task_id, TaskOccurrence.due_date == due_date
    )
    return session.exec(query).first()


def _stale_occurrence() -> TaskError:
    return TaskError(
        409, "stale_occurrence", "The task has changed. Reload and try again."
    )


def _complete_occurrence(
    session: Session, task: Task, occurrence_due: date | None, today: date
) -> Task:
    """Record the current occurrence as done and move on to the next date."""
    if occurrence_due is None:
        raise invalid("Say which date of a repeating task is done.")
    row = _occurrence(session, task.id, occurrence_due)
    if occurrence_due != task.due_date:
        # The same occurrence sent twice.
        if row is not None and row.outcome == OccurrenceOutcome.DONE:
            return task
        raise _stale_occurrence()
    following = catchup.rule_of(task).first_after(max(task.due_date, today))
    if following is None:
        raise TaskError(409, "no_next_date", "There is no later date to move to.")
    # The owner can move a date back to one that was already closed.
    if row is not None:
        session.delete(row)
        session.flush()
    session.add(
        TaskOccurrence(
            task_id=task.id,
            due_date=task.due_date,
            outcome=OccurrenceOutcome.DONE.value,
            closed_on=today,
        )
    )
    task.due_date = following
    _clear_block(session, task)
    session.flush()
    return task


def _reopen_occurrence(session: Session, task: Task) -> Task:
    """Undo the newest completion of a recurring task."""
    query = select(TaskOccurrence).where(TaskOccurrence.task_id == task.id)
    row = session.exec(query.order_by(col(TaskOccurrence.id).desc()).limit(1)).first()
    if row is None or row.outcome != OccurrenceOutcome.DONE:
        raise TaskError(409, "nothing_to_reopen", "There is no completion to undo.")
    restored = row.due_date
    # The schedule may have restarted since. The due date must stay on it.
    if not catchup.rule_of(task).between(restored, restored):
        task.recur_anchor = restored
    task.due_date = restored
    session.add(task)
    session.delete(row)
    session.flush()
    return task


def complete_task(
    session: Session,
    task_id: int,
    *,
    clock: Clock,
    occurrence_due: date | None = None,
) -> Task:
    """Mark a task done, where it is. A done task is left as it was.

    Completing a blocked task clears the block. A recurring task stays open and
    moves to its next date; ``occurrence_due`` is the due date the caller saw,
    so that a request sent twice completes one occurrence.
    """
    task = _get_task(session, task_id)
    if task.place == TaskPlace.RECURRING:
        return _complete_occurrence(session, task, occurrence_due, clock.today())
    if occurrence_due is not None:
        raise _stale_occurrence()
    _check_not_parent(session, task)
    if task.status == TaskStatus.OPEN:
        task.status = TaskStatus.DONE.value
        task.completed_at = clock.now()
        _clear_block(session, task)
        session.flush()
        _update_parent_status(session, task.parent_id)
    return task


def reopen_task(session: Session, task_id: int) -> Task:
    """Mark a done task open again, where it is. An open task is left as it was.

    For a recurring task, undo its newest completion and restore that date.
    """
    task = _get_task(session, task_id)
    if task.place == TaskPlace.RECURRING:
        return _reopen_occurrence(session, task)
    _check_not_parent(session, task)
    if task.status == TaskStatus.DONE:
        task.status = TaskStatus.OPEN.value
        task.completed_at = None
        session.add(task)
        session.flush()
        _update_parent_status(session, task.parent_id)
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
        raise invalid("Name a tag when, and only when, something is unavailable.")
    if _has_subtasks(session, task_id):
        raise TaskError(
            409,
            "parent_not_blockable",
            "A parent can't be blocked. Block a subtask instead.",
        )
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
    parent_id: int | None = None,
    before_id: int | None = None,
) -> Task:
    """Move a task within or between the inbox, the lists and parents.

    ``place`` is ``inbox``, ``list`` with a ``list_id``, or ``subtask`` with a
    ``parent_id``. The task goes directly before ``before_id``, or to the end with
    ``None``. Moving from the inbox to a list is triage. A task's subtasks go with
    it.
    """
    task = _get_task(session, task_id)
    if task.place == TaskPlace.CHECKLIST:
        raise _checklist_fixed()
    if task.place == TaskPlace.RECURRING and place == TaskPlace.LIST:
        raise TaskError(
            409, "recurring_not_listed", "A repeating task can't be put in a list."
        )
    if task.place == TaskPlace.RECURRING and place == TaskPlace.SUBTASK:
        raise TaskError(
            409, "recurring_not_subtask", "A repeating task can't be a subtask."
        )
    if task.place not in (TaskPlace.INBOX, TaskPlace.LIST, TaskPlace.SUBTASK):
        raise TaskError(409, "task_not_movable", "That task can't be moved.")
    if place == TaskPlace.INBOX and list_id is None and parent_id is None:
        destination = ordering.inbox()
    elif place == TaskPlace.LIST and list_id is not None and parent_id is None:
        _get_list(session, list_id)
        destination = ordering.in_list(list_id)
    elif place == TaskPlace.SUBTASK and list_id is None and parent_id is not None:
        if parent_id == task_id:
            raise TaskError(409, "task_own_parent", "A task can't be its own subtask.")
        _parent(session, parent_id)
        if _has_subtasks(session, task_id):
            raise TaskError(
                409,
                "task_has_subtasks",
                "A task with subtasks can't become a subtask.",
            )
        destination = ordering.under_parent(parent_id)
    else:
        raise invalid("Move a task to the inbox, to one list or under one task.")
    old_parent_id = task.parent_id
    ordering.move(session, _container(task), destination, task, before_id)
    _update_parent_status(session, old_parent_id)
    _update_parent_status(session, parent_id)
    return task


def delete_task(session: Session, task_id: int) -> int:
    """Delete a task for good. Its subtasks go with it.

    Returns how many subtasks were deleted.
    """
    task = _get_task(session, task_id)
    # Ids only: rows that the database's cascade deletes mustn't be loaded.
    query = select(Task.id).where(Task.parent_id == task_id)
    subtasks = len(session.exec(query).all())
    parent_id = task.parent_id
    container = _container(task)
    if task.place == TaskPlace.CHECKLIST:
        link = session.exec(
            select(ChecklistOccurrenceTask).where(
                ChecklistOccurrenceTask.task_id == task_id
            )
        ).first()
        if link is not None:
            ordering.remove(session, ordering.links_of(link.occurrence_id), link)
    if container is None:
        session.delete(task)
    else:
        ordering.remove(session, container, task)
    _delete_unused_tags(session)
    _update_parent_status(session, parent_id)
    return subtasks


def delete_generated_tasks(session: Session, task_ids: Select) -> None:
    """Delete checklist tasks whose occurrences are being deleted too.

    ``task_ids`` selects them, so that any number fits in one query. Their link
    rows go by the database's cascade, and aren't renumbered.
    """
    for task in session.exec(select(Task).where(col(Task.id).in_(task_ids))):
        session.delete(task)
    _delete_unused_tags(session)
