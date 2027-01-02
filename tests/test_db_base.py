"""Tests for the base model, metadata, sessions and registry (synthetic data)."""

import subprocess
import sys
from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import CheckConstraint, Engine, inspect, text
from sqlalchemy.exc import StatementError
from sqlmodel import Field, Session, SQLModel, select

from miles.db import (
    NAMING_CONVENTION,
    MilesModel,
    UTCDateTime,
    base,
    iter_session,
    metadata,
)

T0 = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
T1 = T0 + timedelta(hours=3)


class Item(MilesModel, table=True):
    __tablename__ = "test_item"

    name: str = "synthetic"
    due: datetime | None = Field(default=None, sa_type=UTCDateTime)


class Constrained(MilesModel, table=True):
    __tablename__ = "test_constrained"
    __table_args__ = (CheckConstraint("size > 0", name="size_positive"),)

    code: str = Field(unique=True)
    label: str = Field(index=True)
    size: int
    item_id: int = Field(foreign_key="test_item.id")


TABLES = [metadata.tables["test_item"], metadata.tables["test_constrained"]]


@pytest.fixture
def db(engine: Engine) -> Engine:
    metadata.create_all(engine, tables=TABLES)
    return engine


def _set_clock(monkeypatch: pytest.MonkeyPatch, instant: datetime) -> None:
    monkeypatch.setattr(base, "utc_now", lambda: instant)


def _assert_utc(value: datetime) -> None:
    assert value.tzinfo is not None
    assert value.utcoffset() == timedelta(0)


def test_insert_sets_id_and_aware_utc_timestamps(db: Engine) -> None:
    item = Item()
    assert item.id is None
    before = datetime.now(UTC)
    with Session(db) as session:
        session.add(item)
        session.commit()
        assert isinstance(item.id, int)
        _assert_utc(item.created_at)
        _assert_utc(item.updated_at)
        assert item.updated_at >= item.created_at
        assert abs(item.created_at - before) < timedelta(minutes=1)


def test_update_advances_updated_at_only(
    db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_clock(monkeypatch, T0)
    with Session(db) as session:
        item = Item()
        session.add(item)
        session.commit()
        assert (item.created_at, item.updated_at) == (T0, T0)

        _set_clock(monkeypatch, T1)
        item.name = "changed"
        session.commit()
        assert (item.created_at, item.updated_at) == (T0, T1)


def test_timestamps_read_back_as_aware_utc(
    db: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_clock(monkeypatch, T0)
    with Session(db) as session:
        session.add(Item())
        session.commit()
    with Session(db) as session:
        item = session.exec(select(Item)).one()
        for value in (item.created_at, item.updated_at):
            _assert_utc(value)
            assert value == T0


def test_aware_non_utc_datetime_is_stored_as_utc(db: Engine) -> None:
    local = datetime(2030, 6, 1, 9, 30, tzinfo=timezone(timedelta(hours=10)))
    with Session(db) as session:
        session.add(Item(due=local))
        session.commit()
    with Session(db) as session:
        due = session.exec(select(Item)).one().due
        _assert_utc(due)
        assert due == local
        stored = session.scalar(text("SELECT due FROM test_item"))
        assert stored.startswith("2030-05-31 23:30:00")


def test_naive_datetime_is_rejected(db: Engine) -> None:
    with Session(db) as session:
        session.add(Item(due=datetime(2030, 6, 1, 9, 30)))
        with pytest.raises(StatementError, match="naive datetime") as excinfo:
            session.commit()
        assert isinstance(excinfo.value.orig, ValueError)


def test_constraint_names_follow_the_convention(db: Engine) -> None:
    table = "test_constrained"
    inspector = inspect(db)
    assert inspector.get_pk_constraint(table)["name"] == "pk_test_constrained"
    assert [c["name"] for c in inspector.get_unique_constraints(table)] == [
        "uq_test_constrained_code"
    ]
    assert [c["name"] for c in inspector.get_indexes(table)] == [
        "ix_test_constrained_label"
    ]
    assert [c["name"] for c in inspector.get_foreign_keys(table)] == [
        "fk_test_constrained_item_id_test_item"
    ]
    assert [c["name"] for c in inspector.get_check_constraints(table)] == [
        "ck_test_constrained_size_positive"
    ]


def test_metadata_is_shared_and_carries_the_convention() -> None:
    assert metadata is SQLModel.metadata
    assert metadata.naming_convention == NAMING_CONVENTION


def test_iter_session_discards_uncommitted_work(db: Engine) -> None:
    sessions = iter_session(db)
    session = next(sessions)
    assert isinstance(session, Session)
    assert session.get_bind() is db
    session.add(Item())
    session.flush()
    sessions.close()
    assert not session.in_transaction()
    with Session(db) as other:
        assert other.exec(select(Item)).all() == []


def test_iter_session_closes_on_error(db: Engine) -> None:
    sessions = iter_session(db)
    session = next(sessions)
    session.add(Item())
    session.flush()
    with pytest.raises(RuntimeError, match="synthetic"):
        sessions.throw(RuntimeError("synthetic"))
    assert not session.in_transaction()
    assert list(session) == []


def test_registry_registers_exactly_the_known_tables() -> None:
    # A subprocess, because the test models here share the same metadata.
    code = (
        "import miles.db.models\n"
        "from miles.db import metadata\n"
        "expected = {'ai_call', 'system', 'system_primitive', 'ledger_entry',"
        " 'active_system', 'calendar', 'calendar_event', 'calendar_source',"
        " 'conversation', 'message', 'activity_entry', 'question', 'system_change',"
        " 'work_run', 'work_pause', 'day_off', 'presession_item',"
        " 'garmin_run', 'garmin_run_correction', 'garmin_pull_state',"
        " 'task_list', 'task', 'tag', 'task_tag',"
        " 'task_occurrence', 'checklist_template', 'checklist_section',"
        " 'checklist_item', 'checklist_series', 'checklist_occurrence',"
        " 'checklist_occurrence_task'}\n"
        "assert set(metadata.tables) == expected, sorted(metadata.tables)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
