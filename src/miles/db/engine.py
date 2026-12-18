"""The SQLite engine factory."""

from typing import Any

from sqlalchemy import URL, Engine, create_engine, event

from miles.config import Settings


def create_db_engine(settings: Settings) -> Engine:
    """Build an engine for the SQLite file at ``settings.db_path``.

    Nothing is opened until the first connection, and the parent directory is
    not created here. The caller owns the engine and must ``dispose()`` it.
    """
    url = URL.create("sqlite", database=str(settings.db_path))
    # FastAPI runs sync routes and dependencies in a thread pool, so a
    # connection may be used on a different thread from the one that opened it.
    # hide_parameters: a database error must never print personal values.
    engine = create_engine(
        url, connect_args={"check_same_thread": False}, hide_parameters=True
    )
    event.listen(engine, "connect", _enable_foreign_keys)
    return engine


def _enable_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    # SQLite leaves foreign keys off by default, separately for each connection.
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()
