"""This installation's set id and its backups in the destination folder.

Only files named exactly as :mod:`miles.backup.names` says, with this set's id,
are ever listed or deleted. They are never opened, so a cloud folder's
online-only files are not downloaded.
"""

import contextlib
import os
import secrets
from pathlib import Path

from miles.backup.errors import BackupError, Failure
from miles.backup.names import SET_ID, parse_name
from miles.backup.retention import names_to_delete
from miles.privatefiles import write_bytes_atomic

SET_ID_FILE = "backup-set-id"
PARTIAL_SUFFIX = ".partial"
"""Added to a backup's name while it is not yet verified."""


def read_set_id(private_dir: Path) -> str | None:
    """Return this installation's set id, or ``None`` if it has none yet.

    Writes nothing. Raises :class:`BackupError` if the file holds no set id.
    """
    try:
        data = (private_dir / SET_ID_FILE).read_bytes()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise BackupError(Failure.SET_ID_INVALID) from error
    set_id = data.strip().decode("ascii", errors="replace")
    if not SET_ID.fullmatch(set_id):
        raise BackupError(Failure.SET_ID_INVALID)
    return set_id


def ensure_set_id(private_dir: Path) -> str:
    """Return the set id, making one if there is none.

    The caller has already passed ``private_dir`` through ``check_private_dir``.
    A file that holds no set id is left alone and raises :class:`BackupError`.
    """
    set_id = read_set_id(private_dir)
    if set_id is not None:
        return set_id
    set_id = secrets.token_hex(4)
    try:
        write_bytes_atomic(private_dir / SET_ID_FILE, set_id.encode("ascii"))
    except OSError as error:
        raise BackupError(Failure.SET_ID_INVALID) from error
    return set_id


def list_backups(destination: Path, set_id: str) -> list[Path]:
    """Return this set's backups in ``destination``, newest first.

    Links and folders are left out. Raises :class:`BackupError` if the folder
    can't be listed, so that never looks like a folder with no backups.
    """
    found = []
    try:
        with os.scandir(destination) as entries:
            for entry in entries:
                parsed = parse_name(entry.name)
                if parsed is None or parsed.set_id != set_id:
                    continue
                if entry.is_file(follow_symlinks=False):
                    found.append((parsed.made_at, destination / entry.name))
    except OSError as error:
        raise BackupError(Failure.DESTINATION_UNREADABLE) from error
    return [path for _, path in sorted(found, reverse=True)]


def remove_partials(destination: Path, set_id: str) -> None:
    """Delete this set's unfinished files in ``destination``, as a killed run leaves.

    Only regular files named ``<backup name>.partial`` are deleted, and one that
    can't be is left. Raises :class:`BackupError` if the folder can't be listed.
    """
    try:
        with os.scandir(destination) as entries:
            found = [
                destination / entry.name
                for entry in entries
                if entry.name.endswith(PARTIAL_SUFFIX)
                and (parsed := parse_name(entry.name.removesuffix(PARTIAL_SUFFIX)))
                and parsed.set_id == set_id
                and entry.is_file(follow_symlinks=False)
            ]
    except OSError as error:
        raise BackupError(Failure.DESTINATION_UNREADABLE) from error
    for path in found:
        with contextlib.suppress(OSError):
            path.unlink()


def give_final_name(partial: Path, final: Path) -> None:
    """Rename ``partial`` to ``final``, never replacing anything.

    Raises :class:`BackupError` if the name is taken, as by a backup made in the
    same second, and leaves both files as they are. Other ``OSError`` propagates.
    """
    # POSIX rename would replace a file without a word, so look first.
    if os.path.lexists(final):
        raise BackupError(Failure.NAME_TAKEN)
    try:
        os.rename(partial, final)
    except FileExistsError as error:
        raise BackupError(Failure.NAME_TAKEN) from error


def prune_backups(
    newest: Path,
    set_id: str,
    *,
    keep_daily: int,
    keep_weekly: int,
    keep_monthly: int,
) -> None:
    """Delete the backups beside ``newest`` that the retention rule drops.

    ``newest`` is the backup just accepted, and is always kept. A file that
    can't be deleted is left where it is.
    """
    try:
        backups = list_backups(newest.parent, set_id)
    except BackupError:
        return
    old = names_to_delete(
        [path.name for path in backups],
        just_written=newest.name,
        keep_daily=keep_daily,
        keep_weekly=keep_weekly,
        keep_monthly=keep_monthly,
    )
    for path in backups:
        if path.name in old:
            with contextlib.suppress(OSError):
                path.unlink()
