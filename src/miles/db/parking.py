"""The tables behind parking a task and the flow block: ``park`` and ``flow_block``.

``Park.name`` and ``Park.reason`` are the owner's own words, so they must never be
logged or put in an error. Each park is its own row, so that a later change can
link it to a task (#6). Ids come from SQLite ``AUTOINCREMENT``.
"""

from datetime import date, datetime

from sqlalchemy import CheckConstraint
from sqlmodel import Field

from miles.db.base import MilesModel, UTCDateTime

NAME_MAX = 200
REASON_MAX = 40
CHANGES = ("split", "next_action", "asked_for_help", "rescheduled", "dropped")
"""What the owner says changed before the same task is parked again."""
CLOSED_AS = ("dropped", "replaced")
"""Why a park no longer comes back, other than having come back."""


def _one_of(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IS NULL OR {column} IN ({listed})"


class Park(MilesModel, table=True):
    """One time a task was parked."""

    __tablename__ = "park"
    __table_args__ = (
        CheckConstraint(_one_of("change", CHANGES), name="change_valid"),
        CheckConstraint(_one_of("closed_as", CLOSED_AS), name="closed_as_valid"),
        CheckConstraint(
            "(closed_at IS NULL) = (closed_as IS NULL)", name="closed_together"
        ),
        CheckConstraint(
            "(returned_at IS NULL) = (returned_day IS NULL)", name="returned_together"
        ),
        CheckConstraint("price_seconds >= 0", name="price_not_negative"),
        {"sqlite_autoincrement": True},
    )

    name: str
    # The name as compared: trimmed and case-folded.
    name_key: str = Field(index=True)
    reason: str
    change: str | None = None
    price_seconds: int
    parked_at: datetime = Field(sa_type=UTCDateTime)
    parked_day: date
    returned_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    returned_day: date | None = None
    closed_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    closed_as: str | None = None


class FlowBlock(MilesModel, table=True):
    """One flow block, counted in on-task time from ``started_at`` in its run."""

    __tablename__ = "flow_block"
    __table_args__ = (
        CheckConstraint("length_seconds > 0", name="length_positive"),
        {"sqlite_autoincrement": True},
    )

    day: date = Field(index=True)
    run_id: int = Field(foreign_key="work_run.id", index=True)
    started_at: datetime = Field(sa_type=UTCDateTime)
    length_seconds: int
