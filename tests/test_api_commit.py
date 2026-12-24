"""Tests for the commit guard, ``miles.api.commit`` (synthetic data only)."""

import sqlite3
from collections.abc import Iterator
from unittest.mock import MagicMock, call

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlmodel import Session, select

from miles.activity.entries import add_entry
from miles.api.commit import guarded_commit
from miles.config import Settings
from miles.db.activity import ActivityEntry
from miles.db.migrate import migrate_to_head


@pytest.fixture(autouse=True)
def _migrated(settings: Settings) -> None:
    migrate_to_head(settings)


@pytest.fixture
def reader(settings: Settings) -> Iterator[sqlite3.Connection]:
    """Another connection in the middle of a read, so no commit can go through."""
    connection = sqlite3.connect(settings.db_path, isolation_level=None)
    connection.execute("BEGIN")
    connection.execute("SELECT * FROM activity_entry").fetchall()
    yield connection
    connection.close()


def _add(session: Session) -> None:
    add_entry(session, "section_opened", item=("section", "synthetic"))


def _stored(engine: Engine) -> int:
    with Session(engine) as session:
        return len(session.exec(select(ActivityEntry)).all())


def test_a_commit_stores_the_row(engine: Engine) -> None:
    with Session(engine) as session:
        _add(session)
        guarded_commit(session)
    assert _stored(engine) == 1


def test_a_failed_commit_stores_nothing_and_leaves_no_lock(
    engine: Engine, settings: Settings, reader: sqlite3.Connection
) -> None:
    with Session(engine) as session:
        session.connection().exec_driver_sql("PRAGMA busy_timeout = 50")
        _add(session)
        with pytest.raises(OperationalError):
            guarded_commit(session)
        reader.close()
        # While the session still holds its connection.
        other = sqlite3.connect(settings.db_path, timeout=0, isolation_level=None)
        try:
            other.execute("BEGIN IMMEDIATE")
            other.execute("ROLLBACK")
        finally:
            other.close()
    # The pool's next user must not commit the failed row along with its own.
    with Session(engine) as session:
        _add(session)
        session.commit()
    assert _stored(engine) == 1


def test_a_failed_flush_raises_and_stores_nothing(engine: Engine) -> None:
    with Session(engine) as session:
        _add(session)
        session.add(ActivityEntry(id=1, kind=None))
        with pytest.raises(IntegrityError):
            guarded_commit(session)
    assert _stored(engine) == 0


def _driver(session: MagicMock) -> MagicMock:
    return session.connection.return_value.connection.driver_connection


def test_a_failed_flush_leaves_the_connection_alone() -> None:
    # SQLAlchemy has given the connection back by then, so it isn't ours.
    session = MagicMock()
    session.flush.side_effect = RuntimeError("made up")
    with pytest.raises(RuntimeError):
        guarded_commit(session)
    assert session.method_calls == [call.flush()]


def test_an_interrupted_commit_is_rolled_back_too() -> None:
    session = MagicMock()
    session.commit.side_effect = KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        guarded_commit(session)
    _driver(session).rollback.assert_called_once_with()
    session.connection.return_value.invalidate.assert_not_called()


def test_a_failed_rollback_drops_the_connection() -> None:
    session = MagicMock()
    session.commit.side_effect = RuntimeError("the commit")
    _driver(session).rollback.side_effect = sqlite3.OperationalError("the rollback")
    with pytest.raises(RuntimeError, match="the commit"):
        guarded_commit(session)
    session.connection.return_value.invalidate.assert_called_once_with()
