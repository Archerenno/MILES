"""A consistent copy of the live database, for one backup."""

import contextlib
import hashlib
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import URL, NullPool, create_engine
from sqlalchemy.exc import SQLAlchemyError

from miles.backup.errors import BackupError, Failure
from miles.db.migrate import current_revision
from miles.db.upgrade_copy import DatabaseLockedError, back_up


@dataclass(frozen=True)
class Snapshot:
    """The copy, and what it was when it was taken."""

    path: Path
    size: int
    sha256: str
    revision: str | None


def take_snapshot(db_path: Path, target: Path) -> Snapshot:
    """Copy the database at ``db_path`` to ``target`` with the online backup.

    ``target`` is a plain copy of everything, so its folder must be a safe one,
    and the caller deletes it. On failure it is removed. Raises
    :class:`~miles.backup.errors.BackupError`.
    """
    # Checked first, because SQLite would create a missing file and copy that.
    if not db_path.is_file():
        raise BackupError(Failure.DATABASE_MISSING)
    try:
        return _copy(db_path, target)
    except BaseException as error:
        with contextlib.suppress(OSError):
            target.unlink()
        if isinstance(error, (OSError, sqlite3.Error, SQLAlchemyError)):
            raise BackupError(_failure(error)) from None
        raise


def _copy(db_path: Path, target: Path) -> Snapshot:
    back_up(db_path, target)
    engine = create_engine(
        URL.create("sqlite", database=str(target)), poolclass=NullPool
    )
    try:
        revision = current_revision(engine)
    finally:
        engine.dispose()
    with target.open("rb") as copy:
        digest = hashlib.file_digest(copy, "sha256")
        size = copy.tell()
    return Snapshot(target, size, digest.hexdigest(), revision)


def _failure(error: Exception) -> Failure:
    if isinstance(error, DatabaseLockedError):
        return Failure.DATABASE_BUSY
    # The extended code's low byte is the general one.
    code = getattr(error, "sqlite_errorcode", 0) & 0xFF
    if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        return Failure.DATABASE_BUSY
    if code in (sqlite3.SQLITE_FULL, sqlite3.SQLITE_READONLY):
        return Failure.WRITE_FAILED
    return Failure.SOURCE_UNREADABLE
