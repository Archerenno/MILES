"""Lists and tasks: what can be done with them, and what is refused.

Table models don't validate, so every length, choice and range is checked here,
for callers with and without HTTP. Refusals are ``TaskError``, raised before
anything changes, with a fixed sentence that quotes no input.

Every function takes the caller's session, flushes and never commits. Positions
are written by ``miles.tasks.ordering`` alone.
"""

from datetime import date

from sqlmodel import Session, col, or_, select

from miles.db.tasks import DeadlineType, Task, TaskList, TaskPlace, TaskStatus
from miles.tasks import ordering
from miles.tasks.errors import TaskError

LIST_NAME_MAX = 80
TITLE_MAX = 200
NOTES_MAX = 10_000
ROUGH_MINUTES_MIN = 1
ROUGH_MINUTES_MAX = 1440
DUE_DATE_MIN = date(2000, 1, 1)
DUE_DATE_MAX = date(2100, 12, 31)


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
    return len(tasks)


def create_inbox_task(
    session: Session,
    title: str,
    *,
    notes: str = "",
    due_date: date | None = None,
    deadline_type: str | None = None,
    rough_minutes: int | None = None,
) -> Task:
    """The one way a top-level task is made: at the end of the inbox."""
    title = _trimmed(title, TITLE_MAX, "A title needs 1 to 200 characters.")
    if len(notes) > NOTES_MAX:
        raise _invalid("Notes can have at most 10,000 characters.")
    if due_date is None:
        if deadline_type is not None:
            raise _invalid("A deadline type needs a due date.")
    else:
        if not DUE_DATE_MIN <= due_date <= DUE_DATE_MAX:
            raise _invalid("A due date must be between 2000 and 2100.")
        if deadline_type is None:
            deadline_type = DeadlineType.SOFT.value
        if deadline_type not in [choice.value for choice in DeadlineType]:
            raise _invalid("A deadline type is hard or soft.")
    if rough_minutes is not None:
        if not ROUGH_MINUTES_MIN <= rough_minutes <= ROUGH_MINUTES_MAX:
            raise _invalid("A rough length is 1 to 1440 minutes.")
    task = Task(
        title=title,
        notes=notes,
        place=TaskPlace.INBOX.value,
        due_date=due_date,
        deadline_type=deadline_type,
        rough_minutes=rough_minutes,
    )
    ordering.append(session, ordering.inbox(), task)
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
        session.flush()
    else:
        ordering.remove(session, container, task)
