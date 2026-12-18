"""Tests for the engine factory (test-only tables, synthetic data)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Field, Session

from miles.config import Settings
from miles.db import MilesModel, create_db_engine, metadata


class EngineParent(MilesModel, table=True):
    __tablename__ = "test_engine_parent"


class EngineChild(MilesModel, table=True):
    __tablename__ = "test_engine_child"

    parent_id: int = Field(foreign_key="test_engine_parent.id")


class EngineUnique(MilesModel, table=True):
    __tablename__ = "test_engine_unique"

    label: str = Field(unique=True)


TABLES = [
    metadata.tables["test_engine_parent"],
    metadata.tables["test_engine_child"],
    metadata.tables["test_engine_unique"],
]


def test_engine_points_at_db_path_without_creating_it(
    settings: Settings, engine: Engine
) -> None:
    assert engine.url.get_backend_name() == "sqlite"
    assert Path(engine.url.database) == settings.db_path
    assert not settings.db_path.exists()


def test_foreign_keys_enabled_on_every_connection(engine: Engine) -> None:
    with engine.connect() as first, engine.connect() as second:
        assert (
            first.connection.driver_connection
            is not second.connection.driver_connection
        )
        assert first.scalar(text("PRAGMA foreign_keys")) == 1
        assert second.scalar(text("PRAGMA foreign_keys")) == 1


def test_foreign_key_violation_is_rejected(engine: Engine) -> None:
    metadata.create_all(engine, tables=TABLES)
    with Session(engine) as session:
        session.add(EngineChild(parent_id=999))
        with pytest.raises(IntegrityError, match="FOREIGN KEY"):
            session.commit()


def test_a_failing_statement_hides_its_values(engine: Engine) -> None:
    value = "synthetic-value-that-must-stay-hidden"
    metadata.create_all(engine, tables=TABLES)
    with Session(engine) as session:
        session.add(EngineUnique(label=value))
        session.commit()
        session.add(EngineUnique(label=value))
        with pytest.raises(IntegrityError, match="UNIQUE") as caught:
            session.commit()
    assert value not in str(caught.value)
    assert "parameters hidden" in str(caught.value).lower()


def test_session_is_usable_from_a_worker_thread(engine: Engine) -> None:
    with Session(engine) as session, ThreadPoolExecutor(max_workers=1) as pool:
        # Open the connection on this thread, then reuse it on the worker.
        assert session.scalar(text("SELECT 1")) == 1
        assert pool.submit(session.scalar, text("SELECT 2")).result() == 2


def test_database_file_can_be_deleted_after_dispose(settings: Settings) -> None:
    engine = create_db_engine(settings)
    try:
        metadata.create_all(engine, tables=TABLES)
        with Session(engine) as session:
            session.add(EngineParent())
            session.commit()
    finally:
        engine.dispose()
    assert settings.db_path.is_file()
    settings.db_path.unlink()
    assert not settings.db_path.exists()


def test_each_call_builds_an_independent_engine(settings: Settings) -> None:
    engines = [create_db_engine(settings), create_db_engine(settings)]
    try:
        assert engines[0] is not engines[1]
        for engine in engines:
            with engine.connect() as connection:
                assert connection.scalar(text("PRAGMA foreign_keys")) == 1
    finally:
        for engine in engines:
            engine.dispose()
