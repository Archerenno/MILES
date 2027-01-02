"""Reading tasks for a caller. Nothing here writes, flushes or commits."""

from dataclasses import dataclass

from sqlmodel import Session, col, select

from miles.db.tasks import Tag, Task, TaskOccurrence, TaskPlace, TaskTag
from miles.tasks import ordering, service

OCCURRENCES_SHOWN = 10


@dataclass(frozen=True)
class TaskView:
    """One task with what is stored beside it."""

    task: Task
    tags: list[str]
    """By name."""
    blocked_tag: str | None
    subtasks: list[TaskView]
    """In position order."""


def _view(session: Session, task: Task, subtasks: list[TaskView]) -> TaskView:
    query = select(Tag).join(TaskTag).where(TaskTag.task_id == task.id)
    tags = {tag.id: tag.name for tag in session.exec(query)}
    return TaskView(
        task, sorted(tags.values()), tags.get(task.blocked_tag_id), subtasks
    )


def read_task(session: Session, task_id: int) -> TaskView:
    """A task and its subtasks, or a 404 ``TaskError``."""
    task = service.get_task(session, task_id)
    children = ordering.members(session, ordering.under_parent(task_id))
    return _view(session, task, [_view(session, child, []) for child in children])


def newest_occurrences(session: Session, task_id: int) -> list[TaskOccurrence]:
    """A repeating task's closed occurrences, latest due date first, at most ten.

    A task that no longer repeats has none to show, though its rows are kept.
    """
    if service.get_task(session, task_id).place != TaskPlace.RECURRING:
        return []
    query = (
        select(TaskOccurrence)
        .where(TaskOccurrence.task_id == task_id)
        .order_by(col(TaskOccurrence.due_date).desc())
        .limit(OCCURRENCES_SHOWN)
    )
    return list(session.exec(query))
