"""The ``system_change`` table: every change to a system document, asked in chat.

It is the reliable record of each change. Rows are never deleted. Deleting the
chat message that asked for a change only clears ``message_id``.

``request_text``, ``document_title``, ``heading_path``, ``before_text``,
``after_text``, ``conflicts``, ``checked_headings`` and the document and copy
names are private, so they must never be logged or put in an error. A
``SystemChange``'s own ``repr`` shows them, so never log or format one.

This is a table model only; the operations are in :mod:`miles.ai.changes`. Ids
come from SQLite ``AUTOINCREMENT``, so an id is never given to a second row.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, Index
from sqlalchemy import text as sql_text
from sqlmodel import Field

from miles.db.base import MilesModel, UTCDateTime

STATUSES = (
    "draft",
    "applying",
    "applied",
    "undoing",
    "undone",
    "discarded",
    "needs_check",
)
OPEN_STATUSES = ("draft", "applying", "undoing")
"""At most one row in the whole table has one of these."""


def _one_of(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"


_OPEN = _one_of("status", OPEN_STATUSES)


class SystemChange(MilesModel, table=True):
    """One change, from its draft to whatever became of it."""

    __tablename__ = "system_change"
    __table_args__ = (
        CheckConstraint(_one_of("status", STATUSES), name="status_valid"),
        CheckConstraint("start_line >= 0", name="start_line_not_negative"),
        CheckConstraint(
            "before_line_count >= 0", name="before_line_count_not_negative"
        ),
        # Both are stored when approval starts, and recovery and undo need them.
        CheckConstraint(
            "status NOT IN ('applying', 'applied', 'undoing', 'undone')"
            " OR (after_sha256 IS NOT NULL AND copy_name IS NOT NULL)",
            name="approval_columns",
        ),
        # At most one open row. It is on the expression, not on status, so that
        # the three open statuses collide with each other. SQLAlchemy can't read
        # it back, so a batch rebuild of this table must create it again.
        Index(
            "uq_system_change_open",
            sql_text(f"({_OPEN})"),
            unique=True,
            sqlite_where=sql_text(_OPEN),
        ),
        {"sqlite_autoincrement": True},
    )

    status: str
    request_text: str
    # Indexed so that deleting a message doesn't read the whole table.
    message_id: int | None = Field(
        default=None, foreign_key="message.id", ondelete="SET NULL", index=True
    )
    document_key: str
    document_title: str
    # Assign a new list to any JSON column; a change made in place is not saved.
    heading_path: list[str] = Field(sa_type=JSON(none_as_null=True))
    start_line: int
    before_line_count: int
    before_text: str
    after_text: str
    owner_edited: bool = False
    # Each item has "document_title", "heading_path", "line" and "found".
    conflicts: list[dict[str, Any]] = Field(sa_type=JSON(none_as_null=True))
    checked_headings: list[list[str]] = Field(sa_type=JSON(none_as_null=True))
    downgraded: bool
    base_sha256: str
    # Both set when approval starts.
    after_sha256: str | None = None
    copy_name: str | None = None
    decided_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    undone_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
