"""The ``question`` table: what MILES asks the owner, and the outcome.

One row per question. ``created_at`` is when it was raised, and
``announced_at`` when it was marked as announced to the owner. It links to no other
table, so a question outlives any conversation.

``prompt``, ``choices``, ``default_value``, ``answer_value`` and ``answer_text``
may hold the owner's private words, so they must never be logged or put in an
error. A ``Question``'s own ``repr`` shows them, so never log or format one.

This is a table model only; the logic is in :mod:`miles.ai.ask`. Ids come from
SQLite ``AUTOINCREMENT``, so a deleted row's id is never given to a new row.
"""

from datetime import datetime

from sqlalchemy import JSON, CheckConstraint
from sqlmodel import Field

from miles.db.base import MilesModel, UTCDateTime

KINDS = ("choice", "free_text")
STATUSES = ("pending", "answered", "timed_out")
ANSWERED_BY = ("owner", "default")


def _one_of(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"


class Question(MilesModel, table=True):
    """One question, and its outcome once it has one."""

    __tablename__ = "question"
    # SQLite passes a check whose result is NULL, so each rule on a nullable
    # column also says IS NOT NULL and can only be true or false.
    __table_args__ = (
        CheckConstraint(
            "source <> '' AND source NOT GLOB '*[^a-z_]*'", name="source_format"
        ),
        CheckConstraint(_one_of("kind", KINDS), name="kind_valid"),
        CheckConstraint(_one_of("status", STATUSES), name="status_valid"),
        CheckConstraint(
            f"answered_by IS NULL OR {_one_of('answered_by', ANSWERED_BY)}",
            name="answered_by_valid",
        ),
        CheckConstraint(
            "(kind = 'choice') = (choices IS NOT NULL)",
            name="choices_for_choice_kind",
        ),
        CheckConstraint(
            "(expires_at IS NULL) = (default_value IS NULL)",
            name="default_with_timeout",
        ),
        CheckConstraint(
            "status <> 'pending' OR (answer_value IS NULL AND answer_text IS NULL"
            " AND answered_by IS NULL AND resolved_at IS NULL)",
            name="pending_columns",
        ),
        CheckConstraint(
            "status <> 'answered' OR (answer_value IS NOT NULL"
            " AND answer_text IS NOT NULL"
            " AND answered_by IS NOT NULL AND answered_by = 'owner'"
            " AND resolved_at IS NOT NULL)",
            name="answered_columns",
        ),
        CheckConstraint(
            "status <> 'timed_out' OR (expires_at IS NOT NULL"
            " AND default_value IS NOT NULL"
            " AND answer_value IS NOT NULL AND answer_value = default_value"
            " AND answer_text IS NULL"
            " AND answered_by IS NOT NULL AND answered_by = 'default'"
            " AND resolved_at IS NOT NULL)",
            name="timed_out_columns",
        ),
        {"sqlite_autoincrement": True},
    )

    source: str
    prompt: str
    kind: str
    # Each item has a "value" and a "label". Set for the "choice" kind only.
    # Assign a new list; a change made in place is not saved.
    choices: list[dict[str, str]] | None = Field(
        default=None, sa_type=JSON(none_as_null=True)
    )
    # Set together, or neither.
    default_value: str | None = None
    expires_at: datetime | None = Field(default=None, sa_type=UTCDateTime)

    status: str

    # Set once, when the question is answered or times out.
    answer_value: str | None = None
    answer_text: str | None = None
    answered_by: str | None = None
    resolved_at: datetime | None = Field(default=None, sa_type=UTCDateTime)

    # Set once, whatever the status. Null until the question is announced.
    announced_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
