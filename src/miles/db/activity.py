"""The ``activity_entry`` table: one row for each thing the owner did.

``occurred_at`` is when it happened and ``created_at`` when it was logged.
``day`` is the owner's local calendar day, fixed when the row is written. Only a
lapse may have no ``occurred_at``. The links to an item and a subsystem are plain
text, not foreign keys, so an entry outlives what it points at.

``ActivityEntry.note`` holds the owner's private words, so it must never be
logged or put in an error.

This is a table model only. The valid kinds, reasons and lapse causes belong to
``miles.activity``; the database checks only how the names are written. Ids come
from SQLite ``AUTOINCREMENT``, so a deleted row's id is never given to a new row.
"""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, Index
from sqlmodel import Field

from miles.db.base import MilesModel, UTCDateTime


def _name_format(column: str) -> str:
    return f"{column} <> '' AND {column} NOT GLOB '*[^a-z_]*'"


class ActivityEntry(MilesModel, table=True):
    """One entry in the activity history."""

    __tablename__ = "activity_entry"
    __table_args__ = (
        CheckConstraint(_name_format("kind"), name="kind_format"),
        CheckConstraint(
            f"item_type IS NULL OR ({_name_format('item_type')})",
            name="item_type_format",
        ),
        CheckConstraint(
            f"reason IS NULL OR ({_name_format('reason')})", name="reason_format"
        ),
        CheckConstraint(
            "(item_type IS NULL) = (item_id IS NULL)", name="item_link_together"
        ),
        CheckConstraint(
            "duration_seconds IS NULL OR duration_seconds >= 0",
            name="duration_not_negative",
        ),
        CheckConstraint(
            "occurred_at IS NOT NULL OR kind = 'lapse'",
            name="occurred_at_unless_lapse",
        ),
        # Named by hand: the naming convention would use only the first column.
        Index("ix_activity_entry_kind_day", "kind", "day"),
        {"sqlite_autoincrement": True},
    )

    day: date = Field(index=True)
    occurred_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    kind: str
    item_type: str | None = None
    item_id: str | None = None
    gear: str | None = None
    reason: str | None = None
    note: str | None = None
    duration_seconds: int | None = None
    subsystem_uid: str | None = None
