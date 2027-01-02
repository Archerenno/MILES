"""Tests for the focus timer's tables and their revision (synthetic data only)."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlmodel import Session

from miles.config import Settings
from miles.db.migrate import alembic_config, migrate_to_head
from miles.db.timer import (
    END_KINDS,
    ITEM_TEXT_MAX,
    PAUSE_KINDS,
    DayOff,
    PresessionItem,
    WorkPause,
    WorkRun,
)

# Each table's column names, to whether they accept null.
BASE_COLUMNS = {"id": False, "created_at": False, "updated_at": False}
COLUMNS = {
    "work_run": BASE_COLUMNS
    | {"started_at": False, "ended_at": True, "end_kind": True, "by_hand_at": True},
    "work_pause": BASE_COLUMNS
    | {"run_id": False, "kind": False, "started_at": False, "ended_at": True},
    "day_off": BASE_COLUMNS | {"day": False},
    "presession_item": BASE_COLUMNS | {"text": False, "position": False},
}

CHECKS = {
    "work_run": {
        "ck_work_run_end_together",
        "ck_work_run_end_kind_valid",
        "ck_work_run_end_after_start",
    },
    "work_pause": {"ck_work_pause_kind_valid", "ck_work_pause_end_after_start"},
    "day_off": set(),
    "presession_item": {"ck_presession_item_text_length"},
}

START = "2030-01-02 03:00:00.000000"
BEFORE = "2030-01-02 02:59:59.999999"
END = "2030-01-02 04:00:00.000000"

OPEN_RUN = {"started_at": START}
ENDED_RUN = OPEN_RUN | {"ended_at": END, "end_kind": "stopped"}


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


def _insert(engine: Engine, table: str, values: dict[str, Any]) -> int:
    """Insert with plain SQL, so nothing but the database checks the row."""
    row = {"created_at": START, "updated_at": START} | values
    names = ", ".join(row)
    marks = ", ".join(f":{name}" for name in row)
    with engine.begin() as connection:
        result = connection.execute(
            text(f"INSERT INTO {table} ({names}) VALUES ({marks})"), row
        )
        return result.lastrowid


def _count(engine: Engine, table: str) -> int:
    with engine.connect() as connection:
        return connection.scalar(text(f"SELECT count(*) FROM {table}"))


def _refused(engine: Engine, table: str, match: str, values: dict[str, Any]) -> None:
    before = _count(engine, table)
    with pytest.raises(IntegrityError, match=match):
        _insert(engine, table, values)
    assert _count(engine, table) == before


def _pause(run_id: int, **values: Any) -> dict[str, Any]:
    return {"run_id": run_id, "kind": "needs", "started_at": START} | values


def test_allowed_values() -> None:
    assert END_KINDS == ("stopped", "fixed")
    assert PAUSE_KINDS == ("needs", "off_task")
    assert ITEM_TEXT_MAX == 200


@pytest.mark.parametrize("table", COLUMNS)
def test_columns_checks_and_autoincrement(db: Engine, table: str) -> None:
    inspector = inspect(db)
    columns = inspector.get_columns(table)
    assert {c["name"]: c["nullable"] for c in columns} == COLUMNS[table]
    checks = {c["name"] for c in inspector.get_check_constraints(table)}
    assert checks == CHECKS[table]
    with db.connect() as connection:
        sql = connection.scalar(
            text("SELECT sql FROM sqlite_master WHERE name = :name"), {"name": table}
        )
    assert "AUTOINCREMENT" in sql


def test_types_keys_and_indexes(db: Engine) -> None:
    inspector = inspect(db)
    types = {
        (table, c["name"]): str(c["type"])
        for table in COLUMNS
        for c in inspector.get_columns(table)
    }
    assert types[("day_off", "day")] == "DATE"
    for key in [("work_run", "started_at"), ("work_pause", "ended_at")]:
        assert types[key] == "DATETIME"
    assert [u["name"] for u in inspector.get_unique_constraints("day_off")] == [
        "uq_day_off_day"
    ]
    (key,) = inspector.get_foreign_keys("work_pause")
    assert key["referred_table"] == "work_run"
    assert key["constrained_columns"] == ["run_id"]
    with db.connect() as connection:
        indexes = dict(
            connection.execute(
                text(
                    "SELECT name, sql FROM sqlite_master"
                    " WHERE type = 'index' AND sql IS NOT NULL"
                    " AND tbl_name IN ('work_run', 'work_pause')"
                )
            ).all()
        )
    assert set(indexes) == {
        "ix_work_run_started_at",
        "ix_work_pause_run_id",
        "uq_work_run_open",
        "uq_work_pause_open_run",
    }
    for name in ("uq_work_run_open", "uq_work_pause_open_run"):
        assert indexes[name].startswith("CREATE UNIQUE INDEX")
        assert indexes[name].endswith("WHERE ended_at IS NULL")


@pytest.mark.parametrize(
    ("check", "values"),
    [
        ("end_together", OPEN_RUN | {"ended_at": END}),
        ("end_together", OPEN_RUN | {"end_kind": "stopped"}),
        ("end_kind_valid", ENDED_RUN | {"end_kind": "paused"}),
        ("end_kind_valid", ENDED_RUN | {"end_kind": ""}),
        ("end_after_start", ENDED_RUN | {"ended_at": BEFORE}),
    ],
)
def test_run_checks(db: Engine, check: str, values: dict[str, Any]) -> None:
    _refused(db, "work_run", f"ck_work_run_{check}", values)


@pytest.mark.parametrize("end_kind", END_KINDS)
def test_run_may_end_when_it_started(db: Engine, end_kind: str) -> None:
    _insert(db, "work_run", ENDED_RUN | {"ended_at": START, "end_kind": end_kind})


def test_pause_checks(db: Engine) -> None:
    run = _insert(db, "work_run", OPEN_RUN)
    kind = "ck_work_pause_kind_valid"
    _refused(db, "work_pause", kind, _pause(run, kind="lunch"))
    _refused(
        db,
        "work_pause",
        "ck_work_pause_end_after_start",
        _pause(run, ended_at=BEFORE),
    )
    _refused(db, "work_pause", "NOT NULL", _pause(run, kind=None))
    _refused(db, "work_pause", "NOT NULL", _pause(run, started_at=None))
    _refused(db, "work_pause", "NOT NULL", _pause(run) | {"run_id": None})
    _refused(db, "work_pause", "FOREIGN KEY", _pause(run + 1))
    for value in PAUSE_KINDS:
        _insert(db, "work_pause", _pause(run, kind=value, ended_at=START))


def test_run_needs_a_start(db: Engine) -> None:
    _refused(db, "work_run", "NOT NULL", {"started_at": None})


def test_only_one_open_run(db: Engine) -> None:
    first = _insert(db, "work_run", OPEN_RUN)
    _refused(db, "work_run", "uq_work_run_open", {"started_at": END})
    # Finished runs are never blocked, and never block.
    _insert(db, "work_run", ENDED_RUN)
    _insert(db, "work_run", ENDED_RUN)
    with pytest.raises(IntegrityError, match="uq_work_run_open"):
        with db.begin() as connection:
            connection.execute(
                text("UPDATE work_run SET ended_at = NULL, end_kind = NULL")
            )
    with db.begin() as connection:
        connection.execute(
            text(
                "UPDATE work_run SET ended_at = :end, end_kind = 'stopped'"
                " WHERE id = :id"
            ),
            {"end": END, "id": first},
        )
    _insert(db, "work_run", OPEN_RUN)


def test_only_one_open_pause_for_each_run(db: Engine) -> None:
    first = _insert(db, "work_run", ENDED_RUN)
    second = _insert(db, "work_run", OPEN_RUN)
    _insert(db, "work_pause", _pause(first, ended_at=END))
    _insert(db, "work_pause", _pause(first))
    _refused(db, "work_pause", "work_pause.run_id", _pause(first, kind="off_task"))
    # Another run has its own open pause, and a finished pause never blocks.
    _insert(db, "work_pause", _pause(second))
    _insert(db, "work_pause", _pause(first, ended_at=END))
    with db.begin() as connection:
        connection.execute(text("UPDATE work_pause SET ended_at = :end"), {"end": END})
    _insert(db, "work_pause", _pause(first))


def test_day_off_is_unique_and_required(db: Engine) -> None:
    _insert(db, "day_off", {"day": "2030-01-02"})
    _refused(db, "day_off", "day_off.day", {"day": "2030-01-02"})
    _refused(db, "day_off", "NOT NULL", {"day": None})
    _insert(db, "day_off", {"day": "2030-01-03"})


@pytest.mark.parametrize(
    "value",
    ["", " ", "\t\n", " Item", "Item ", "Item\n", "\rItem", "x" * 201],
)
def test_item_text_is_refused(db: Engine, value: str) -> None:
    values = {"text": value, "position": 0}
    _refused(db, "presession_item", "ck_presession_item_text_length", values)


@pytest.mark.parametrize("value", ["x", "x" * 200, "é" * 200, "Fill the bottle"])
def test_item_text_is_stored(db: Engine, value: str) -> None:
    _insert(db, "presession_item", {"text": value, "position": 0})
    # Two items may share a position, so a reorder can write one row at a time.
    _insert(db, "presession_item", {"text": value, "position": 0})


def test_item_needs_text_and_position(db: Engine) -> None:
    _refused(db, "presession_item", "NOT NULL", {"text": None, "position": 0})
    _refused(db, "presession_item", "NOT NULL", {"text": "Item", "position": None})


def _add(engine: Engine, row: Any) -> int:
    with Session(engine) as session:
        session.add(row)
        session.commit()
        assert row.id is not None
        return row.id


def test_models_round_trip(db: Engine) -> None:
    zone = timezone(timedelta(hours=13))
    started = datetime(2030, 1, 2, 16, 0, 0, 5, tzinfo=zone)
    run_id = _add(db, WorkRun(started_at=started))
    _add(db, WorkPause(run_id=run_id, kind="off_task", started_at=started))
    _add(db, DayOff(day=date(2030, 1, 2)))
    item_id = _add(db, PresessionItem(text="Synthetic item", position=3))
    with Session(db) as session:
        run = session.get_one(WorkRun, run_id)
        assert run.started_at == started
        assert run.started_at.tzinfo == UTC
        assert run.ended_at is None and run.end_kind is None
        assert session.get_one(DayOff, 1).day == date(2030, 1, 2)
        assert session.get_one(PresessionItem, item_id).position == 3


@pytest.mark.parametrize(
    "row",
    [
        lambda naive: WorkRun(started_at=naive),
        lambda naive: WorkPause(run_id=1, kind="needs", started_at=naive),
    ],
)
def test_naive_instants_are_refused(db: Engine, row: Callable[[datetime], Any]) -> None:
    with pytest.raises(StatementError, match="naive datetime"):
        _add(db, row(datetime(2030, 1, 2)))


@pytest.mark.parametrize(
    "make",
    [
        lambda: WorkRun(
            started_at=datetime(2030, 1, 2, tzinfo=UTC),
            ended_at=datetime(2030, 1, 2, tzinfo=UTC),
            end_kind="stopped",
        ),
        lambda: DayOff(day=date(2030, 1, 2)),
        lambda: PresessionItem(text="Synthetic item", position=0),
    ],
)
def test_ids_are_not_reused(db: Engine, make: Callable[[], Any]) -> None:
    first = _add(db, make())
    with Session(db) as session:
        row = session.get_one(type(make()), first)
        session.delete(row)
        session.commit()
    assert _add(db, make()) > first


def test_revision_downgrades_and_upgrades(settings: Settings, db: Engine) -> None:
    run_id = _insert(db, "work_run", OPEN_RUN)
    _insert(db, "work_pause", _pause(run_id))

    config = alembic_config(settings)
    scripts = ScriptDirectory.from_config(config)
    (revision,) = [
        script for script in scripts.walk_revisions() if "focus timer" in script.doc
    ]
    assert revision.down_revision == "e21617475b99"

    # Any later revision is undone first, so only this one's tables are compared.
    command.downgrade(config, revision.revision)
    before = set(inspect(db).get_table_names())
    command.downgrade(config, revision.down_revision)
    assert set(inspect(db).get_table_names()) == before - set(COLUMNS)
    command.upgrade(config, "head")
    assert before <= set(inspect(db).get_table_names())
    _insert(db, "work_run", OPEN_RUN)
    _refused(db, "work_run", "uq_work_run_open", OPEN_RUN)
