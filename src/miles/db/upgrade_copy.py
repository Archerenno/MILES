"""Copies of the database, made before an upgrade changes it.

A copy sits beside the database as ``<name>.before-upgrade-<UTC time>.db``, which
``.gitignore`` covers. Only files named exactly like that are ever deleted.
"""

import contextlib
import filecmp
import os
import re
import sqlite3
from pathlib import Path

from miles.db import base

KEPT_COPIES = 3
"""How many copies stay after an upgrade, counting the newest."""

MAX_BUSY_STEPS = 20
"""How often the backup may find the database locked before it fails (about 13 s)."""


class DatabaseLockedError(sqlite3.OperationalError):
    """:func:`back_up` gave up on a locked database."""


def copy_name_pattern(db_name: str) -> str:
    """A regex for the name of a copy of ``db_name``, up to its ``.db`` ending."""
    return re.escape(db_name) + r"\.before-upgrade-\d{8}T\d{12}Z"


def copy_database(db_path: Path) -> Path:
    """Copy the database beside itself with SQLite's online backup, and return it.

    An earlier copy with exactly the same bytes is deleted, so starts that keep
    failing to upgrade don't pile up copies. On failure no copy is left behind.
    Raises ``OSError`` or ``sqlite3.Error``.
    """
    stamp = base.utc_now().strftime("%Y%m%dT%H%M%S%fZ")
    copy = db_path.with_name(f"{db_path.name}.before-upgrade-{stamp}.db")
    partial = copy.with_suffix(".partial.db")
    try:
        _back_up(db_path, partial)
        os.replace(partial, copy)
    except BaseException:
        with contextlib.suppress(OSError):
            partial.unlink()
        raise
    with contextlib.suppress(OSError):
        for other in _copies_of(db_path):
            if other != copy and filecmp.cmp(other, copy, shallow=False):
                other.unlink()
    return copy


def prune_copies(db_path: Path, newest: Path) -> None:
    """Delete all but ``newest`` and the latest other copies of ``db_path``.

    ``newest`` is kept even if the clock went back and its name sorts first. A
    copy that can't be deleted is left where it is.
    """
    with contextlib.suppress(OSError):
        others = sorted(
            (copy for copy in _copies_of(db_path) if copy != newest), reverse=True
        )
        for old in others[KEPT_COPIES - 1 :]:
            with contextlib.suppress(OSError):
                old.unlink()


def _copies_of(db_path: Path) -> list[Path]:
    name = re.compile(copy_name_pattern(db_path.name) + r"\.db")
    return [
        path
        for path in db_path.parent.iterdir()
        if name.fullmatch(path.name) and path.is_file() and not path.is_symlink()
    ]


def back_up(source_path: Path, target_path: Path) -> None:
    """Copy one database into ``target_path`` with SQLite's online backup.

    ``source_path`` must exist: SQLite would create it. Raises
    :class:`DatabaseLockedError` if it stays locked, and ``sqlite3.Error``.
    """
    _back_up(source_path, target_path)


def _back_up(source_path: Path, target_path: Path) -> None:
    busy_steps = 0

    def give_up_if_locked(status: int, _remaining: int, _total: int) -> None:
        # Without this, backup() retries a locked database forever.
        nonlocal busy_steps
        if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            busy_steps += 1
            if busy_steps >= MAX_BUSY_STEPS:
                raise DatabaseLockedError("database is locked")

    with (
        contextlib.closing(sqlite3.connect(source_path)) as source,
        contextlib.closing(sqlite3.connect(target_path)) as target,
    ):
        source.backup(target, progress=give_up_if_locked)
