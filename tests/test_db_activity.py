"""Tests for the activity_entry table and its revision (synthetic data only)."""

from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlmodel import Session

from miles.config import Settings
from miles.db.activity import ActivityEntry
from miles.db.migrate import alembic_config, migrate_to_head

TABLE = "activity_entry"

# Column name to whether it accepts null.
COLUMNS = {
    "id": False,
    "created_at": False,
    "updated_at": False,
    "day": False,
    "occurred_at": True,
    "kind": False,
    "item_type": True,
    "item_id": True,
    "gear": True,
    "reason": True,
    "note": True,
    "duration_seconds": True,
    "subsystem_uid": True,
}

CHECKS = {
    "ck_activity_entry_kind_format",
    "ck_activity_entry_item_type_format",
    "ck_activity_entry_reason_format",
    "ck_activity_entry_item_link_together",
    "ck_activity_entry_duration_not_negative",
    "ck_activity_entry_occurred_at_unless_lapse",
}

INDEXES = {
    "ix_activity_entry_kind_day": ["kind", "day"],
    "ix_activity_entry_day": ["day"],
}

BAD_NAMES = ["", "Section", "section-opened", "section opened", "kind1"]

DAY = date(2030, 1, 2)
OCCURRED_AT = datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC)
NOTE = "Synthetic note"


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


def _entry(**overrides: Any) -> ActivityEntry:
    values: dict[str, Any] = {
        "day": DAY,
        "occurred_at": OCCURRED_AT,
        "kind": "synthetic_kind",
    }
    return ActivityEntry(**(values | overrides))


def _add(engine: Engine, row: ActivityEntry) -> int:
    with Session(engine) as session:
        session.add(row)
        session.commit()
        assert row.id is not None
        return row.id


def _read(engine: Engine, row_id: int) -> ActivityEntry:
    with Session(engine) as session:
        return session.get_one(ActivityEntry, row_id)


def _refused(engine: Engine, match: str, **overrides: Any) -> None:
    """Assert the row is refused, by an error that shows none of its values."""
    with pytest.raises(IntegrityError, match=match) as caught:
        _add(engine, _entry(note=NOTE, **overrides))
    message = str(caught.value)
    assert NOTE not in message
    for value in overrides.values():
        if value not in (None, ""):
            assert str(value) not in message


def test_columns_and_nullability(db: Engine) -> None:
    columns = inspect(db).get_columns(TABLE)
    assert {column["name"]: column["nullable"] for column in columns} == COLUMNS


def test_column_types(db: Engine) -> None:
    types = {c["name"]: str(c["type"]) for c in inspect(db).get_columns(TABLE)}
    assert types.pop("day") == "DATE"
    for name in ("created_at", "updated_at", "occurred_at"):
        assert types.pop(name) == "DATETIME"
    for name in ("id", "duration_seconds"):
        assert types.pop(name) == "INTEGER"
    assert set(types.values()) == {"VARCHAR"}


def test_constraint_and_index_names(db: Engine) -> None:
    inspector = inspect(db)
    checks = [check["name"] for check in inspector.get_check_constraints(TABLE)]
    assert sorted(checks) == sorted(CHECKS)
    assert inspector.get_unique_constraints(TABLE) == []
    indexes = inspector.get_indexes(TABLE)
    assert {index["name"]: index["column_names"] for index in indexes} == INDEXES
    assert not any(index["unique"] for index in indexes)


def test_primary_key_and_no_foreign_keys(db: Engine) -> None:
    # With AUTOINCREMENT the name is in the model but not in the stored SQL.
    assert ActivityEntry.__table__.primary_key.name == "pk_activity_entry"
    inspector = inspect(db)
    assert inspector.get_pk_constraint(TABLE)["constrained_columns"] == ["id"]
    assert inspector.get_foreign_keys(TABLE) == []


def test_table_uses_autoincrement(db: Engine) -> None:
    with db.connect() as connection:
        sql = connection.scalar(
            text("SELECT sql FROM sqlite_master WHERE name = :name"), {"name": TABLE}
        )
    assert "AUTOINCREMENT" in sql


@pytest.mark.parametrize("keep_one", [False, True], ids=["emptied", "one-left"])
def test_ids_are_not_reused(db: Engine, keep_one: bool) -> None:
    first = _add(db, _entry())
    last = _add(db, _entry())
    assert last > first
    with db.begin() as connection:
        connection.execute(
            text("DELETE FROM activity_entry WHERE id >= :id"),
            {"id": last if keep_one else first},
        )
        left = connection.scalar(text("SELECT count(*) FROM activity_entry"))
    assert left == (1 if keep_one else 0)
    assert _add(db, _entry()) > last


def test_full_row_round_trip(db: Engine) -> None:
    values = {
        "day": DAY,
        "kind": "synthetic_kind",
        "item_type": "synthetic_item",
        "item_id": "item-1",
        "gear": "Synthetic gear",
        "reason": "synthetic_reason",
        "note": NOTE,
        "duration_seconds": 90,
        "subsystem_uid": "subsystem-1",
    }
    local = OCCURRED_AT.astimezone(timezone(timedelta(hours=13)))
    row = _read(db, _add(db, ActivityEntry(occurred_at=local, **values)))
    assert {name: getattr(row, name) for name in values} == values
    assert type(row.day) is date
    assert row.occurred_at == OCCURRED_AT
    assert row.occurred_at.tzinfo is UTC


def test_minimal_row_round_trip(db: Engine) -> None:
    row = _read(db, _add(db, _entry()))
    given = {"day": DAY, "occurred_at": OCCURRED_AT, "kind": "synthetic_kind"}
    assert {name: getattr(row, name) for name in given} == given
    rest = COLUMNS.keys() - given.keys() - {"id", "created_at", "updated_at"}
    assert {getattr(row, name) for name in rest} == {None}


@pytest.mark.parametrize("occurred_at", [None, OCCURRED_AT])
def test_a_lapse_may_have_no_time(db: Engine, occurred_at: datetime | None) -> None:
    row = _read(db, _add(db, _entry(kind="lapse", occurred_at=occurred_at)))
    assert row.occurred_at == occurred_at


def test_zero_duration_is_stored(db: Engine) -> None:
    assert _read(db, _add(db, _entry(duration_seconds=0))).duration_seconds == 0


def test_day_may_differ_from_occurred_at(db: Engine) -> None:
    earlier = date(2029, 12, 30)
    row = _read(db, _add(db, _entry(day=earlier)))
    assert (row.day, row.occurred_at) == (earlier, OCCURRED_AT)


@pytest.mark.parametrize("bad", BAD_NAMES)
def test_badly_written_names_are_refused(db: Engine, bad: str) -> None:
    _refused(db, "ck_activity_entry_kind_format", kind=bad)
    _refused(db, "ck_activity_entry_reason_format", reason=bad)
    _refused(
        db, "ck_activity_entry_item_type_format", item_type=bad, item_id="item-secret"
    )


@pytest.mark.parametrize(
    "link", [{"item_type": "secret_item"}, {"item_id": "item-secret"}]
)
def test_half_an_item_link_is_refused(db: Engine, link: dict[str, str]) -> None:
    _refused(db, "ck_activity_entry_item_link_together", **link)


def test_negative_duration_is_refused(db: Engine) -> None:
    _refused(db, "ck_activity_entry_duration_not_negative", duration_seconds=-1)


def test_only_a_lapse_may_have_no_time(db: Engine) -> None:
    _refused(
        db,
        "ck_activity_entry_occurred_at_unless_lapse",
        kind="secret_kind",
        occurred_at=None,
    )


@pytest.mark.parametrize("column", ["day", "kind"])
def test_day_and_kind_are_required(db: Engine, column: str) -> None:
    _refused(db, f"NOT NULL.*activity_entry.{column}", **{column: None})


def test_naive_occurred_at_is_refused(db: Engine) -> None:
    with pytest.raises(StatementError):
        _add(db, _entry(occurred_at=OCCURRED_AT.replace(tzinfo=None)))


def test_revision_downgrades_and_upgrades(settings: Settings, db: Engine) -> None:
    _add(db, _entry())

    config = alembic_config(settings)
    scripts = ScriptDirectory.from_config(config)
    (revision,) = [script for script in scripts.walk_revisions() if TABLE in script.doc]
    assert isinstance(revision.down_revision, str)

    # Any later revision is undone first, so only this one's table is compared.
    command.downgrade(config, revision.revision)
    before = set(inspect(db).get_table_names())
    assert TABLE in before
    command.downgrade(config, revision.down_revision)
    assert set(inspect(db).get_table_names()) == before - {TABLE}
    with db.connect() as connection:
        names = set(connection.scalars(text("SELECT name FROM sqlite_master")))
    assert names.isdisjoint(INDEXES)

    command.upgrade(config, "head")
    inspector = inspect(db)
    assert before <= set(inspector.get_table_names())
    assert {index["name"] for index in inspector.get_indexes(TABLE)} == set(INDEXES)
    assert _add(db, _entry())
