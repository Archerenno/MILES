"""Storage for ML-05's tasks: lists, tasks, tags and closed occurrences.

These are table models only. Nothing here validates lengths, ranges or the
meaning of a value: the tasks service (``miles.tasks``, in later tasks) does.
The database refuses only rows that break a structural rule.

- The fixed choices are the ``StrEnum`` classes below. Their columns are plain
  text with a ``CHECK`` built by :func:`one_of`, so annotate the field ``str``:
  SQLModel turns an enum annotation into an ``Enum`` column. Changing an enum
  needs a revision, which the drift check doesn't notice (a test does).
- A ``CHECK`` passes when it evaluates to ``NULL``. Compare a nullable column to
  a value with ``IS``, not ``=``, in a "set exactly when" rule.
- Rows can be deleted. Every table except the link table ``task_tag`` uses
  ``AUTOINCREMENT``, so a deleted row's id is never given out again.
"""

from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, Index, UniqueConstraint
from sqlmodel import Field

from miles.db.base import MilesModel, UTCDateTime


class TaskStatus(StrEnum):
    """Whether a task is still to do."""

    OPEN = "open"
    DONE = "done"


class TaskPlace(StrEnum):
    """Where a task lives."""

    INBOX = "inbox"
    LIST = "list"
    SUBTASK = "subtask"
    RECURRING = "recurring"
    CHECKLIST = "checklist"


class DeadlineType(StrEnum):
    """How firm a due date is."""

    HARD = "hard"
    SOFT = "soft"


class BlockedReason(StrEnum):
    """Why a task can't be done yet."""

    UNAVAILABLE = "unavailable"
    PURCHASE = "purchase"
    WAITING = "waiting"


class RecurUnit(StrEnum):
    """The unit a repeat interval counts in."""

    DAY = "day"
    MONTH = "month"
    YEAR = "year"


class OverduePolicy(StrEnum):
    """What happens to a recurring task that isn't done in time."""

    MUST_DO = "must_do"
    SKIP_TO_NEXT = "skip_to_next"
    LOW_GEARS = "low_gears"


class OccurrenceOutcome(StrEnum):
    """How one occurrence of a recurring task ended."""

    DONE = "done"
    MISSED = "missed"


def one_of(column: str, choices: type[StrEnum]) -> str:
    """Return the SQL condition that ``column`` holds one of the enum's values."""
    listed = ", ".join(f"'{choice.value}'" for choice in choices)
    return f"{column} IN ({listed})"


class TaskList(MilesModel, table=True):
    """A named list of tasks."""

    __tablename__ = "task_list"
    __table_args__ = {"sqlite_autoincrement": True}

    name: str = Field(unique=True)
    position: int


class Task(MilesModel, table=True):
    """A task, a subtask, a recurring task or a checklist entry (see ``place``)."""

    __tablename__ = "task"
    __table_args__ = (
        CheckConstraint(one_of("status", TaskStatus), name="status_valid"),
        CheckConstraint(one_of("place", TaskPlace), name="place_valid"),
        CheckConstraint(
            one_of("deadline_type", DeadlineType), name="deadline_type_valid"
        ),
        CheckConstraint(
            one_of("blocked_reason", BlockedReason), name="blocked_reason_valid"
        ),
        CheckConstraint(one_of("recur_unit", RecurUnit), name="recur_unit_valid"),
        CheckConstraint(
            one_of("overdue_policy", OverduePolicy), name="overdue_policy_valid"
        ),
        CheckConstraint(
            "(status = 'done') = (completed_at IS NOT NULL)",
            name="completed_at_matches_status",
        ),
        CheckConstraint(
            "(place = 'list') = (list_id IS NOT NULL)",
            name="place_list_matches_list_id",
        ),
        CheckConstraint(
            "(place = 'subtask') = (parent_id IS NOT NULL)",
            name="place_subtask_matches_parent_id",
        ),
        CheckConstraint("parent_id <> id", name="parent_not_self"),
        CheckConstraint(
            "(place IN ('inbox', 'list', 'subtask')) = (position IS NOT NULL)",
            name="place_matches_position",
        ),
        CheckConstraint(
            "(due_date IS NOT NULL) = (deadline_type IS NOT NULL)",
            name="deadline_type_matches_due_date",
        ),
        CheckConstraint(
            "(blocked_reason IS 'unavailable') = (blocked_tag_id IS NOT NULL)",
            name="blocked_tag_matches_reason",
        ),
        CheckConstraint(
            "(place = 'recurring') = (recur_unit IS NOT NULL)",
            name="place_recurring_matches_recur_unit",
        ),
        CheckConstraint(
            "(recur_unit IS NOT NULL) = (recur_interval IS NOT NULL)"
            " AND (recur_unit IS NOT NULL) = (recur_anchor IS NOT NULL)",
            name="recur_fields_together",
        ),
        CheckConstraint(
            "(place = 'recurring') = (overdue_policy IS NOT NULL)",
            name="place_recurring_matches_overdue_policy",
        ),
        CheckConstraint(
            "(overdue_policy IS 'low_gears') = (overdue_gear_max IS NOT NULL)",
            name="overdue_gear_max_matches_policy",
        ),
        CheckConstraint(
            "place <> 'recurring' OR due_date IS NOT NULL",
            name="recurring_has_due_date",
        ),
        Index("ix_task_place_list_id_position", "place", "list_id", "position"),
        Index("ix_task_parent_id_position", "parent_id", "position"),
        {"sqlite_autoincrement": True},
    )

    title: str
    notes: str = ""
    status: str = TaskStatus.OPEN.value
    completed_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    place: str
    list_id: int | None = Field(
        default=None, foreign_key="task_list.id", ondelete="RESTRICT"
    )
    parent_id: int | None = Field(
        default=None, foreign_key="task.id", ondelete="CASCADE"
    )
    position: int | None = None
    due_date: date | None = Field(default=None, index=True)
    deadline_type: str | None = None
    rough_minutes: int | None = None
    blocked_reason: str | None = None
    blocked_tag_id: int | None = Field(
        default=None, foreign_key="tag.id", ondelete="RESTRICT"
    )
    recur_unit: str | None = None
    recur_interval: int | None = None
    recur_anchor: date | None = None
    overdue_policy: str | None = None
    overdue_gear_max: int | None = None


class Tag(MilesModel, table=True):
    """A label that can be put on tasks."""

    __tablename__ = "tag"
    __table_args__ = {"sqlite_autoincrement": True}

    name: str = Field(unique=True)


class TaskTag(MilesModel, table=True):
    """One tag on one task."""

    __tablename__ = "task_tag"
    __table_args__ = (
        UniqueConstraint("task_id", "tag_id", name="uq_task_tag_task_id_tag_id"),
    )

    task_id: int = Field(foreign_key="task.id", ondelete="CASCADE")
    tag_id: int = Field(foreign_key="tag.id", ondelete="CASCADE")


class TaskOccurrence(MilesModel, table=True):
    """One closed occurrence of a recurring task: done or missed."""

    __tablename__ = "task_occurrence"
    __table_args__ = (
        CheckConstraint(one_of("outcome", OccurrenceOutcome), name="outcome_valid"),
        UniqueConstraint(
            "task_id", "due_date", name="uq_task_occurrence_task_id_due_date"
        ),
        {"sqlite_autoincrement": True},
    )

    task_id: int = Field(foreign_key="task.id", ondelete="CASCADE")
    due_date: date
    outcome: str
    closed_on: date
