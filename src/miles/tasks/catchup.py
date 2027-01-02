"""What has to change because a date has passed. It stands in for a scheduler.

``catch_up`` runs at the start of a tasks request, and its caller commits it
before the request's own work. The result depends only on the stored rows and on
``today``, never on how often it ran. A ``today`` earlier than a previous run's
changes nothing.

Every function takes the caller's session, flushes and never commits.
"""

from datetime import date, timedelta

from sqlmodel import Session, col, or_, select

from miles.db.checklists import (
    ChecklistOccurrence,
    ChecklistOccurrenceTask,
    ChecklistSeries,
)
from miles.db.tasks import (
    OccurrenceOutcome,
    OverduePolicy,
    Task,
    TaskOccurrence,
    TaskPlace,
    TaskStatus,
)
from miles.tasks import ordering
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


def _template_items(session: Session, template_id: int) -> list[tuple[str, str, bool]]:
    """Each item of a template in order: section title, title and optional."""
    return [
        (section.title, item.title, item.optional)
        for section in ordering.members(session, ordering.sections_of(template_id))
        for item in ordering.members(session, ordering.items_of(section.id))
    ]


def _add_occurrence(
    session: Session,
    series_id: int,
    day: date,
    items: list[tuple[str, str, bool]],
) -> None:
    """One occurrence, with a task and a link row for each item."""
    occurrence = ChecklistOccurrence(series_id=series_id, occurrence_date=day)
    session.add(occurrence)
    tasks = [
        Task(title=title, place=TaskPlace.CHECKLIST.value) for _, title, _ in items
    ]
    session.add_all(tasks)
    session.flush()
    links = [
        ChecklistOccurrenceTask(
            occurrence_id=occurrence.id,
            task_id=task.id,
            section_title=section_title,
            optional=optional,
        )
        for task, (section_title, _, optional) in zip(tasks, items, strict=True)
    ]
    ordering.append_all(session, ordering.links_of(occurrence.id), links)


def generate_occurrences(session: Session, today: date) -> None:
    """Generate each series' occurrences up to ``today`` or its last date.

    Only dates after ``generated_through`` are generated, and it never goes back,
    so a date is generated once, even if its occurrence or tasks are deleted.
    """
    through = col(ChecklistSeries.generated_through)
    behind = select(ChecklistSeries).where(
        col(ChecklistSeries.first_date) <= today,
        or_(
            through.is_(None),
            (through < today) & (through < col(ChecklistSeries.last_date)),
        ),
    )
    for series in session.exec(behind.order_by(col(ChecklistSeries.id))).all():
        rule = Rule(series.recur_unit, series.recur_interval, series.first_date)
        done = series.generated_through
        start = series.first_date if done is None else done + timedelta(days=1)
        end = min(today, series.last_date)
        items = _template_items(session, series.template_id)
        for day in rule.between(start, end):
            _add_occurrence(session, series.id, day, items)
        series.generated_through = end
        session.add(series)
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
    generate_occurrences(session, today)
