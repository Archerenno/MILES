"""The focus timer's tables: ``work_run``, ``work_pause``, ``day_off`` and
``presession_item``.

A run or a pause is open while ``ended_at`` is null. The database holds at most
one open run, and at most one open pause for each run. Nothing derived is
stored: on-task time is a run's length minus its pauses.

``PresessionItem.text`` is the owner's own words, so it must never be logged or
put in an error. These are table models only. Ids come from SQLite
``AUTOINCREMENT``, so a deleted row's id is never given to a new row.
"""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, Index
from sqlalchemy import text as sql_text
from sqlmodel import Field

from miles.db.base import MilesModel, UTCDateTime

END_KINDS = ("stopped", "fixed")
PAUSE_KINDS = ("needs", "off_task")
ITEM_TEXT_MAX = 200

_OPEN = "ended_at IS NULL"
# Space, tab, line feed, vertical tab, form feed and carriage return.
_BLANKS = "' ' || char(9, 10, 11, 12, 13)"


def _one_of(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"


class WorkRun(MilesModel, table=True):
    """One work block, from start to stop."""

    __tablename__ = "work_run"
    __table_args__ = (
        CheckConstraint("(ended_at IS NULL) = (end_kind IS NULL)", name="end_together"),
        # SQLite passes a check whose result is NULL; here that is an open row,
        # which "end_together" has already settled.
        CheckConstraint(
            f"end_kind IS NULL OR {_one_of('end_kind', END_KINDS)}",
            name="end_kind_valid",
        ),
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at", name="end_after_start"
        ),
        # At most one open run. It is on the expression, not on ended_at, because
        # a unique index treats every NULL as different. SQLAlchemy can't read
        # it back, so a batch rebuild of this table must create it again.
        Index(
            "uq_work_run_open",
            sql_text(f"({_OPEN})"),
            unique=True,
            sqlite_where=sql_text(_OPEN),
        ),
        {"sqlite_autoincrement": True},
    )

    started_at: datetime = Field(sa_type=UTCDateTime, index=True)
    ended_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    end_kind: str | None = None
    # When the owner last added or corrected the block by hand, else null.
    by_hand_at: datetime | None = Field(default=None, sa_type=UTCDateTime)


class WorkPause(MilesModel, table=True):
    """One pause inside a work block."""

    __tablename__ = "work_pause"
    __table_args__ = (
        CheckConstraint(_one_of("kind", PAUSE_KINDS), name="kind_valid"),
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at", name="end_after_start"
        ),
        # At most one open pause for each run.
        Index(
            "uq_work_pause_open_run",
            "run_id",
            unique=True,
            sqlite_where=sql_text(_OPEN),
        ),
        {"sqlite_autoincrement": True},
    )

    run_id: int = Field(foreign_key="work_run.id", index=True)
    kind: str
    started_at: datetime = Field(sa_type=UTCDateTime)
    ended_at: datetime | None = Field(default=None, sa_type=UTCDateTime)


class DayOff(MilesModel, table=True):
    """One local day the owner marked as not a working day."""

    __tablename__ = "day_off"
    __table_args__ = ({"sqlite_autoincrement": True},)

    day: date = Field(unique=True)


class PresessionItem(MilesModel, table=True):
    """One line of the checklist shown before a work block starts."""

    __tablename__ = "presession_item"
    __table_args__ = (
        CheckConstraint(
            f"length(text) BETWEEN 1 AND {ITEM_TEXT_MAX}"
            f" AND text = trim(text, {_BLANKS})",
            name="text_length",
        ),
        {"sqlite_autoincrement": True},
    )

    text: str
    # The order of display.
    position: int
