"""The work folder, ``<private_dir>/backup-work/``, shared between processes.

All plain data of a backup stays in this folder. More than one process uses it:
MILES itself, and a ``miles backup`` command run while MILES is open. So:

- A command works only in a folder of its own, from :func:`command_folder`.
  While it does, it holds a shared lock on ``backup-work/commands.lock``.
- Whatever else empties the work folder (MILES at start, and each backup run)
  calls :func:`clear_work_folder`, never deletes the folder itself. That keeps
  the folders of running commands and removes everything else.
- A command that was killed leaves its folder, but not its lock. The next
  command or :func:`clear_work_folder` removes it.

The lock is an SQLite transaction on an empty file, which every system supports
and which ends with the process that holds it.
"""

import contextlib
import os
import shutil
import sqlite3
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from secrets import token_hex

from miles.backup.archive import WORK_DIR_NAME
from miles.backup.errors import BackupError, Failure
from miles.privatefiles import check_private_dir

COMMAND_PREFIX = "command-"
"""The start of the name of each command's own folder."""

LOCK_NAME = "commands.lock"

_LOCK_WAIT = 30  # seconds, for a clean-up that is removing a lot


@dataclass
class CommandFolder:
    """A command's own folder inside the work folder."""

    path: Path
    left_behind: bool = False
    """Set on leaving the block if the folder could not be removed."""


def work_folder(private_dir: Path, repo_root: Path) -> Path:
    """Return the work folder, after checking that it is safe. Creates nothing.

    It is unsafe if the private folder is, or if it is a link that leads away.
    """
    try:
        root = private_dir.resolve()
        work = root / WORK_DIR_NAME
        safe = check_private_dir(root, repo_root) is None and work.resolve() == work
    except OSError:
        safe = False
    if not safe:
        raise BackupError(Failure.PRIVATE_DIR_UNSAFE)
    return work


@contextlib.contextmanager
def command_folder(private_dir: Path, repo_root: Path) -> Iterator[CommandFolder]:
    """Give an empty folder for one command, and remove it afterwards.

    It is removed however the block is left, Ctrl+C included. Folders that
    killed commands left are removed first. Raises
    :class:`~miles.backup.errors.BackupError`.
    """
    work = work_folder(private_dir, repo_root)
    try:
        work.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise BackupError(Failure.WRITE_FAILED) from None
    with contextlib.suppress(OSError), _lock(work, exclusive=True) as alone:
        if alone:
            _remove_entries(work, commands=True, others=False)
    with _lock(work, exclusive=False) as held:
        if not held:
            raise BackupError(Failure.WRITE_FAILED)
        folder = CommandFolder(work / f"{COMMAND_PREFIX}{token_hex(8)}")
        try:
            try:
                folder.path.mkdir()
            except OSError:
                raise BackupError(Failure.WRITE_FAILED) from None
            yield folder
        finally:
            try:
                _remove_tree(folder.path)
            except KeyboardInterrupt:
                _remove_tree(folder.path)  # A second Ctrl+C: finish the job.
                raise
            finally:
                folder.left_behind = os.path.lexists(long_path(folder.path))


def clear_work_folder(private_dir: Path, repo_root: Path) -> None:
    """Empty the work folder, except for what running commands are using.

    Does nothing if there is no work folder. Links are removed, not followed.
    What can't be removed is left. Raises
    :class:`~miles.backup.errors.BackupError` if the folder is unsafe.
    """
    work = work_folder(private_dir, repo_root)
    if not work.is_dir():
        return
    with contextlib.suppress(OSError), _lock(work, exclusive=True) as alone:
        _remove_entries(work, commands=alone, others=True)


def long_path(path: Path) -> Path:
    """``path``, in the form Windows allows to be longer than 259 characters."""
    if sys.platform != "win32":
        return path
    return Path(extended_length(os.path.abspath(path)))


def extended_length(path: str) -> str:
    """An absolute Windows path with the extended-length prefix."""
    if path.startswith("\\\\?\\"):
        return path
    if path.startswith("\\\\"):
        return "\\\\?\\UNC\\" + path[2:]
    return "\\\\?\\" + path


@contextlib.contextmanager
def _lock(work: Path, *, exclusive: bool) -> Iterator[bool]:
    """Hold the commands' lock. Yields whether it was taken.

    A shared lock waits for a clean-up to finish. An exclusive one doesn't wait:
    if a command is running, it is not taken.
    """
    connection = None
    try:
        try:
            connection = sqlite3.connect(
                work / LOCK_NAME,
                timeout=0 if exclusive else _LOCK_WAIT,
                isolation_level=None,
            )
            if exclusive:
                connection.execute("BEGIN EXCLUSIVE")
            else:
                connection.execute("BEGIN")
                # The read is what takes the shared lock.
                connection.execute("SELECT 1 FROM sqlite_master").fetchall()
            taken = True
        except sqlite3.Error:
            taken = False
        yield taken
    finally:
        if connection is not None:
            connection.close()


def _remove_entries(work: Path, *, commands: bool, others: bool) -> None:
    with os.scandir(work) as entries:
        found = list(entries)
    for entry in found:
        if entry.name == LOCK_NAME:
            continue
        if commands if entry.name.startswith(COMMAND_PREFIX) else others:
            path = work / entry.name
            with contextlib.suppress(OSError):
                if entry.is_junction():
                    path.rmdir()  # The junction only, never what it leads to.
                elif entry.is_dir(follow_symlinks=False):
                    _remove_tree(path)
                else:
                    path.unlink()


def _remove_tree(folder: Path) -> None:
    """Remove as much of ``folder`` as can be removed, following no link."""
    shutil.rmtree(long_path(folder), ignore_errors=True)
