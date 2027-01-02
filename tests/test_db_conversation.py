"""Tests for the conversation tables and their revision (synthetic data only)."""

from typing import Any

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from miles.config import Settings
from miles.db.base import MilesModel
from miles.db.conversation import (
    OUTCOMES,
    REPLY_STATUSES,
    ROLES,
    Conversation,
    Message,
)
from miles.db.migrate import alembic_config, migrate_to_head

BASE_COLUMNS = {"id": False, "created_at": False, "updated_at": False}

# Column name to whether it accepts null.
COLUMNS = {
    "conversation": BASE_COLUMNS,
    "message": BASE_COLUMNS
    | {
        "conversation_id": False,
        "role": False,
        "text": False,
        "client_token": True,
        "reply_status": True,
        "failure_code": True,
        "reply_to_id": True,
        "advisory": True,
        "outcome": True,
        "context_headings": True,
        "recalled_dates": True,
        "skipped_files": True,
    },
}

CHECKS = {
    "conversation": set(),
    "message": {
        "ck_message_role_valid",
        "ck_message_reply_status_valid",
        "ck_message_outcome_valid",
        "ck_message_owner_columns",
        "ck_message_miles_columns",
        "ck_message_failure_code_when_failed",
    },
}

UNIQUES = {
    "conversation": {},
    "message": {"uq_message_client_token": ["client_token"]},
}

INDEXES = {
    "conversation": {},
    "message": {
        "ix_message_conversation_id": ["conversation_id"],
        "ix_message_reply_to_id": ["reply_to_id"],
    },
}

TABLES = tuple(COLUMNS)
MODELS = (Conversation, Message)
UNKNOWN_ID = 9999


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


@pytest.fixture
def conversation_id(db: Engine) -> int:
    """The id of a stored conversation for messages to belong to."""
    return _add(db, Conversation())


@pytest.fixture
def owner_id(db: Engine, conversation_id: int) -> int:
    """The id of a stored owner message for replies to answer."""
    return _add(db, _owner(conversation_id))


def _owner(conversation_id: int, **overrides: Any) -> Message:
    values: dict[str, Any] = {
        "conversation_id": conversation_id,
        "role": "owner",
        "text": "Synthetic question",
        "reply_status": "answered",
    }
    return Message(**(values | overrides))


def _reply(
    conversation_id: int, reply_to_id: int | None, /, **overrides: Any
) -> Message:
    values: dict[str, Any] = {
        "conversation_id": conversation_id,
        "role": "miles",
        "text": "Synthetic answer",
        "reply_to_id": reply_to_id,
        "advisory": False,
        "outcome": "ok",
        "context_headings": [],
    }
    return Message(**(values | overrides))


def _add(engine: Engine, row: MilesModel) -> int:
    with Session(engine) as session:
        session.add(row)
        session.commit()
        assert row.id is not None
        return row.id


def _delete(engine: Engine, table: str, row_id: int) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"DELETE FROM {table} WHERE id = :id"), {"id": row_id})


def _message_ids(engine: Engine) -> set[int | None]:
    with Session(engine) as session:
        return set(session.exec(select(Message.id)))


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
    # With AUTOINCREMENT the name is in the model but not in the stored SQL.
    table = model.__table__
    assert table.primary_key.name == f"pk_{table.name}"
    assert inspect(db).get_pk_constraint(table.name)["constrained_columns"] == ["id"]


def test_foreign_keys(db: Engine) -> None:
    inspector = inspect(db)
    assert inspector.get_foreign_keys("conversation") == []
    keys = {
        key["name"]: (
            key["constrained_columns"],
            key["referred_table"],
            key["referred_columns"],
            key["options"],
        )
        for key in inspector.get_foreign_keys("message")
    }
    cascade = {"ondelete": "CASCADE"}
    assert keys == {
        "fk_message_conversation_id_conversation": (
            ["conversation_id"],
            "conversation",
            ["id"],
            cascade,
        ),
        "fk_message_reply_to_id_message": (["reply_to_id"], "message", ["id"], cascade),
    }


@pytest.mark.parametrize("table", TABLES)
def test_table_uses_autoincrement(db: Engine, table: str) -> None:
    with db.connect() as connection:
        sql = connection.scalar(
            text("SELECT sql FROM sqlite_master WHERE name = :name"), {"name": table}
        )
    assert "AUTOINCREMENT" in sql


@pytest.mark.parametrize("keep_one", [False, True], ids=["emptied", "one-left"])
@pytest.mark.parametrize("table", TABLES)
def test_ids_are_not_reused(
    db: Engine, conversation_id: int, table: str, keep_one: bool
) -> None:
    def add() -> int:
        if table == "conversation":
            return _add(db, Conversation())
        return _add(db, _owner(conversation_id))

    first = add()
    last = add()
    _delete(db, table, last)
    if not keep_one:
        with db.begin() as connection:
            connection.execute(text(f"DELETE FROM {table}"))
        if table == "message":
            assert _message_ids(db) == set()
    assert last > first
    assert add() > last


def test_owner_message_round_trip(db: Engine, conversation_id: int) -> None:
    row_id = _add(
        db,
        _owner(
            conversation_id,
            client_token="token-1",
            reply_status="failed",
            failure_code="synthetic_code",
        ),
    )
    with Session(db) as session:
        row = session.get_one(Message, row_id)
        assert (row.conversation_id, row.role) == (conversation_id, "owner")
        assert row.text == "Synthetic question"
        assert (row.client_token, row.reply_status) == ("token-1", "failed")
        assert row.failure_code == "synthetic_code"
        assert (row.reply_to_id, row.advisory, row.outcome) == (None, None, None)
        assert row.context_headings is None
        # SQL NULL, not the JSON text "null".
        assert session.scalar(
            text("SELECT context_headings IS NULL FROM message WHERE id = :id"),
            {"id": row_id},
        )


@pytest.mark.parametrize("advisory", [True, False])
@pytest.mark.parametrize("headings", [[], ["Work > Gears", "Synthetic – ünï"]])
def test_miles_message_round_trip(
    db: Engine,
    conversation_id: int,
    owner_id: int,
    advisory: bool,
    headings: list[str],
) -> None:
    row_id = _add(
        db,
        _reply(conversation_id, owner_id, advisory=advisory, context_headings=headings),
    )
    with Session(db) as session:
        row = session.get_one(Message, row_id)
        assert (row.role, row.text) == ("miles", "Synthetic answer")
        assert (row.reply_to_id, row.outcome) == (owner_id, "ok")
        assert row.advisory is advisory
        assert row.context_headings == headings
        assert (row.client_token, row.reply_status, row.failure_code) == (
            None,
            None,
            None,
        )


@pytest.mark.parametrize("same_conversation", [True, False])
def test_client_token_is_unique(
    db: Engine, conversation_id: int, same_conversation: bool
) -> None:
    other = conversation_id if same_conversation else _add(db, Conversation())
    _add(db, _owner(conversation_id, client_token="token-secret"))
    with pytest.raises(IntegrityError, match="UNIQUE") as caught:
        _add(db, _owner(other, client_token="token-secret"))
    assert "token-secret" not in str(caught.value)
    assert "Synthetic question" not in str(caught.value)


def test_many_messages_may_have_no_client_token(
    db: Engine, conversation_id: int
) -> None:
    ids = {_add(db, _owner(conversation_id)) for _ in range(3)}
    assert _message_ids(db) == ids


def test_allowed_values() -> None:
    assert ROLES == ("owner", "miles")
    assert REPLY_STATUSES == ("pending", "answered", "failed")
    assert OUTCOMES == ("ok", "truncated", "refused")


@pytest.mark.parametrize("status", REPLY_STATUSES)
def test_listed_reply_statuses_are_accepted(
    db: Engine, conversation_id: int, status: str
) -> None:
    code = "synthetic_code" if status == "failed" else None
    assert _add(db, _owner(conversation_id, reply_status=status, failure_code=code))


@pytest.mark.parametrize("outcome", OUTCOMES)
def test_listed_outcomes_are_accepted(
    db: Engine, conversation_id: int, owner_id: int, outcome: str
) -> None:
    assert _add(db, _reply(conversation_id, owner_id, outcome=outcome))


def test_unknown_values_are_refused(
    db: Engine, conversation_id: int, owner_id: int
) -> None:
    with pytest.raises(IntegrityError, match="ck_message_role_valid"):
        _add(db, _owner(conversation_id, role="system"))
    with pytest.raises(IntegrityError, match="ck_message_reply_status_valid"):
        _add(db, _owner(conversation_id, reply_status="done"))
    with pytest.raises(IntegrityError, match="ck_message_outcome_valid"):
        _add(db, _reply(conversation_id, owner_id, outcome="error"))


@pytest.mark.parametrize(
    "column", ["reply_status", "reply_to_id", "advisory", "outcome", "context_headings"]
)
def test_owner_message_column_rules(
    db: Engine, conversation_id: int, owner_id: int, column: str
) -> None:
    wrong = {
        "reply_status": None,
        "reply_to_id": owner_id,
        "advisory": False,
        "outcome": "ok",
        "context_headings": [],
    }
    with pytest.raises(IntegrityError, match="ck_message_owner_columns"):
        _add(db, _owner(conversation_id, **{column: wrong[column]}))


@pytest.mark.parametrize(
    "wrong",
    [
        {"client_token": "token-1"},
        {"reply_status": "answered"},
        # Alone, a failure code also breaks ck_message_failure_code_when_failed.
        {"reply_status": "failed", "failure_code": "synthetic_code"},
        {"reply_to_id": None},
        {"advisory": None},
        {"outcome": None},
        {"context_headings": None},
    ],
    ids=lambda wrong: "-".join(wrong),
)
def test_miles_message_column_rules(
    db: Engine, conversation_id: int, owner_id: int, wrong: dict[str, Any]
) -> None:
    with pytest.raises(IntegrityError, match="ck_message_miles_columns"):
        _add(db, _reply(conversation_id, owner_id, **wrong))


def test_miles_message_refuses_a_failure_code_alone(
    db: Engine, conversation_id: int, owner_id: int
) -> None:
    with pytest.raises(IntegrityError, match="CHECK"):
        _add(db, _reply(conversation_id, owner_id, failure_code="synthetic_code"))


@pytest.mark.parametrize(
    ("status", "code"),
    [("pending", "synthetic_code"), ("answered", "synthetic_code"), ("failed", None)],
)
def test_failure_code_is_set_exactly_when_failed(
    db: Engine, conversation_id: int, status: str, code: str | None
) -> None:
    with pytest.raises(IntegrityError, match="ck_message_failure_code_when_failed"):
        _add(db, _owner(conversation_id, reply_status=status, failure_code=code))


def test_unknown_parents_are_refused(db: Engine, conversation_id: int) -> None:
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        _add(db, _owner(UNKNOWN_ID))
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        _add(db, _reply(conversation_id, UNKNOWN_ID))


def test_deleting_a_conversation_removes_only_its_messages(
    db: Engine, conversation_id: int, owner_id: int
) -> None:
    _add(db, _reply(conversation_id, owner_id))
    other = _add(db, Conversation())
    kept_question = _add(db, _owner(other))
    kept_reply = _add(db, _reply(other, kept_question))

    _delete(db, "conversation", conversation_id)
    assert _message_ids(db) == {kept_question, kept_reply}


def test_deleting_an_owner_message_removes_its_reply(
    db: Engine, conversation_id: int, owner_id: int
) -> None:
    _add(db, _reply(conversation_id, owner_id))
    kept = _add(db, _owner(conversation_id))

    _delete(db, "message", owner_id)
    assert _message_ids(db) == {kept}


def test_revision_downgrades_and_upgrades(settings: Settings, db: Engine) -> None:
    conversation_id = _add(db, Conversation())
    _add(db, _reply(conversation_id, _add(db, _owner(conversation_id))))

    config = alembic_config(settings)
    scripts = ScriptDirectory.from_config(config)
    (revision,) = [
        script for script in scripts.walk_revisions() if "conversation" in script.doc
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


def test_recalled_dates_downgrade_keeps_the_table(
    settings: Settings, engine: Engine
) -> None:
    def table_sql() -> str:
        with engine.connect() as connection:
            return connection.scalar(
                text("SELECT sql FROM sqlite_master WHERE name = 'message'")
            )

    config = alembic_config(settings)
    scripts = ScriptDirectory.from_config(config)
    (revision,) = [
        script for script in scripts.walk_revisions() if "recalled dates" in script.doc
    ]
    assert isinstance(revision.down_revision, str)
    command.upgrade(config, revision.down_revision)
    before = table_sql()

    migrate_to_head(settings)
    conversation_id = _add(engine, Conversation())
    owner_id = _add(engine, _owner(conversation_id))
    reply_id = _add(engine, _reply(conversation_id, owner_id))
    deleted = _add(engine, _owner(conversation_id))
    _delete(engine, "message", deleted)

    command.downgrade(config, revision.down_revision)
    assert table_sql() == before
    assert "AUTOINCREMENT" in table_sql()

    command.upgrade(config, "head")
    assert "AUTOINCREMENT" in table_sql()
    assert _message_ids(engine) == {owner_id, reply_id}
    assert _add(engine, _owner(conversation_id)) > deleted


def test_the_skipped_files_column_leaves_the_table_as_it_was(
    settings: Settings, db: Engine
) -> None:
    conversation_id = _add(db, Conversation())
    owner_id = _add(db, _owner(conversation_id))
    reply_id = _add(db, _reply(conversation_id, owner_id, skipped_files=["a.txt"]))

    def table_sql() -> str:
        with db.connect() as connection:
            return connection.scalar(
                text("SELECT sql FROM sqlite_master WHERE name = 'message'")
            )

    config = alembic_config(settings)
    command.downgrade(config, "eefb818b2246")
    assert "skipped_files" not in table_sql()
    assert "AUTOINCREMENT" in table_sql()
    command.upgrade(config, "head")
    assert "AUTOINCREMENT" in table_sql()
    assert _message_ids(db) == {owner_id, reply_id}
    with Session(db) as session:
        # A reply stored before the column says nothing about left out files.
        assert session.get_one(Message, reply_id).skipped_files is None
