"""The migration runner: create the database and bring it to the latest revision.

Alembic is the only thing that creates or changes schema. The app calls
:func:`migrate_to_head` at startup; developers use the ``alembic`` CLI through
the root ``alembic.ini``. Both run ``miles/migrations/env.py``.
"""

import sqlite3
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import URL, Connection, Engine, NullPool, create_engine, event
from sqlalchemy.exc import DBAPIError

from miles.config import Settings
from miles.db.upgrade_copy import copy_database, prune_copies

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


class DatabaseSetupError(RuntimeError):
    """The database could not be created, opened or migrated."""


def ensure_database_dir(settings: Settings) -> None:
    """Create the database file's parent directory if it is missing.

    Raises :class:`DatabaseSetupError` if that fails or if ``db_path`` is
    itself a directory.
    """
    if settings.db_path.is_dir():
        raise _setup_error(settings, "the path is a directory, not a file")
    try:
        settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise _setup_error(settings, f"can't create its folder: {error}") from error


def create_migration_engine(settings: Settings) -> Engine:
    """Build the short-lived engine migrations run on.

    Foreign-key enforcement is left off, unlike ``create_db_engine``. Changing a
    table in SQLite means rebuilding it, and with enforcement on, dropping the
    old table can cascade into child rows. The pragma has no effect inside a
    transaction, so it has to be decided per connection.

    Transactions cover schema changes too, so a failed run leaves nothing
    behind. By default the sqlite3 driver only opens one before a data change,
    and each schema change commits on its own.

    Errors don't show statement parameters, which can hold personal data.

    The caller owns the engine and must ``dispose()`` it.
    """
    url = URL.create("sqlite", database=str(settings.db_path))
    engine = create_engine(url, poolclass=NullPool, hide_parameters=True)
    event.listen(engine, "connect", _disable_driver_transactions)
    event.listen(engine, "begin", _begin_transaction)
    return engine


def _disable_driver_transactions(
    dbapi_connection: Any, _connection_record: Any
) -> None:
    dbapi_connection.isolation_level = None


def _begin_transaction(connection: Connection) -> None:
    connection.exec_driver_sql("BEGIN")


def alembic_config(settings: Settings) -> Config:
    """Build the Alembic config in code, without reading ``alembic.ini``."""
    config = Config()
    # Config values are %-interpolated, so a literal % in the path is doubled.
    config.set_main_option("script_location", str(MIGRATIONS_DIR).replace("%", "%%"))
    config.attributes["settings"] = settings
    return config


def migrate_to_head(settings: Settings) -> None:
    """Create the database if it is missing and upgrade it to the latest revision.

    Idempotent, and leaves no connection open. All pending revisions run in one
    transaction: if one fails, the schema, data and stamp stay as they were.
    Before an existing database is upgraded, it is copied beside itself
    (:mod:`miles.db.upgrade_copy`), and if that fails nothing is upgraded.
    Raises :class:`DatabaseSetupError` if the database can't be created, opened,
    copied or migrated.
    """
    ensure_database_dir(settings)
    try:
        copy = _copy_before_upgrade(settings)
        command.upgrade(alembic_config(settings), "head")
    except DBAPIError as error:
        # error.orig is SQLite's own message, without SQLAlchemy's SQL and link.
        message = describe_database_error(settings, error)
        if message is None:
            raise _setup_error(settings, str(error.orig)) from error
        raise DatabaseSetupError(message) from error
    except CommandError as error:
        raise _setup_error(settings, str(error)) from error
    if copy is not None:
        prune_copies(settings.db_path, copy)


def _copy_before_upgrade(settings: Settings) -> Path | None:
    """Copy the database if an upgrade is about to change it, and return the copy.

    No database yet, an empty file or nothing pending: no copy.
    """
    path = settings.db_path
    if not path.is_file() or path.stat().st_size == 0:
        return None
    if not _upgrade_is_pending(settings):
        return None
    try:
        return copy_database(path)
    except (OSError, sqlite3.Error) as error:
        message = describe_database_error(settings, error)
        if message is not None:
            raise DatabaseSetupError(message) from error
        raise DatabaseSetupError(
            f"Could not copy the MILES database at {path} before upgrading it, "
            f"so it was not upgraded: {error}. Check that its folder is writable "
            "and has free space, and that no other program is using the database."
        ) from error


def _upgrade_is_pending(settings: Settings) -> bool:
    # Raises CommandError for a revision this code doesn't know, as the upgrade
    # would: nothing would change, so there is nothing to copy for.
    scripts = ScriptDirectory.from_config(alembic_config(settings))
    engine = create_migration_engine(settings)
    try:
        current = current_revision(engine)
    finally:
        engine.dispose()
    if current is not None:
        scripts.get_revision(current)
    return current != scripts.get_current_head()


def current_revision(engine: Engine) -> str | None:
    """Return the revision the database is stamped with, or ``None`` if unstamped.

    Call :func:`migrate_to_head` first: connecting to a file that doesn't exist
    creates an empty one, and fails if its parent directory is missing.
    """
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def describe_database_error(settings: Settings, error: Exception) -> str | None:
    """Say what to do about a locked file or one that isn't a database.

    Returns ``None`` for any other error. Shows none of the error's own text.
    """
    cause = error.orig if isinstance(error, DBAPIError) else error
    code = getattr(cause, "sqlite_errorcode", None)
    if code is None:
        return None
    # The low byte is the primary code; SQLite can add detail above it.
    match code & 0xFF:
        case sqlite3.SQLITE_BUSY | sqlite3.SQLITE_LOCKED:
            return (
                f"The MILES database at {settings.db_path} is locked, so close the "
                "other program that is using it, or the other copy of MILES, and "
                "start MILES again."
            )
        case sqlite3.SQLITE_NOTADB:
            return (
                f"The file at {settings.db_path} is not a database, so set "
                "MILES_DB_PATH to your MILES database or move that file away."
            )
    return None


def _setup_error(settings: Settings, reason: str) -> DatabaseSetupError:
    return DatabaseSetupError(
        f"Could not set up the MILES database at {settings.db_path}: {reason}. "
        "Check MILES_DB_PATH."
    )
