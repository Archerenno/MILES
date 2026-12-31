"""What has to change because a date has passed. It stands in for a scheduler.

``catch_up`` runs at the start of a tasks request, and its caller commits it
before the request's own work. The result depends only on the stored rows and on
``today``, never on how often it ran. A ``today`` earlier than a previous run's
changes nothing.

Every function takes the caller's session, flushes and never commits.
"""

from datetime import date

from sqlmodel import Session, col, select

from miles.db.tasks import (
    OccurrenceOutcome,
    OverduePolicy,
    Task,
    TaskOccurrence,
    TaskPlace,
    TaskStatus,
)
from miles.tasks.recurrence import Rule


def rule_of(task: Task) -> Rule:
    """The repeat rule of a recurring task."""
    return Rule(task.recur_unit, task.recur_interval, task.recur_anchor)


def close_missed(session: Session, task: Task, today: date) -> None:
    """Close the occurrences of one "skip to next" task that are over.

    An occurrence is missed on the day the next one is due. A date that already
    has a row keeps it. Any other task is left alone.
    """
    if (
        task.place != TaskPlace.RECURRING
        or task.status != TaskStatus.OPEN
        or task.overdue_policy != OverduePolicy.SKIP_TO_NEXT
    ):
        return
    rule = rule_of(task)
    due = task.due_date
    over = []
    while (following := rule.first_after(due)) is not None and following <= today:
        over.append((due, following))
        due = following
    if not over:
        return
    closed = set(
        session.exec(
            select(TaskOccurrence.due_date).where(
                TaskOccurrence.task_id == task.id,
                col(TaskOccurrence.due_date) >= task.due_date,
            )
        )
    )
    for missed, following in over:
        if missed not in closed:
            session.add(
                TaskOccurrence(
                    task_id=task.id,
                    due_date=missed,
                    outcome=OccurrenceOutcome.MISSED.value,
                    closed_on=following,
                )
            )
    task.due_date = due
    session.add(task)
    session.flush()


def catch_up(session: Session, today: date) -> None:
    """Bring the stored tasks up to ``today``."""
    overdue = select(Task).where(
        Task.place == TaskPlace.RECURRING.value,
        Task.status == TaskStatus.OPEN.value,
        Task.overdue_policy == OverduePolicy.SKIP_TO_NEXT.value,
        col(Task.due_date) < today,
    )
    for task in session.exec(overdue.order_by(col(Task.id))).all():
        close_missed(session, task, today)
