"""Tests for the Garmin tables and their revision (synthetic data only)."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import CheckConstraint, Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from miles.config import Settings
from miles.db.base import MilesModel
from miles.db.calendar import CalendarSource
from miles.db.garmin import (
    PULL_ERRORS,
    GarminPullState,
    GarminRun,
    GarminRunCorrection,
)
from miles.db.migrate import alembic_config, migrate_to_head
from miles.db.timer import DayOff

BASE_COLUMNS = {"id": False, "created_at": False, "updated_at": False}

# Column name to whether it accepts null.
COLUMNS = {
    "garmin_run": BASE_COLUMNS
    | {
        "activity_id": False,
        "started_local": False,
        "started_at": False,
        "distance_m": True,
        "duration_s": True,
        "moving_duration_s": True,
        "average_speed_mps": True,
        "elevation_gain_m": True,
        "average_hr": True,
        "max_hr": True,
        "removed_at": True,
    },
    "garmin_run_correction": BASE_COLUMNS
    | {
        "garmin_run_id": False,
        "started_local": True,
        "distance_m": True,
        "duration_s": True,
        "pace_s_per_km": True,
        "elevation_gain_m": True,
        "average_hr": True,
        "max_hr": True,
    },
    "garmin_pull_state": BASE_COLUMNS
    | {
        "last_attempt_at": True,
        "last_success_at": True,
        "last_error": True,
        "last_error_class": True,
        "last_partial": False,
        "failure_count": False,
        "next_attempt_at": True,
        "key_mark": True,
        "key_first_ok_at": True,
        "key_expiry_seen": True,
    },
}

CHECKS = {
    "garmin_run": {"ck_garmin_run_started_local_form"},
    "garmin_run_correction": {
        f"ck_garmin_run_correction_{name}"
        for name in (
            "started_local_form",
            "distance_m_positive",
            "duration_s_positive",
            "pace_s_per_km_positive",
            "elevation_gain_m_not_negative",
            "average_hr_range",
            "max_hr_range",
        )
    },
    "garmin_pull_state": {
        "ck_garmin_pull_state_single_row",
        "ck_garmin_pull_state_last_error_valid",
    },
}

UNIQUES = {
    "garmin_run": {"uq_garmin_run_activity_id": ["activity_id"]},
    "garmin_run_correction": {
        "uq_garmin_run_correction_garmin_run_id": ["garmin_run_id"]
    },
    "garmin_pull_state": {},
}

TABLES = tuple(COLUMNS)

STARTED_AT = datetime(2031, 3, 4, 9, 0, tzinfo=UTC)
STARTED_LOCAL = "2031-03-04T10:00:00"

BAD_TIMES = (
    "",
    "2031-03-04",
    "2031-03-04T10:00",
    "2031-03-04 10:00:00",
    "2031-03-04T10:00:00Z",
    "2031-03-04T10:00:00+01:00",
    "x2031-03-04T10:00:00",
    "2031-3-04T10:00:00",
    "203a-03-04T10:00:00",
)


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


@pytest.fixture
def run_id(db: Engine) -> int:
    """The id of a stored run for a correction to belong to."""
    return _add(db, _run())


def _run(**overrides: Any) -> GarminRun:
    values: dict[str, Any] = {
        "activity_id": 1,
        "started_local": STARTED_LOCAL,
        "started_at": STARTED_AT,
    }
    return GarminRun(**(values | overrides))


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
def test_constraint_names(db: Engine, table: str) -> None:
    inspector = inspect(db)
    checks = [check["name"] for check in inspector.get_check_constraints(table)]
    assert sorted(checks) == sorted(CHECKS[table])
    assert {
        unique["name"]: unique["column_names"]
        for unique in inspector.get_unique_constraints(table)
    } == UNIQUES[table]


@pytest.mark.parametrize("model", [GarminRun, GarminRunCorrection, GarminPullState])
def test_model_and_revision_agree_on_the_checks(
    db: Engine, model: type[MilesModel]
) -> None:
    # The drift check doesn't compare CHECK constraints.
    table = model.__table__
    declared = {
        str(constraint.name): str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    stored = inspect(db).get_check_constraints(table.name)
    assert declared == {check["name"]: check["sqltext"] for check in stored}


def test_the_only_foreign_key_is_the_corrections_run(db: Engine) -> None:
    inspector = inspect(db)
    assert inspector.get_foreign_keys("garmin_run") == []
    assert inspector.get_foreign_keys("garmin_pull_state") == []
    (key,) = inspector.get_foreign_keys("garmin_run_correction")
    assert key["name"] == "fk_garmin_run_correction_garmin_run_id_garmin_run"
    assert key["constrained_columns"] == ["garmin_run_id"]
    assert (key["referred_table"], key["referred_columns"]) == ("garmin_run", ["id"])
    assert key["options"] == {}


@pytest.mark.parametrize("activity_id", [2**32 + 1, 2**53 + 1, 2**63 - 1])
def test_a_64_bit_activity_id_is_stored_exactly(db: Engine, activity_id: int) -> None:
    row_id = _add(db, _run(activity_id=activity_id))
    with Session(db) as session:
        assert session.get_one(GarminRun, row_id).activity_id == activity_id
    with db.connect() as connection:
        stored = connection.execute(
            text("SELECT activity_id, typeof(activity_id) FROM garmin_run")
        ).one()
    assert tuple(stored) == (activity_id, "integer")


def test_run_round_trip_keeps_values_unrounded(db: Engine) -> None:
    values: dict[str, Any] = {
        "distance_m": 8012.345,
        "duration_s": 2710.5,
        "moving_duration_s": 2700.25,
        "average_speed_mps": 2.956,
        "elevation_gain_m": 61.75,
        "average_hr": 148,
        "max_hr": 171,
        "removed_at": STARTED_AT + timedelta(days=1),
    }
    row_id = _add(db, _run(**values))
    with Session(db) as session:
        row = session.get_one(GarminRun, row_id)
        assert {name: getattr(row, name) for name in values} == values
        assert row.started_at == STARTED_AT
        assert row.started_at.tzinfo is UTC


def test_one_row_per_activity(db: Engine) -> None:
    _add(db, _run())
    with pytest.raises(IntegrityError, match="UNIQUE"):
        _add(db, _run(started_local="2031-03-05T10:00:00"))


@pytest.mark.parametrize("bad", BAD_TIMES)
def test_run_refuses_a_badly_written_start(db: Engine, bad: str) -> None:
    with pytest.raises(IntegrityError, match="ck_garmin_run_started_local_form"):
        _add(db, _run(started_local=bad))


@pytest.mark.parametrize("bad", BAD_TIMES)
def test_correction_refuses_a_badly_written_start(
    db: Engine, run_id: int, bad: str
) -> None:
    check = "ck_garmin_run_correction_started_local_form"
    with pytest.raises(IntegrityError, match=check):
        _add(db, GarminRunCorrection(garmin_run_id=run_id, started_local=bad))


@pytest.mark.parametrize(
    ("column", "value", "check"),
    [
        ("distance_m", 0, "distance_m_positive"),
        ("distance_m", -1, "distance_m_positive"),
        ("duration_s", 0, "duration_s_positive"),
        ("duration_s", -1, "duration_s_positive"),
        ("pace_s_per_km", 0, "pace_s_per_km_positive"),
        ("pace_s_per_km", -1, "pace_s_per_km_positive"),
        ("elevation_gain_m", -0.1, "elevation_gain_m_not_negative"),
        ("average_hr", 0, "average_hr_range"),
        ("average_hr", 301, "average_hr_range"),
        ("max_hr", 0, "max_hr_range"),
        ("max_hr", 301, "max_hr_range"),
    ],
)
def test_correction_refuses_a_value_out_of_limits(
    db: Engine, run_id: int, column: str, value: float, check: str
) -> None:
    with pytest.raises(IntegrityError, match=f"ck_garmin_run_correction_{check}"):
        _add(db, GarminRunCorrection(garmin_run_id=run_id, **{column: value}))


@pytest.mark.parametrize(
    "values",
    [
        {"started_local": STARTED_LOCAL},
        {"distance_m": 0.1, "duration_s": 0.1, "pace_s_per_km": 0.1},
        {"elevation_gain_m": 0},
        {"average_hr": 1, "max_hr": 1},
        {"average_hr": 300, "max_hr": 300},
        {},
    ],
    ids=str,
)
def test_correction_accepts_values_within_limits(
    db: Engine, run_id: int, values: dict[str, Any]
) -> None:
    row_id = _add(db, GarminRunCorrection(garmin_run_id=run_id, **values))
    with Session(db) as session:
        row = session.get_one(GarminRunCorrection, row_id)
        for name in COLUMNS["garmin_run_correction"]:
            if name not in BASE_COLUMNS and name != "garmin_run_id":
                assert getattr(row, name) == values.get(name)


def test_one_correction_per_run(db: Engine, run_id: int) -> None:
    _add(db, GarminRunCorrection(garmin_run_id=run_id, distance_m=1))
    with pytest.raises(IntegrityError, match="UNIQUE"):
        _add(db, GarminRunCorrection(garmin_run_id=run_id, duration_s=1))
    other = _add(db, _run(activity_id=2))
    assert _add(db, GarminRunCorrection(garmin_run_id=other, distance_m=1))


def test_a_correction_needs_a_run(db: Engine) -> None:
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        _add(db, GarminRunCorrection(garmin_run_id=99))


def test_a_corrected_run_cannot_be_deleted(db: Engine, run_id: int) -> None:
    _add(db, GarminRunCorrection(garmin_run_id=run_id, distance_m=1))
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        _delete(db, "garmin_run", run_id)


@pytest.mark.parametrize("table", ["garmin_run", "garmin_run_correction"])
def test_ids_are_not_reused(db: Engine, run_id: int, table: str) -> None:
    def add() -> int:
        if table == "garmin_run":
            return _add(db, _run(activity_id=2))
        return _add(db, GarminRunCorrection(garmin_run_id=run_id))

    first = add()
    _delete(db, table, first)
    assert add() > first


def test_state_starts_empty_with_id_1(db: Engine) -> None:
    assert _add(db, GarminPullState()) == 1
    with Session(db) as session:
        row = session.get_one(GarminPullState, 1)
        assert (row.last_partial, row.failure_count) == (False, 0)
        assert (row.last_error, row.key_mark) == (None, None)


@pytest.mark.parametrize("row_id", [None, 1, 2], ids=["no-id", "same-id", "new-id"])
def test_a_second_state_row_is_refused(db: Engine, row_id: int | None) -> None:
    _add(db, GarminPullState())
    match = "UNIQUE" if row_id == 1 else "ck_garmin_pull_state_single_row"
    with pytest.raises(IntegrityError, match=match):
        _add(db, GarminPullState(id=row_id))


def test_state_can_be_written_again_after_a_delete(db: Engine) -> None:
    _delete(db, "garmin_pull_state", _add(db, GarminPullState()))
    assert _add(db, GarminPullState()) == 1


@pytest.mark.parametrize("error", [*PULL_ERRORS, None])
def test_state_accepts_listed_errors(db: Engine, error: str | None) -> None:
    assert _add(db, GarminPullState(last_error=error))


def test_listed_errors() -> None:
    assert PULL_ERRORS == (
        "key_refused",
        "unreachable",
        "rejected",
        "storage_failed",
    )


@pytest.mark.parametrize("error", ["", "auth_failed", "UNREACHABLE"])
def test_state_refuses_an_unknown_error(db: Engine, error: str) -> None:
    with pytest.raises(IntegrityError, match="ck_garmin_pull_state_last_error_valid"):
        _add(db, GarminPullState(last_error=error))


def _all_rows(engine: Engine, tables: set[str]) -> dict[str, list[tuple[Any, ...]]]:
    with engine.connect() as connection:
        return {
            table: [
                tuple(row)
                for row in connection.execute(text(f'SELECT * FROM "{table}"'))
            ]
            for table in tables
        }


def test_revision_keeps_existing_rows_both_ways(
    settings: Settings, engine: Engine
) -> None:
    config = alembic_config(settings)
    scripts = ScriptDirectory.from_config(config)
    (revision,) = [
        script for script in scripts.walk_revisions() if "garmin" in script.doc
    ]
    assert isinstance(revision.down_revision, str)

    command.upgrade(config, revision.down_revision)
    _add(engine, CalendarSource(source="google", last_outcome="ok"))
    _add(engine, DayOff(day=date(2031, 3, 4)))
    existing = set(inspect(engine).get_table_names()) - {"alembic_version"}
    assert not existing & set(TABLES)
    before = _all_rows(engine, existing)
    assert before["calendar_source"] and before["day_off"]

    command.upgrade(config, revision.revision)
    assert set(inspect(engine).get_table_names()) >= existing | set(TABLES)
    assert _all_rows(engine, existing) == before

    command.downgrade(config, revision.down_revision)
    assert set(inspect(engine).get_table_names()) == existing | {"alembic_version"}
    assert _all_rows(engine, existing) == before

    command.upgrade(config, "head")
    assert set(TABLES) <= set(inspect(engine).get_table_names())
