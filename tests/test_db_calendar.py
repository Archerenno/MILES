"""Tests for the calendar tables and their revision (synthetic data only)."""

from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from miles.config import Settings
from miles.db.base import MilesModel
from miles.db.calendar import (
    OUTCOMES,
    RESPONSES,
    SHOWS_AS,
    SOURCES,
    WORKSPACES,
    Calendar,
    CalendarEvent,
    CalendarSource,
)
from miles.db.migrate import alembic_config, migrate_to_head

BASE_COLUMNS = {"id": False, "created_at": False, "updated_at": False}

# Column name to whether it accepts null.
COLUMNS = {
    "calendar_source": BASE_COLUMNS
    | {
        "source": False,
        "last_attempt_at": True,
        "last_success_at": True,
        "last_outcome": True,
        "covered_start": True,
        "covered_end": True,
    },
    "calendar": BASE_COLUMNS
    | {
        "source": False,
        "workspace": False,
        "external_id": False,
        "name": False,
        "last_success_at": True,
    },
    "calendar_event": BASE_COLUMNS
    | {
        "calendar_id": False,
        "external_key": False,
        "series_key": True,
        "ical_uid": True,
        "title": False,
        "location": False,
        "description": False,
        "all_day": False,
        "starts_at": True,
        "ends_at": True,
        "start_date": True,
        "end_date": True,
        "shows_as": False,
        "response": False,
    },
}

CHECKS = {
    "calendar_source": {
        "ck_calendar_source_source_valid",
        "ck_calendar_source_last_outcome_valid",
    },
    "calendar": {"ck_calendar_source_valid", "ck_calendar_workspace_valid"},
    "calendar_event": {
        "ck_calendar_event_shows_as_valid",
        "ck_calendar_event_response_valid",
        "ck_calendar_event_time_shape",
    },
}

UNIQUES = {
    "calendar_source": {"uq_calendar_source_source": ["source"]},
    "calendar": {"uq_calendar_source_external_id": ["source", "external_id"]},
    "calendar_event": {
        "uq_calendar_event_calendar_id_external_key": ["calendar_id", "external_key"]
    },
}

INDEXES = {
    "calendar_source": {},
    "calendar": {},
    "calendar_event": {
        "ix_calendar_event_calendar_id": ["calendar_id"],
        "ix_calendar_event_starts_at": ["starts_at"],
        "ix_calendar_event_start_date": ["start_date"],
    },
}

TABLES = tuple(COLUMNS)
MODELS = (CalendarSource, Calendar, CalendarEvent)

START = datetime(2031, 3, 4, 9, 0, tzinfo=UTC)
END = START + timedelta(hours=1)
DAY = date(2031, 3, 4)
NEXT_DAY = date(2031, 3, 5)

NO_TIMES: dict[str, Any] = {
    "starts_at": None,
    "ends_at": None,
    "start_date": None,
    "end_date": None,
}
TIMED = NO_TIMES | {"all_day": False, "starts_at": START, "ends_at": END}
ALL_DAY = NO_TIMES | {"all_day": True, "start_date": DAY, "end_date": NEXT_DAY}


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


@pytest.fixture
def calendar_id(db: Engine) -> int:
    """The id of a stored calendar for events to belong to."""
    return _add(db, _calendar())


def _source(**overrides: Any) -> CalendarSource:
    return CalendarSource(**({"source": "google"} | overrides))


def _calendar(**overrides: Any) -> Calendar:
    values: dict[str, Any] = {
        "source": "google",
        "workspace": "work",
        "external_id": "cal-1",
        "name": "Test calendar",
    }
    return Calendar(**(values | overrides))


def _event(calendar_id: int, **overrides: Any) -> CalendarEvent:
    values: dict[str, Any] = {
        "calendar_id": calendar_id,
        "external_key": "event-1",
        "title": "Test event",
        "shows_as": "busy",
        "response": "none",
        **TIMED,
    }
    return CalendarEvent(**(values | overrides))


def _add(engine: Engine, row: MilesModel) -> int:
    with Session(engine) as session:
        session.add(row)
        session.commit()
        assert row.id is not None
        return row.id


def _delete(engine: Engine, table: str, row_id: int) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"DELETE FROM {table} WHERE id = :id"), {"id": row_id})


@pytest.mark.parametrize("table", TABLES)
def test_columns_and_nullability(db: Engine, table: str) -> None:
    columns = inspect(db).get_columns(table)
    assert {column["name"]: column["nullable"] for column in columns} == COLUMNS[table]


@pytest.mark.parametrize("table", TABLES)
def test_constraint_and_index_names(db: Engine, table: str) -> None:
    inspector = inspect(db)
    checks = [check["name"] for check in inspector.get_check_constraints(table)]
    assert sorted(checks) == sorted(CHECKS[table])
    assert {
        unique["name"]: unique["column_names"]
        for unique in inspector.get_unique_constraints(table)
    } == UNIQUES[table]
    indexes = inspector.get_indexes(table)
    assert {index["name"]: index["column_names"] for index in indexes} == INDEXES[table]
    assert not any(index["unique"] for index in indexes)


@pytest.mark.parametrize("model", MODELS)
def test_primary_key(db: Engine, model: type[MilesModel]) -> None:
    # With AUTOINCREMENT, SQLite needs the primary key inline on the column, so
    # its name lives in the model and the revision but not in the stored SQL.
    table = model.__table__
    assert table.primary_key.name == f"pk_{table.name}"
    assert inspect(db).get_pk_constraint(table.name)["constrained_columns"] == ["id"]


def test_foreign_keys(db: Engine) -> None:
    inspector = inspect(db)
    assert inspector.get_foreign_keys("calendar_source") == []
    assert inspector.get_foreign_keys("calendar") == []
    (key,) = inspector.get_foreign_keys("calendar_event")
    assert key["name"] == "fk_calendar_event_calendar_id_calendar"
    assert key["constrained_columns"] == ["calendar_id"]
    assert (key["referred_table"], key["referred_columns"]) == ("calendar", ["id"])
    assert key["options"] == {}


@pytest.mark.parametrize("table", TABLES)
def test_table_uses_autoincrement(db: Engine, table: str) -> None:
    with db.connect() as connection:
        sql = connection.scalar(
            text("SELECT sql FROM sqlite_master WHERE name = :name"), {"name": table}
        )
    assert "AUTOINCREMENT" in sql


@pytest.mark.parametrize("table", TABLES)
def test_ids_are_not_reused(db: Engine, table: str) -> None:
    def add() -> int:
        if table == "calendar_source":
            return _add(db, _source())
        if table == "calendar":
            return _add(db, _calendar())
        return _add(db, _event(parent))

    parent = _add(db, _calendar(source="icloud"))
    first = add()
    _delete(db, table, first)
    assert add() > first


def test_source_round_trip(db: Engine) -> None:
    row_id = _add(
        db,
        _source(
            last_attempt_at=END,
            last_success_at=START,
            last_outcome="ok",
            covered_start=DAY,
            covered_end=NEXT_DAY,
        ),
    )
    with Session(db) as session:
        row = session.get_one(CalendarSource, row_id)
        assert (row.last_attempt_at, row.last_success_at) == (END, START)
        assert row.last_attempt_at.utcoffset() == timedelta(0)
        assert (row.covered_start, row.covered_end) == (DAY, NEXT_DAY)


def test_timed_event_round_trip(db: Engine, calendar_id: int) -> None:
    local = timezone(timedelta(hours=13))
    row_id = _add(
        db,
        _event(
            calendar_id,
            starts_at=START.astimezone(local),
            ends_at=END.astimezone(local),
            series_key="series-1",
            ical_uid="uid-1",
        ),
    )
    with Session(db) as session:
        event = session.get_one(CalendarEvent, row_id)
        assert event.all_day is False
        assert (event.starts_at, event.ends_at) == (START, END)
        assert event.starts_at.tzinfo is UTC
        assert event.ends_at.tzinfo is UTC
        assert (event.start_date, event.end_date) == (None, None)
        assert (event.series_key, event.ical_uid) == ("series-1", "uid-1")
        assert (event.location, event.description) == ("", "")


def test_all_day_event_round_trip(db: Engine, calendar_id: int) -> None:
    row_id = _add(db, _event(calendar_id, **ALL_DAY))
    with Session(db) as session:
        event = session.get_one(CalendarEvent, row_id)
        assert event.all_day is True
        assert (event.start_date, event.end_date) == (DAY, NEXT_DAY)
        assert type(event.start_date) is date
        assert type(event.end_date) is date
        assert (event.starts_at, event.ends_at) == (None, None)


@pytest.mark.parametrize("all_day", [True, False])
@pytest.mark.parametrize(
    "times",
    [
        {"starts_at": START, "ends_at": END, "start_date": DAY, "end_date": NEXT_DAY},
        {},
        {"starts_at": START},
        {"ends_at": END},
        {"start_date": DAY},
        {"end_date": NEXT_DAY},
    ],
    ids=["both", "neither", "no-end", "no-start", "no-end-date", "no-start-date"],
)
def test_time_shape_refuses_mixed_and_partial_shapes(
    db: Engine, calendar_id: int, all_day: bool, times: dict[str, Any]
) -> None:
    with pytest.raises(IntegrityError, match="ck_calendar_event_time_shape"):
        _add(db, _event(calendar_id, **(NO_TIMES | times | {"all_day": all_day})))


@pytest.mark.parametrize(
    "shape",
    [TIMED | {"all_day": True}, ALL_DAY | {"all_day": False}],
    ids=["timed-flagged-all-day", "all-day-flagged-timed"],
)
def test_time_shape_refuses_a_contradicting_flag(
    db: Engine, calendar_id: int, shape: dict[str, Any]
) -> None:
    with pytest.raises(IntegrityError, match="ck_calendar_event_time_shape"):
        _add(db, _event(calendar_id, **shape))


@pytest.mark.parametrize(
    "row",
    [
        *({"source": source} for source in SOURCES),
        *({"last_outcome": outcome} for outcome in (*OUTCOMES, None)),
    ],
    ids=str,
)
def test_source_accepts_listed_values(db: Engine, row: dict[str, Any]) -> None:
    assert _add(db, _source(**row))


@pytest.mark.parametrize(
    "row",
    [
        *({"source": source} for source in SOURCES),
        *({"workspace": workspace} for workspace in WORKSPACES),
    ],
    ids=str,
)
def test_calendar_accepts_listed_values(db: Engine, row: dict[str, Any]) -> None:
    assert _add(db, _calendar(**row))


@pytest.mark.parametrize(
    "row",
    [
        *({"shows_as": shows_as} for shows_as in SHOWS_AS),
        *({"response": response} for response in RESPONSES),
    ],
    ids=str,
)
def test_event_accepts_listed_values(
    db: Engine, calendar_id: int, row: dict[str, Any]
) -> None:
    assert _add(db, _event(calendar_id, **row))


@pytest.mark.parametrize(
    ("column", "value", "check"),
    [
        ("source", "outlook", "ck_calendar_source_source_valid"),
        ("last_outcome", "done", "ck_calendar_source_last_outcome_valid"),
    ],
)
def test_source_refuses_unknown_values(
    db: Engine, column: str, value: str, check: str
) -> None:
    with pytest.raises(IntegrityError, match=check):
        _add(db, _source(**{column: value}))


@pytest.mark.parametrize(
    ("column", "value", "check"),
    [
        ("source", "outlook", "ck_calendar_source_valid"),
        ("workspace", "home", "ck_calendar_workspace_valid"),
    ],
)
def test_calendar_refuses_unknown_values(
    db: Engine, column: str, value: str, check: str
) -> None:
    with pytest.raises(IntegrityError, match=check):
        _add(db, _calendar(**{column: value}))


@pytest.mark.parametrize(
    ("column", "value", "check"),
    [
        ("shows_as", "away", "ck_calendar_event_shows_as_valid"),
        ("response", "maybe", "ck_calendar_event_response_valid"),
        ("response", "declined", "ck_calendar_event_response_valid"),
    ],
)
def test_event_refuses_unknown_values(
    db: Engine, calendar_id: int, column: str, value: str, check: str
) -> None:
    with pytest.raises(IntegrityError, match=check):
        _add(db, _event(calendar_id, **{column: value}))


def test_one_row_per_source(db: Engine) -> None:
    _add(db, _source())
    with pytest.raises(IntegrityError, match="UNIQUE"):
        _add(db, _source())


def test_external_id_is_unique_within_a_source(db: Engine) -> None:
    _add(db, _calendar())
    with pytest.raises(IntegrityError, match="UNIQUE"):
        _add(db, _calendar(name="Other name"))
    assert _add(db, _calendar(source="icloud"))


def test_external_key_is_unique_within_a_calendar(db: Engine, calendar_id: int) -> None:
    other_id = _add(db, _calendar(external_id="cal-2"))
    _add(db, _event(calendar_id))
    with pytest.raises(IntegrityError, match="UNIQUE"):
        _add(db, _event(calendar_id, title="Other event"))
    assert _add(db, _event(other_id))


def test_calendar_with_events_cannot_be_deleted(db: Engine, calendar_id: int) -> None:
    event_id = _add(db, _event(calendar_id))
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        _delete(db, "calendar", calendar_id)

    _delete(db, "calendar_event", event_id)
    _delete(db, "calendar", calendar_id)
    with Session(db) as session:
        assert session.get(Calendar, calendar_id) is None


def test_revision_downgrades_and_upgrades(settings: Settings, db: Engine) -> None:
    config = alembic_config(settings)
    scripts = ScriptDirectory.from_config(config)
    (revision,) = [
        script for script in scripts.walk_revisions() if "calendar" in script.doc
    ]
    assert isinstance(revision.down_revision, str)

    # Any later revision is undone first, so only this one's tables are compared.
    command.downgrade(config, revision.revision)
    before = set(inspect(db).get_table_names())
    command.downgrade(config, revision.down_revision)
    assert set(inspect(db).get_table_names()) == before - set(TABLES)
    assert set(TABLES) <= before

    command.upgrade(config, "head")
    assert set(TABLES) <= set(inspect(db).get_table_names())
