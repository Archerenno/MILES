"""Tests for the systems storage tables and their revision (synthetic data only).

Every test migrates with ``migrate_to_head``; none uses ``create_all``. Anything
written is read back through a new session.
"""

import subprocess
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from conftest import SRC, head_revision, imported_names
from miles.config import Settings
from miles.db.migrate import alembic_config, current_revision, migrate_to_head
from miles.db.systems import ActiveSystem, LedgerEntry, System, SystemPrimitive

TABLES = ["system", "system_primitive", "ledger_entry", "active_system"]

# Column name -> nullable, as in the plan's "Design notes".
COMMON = {"id": False, "created_at": False, "updated_at": False}
COLUMNS = {
    "system": {
        **COMMON,
        "uid": False,
        "parent_id": True,
        "name": False,
        "description": False,
        "archived_at": True,
        "version": False,
    },
    "system_primitive": {
        **COMMON,
        "uid": False,
        "system_id": False,
        "kind": False,
        "schema_version": False,
        "name": False,
        "notes": False,
        "definition": False,
        "state": False,
        "definition_version": False,
        "state_version": False,
        "archived_at": True,
    },
    "ledger_entry": {
        **COMMON,
        "uid": False,
        "primitive_id": False,
        "amount": False,
        "reason": False,
        "rule_id": True,
        "occurred_at": False,
    },
    "active_system": {**COMMON, "system_id": True},
}

UNIQUE = {
    "system": ["uq_system_uid"],
    "system_primitive": ["uq_system_primitive_uid"],
    "ledger_entry": ["uq_ledger_entry_uid"],
    "active_system": [],
}
FOREIGN_KEYS = {
    "system": ["fk_system_parent_id_system"],
    "system_primitive": ["fk_system_primitive_system_id_system"],
    "ledger_entry": ["fk_ledger_entry_primitive_id_system_primitive"],
    "active_system": ["fk_active_system_system_id_system"],
}
INDEXES = {
    "system": [],
    "system_primitive": ["ix_system_primitive_system_id"],
    "ledger_entry": ["ix_ledger_entry_primitive_id"],
    "active_system": [],
}
CHECKS = {
    "system": [],
    "system_primitive": [],
    "ledger_entry": [],
    "active_system": ["ck_active_system_single_row"],
}

WHEN = datetime(2030, 3, 4, 5, 6, 7, tzinfo=UTC)


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The app engine on a database migrated to head."""
    migrate_to_head(settings)
    return engine


def _add(engine: Engine, *rows: object) -> None:
    # Rows keep their loaded values after the session closes, so ids can be read.
    with Session(engine, expire_on_commit=False) as session:
        for row in rows:
            session.add(row)
            session.flush()
        session.commit()


def _system(uid: str = "sys-a", **fields: object) -> System:
    return System(uid=uid, name="Synthetic system", **fields)


def _primitive(
    system_id: int, uid: str = "prim-a", **fields: object
) -> SystemPrimitive:
    values: dict[str, object] = {
        "uid": uid,
        "system_id": system_id,
        "kind": "counter",
        "schema_version": 1,
        "name": "Synthetic counter",
        "definition": {"limit": 3},
    }
    return SystemPrimitive(**{**values, **fields})


def test_every_table_uses_autoincrement(db: Engine) -> None:
    with db.connect() as connection:
        for table in TABLES:
            sql = connection.scalar(
                text(
                    "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = :t"
                ),
                {"t": table},
            )
            assert "AUTOINCREMENT" in sql, table


def test_ids_are_not_reused(db: Engine) -> None:
    _add(db, _system("sys-a"))
    with db.begin() as connection:
        first = connection.scalar(text("SELECT id FROM system"))
        connection.execute(text("DELETE FROM system"))
    _add(db, _system("sys-b"))
    with Session(db) as session:
        second = session.exec(select(System)).one().id
    assert second is not None
    assert second > first


def test_columns_and_nullability(db: Engine) -> None:
    inspector = inspect(db)
    for table, expected in COLUMNS.items():
        columns = {c["name"]: c["nullable"] for c in inspector.get_columns(table)}
        assert columns == expected, table


def test_constraint_and_index_names(db: Engine) -> None:
    inspector = inspect(db)
    for table in TABLES:
        uniques = inspector.get_unique_constraints(table)
        foreign_keys = inspector.get_foreign_keys(table)
        indexes = inspector.get_indexes(table)
        assert sorted(c["name"] for c in uniques) == UNIQUE[table], table
        assert sorted(c["name"] for c in foreign_keys) == FOREIGN_KEYS[table], table
        assert sorted(c["name"] for c in indexes) == INDEXES[table], table
        assert all(not index["unique"] for index in indexes), table
        checks = inspector.get_check_constraints(table)
        assert sorted(c["name"] for c in checks) == CHECKS[table], table
        # Only single-column constraints and indexes.
        for constraint in [*uniques, *indexes]:
            assert len(constraint["column_names"]) == 1, (table, constraint)
        for constraint in foreign_keys:
            assert len(constraint["constrained_columns"]) == 1, (table, constraint)
        assert inspector.get_pk_constraint(table)["constrained_columns"] == ["id"]


def test_active_system_holds_one_row(db: Engine) -> None:
    _add(db, ActiveSystem())
    with Session(db) as session:
        row = session.exec(select(ActiveSystem)).one()
        assert row.id == 1
        assert row.system_id is None

        session.add(ActiveSystem())
        with pytest.raises(IntegrityError, match="ck_active_system_single_row"):
            session.commit()


@pytest.mark.parametrize("column", ["definition", "state"])
def test_json_columns_refuse_none(db: Engine, column: str) -> None:
    _add(db, _system())
    with Session(db) as session:
        session.add(_primitive(1, **{column: None}))
        with pytest.raises(IntegrityError, match="NOT NULL"):
            session.commit()
    with db.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM system_primitive")) == 0


def test_round_trip(db: Engine) -> None:
    archived = datetime(2030, 1, 2, 9, 0, tzinfo=timezone(timedelta(hours=10)))
    definition = {"zeta": 1, "alpha": [1, 2], "mid": {"b": True, "a": None}}
    parent = _system("sys-parent")
    _add(db, parent)
    child = _system("sys-child", parent_id=parent.id, archived_at=archived)
    _add(db, child)
    primitive = _primitive(child.id, definition=definition)
    _add(db, primitive)
    entry = LedgerEntry(
        uid="entry-a",
        primitive_id=primitive.id,
        amount=-2,
        reason="Synthetic reason",
        occurred_at=WHEN,
    )
    _add(db, entry)

    with Session(db) as session:
        stored_parent = session.get(System, parent.id)
        stored_child = session.get(System, child.id)
        stored_primitive = session.get(SystemPrimitive, primitive.id)
        stored_entry = session.get(LedgerEntry, entry.id)

    assert stored_parent is not None
    assert stored_parent.description == ""
    assert stored_parent.version == 1
    assert stored_parent.parent_id is None
    assert stored_parent.archived_at is None

    assert stored_child is not None
    assert stored_child.parent_id == parent.id
    assert stored_child.archived_at == archived
    assert stored_child.archived_at.tzinfo is UTC

    assert stored_primitive is not None
    assert stored_primitive.notes == ""
    assert stored_primitive.state == {}
    assert stored_primitive.definition_version == 1
    assert stored_primitive.state_version == 1
    assert stored_primitive.definition == definition
    assert list(stored_primitive.definition) == ["zeta", "alpha", "mid"]
    assert list(stored_primitive.definition["mid"]) == ["b", "a"]

    assert stored_entry is not None
    assert stored_entry.primitive_id == primitive.id
    assert stored_entry.amount == -2
    assert stored_entry.reason == "Synthetic reason"
    assert stored_entry.rule_id is None
    assert stored_entry.occurred_at == WHEN
    assert stored_entry.occurred_at.tzinfo is UTC


def test_foreign_keys_are_enforced(db: Engine) -> None:
    with Session(db) as session:
        session.add(_primitive(999))
        with pytest.raises(IntegrityError, match="FOREIGN KEY"):
            session.commit()


ENV_LOADS_REGISTRY = """
import sys
from pathlib import Path

from miles.config import Settings
from miles.db.migrate import migrate_to_head

assert "miles.db.models" not in sys.modules
db_path, private_dir = map(Path, sys.argv[1:])
migrate_to_head(Settings(db_path=db_path, private_dir=private_dir))
assert "miles.db.models" in sys.modules

from miles.db import metadata

expected = {"ai_call", "system", "system_primitive", "ledger_entry", "active_system"}
expected |= {"calendar", "calendar_event", "calendar_source"}
expected |= {"conversation", "message"}
expected |= {"activity_entry"}
expected |= {"question", "system_change"}
expected |= {"garmin_run", "garmin_run_correction", "garmin_pull_state"}
expected |= {"work_run", "work_pause", "day_off", "presession_item"}
expected |= {"task_list", "task", "tag", "task_tag", "task_occurrence"}
expected |= {"checklist_template", "checklist_section", "checklist_item"}
expected |= {"checklist_series", "checklist_occurrence", "checklist_occurrence_task"}
assert set(metadata.tables) == expected, sorted(metadata.tables)
"""


def test_env_loads_the_model_registry(settings: Settings) -> None:
    # A subprocess, because other test modules have imported the registry here.
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            ENV_LOADS_REGISTRY,
            str(settings.db_path),
            str(settings.private_dir),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_env_imports_the_model_registry() -> None:
    env = SRC / "miles" / "migrations" / "env.py"
    assert "miles.db.models" in imported_names(Path(env))


def test_down_and_up_again(settings: Settings, engine: Engine) -> None:
    migrate_to_head(settings)
    command.downgrade(alembic_config(settings), "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    migrate_to_head(settings)
    assert set(TABLES) <= set(inspect(engine).get_table_names())
    assert current_revision(engine) == head_revision(settings)
