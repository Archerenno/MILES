"""Make one verified backup.

The invariant: a file gets a backup's final name only after it was read back
from the destination, passed every check of :func:`unpack_backup`, and gave a
database with the snapshot's hash.

Plain copies exist only in the work folder (see
:mod:`miles.backup.workfolder`), never in the destination or a temporary folder.
"""

import contextlib
import logging
import os
import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from miles.backup.archive import WORK_DIR_NAME, write_archive
from miles.backup.encryption import EncryptingWriter, ScryptParams
from miles.backup.errors import BackupError, Failure
from miles.backup.files import (
    PARTIAL_SUFFIX,
    ensure_set_id,
    give_final_name,
    prune_backups,
    remove_partials,
)
from miles.backup.names import backup_name
from miles.backup.restore import unpack_backup
from miles.backup.snapshot import take_snapshot
from miles.backup.workfolder import (
    clear_work_folder,
    is_work_folder_safe,
    long_path,
    make_run_folder,
)
from miles.config import BackupSetup, Settings
from miles.db import base
from miles.privatefiles import check_private_dir

_COPY_SIZE = 1024 * 1024
_DEFAULT_PARAMS = ScryptParams()
_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class BackupResult:
    """How a run ended: the accepted file's ``name``, or the ``code``."""

    name: str | None = None
    code: Failure | None = None


def run_backup(
    settings: Settings,
    repo_root: Path,
    *,
    stop: Callable[[], bool] = lambda: False,
    params: ScryptParams = _DEFAULT_PARAMS,
) -> BackupResult:
    """Back up the database and the private folder to the destination.

    ``stop`` is asked between steps, and ends the run with ``stopped``. Only one
    run at a time may use a private folder. No ``Exception`` leaves this
    function, and nothing but codes and class names is logged.
    """
    try:
        name = _run(settings, repo_root, stop, params)
    except Exception as error:
        code = error.code if isinstance(error, BackupError) else Failure.UNEXPECTED
        cause = error.__context__ if isinstance(error, BackupError) else None
        level = logging.INFO if code is Failure.STOPPED else logging.ERROR
        _log.log(level, "backup: %s (%s)", code, type(cause or error).__name__)
        return BackupResult(code=code)
    return BackupResult(name=name)


def _run(
    settings: Settings,
    repo_root: Path,
    stop: Callable[[], bool],
    params: ScryptParams,
) -> str:
    private, destination = _check(settings, repo_root)
    _stop_here(stop)
    try:
        if not clear_work_folder(private, repo_root):
            raise BackupError(Failure.WRITE_FAILED)
        set_id = ensure_set_id(private)
        remove_partials(destination, set_id)
        name = _make_backup(
            settings, repo_root, private, destination, set_id, stop, params
        )
    finally:
        if not clear_work_folder(private, repo_root):
            _log.warning("backup: the work folder was not emptied")
    # The backup is accepted, so nothing from here on may fail the run.
    try:
        if not stop():
            prune_backups(
                destination / name,
                set_id,
                keep_daily=settings.backup_keep_daily,
                keep_weekly=settings.backup_keep_weekly,
                keep_monthly=settings.backup_keep_monthly,
            )
    except Exception as error:
        _log.warning("backup: pruning failed (%s)", type(error).__name__)
    return name


def _make_backup(
    settings: Settings,
    repo_root: Path,
    private: Path,
    destination: Path,
    set_id: str,
    stop: Callable[[], bool],
    params: ScryptParams,
) -> str:
    passphrase = settings.backup_passphrase
    name = backup_name(set_id, base.utc_now())
    try:
        work = make_run_folder(private)
    except OSError:
        raise BackupError(Failure.WRITE_FAILED) from None

    _stop_here(stop)
    snapshot = take_snapshot(settings.db_path, work / "snapshot.db")

    _stop_here(stop)
    sealed = work / name
    try:
        with (
            sealed.open("wb") as target,
            EncryptingWriter(target, passphrase, params) as writer,
        ):
            write_archive(
                writer,
                snapshot=snapshot,
                private_dir=private,
                db_path=settings.db_path,
                repo_root=repo_root,
                set_id=set_id,
            )
    except OSError:
        raise BackupError(Failure.WRITE_FAILED) from None

    _stop_here(stop)
    partial = destination / (name + PARTIAL_SUFFIX)
    accepted = False
    try:
        _copy(sealed, partial)

        _stop_here(stop)
        staging = long_path(work / "verify")
        try:
            staging.mkdir()
        except OSError:
            raise BackupError(Failure.WRITE_FAILED) from None
        unpacked = unpack_backup(partial, passphrase, staging, settings)
        if unpacked.database_sha256 != snapshot.sha256:
            raise BackupError(Failure.VERIFY_FAILED)

        _stop_here(stop)
        try:
            give_final_name(partial, destination / name)
        except OSError:
            raise BackupError(Failure.WRITE_FAILED) from None
        accepted = True
    finally:
        if not accepted:
            with contextlib.suppress(OSError):
                partial.unlink()
    return name


def _copy(source: Path, target: Path) -> None:
    """Copy ``source`` to the new file ``target``, flushed to disk."""
    try:
        with source.open("rb") as data, target.open("xb") as copy:
            while chunk := data.read(_COPY_SIZE):
                copy.write(chunk)
            copy.flush()
            os.fsync(copy.fileno())
    except OSError:
        raise BackupError(Failure.WRITE_FAILED) from None


def _stop_here(stop: Callable[[], bool]) -> None:
    if stop():
        raise BackupError(Failure.STOPPED)


def _check(settings: Settings, repo_root: Path) -> tuple[Path, Path]:
    """Return the resolved private folder and destination. Changes nothing."""
    if settings.backup_setup is not BackupSetup.ON:
        raise BackupError(Failure.INCOMPLETE_SETTINGS)
    try:
        private = settings.private_dir.resolve()
        unsafe = check_private_dir(private, repo_root) is not None
    except OSError:
        unsafe = True
    if unsafe or not is_work_folder_safe(private / WORK_DIR_NAME):
        raise BackupError(Failure.PRIVATE_DIR_UNSAFE)
    if not os.path.isdir(private):
        raise BackupError(Failure.SOURCE_UNREADABLE)
    if not os.path.isfile(settings.db_path):
        raise BackupError(Failure.DATABASE_MISSING)
    return private, _checked_destination(settings, private, repo_root)


def _checked_destination(settings: Settings, private: Path, repo_root: Path) -> Path:
    # A relative path would depend on the folder MILES was started from.
    if not settings.backup_dir.is_absolute():
        raise BackupError(Failure.DESTINATION_UNSAFE)
    try:
        destination = settings.backup_dir.resolve()
        is_folder = stat.S_ISDIR(os.stat(destination).st_mode)
    except FileNotFoundError, NotADirectoryError:
        raise BackupError(Failure.DESTINATION_MISSING) from None
    except OSError:
        raise BackupError(Failure.DESTINATION_UNSAFE) from None
    if not is_folder:
        raise BackupError(Failure.DESTINATION_MISSING)
    try:
        # Compared on disk, because one folder can be spelt in several ways.
        inside = any(
            os.path.samefile(folder, forbidden)
            for folder in (destination, *destination.parents)
            for forbidden in (repo_root, private)
        )
        # The work folder's plain copies would be inside the destination.
        holds_private = any(
            os.path.samefile(folder, destination)
            for folder in (private, *private.parents)
        )
        # Both spellings, as the database may be a link into or out of it.
        holds_database = any(
            os.path.samefile(folder, destination)
            for database in (
                settings.db_path.resolve(),
                settings.db_path.parent.resolve() / settings.db_path.name,
            )
            for folder in database.parents
        )
    except OSError:
        raise BackupError(Failure.DESTINATION_UNSAFE) from None
    if inside or holds_private or holds_database:
        raise BackupError(Failure.DESTINATION_UNSAFE)
    return destination
