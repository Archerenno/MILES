"""Tests for the ``ai_call`` table and its revision (synthetic data only)."""

from decimal import Decimal
from typing import Any

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlmodel import Session, select

from miles.config import Settings
from miles.db.ai_call import ORIGINS, OUTCOMES, TOKEN_COLUMNS, AICall
from miles.db.migrate import alembic_config, migrate_to_head

COLUMNS = {
    "id": False,
    "created_at": False,
    "updated_at": False,
    "request_type": False,
    "origin": False,
    "essential": False,
    "model": False,
    "outcome": False,
    "error_type": True,
    "input_tokens": True,
    "cache_write_5m_tokens": True,
    "cache_write_1h_tokens": True,
    "cache_read_tokens": True,
    "output_tokens": True,
    "cost_usd_micros": False,
    "cost_nzd_micros": False,
    "cost_is_estimate": False,
    "nzd_per_usd": False,
}

CHECKS = {
    "ck_ai_call_request_type_format",
    "ck_ai_call_origin_valid",
    "ck_ai_call_owner_is_essential",
    "ck_ai_call_outcome_valid",
    "ck_ai_call_tokens_not_negative",
    "ck_ai_call_costs_not_negative",
    "ck_ai_call_nzd_per_usd_positive",
}


@pytest.fixture
def db(settings: Settings, engine: Engine) -> Engine:
    """The isolated database, brought to head by the real revisions."""
    migrate_to_head(settings)
    return engine


def _call(**overrides: Any) -> AICall:
    values: dict[str, Any] = {
        "request_type": "chat",
        "origin": "owner",
        "essential": True,
        "model": "synthetic-model",
        "outcome": "started",
        "cost_usd_micros": 1_000,
        "cost_nzd_micros": 1_800,
        "cost_is_estimate": True,
        "nzd_per_usd": Decimal("1.80"),
    }
    values.update(overrides)
    return AICall(**values)


def _add(engine: Engine, *calls: AICall) -> list[int]:
    with Session(engine) as session:
        session.add_all(calls)
        session.commit()
        return [call.id for call in calls if call.id is not None]


def test_columns_and_nullability(db: Engine) -> None:
    columns = inspect(db).get_columns("ai_call")
    assert {column["name"]: column["nullable"] for column in columns} == COLUMNS


def test_no_links_unique_constraints_or_indexes(db: Engine) -> None:
    inspector = inspect(db)
    assert inspector.get_foreign_keys("ai_call") == []
    assert inspector.get_unique_constraints("ai_call") == []
    assert inspector.get_indexes("ai_call") == []


def test_constraint_names(db: Engine) -> None:
    # With AUTOINCREMENT, SQLite needs the primary key inline on the column, so
    # its name lives in the model and the revision but not in the stored SQL.
    assert AICall.__table__.primary_key.name == "pk_ai_call"
    inspector = inspect(db)
    assert inspector.get_pk_constraint("ai_call")["constrained_columns"] == ["id"]
    names = [check["name"] for check in inspector.get_check_constraints("ai_call")]
    assert sorted(names) == sorted(CHECKS)


def test_table_uses_autoincrement(db: Engine) -> None:
    with db.connect() as connection:
        sql = connection.scalar(
            text("SELECT sql FROM sqlite_master WHERE name = 'ai_call'")
        )
    assert "AUTOINCREMENT" in sql


def test_ids_are_not_reused(db: Engine) -> None:
    first, second = _add(db, _call(), _call())
    with db.begin() as connection:
        connection.execute(text("DELETE FROM ai_call WHERE id = :id"), {"id": second})
    (third,) = _add(db, _call())
    assert third > max(first, second)

    with db.begin() as connection:
        connection.execute(text("DELETE FROM ai_call"))
    (fourth,) = _add(db, _call())
    assert fourth > third


def test_round_trip(db: Engine) -> None:
    big = 2**31 + 7
    (row_id,) = _add(db, _call(cost_usd_micros=big, cost_nzd_micros=big * 2))
    with Session(db) as session:
        call = session.exec(select(AICall).where(AICall.id == row_id)).one()
        assert call.outcome == "started"
        assert call.error_type is None
        assert all(getattr(call, column) is None for column in TOKEN_COLUMNS)
        assert (call.cost_usd_micros, call.cost_nzd_micros) == (big, big * 2)
        assert call.essential is True
        assert call.cost_is_estimate is True
        assert isinstance(call.nzd_per_usd, Decimal)
        assert str(call.nzd_per_usd) == "1.80"
        stored = session.scalar(text("SELECT nzd_per_usd FROM ai_call"))
        assert stored == "1.80"


@pytest.mark.parametrize(
    "overrides",
    [
        *({"outcome": outcome} for outcome in OUTCOMES),
        *({"origin": origin} for origin in ORIGINS),
        {"request_type": "chat"},
        {"request_type": "daily_plan"},
        {"origin": "scheduled", "essential": False},
        {
            "outcome": "ok",
            "error_type": "SyntheticError",
            **{column: 0 for column in TOKEN_COLUMNS},
            "cost_is_estimate": False,
        },
    ],
)
def test_valid_values_are_accepted(db: Engine, overrides: dict[str, Any]) -> None:
    assert _add(db, _call(**overrides))


@pytest.mark.parametrize(
    "overrides",
    [
        {"origin": "user"},
        {"outcome": "done"},
        {"request_type": ""},
        {"request_type": "Chat"},
        {"request_type": "chat1"},
        {"request_type": "chat-x"},
        {"request_type": "chat x"},
        {"origin": "owner", "essential": False},
        *({column: -1} for column in TOKEN_COLUMNS),
        {"cost_usd_micros": -1},
        {"cost_nzd_micros": -1},
        {"nzd_per_usd": Decimal("0")},
    ],
)
def test_refused_values(db: Engine, overrides: dict[str, Any]) -> None:
    with pytest.raises(IntegrityError):
        _add(db, _call(**overrides))


@pytest.mark.parametrize(
    "rate", [1.8, "1.80", Decimal("NaN"), Decimal("Infinity")], ids=repr
)
def test_decimal_text_refuses_bad_values(db: Engine, rate: object) -> None:
    with Session(db) as session:
        session.add(_call(nzd_per_usd=rate))
        with pytest.raises(StatementError) as excinfo:
            session.commit()
    assert isinstance(excinfo.value.orig, ValueError)


def test_revision_downgrades_and_upgrades(settings: Settings, db: Engine) -> None:
    config = alembic_config(settings)
    scripts = ScriptDirectory.from_config(config)
    (revision,) = [
        script
        for script in scripts.walk_revisions()
        if "ai_call" in script.doc and script.down_revision is not None
    ]
    assert isinstance(revision.down_revision, str)

    # Any later revision is undone first, so only this one's table is compared.
    command.downgrade(config, revision.revision)
    before = set(inspect(db).get_table_names())
    command.downgrade(config, revision.down_revision)
    assert set(inspect(db).get_table_names()) == before - {"ai_call"}

    command.upgrade(config, "head")
    assert "ai_call" in inspect(db).get_table_names()
