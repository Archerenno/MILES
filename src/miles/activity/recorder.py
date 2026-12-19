"""``record``: the one call other features use to store what happened.

It can't break the action it describes, and a locked database delays it only
briefly. The one thing this module logs is a fixed line that names an
exception's class.
"""

import logging
import time
from datetime import datetime, tzinfo
from typing import Any

from sqlalchemy import Connection, Engine
from sqlmodel import Session

from miles.activity.entries import add_entry

# How long SQLite may wait for a lock, over the whole call.
LOCK_WAIT_MS = 250

_logger = logging.getLogger(__name__)


def record(
    engine: Engine,
    kind: str,
    *,
    occurred_at: datetime | None = None,
    item: tuple[str, str] | None = None,
    gear: str | None = None,
    reason: str | None = None,
    note: str | None = None,
    duration_seconds: int | None = None,
    subsystem_uid: str | None = None,
    zone: tzinfo | None = None,
) -> int | None:
    """Store one entry and return its id, or None when nothing was stored.

    Call it after your own commit. While your own write is still open, the
    database is locked, so the entry is lost. It never raises an ``Exception``:
    a refused value, a lock or any other failure gives None and one log line.

    The values are those of ``add_entry``. A new kind must be added to ``KINDS``,
    with a test that it is stored, because an unknown one is dropped here.
    """
    entry_id = None
    failure = None
    try:
        with engine.connect() as connection:
            # PRAGMAs run on the driver's connection. Through SQLAlchemy they
            # would begin a transaction, and the session's commit wouldn't end it.
            driver = connection.connection.driver_connection
            [old_wait] = driver.execute("PRAGMA busy_timeout").fetchone()
            try:
                entry_id = _write(
                    connection,
                    driver,
                    kind,
                    occurred_at=occurred_at,
                    item=item,
                    gear=gear,
                    reason=reason,
                    note=note,
                    duration_seconds=duration_seconds,
                    subsystem_uid=subsystem_uid,
                    zone=zone,
                )
            finally:
                _clean_up(connection, driver, old_wait)
    except Exception as error:
        failure = type(error).__name__
    # Logged outside the except block: there, a failing log handler would print
    # the database exception too, and that can hold the owner's note.
    if entry_id is None:
        _logger.warning("An activity entry was not stored: %s", failure)
    return entry_id


def _write(connection: Connection, driver: Any, kind: str, **values: Any) -> int | None:
    deadline = time.monotonic() + LOCK_WAIT_MS / 1000
    driver.execute(f"PRAGMA busy_timeout = {LOCK_WAIT_MS}")
    with Session(connection) as session:
        entry = add_entry(session, kind, **values)
        session.flush()
        entry_id = entry.id  # After the commit, this would run a SELECT.
        # The commit can wait too, for an open reader, so it gets what is left.
        left = max(0, int((deadline - time.monotonic()) * 1000))
        driver.execute(f"PRAGMA busy_timeout = {left}")
        session.commit()
    return entry_id


def _clean_up(connection: Connection, driver: Any, old_wait: int) -> None:
    """Make the connection safe to reuse, or have the pool drop it."""
    try:
        # After a failed commit, SQLAlchemy counts the transaction as over and
        # rolls nothing back, so the connection would keep the write lock.
        driver.rollback()
        driver.execute(f"PRAGMA busy_timeout = {old_wait}")
    except Exception:
        connection.invalidate()
