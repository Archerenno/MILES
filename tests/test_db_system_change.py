"""Tests for the system_change table and its revision (synthetic data only)."""

import json
from datetime import UTC, datetime
from typing import Any

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from miles.config import Settings
from miles.db.conversation import Conversation, Message
from miles.db.migrate import alembic_config, migrate_to_head
from miles.db.system_change import OPEN_STATUSES, STATUSES, SystemChange

TABLE = "system_change"

# Column name to whether it accepts null.
COLUMNS = {
    "id": False,
    "created_at": False,
    "updated_at": False,
    "status": False,
    "request_text": False,
    "message_id": True,
    "document_key": False,
    "document_title": False,
    "heading_path": False,
    "start_line": False,
    "before_line_count": False,
    "before_text": False,
    "after_text": False,
    "owner_edited": False,
    "conflicts": False,
    "checked_headings": False,
    "downgraded": False,
    "base_sha256": False,
    "after_sha256": True,
    "copy_name": True,
    "decided_at": True,
    "undone_at": True,
}

CHECKS = {
    "ck_system_change_status_valid",
    "ck_system_change_start_line_not_negative",
    "ck_system_change_before_line_count_not_negative",
    "ck_system_change_approval_columns",
}

SECRET = "Synthetic private words"
NOW = datetime(2030, 1, 2, 3, 4, 5, 678, tzinfo=UTC)

DRAFT: dict[str, Any] = {
    "status": "draft",
    "request_text": SECRET,
    "document_key": "synthetic-key",
    "document_title": "Synthetic title",
    "heading_path": ["Synthetic", "Part"],
    "start_line": 0,
    "before_line_count": 0,
    "before_text": "",
    "after_text": SECRET,
    "owner_edited": False,
    "conflicts": [],
    "checked_headings": [["Synthetic"]],
    "downgraded": False,
    "base_sha256": "a" * 64,
}
APPROVED = {"after_sha256": "b" * 64, "copy_name": "synthetic.bak"}


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


def _insert_raw(engine: Engine, values: dict[str, Any]) -> None:
    """Insert with plain SQL, so nothing but the database checks the row."""
    row = {"created_at": NOW, "updated_at": NOW} | DRAFT | values
    names = ", ".join(row)
    marks = ", ".join(f":{name}" for name in row)
    stored = {
        name: value.strftime("%Y-%m-%d %H:%M:%S.%f")
        if isinstance(value, datetime)
        else json.dumps(value)
        if isinstance(value, list)
        else value
        for name, value in row.items()
    }
    with engine.begin() as connection:
        connection.execute(
            text(f"INSERT INTO {TABLE} ({names}) VALUES ({marks})"), stored
        )


def _count(engine: Engine) -> int:
    with engine.connect() as connection:
        return connection.scalar(text(f"SELECT count(*) FROM {TABLE}"))


def _refused(engine: Engine, match: str, values: dict[str, Any]) -> None:
    before = _count(engine)
    with pytest.raises(IntegrityError, match=match) as caught:
        _insert_raw(engine, values)
    assert SECRET not in str(caught.value)
    assert _count(engine) == before


def test_columns_and_nullability(db: Engine) -> None:
    columns = inspect(db).get_columns(TABLE)
    assert {column["name"]: column["nullable"] for column in columns} == COLUMNS


def test_constraint_and_index_names(db: Engine) -> None:
    checks = [check["name"] for check in inspect(db).get_check_constraints(TABLE)]
    assert sorted(checks) == sorted(CHECKS)
    with db.connect() as connection:
        indexes = set(
            connection.scalars(
                text(
                    "SELECT name FROM sqlite_master"
                    " WHERE type = 'index' AND tbl_name = :table"
                ),
                {"table": TABLE},
            )
        )
    assert indexes == {"uq_system_change_open", "ix_system_change_message_id"}


def test_model_and_revision_agree_on_the_open_statuses(db: Engine) -> None:
    with db.connect() as connection:
        sql = connection.scalar(
            text("SELECT sql FROM sqlite_master WHERE name = 'uq_system_change_open'")
        )
    listed = ", ".join(f"'{status}'" for status in OPEN_STATUSES)
    assert sql.count(f"status IN ({listed})") == 2


def test_listed_values() -> None:
    assert STATUSES == (
        "draft",
        "applying",
        "applied",
        "undoing",
        "undone",
        "discarded",
        "needs_check",
    )
    assert OPEN_STATUSES == ("draft", "applying", "undoing")


@pytest.mark.parametrize("status", STATUSES)
def test_every_status_is_accepted(db: Engine, status: str) -> None:
    _insert_raw(db, APPROVED | {"status": status})


@pytest.mark.parametrize("bad", ["other", "", "Draft"])
def test_unknown_status_is_refused(db: Engine, bad: str) -> None:
    _refused(db, "ck_system_change_status_valid", {"status": bad})


@pytest.mark.parametrize("column", ["start_line", "before_line_count"])
def test_negative_positions_are_refused(db: Engine, column: str) -> None:
    _refused(db, f"ck_system_change_{column}_not_negative", {column: -1})


@pytest.mark.parametrize("status", ["applying", "applied", "undoing", "undone"])
@pytest.mark.parametrize("column", sorted(APPROVED))
def test_approved_rows_need_the_hash_and_the_copy(
    db: Engine, status: str, column: str
) -> None:
    values = APPROVED | {"status": status, column: None}
    _refused(db, "ck_system_change_approval_columns", values)


@pytest.mark.parametrize("first", OPEN_STATUSES)
@pytest.mark.parametrize("second", OPEN_STATUSES)
def test_only_one_open_row(db: Engine, first: str, second: str) -> None:
    _insert_raw(db, APPROVED | {"status": first})
    _refused(db, "uq_system_change_open", APPROVED | {"status": second})


def test_closed_rows_are_not_limited(db: Engine) -> None:
    for status in set(STATUSES) - set(OPEN_STATUSES):
        _insert_raw(db, APPROVED | {"status": status})
        _insert_raw(db, APPROVED | {"status": status})
    _insert_raw(db, {})
    assert _count(db) == 9


def test_deleting_the_message_keeps_the_change(db: Engine) -> None:
    with Session(db) as session:
        conversation = Conversation()
        session.add(conversation)
        session.flush()
        message = Message(
            conversation_id=conversation.id,
            role="owner",
            text=SECRET,
            reply_status="answered",
        )
        session.add(message)
        session.flush()
        change = SystemChange(**DRAFT, message_id=message.id)
        session.add(change)
        session.commit()
        change_id = change.id

        # The conversation's delete cascades to the message.
        session.delete(conversation)
        session.commit()

    with Session(db) as session:
        stored = session.get_one(SystemChange, change_id)
        assert stored.message_id is None
        assert stored.request_text == SECRET


def test_ids_are_not_reused(db: Engine) -> None:
    _insert_raw(db, {})
    with db.begin() as connection:
        first = connection.scalar(text(f"SELECT id FROM {TABLE}"))
        connection.execute(text(f"DELETE FROM {TABLE}"))
    _insert_raw(db, {})
    with db.connect() as connection:
        assert connection.scalar(text(f"SELECT id FROM {TABLE}")) > first


def test_revision_downgrades_and_upgrades(settings: Settings, db: Engine) -> None:
    config = alembic_config(settings)
    scripts = ScriptDirectory.from_config(config)
    (revision,) = [
        script
        for script in scripts.walk_revisions()
        if "system change table" in script.doc
    ]
    assert isinstance(revision.down_revision, str)

    command.downgrade(config, revision.revision)
    before = set(inspect(db).get_table_names())
    assert TABLE in before
    command.downgrade(config, revision.down_revision)
    assert set(inspect(db).get_table_names()) == before - {TABLE}

    command.upgrade(config, "head")
    _insert_raw(db, {})
    _refused(db, "uq_system_change_open", {})
