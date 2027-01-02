"""Tests for the question table and its revision (synthetic data only)."""

import json
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlmodel import Session

from miles.config import Settings
from miles.db.migrate import alembic_config, migrate_to_head
from miles.db.question import ANSWERED_BY, KINDS, STATUSES, Question

TABLE = "question"

# Column name to whether it accepts null.
COLUMNS = {
    "id": False,
    "created_at": False,
    "updated_at": False,
    "source": False,
    "prompt": False,
    "kind": False,
    "choices": True,
    "default_value": True,
    "expires_at": True,
    "status": False,
    "answer_value": True,
    "answer_text": True,
    "answered_by": True,
    "resolved_at": True,
    "announced_at": True,
}

CHECKS = {
    "ck_question_source_format",
    "ck_question_kind_valid",
    "ck_question_status_valid",
    "ck_question_answered_by_valid",
    "ck_question_choices_for_choice_kind",
    "ck_question_default_with_timeout",
    "ck_question_pending_columns",
    "ck_question_answered_columns",
    "ck_question_timed_out_columns",
}

PROMPT = "Synthetic prompt"
CHOICES = [{"value": "long", "label": "Two hours"}, {"value": "café", "label": "短い"}]
EXPIRES_AT = datetime(2030, 1, 2, 3, 4, 5, 678, tzinfo=UTC)
RESOLVED_AT = datetime(2030, 1, 2, 3, 0, tzinfo=UTC)

# Valid rows of each kind, as the model takes them.
PENDING: dict[str, Any] = {
    "source": "synthetic_source",
    "prompt": PROMPT,
    "kind": "free_text",
    "status": "pending",
}
CHOICE = PENDING | {"kind": "choice", "choices": CHOICES}
ANSWERED = CHOICE | {
    "status": "answered",
    "answer_value": "long",
    "answer_text": " 1 ",
    "answered_by": "owner",
    "resolved_at": RESOLVED_AT,
}
TIMED_OUT = CHOICE | {
    "default_value": "long",
    "expires_at": EXPIRES_AT,
    "status": "timed_out",
    "answer_value": "long",
    "answered_by": "default",
    "resolved_at": EXPIRES_AT,
}


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


def _add(engine: Engine, values: dict[str, Any]) -> int:
    with Session(engine) as session:
        row = Question(**values)
        session.add(row)
        session.commit()
        assert row.id is not None
        return row.id


def _read(engine: Engine, row_id: int) -> Question:
    with Session(engine) as session:
        return session.get_one(Question, row_id)


def _stored(value: Any) -> Any:
    """``value`` as SQLite holds it."""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S.%f")
    return json.dumps(value) if isinstance(value, list) else value


def _insert_raw(engine: Engine, values: dict[str, Any]) -> None:
    """Insert with plain SQL, so nothing but the database checks the row."""
    row = dict.fromkeys(COLUMNS.keys() - {"id"})
    row |= {"created_at": RESOLVED_AT, "updated_at": RESOLVED_AT} | values
    names = ", ".join(row)
    marks = ", ".join(f":{name}" for name in row)
    with engine.begin() as connection:
        connection.execute(
            text(f"INSERT INTO question ({names}) VALUES ({marks})"),
            {name: _stored(value) for name, value in row.items()},
        )


def _refused(engine: Engine, match: str, values: dict[str, Any]) -> None:
    """Assert the row is refused, by an error that shows none of its text."""
    with pytest.raises(IntegrityError, match=match) as caught:
        _insert_raw(engine, values)
    for hidden in (PROMPT, "Two hours", "long", "other-secret"):
        assert hidden not in str(caught.value)
        assert hidden not in repr(caught.value)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM question")) == 0


def test_columns_and_nullability(db: Engine) -> None:
    columns = inspect(db).get_columns(TABLE)
    assert {column["name"]: column["nullable"] for column in columns} == COLUMNS


def test_column_types(db: Engine) -> None:
    types = {c["name"]: str(c["type"]) for c in inspect(db).get_columns(TABLE)}
    times = ("created_at", "updated_at", "expires_at", "resolved_at", "announced_at")
    for name in times:
        assert types.pop(name) == "DATETIME"
    assert types.pop("id") == "INTEGER"
    assert types.pop("choices") == "JSON"
    assert set(types.values()) == {"VARCHAR"}


def test_constraint_names_and_no_index(db: Engine) -> None:
    inspector = inspect(db)
    checks = [check["name"] for check in inspector.get_check_constraints(TABLE)]
    assert sorted(checks) == sorted(CHECKS)
    assert inspector.get_unique_constraints(TABLE) == []
    assert inspector.get_indexes(TABLE) == []


def test_primary_key_and_no_foreign_keys(db: Engine) -> None:
    # With AUTOINCREMENT the name is in the model but not in the stored SQL.
    assert Question.__table__.primary_key.name == "pk_question"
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
    first = _add(db, PENDING)
    last = _add(db, PENDING)
    assert last > first
    with db.begin() as connection:
        connection.execute(
            text("DELETE FROM question WHERE id >= :id"),
            {"id": last if keep_one else first},
        )
        left = connection.scalar(text("SELECT count(*) FROM question"))
    assert left == (1 if keep_one else 0)
    assert _add(db, PENDING) > last


@pytest.mark.parametrize(
    "values",
    [PENDING, CHOICE, ANSWERED, TIMED_OUT],
    ids=["free-text", "choice", "answered", "timed-out"],
)
def test_round_trip(db: Engine, values: dict[str, Any]) -> None:
    row = _read(db, _add(db, values))
    assert {name: getattr(row, name) for name in values} == values
    rest = COLUMNS.keys() - values.keys() - {"id", "created_at", "updated_at"}
    assert all(getattr(row, name) is None for name in rest)


def test_times_come_back_as_utc(db: Engine) -> None:
    local = EXPIRES_AT.astimezone(timezone(timedelta(hours=13)))
    row = _read(db, _add(db, TIMED_OUT | {"expires_at": local, "resolved_at": local}))
    for value in (row.expires_at, row.resolved_at):
        assert value == EXPIRES_AT
        assert value.tzinfo is UTC


@pytest.mark.parametrize("column", ["expires_at", "resolved_at"])
def test_naive_times_are_refused(db: Engine, column: str) -> None:
    naive = EXPIRES_AT.replace(tzinfo=None)
    with pytest.raises(StatementError):
        _add(db, TIMED_OUT | {column: naive})


def test_free_text_choices_are_sql_null(db: Engine) -> None:
    _add(db, PENDING | {"choices": None})
    with db.connect() as connection:
        kind = connection.scalar(text("SELECT typeof(choices) FROM question"))
    assert kind == "null"


def test_listed_values() -> None:
    assert KINDS == ("choice", "free_text")
    assert STATUSES == ("pending", "answered", "timed_out")
    assert ANSWERED_BY == ("owner", "default")


@pytest.mark.parametrize(
    "values",
    [PENDING, CHOICE, ANSWERED, TIMED_OUT],
    ids=["free-text", "choice", "answered", "timed-out"],
)
def test_raw_insert_accepts_the_valid_rows(db: Engine, values: dict[str, Any]) -> None:
    # Between them these hold every listed value, and show that each refusal
    # below comes from the one change it makes.
    _insert_raw(db, values)


@pytest.mark.parametrize("bad", ["", "Plan", "daily-plan", "daily plan", "plan1"])
def test_badly_written_source_is_refused(db: Engine, bad: str) -> None:
    _refused(db, "ck_question_source_format", PENDING | {"source": bad})


@pytest.mark.parametrize("bad", ["other", "", "Choice"])
def test_unknown_kind_is_refused(db: Engine, bad: str) -> None:
    _refused(db, "ck_question_kind_valid", PENDING | {"kind": bad})


@pytest.mark.parametrize("bad", ["other", "", "Pending"])
def test_unknown_status_is_refused(db: Engine, bad: str) -> None:
    _refused(db, "ck_question_status_valid", PENDING | {"status": bad})


@pytest.mark.parametrize("bad", ["someone", "", "Owner"])
def test_unknown_answered_by_is_refused(db: Engine, bad: str) -> None:
    # It breaks answered_columns too. SQLite reports the first rule in the table.
    _refused(db, "ck_question_answered_by_valid", ANSWERED | {"answered_by": bad})


@pytest.mark.parametrize("column", ["source", "prompt", "kind", "status"])
def test_required_columns(db: Engine, column: str) -> None:
    _refused(db, f"NOT NULL.*question.{column}", PENDING | {column: None})


@pytest.mark.parametrize(
    "change",
    [
        {"answer_value": None},
        {"answer_text": None},
        {"answered_by": None},
        {"answered_by": "default"},
        {"resolved_at": None},
    ],
    ids=str,
)
def test_answered_row_needs_the_owners_answer(
    db: Engine, change: dict[str, Any]
) -> None:
    _refused(db, "ck_question_answered_columns", ANSWERED | change)


@pytest.mark.parametrize(
    "change",
    [
        {"answer_value": None},
        {"answer_value": "other-secret"},
        {"answer_text": "other-secret"},
        {"answered_by": None},
        {"answered_by": "owner"},
        {"resolved_at": None},
        # Both, because one alone breaks default_with_timeout too.
        {"expires_at": None, "default_value": None},
    ],
    ids=str,
)
def test_timed_out_row_needs_the_default(db: Engine, change: dict[str, Any]) -> None:
    _refused(db, "ck_question_timed_out_columns", TIMED_OUT | change)


@pytest.mark.parametrize("column", ["expires_at", "default_value"])
def test_timed_out_row_with_half_a_timeout_is_refused(db: Engine, column: str) -> None:
    # Breaks two rules; SQLite reports whichever it checks first.
    _refused(
        db,
        "ck_question_(timed_out_columns|default_with_timeout)",
        TIMED_OUT | {column: None},
    )


@pytest.mark.parametrize(
    "change",
    [
        {"answer_value": "other-secret"},
        {"answer_text": "other-secret"},
        {"answered_by": "owner"},
        {"resolved_at": RESOLVED_AT},
    ],
    ids=str,
)
def test_pending_row_has_no_outcome(db: Engine, change: dict[str, Any]) -> None:
    _refused(db, "ck_question_pending_columns", PENDING | change)


@pytest.mark.parametrize(
    "values",
    [CHOICE | {"choices": None}, PENDING | {"choices": CHOICES}],
    ids=["choice-without", "free-text-with"],
)
def test_choices_go_with_the_choice_kind(db: Engine, values: dict[str, Any]) -> None:
    _refused(db, "ck_question_choices_for_choice_kind", values)


@pytest.mark.parametrize(
    "values",
    [
        PENDING | {"expires_at": EXPIRES_AT},
        PENDING | {"default_value": "other-secret"},
        ANSWERED | {"expires_at": EXPIRES_AT},
    ],
    ids=["no-default", "no-timeout", "answered-no-default"],
)
def test_timeout_and_default_go_together(db: Engine, values: dict[str, Any]) -> None:
    _refused(db, "ck_question_default_with_timeout", values)


def test_revision_downgrades_and_upgrades(settings: Settings, db: Engine) -> None:
    _add(db, PENDING)

    config = alembic_config(settings)
    scripts = ScriptDirectory.from_config(config)
    (revision,) = [
        script for script in scripts.walk_revisions() if script.doc == "question table"
    ]
    assert isinstance(revision.down_revision, str)

    # Any later revision is undone first, so only this one's table is compared.
    command.downgrade(config, revision.revision)
    before = set(inspect(db).get_table_names())
    assert TABLE in before
    command.downgrade(config, revision.down_revision)
    assert set(inspect(db).get_table_names()) == before - {TABLE}

    command.upgrade(config, "head")
    assert before <= set(inspect(db).get_table_names())
    assert _add(db, PENDING)


def test_upgrading_marks_existing_questions_as_announced(
    settings: Settings, engine: Engine
) -> None:
    config = alembic_config(settings)
    scripts = ScriptDirectory.from_config(config)
    (revision,) = [
        script
        for script in scripts.walk_revisions()
        if script.doc == "add the announced_at column"
    ]
    assert isinstance(revision.down_revision, str)
    command.upgrade(config, revision.down_revision)
    # Each row has its own times, so a copy of the wrong column or row shows.
    rows = [PENDING, CHOICE, ANSWERED, TIMED_OUT]
    with engine.begin() as connection:
        for day, values in enumerate(rows, start=1):
            row = {name: _stored(value) for name, value in values.items()} | {
                "created_at": _stored(datetime(2030, 1, day, 1, 2, 3, 4, tzinfo=UTC)),
                "updated_at": _stored(datetime(2030, 2, day, tzinfo=UTC)),
            }
            connection.execute(
                text(
                    f"INSERT INTO question ({', '.join(row)}) "
                    f"VALUES ({', '.join(f':{name}' for name in row)})"
                ),
                row,
            )
        before = connection.execute(text("SELECT * FROM question ORDER BY id"))
        before = [dict(row) for row in before.mappings()]

    migrate_to_head(settings)

    with engine.connect() as connection:
        after = connection.execute(text("SELECT * FROM question ORDER BY id"))
        after = [dict(row) for row in after.mappings()]
    assert after == [row | {"announced_at": row["created_at"]} for row in before]
    assert len(after) == len(rows)
    assert len(scripts.get_heads()) == 1
    checks = inspect(engine).get_check_constraints(TABLE)
    assert {check["name"] for check in checks} == CHECKS
    assert _read(engine, _add(engine, PENDING)).announced_at is None
