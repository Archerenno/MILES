"""The calendar tables: what ML-07 last pulled from the owner's calendars.

``calendar_source`` holds how each source's last pull went, ``calendar`` the
calendars found, and ``calendar_event`` one row per occurrence. A repeating
event is stored as its separate occurrences, never as a rule.

These are table models only. Nothing here validates: the calendar service
checks every value before it is written. No attendee, organiser, guest list,
conference link or reminder is stored. Ids come from SQLite ``AUTOINCREMENT``,
so a deleted row's id is never given to a new row.
"""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlmodel import Field

from miles.db.base import MilesModel, UTCDateTime

SOURCES = ("google", "icloud")
WORKSPACES = ("work", "personal")
OUTCOMES = (
    "ok",
    "partial",
    "needs_sign_in",
    "auth_failed",
    "unreachable",
    "rejected",
    "storage_failed",
)
SHOWS_AS = ("busy", "free")
# Declined events are never stored, so there is no value for them.
RESPONSES = ("none", "accepted", "tentative", "needs_action")


def _one_of(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"


class CalendarSource(MilesModel, table=True):
    """One calendar account and how its last pull went."""

    __tablename__ = "calendar_source"
    __table_args__ = (
        CheckConstraint(_one_of("source", SOURCES), name="source_valid"),
        CheckConstraint(
            f"last_outcome IS NULL OR {_one_of('last_outcome', OUTCOMES)}",
            name="last_outcome_valid",
        ),
        {"sqlite_autoincrement": True},
    )

    source: str = Field(unique=True)
    last_attempt_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    last_success_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    last_outcome: str | None = None
    covered_start: date | None = None
    # Exclusive.
    covered_end: date | None = None


class Calendar(MilesModel, table=True):
    """One calendar found in a source."""

    __tablename__ = "calendar"
    __table_args__ = (
        CheckConstraint(_one_of("source", SOURCES), name="source_valid"),
        CheckConstraint(_one_of("workspace", WORKSPACES), name="workspace_valid"),
        UniqueConstraint(
            "source", "external_id", name="uq_calendar_source_external_id"
        ),
        {"sqlite_autoincrement": True},
    )

    source: str
    workspace: str
    external_id: str
    name: str
    last_success_at: datetime | None = Field(default=None, sa_type=UTCDateTime)


class CalendarEvent(MilesModel, table=True):
    """One occurrence of an event: all-day with dates, or timed with instants."""

    __tablename__ = "calendar_event"
    __table_args__ = (
        CheckConstraint(_one_of("shows_as", SHOWS_AS), name="shows_as_valid"),
        CheckConstraint(_one_of("response", RESPONSES), name="response_valid"),
        CheckConstraint(
            "(all_day = 1 AND start_date IS NOT NULL AND end_date IS NOT NULL"
            " AND starts_at IS NULL AND ends_at IS NULL)"
            " OR (all_day = 0 AND starts_at IS NOT NULL AND ends_at IS NOT NULL"
            " AND start_date IS NULL AND end_date IS NULL)",
            name="time_shape",
        ),
        UniqueConstraint(
            "calendar_id",
            "external_key",
            name="uq_calendar_event_calendar_id_external_key",
        ),
        {"sqlite_autoincrement": True},
    )

    calendar_id: int = Field(foreign_key="calendar.id", index=True)
    external_key: str
    series_key: str | None = None
    ical_uid: str | None = None
    title: str
    location: str = ""
    description: str = ""
    all_day: bool
    starts_at: datetime | None = Field(default=None, sa_type=UTCDateTime, index=True)
    ends_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    start_date: date | None = Field(default=None, index=True)
    # Exclusive.
    end_date: date | None = None
    shows_as: str
    response: str
