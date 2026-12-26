"""The SQLite engine factory."""

import sqlite3
from typing import Any

from sqlalchemy import URL, Engine, create_engine, event
from sqlalchemy.exc import DisconnectionError

from miles.config import Settings


class _Connection(sqlite3.Connection):
    """A connection whose failed commit leaves nothing behind.

    A commit can fail because another connection is reading, and the transaction
    then stays open. SQLAlchemy counts it as over and rolls nothing back, so the
    connection would keep the write lock and the pool's next user would commit
    the rows.
    """

    unusable = False
    """Set when the connection had to be closed, so the pool replaces it."""

    def commit(self) -> None:
        try:
            super().commit()
        except BaseException:
            try:
                self.rollback()
            except Exception:
                # Closing releases the lock too.
                self.unusable = True
                self.close()
            raise


def create_db_engine(settings: Settings) -> Engine:
    """Build an engine for the SQLite file at ``settings.db_path``.

    A commit that fails is rolled back before its error is raised, so callers
    need no guard of their own.

    Nothing is opened until the first connection, and the parent directory is
    not created here. The caller owns the engine and must ``dispose()`` it.
    """
    url = URL.create("sqlite", database=str(settings.db_path))
    # FastAPI runs sync routes and dependencies in a thread pool, so a
    # connection may be used on a different thread from the one that opened it.
    # hide_parameters: a database error must never print personal values.
    engine = create_engine(
        url,
        connect_args={"check_same_thread": False, "factory": _Connection},
        hide_parameters=True,
    )
    event.listen(engine, "connect", _enable_foreign_keys)
    event.listen(engine, "checkout", _replace_unusable)
    return engine


def _enable_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    # SQLite leaves foreign keys off by default, separately for each connection.
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def _replace_unusable(dbapi_connection: Any, *_: Any) -> None:
    if dbapi_connection.unusable:
        raise DisconnectionError  # The pool opens a new connection instead.
