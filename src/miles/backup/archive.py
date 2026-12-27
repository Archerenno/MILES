"""What goes inside a backup: the snapshot and the private folder, as a tar.

A gzip-compressed tar stream, described in ``docs/backup-format.md``:
``database/miles.db``, then ``private/<relative path>`` for each file and
folder, and last ``manifest.json``. Encryption is applied by the caller, through
the stream it passes in.
"""

import hashlib
import io
import json
import os
import re
import tarfile
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import BinaryIO

from miles.backup.errors import BackupError, Failure
from miles.backup.snapshot import Snapshot
from miles.db import base
from miles.db.upgrade_copy import copy_name_pattern
from miles.privatefiles import STORAGE_DIR_NAME, check_private_dir

ARCHIVE_VERSION = 1
WORK_DIR_NAME = "backup-work"
"""Where a run keeps its plain files, inside the private folder."""

DATABASE_ENTRY = "database/miles.db"
MANIFEST_ENTRY = "manifest.json"
PRIVATE_PREFIX = "private/"


@dataclass(frozen=True)
class FileRecord:
    """A private file as it went into the archive."""

    path: str  # relative to the private folder, with "/"
    size: int
    sha256: str


@dataclass(frozen=True)
class Manifest:
    """The contents of ``manifest.json``."""

    format_version: int
    created_at: str
    set_id: str
    database_revision: str | None
    database_size: int
    database_sha256: str
    skipped: int
    files: tuple[FileRecord, ...]


def write_archive(
    target: BinaryIO,
    *,
    snapshot: Snapshot,
    private_dir: Path,
    db_path: Path,
    repo_root: Path,
    set_id: str,
) -> Manifest:
    """Write the archive of one backup to ``target``, and return its manifest.

    ``db_path`` is the live database, which is left out. ``target`` is not
    flushed or closed. Raises :class:`~miles.backup.errors.BackupError`, and
    then what was written must be thrown away: with an ``EncryptingWriter``, let
    the error leave its ``with`` block.
    """
    root = _checked_root(private_dir, repo_root)
    walk = _Walk(root, db_path)
    files = []
    # Every OSError left to catch here comes from reading: _Sink handles writes.
    try:
        with tarfile.open(fileobj=_Sink(target), mode="w|gz") as tar:
            database = _add_file(tar, DATABASE_ENTRY, snapshot.path)
            for path, is_folder in walk:
                relative = path.relative_to(root).as_posix()
                if is_folder:
                    tar.addfile(_folder_info(PRIVATE_PREFIX + relative))
                else:
                    record = _add_file(tar, PRIVATE_PREFIX + relative, path)
                    files.append(FileRecord(relative, record.size, record.sha256))
            manifest = Manifest(
                format_version=ARCHIVE_VERSION,
                created_at=base.utc_now().isoformat(),
                set_id=set_id,
                database_revision=snapshot.revision,
                database_size=database.size,
                database_sha256=database.sha256,
                skipped=walk.skipped,
                files=tuple(files),
            )
            _add_manifest(tar, manifest)
    except OSError:
        raise BackupError(Failure.SOURCE_UNREADABLE) from None
    return manifest


def _checked_root(private_dir: Path, repo_root: Path) -> Path:
    try:
        root = private_dir.resolve()
        unsafe = check_private_dir(root, repo_root) is not None
    except OSError:
        unsafe = True
    if unsafe:
        raise BackupError(Failure.PRIVATE_DIR_UNSAFE)
    return root


class _Walk:
    """The files and folders of the private folder that belong in a backup.

    Yields ``(path, is_folder)``, each folder before what it holds. ``skipped``
    counts the links, junctions and odd entries passed over so far.
    """

    def __init__(self, root: Path, db_path: Path) -> None:
        self.root = root
        self.skipped = 0
        # SQLite puts its working files beside the file a link leads to, so
        # both spellings of the database's path count.
        spellings = (db_path.resolve(), db_path.parent.resolve() / db_path.name)
        self._live = {
            os.path.normcase(f"{path}{suffix}")
            for path in spellings
            for suffix in ("", "-journal", "-wal", "-shm")
        }
        try:
            self._database = os.stat(db_path)
        except FileNotFoundError:
            self._database = None
        # Windows ignores case in names.
        flags = re.IGNORECASE if os.path.normcase("A") == "a" else 0
        self._copy = re.compile(
            copy_name_pattern(db_path.name) + r"(\.partial)?\.db", flags
        )

    def __iter__(self) -> Iterator[tuple[Path, bool]]:
        return self._walk(self.root)

    def _walk(self, folder: Path) -> Iterator[tuple[Path, bool]]:
        with os.scandir(folder) as scan:
            entries = sorted(scan, key=lambda entry: entry.name)
        for entry in entries:
            path = Path(entry.path)
            is_folder = entry.is_dir(follow_symlinks=False)
            # Left out by name before anything else looks at them, because
            # working and temporary files can vanish at any moment.
            if os.path.normcase(entry.path) in self._live:
                continue
            if not is_folder and (
                self._copy.fullmatch(entry.name)
                or os.path.normcase(entry.name).endswith(".tmp")
            ):
                continue
            if (
                entry.is_symlink()
                or os.path.isjunction(entry.path)
                or not path.resolve().is_relative_to(self.root)
            ):
                self.skipped += 1
            elif is_folder:
                if folder == self.root and os.path.normcase(entry.name) in (
                    STORAGE_DIR_NAME,
                    WORK_DIR_NAME,
                ):
                    continue
                yield path, True
                yield from self._walk(path)
            elif not entry.is_file(follow_symlinks=False):
                self.skipped += 1
            # Another name for the database, such as a hard link. It is never
            # opened: on POSIX, closing it would drop SQLite's locks.
            elif self._database is None or not os.path.samestat(
                os.stat(path), self._database
            ):
                yield path, False


class _HashingReader:
    """Reads exactly ``size`` bytes of a file, and hashes what it hands on."""

    def __init__(self, source: BinaryIO, size: int) -> None:
        self._source = source
        self._left = size
        self.digest = hashlib.sha256()

    def read(self, size: int) -> bytes:
        size = min(size, self._left)
        data = self._source.read(size)
        if len(data) < size:
            raise BackupError(Failure.SOURCE_CHANGED)
        self._left -= size
        self.digest.update(data)
        return data


class _Sink:
    """The caller's stream, written in full, with its errors told apart."""

    def __init__(self, target: BinaryIO) -> None:
        self._target = target

    def write(self, data: bytes) -> int:
        view = memoryview(data)
        try:
            while view:
                view = view[self._target.write(view) :]
        except OSError:
            raise BackupError(Failure.WRITE_FAILED) from None
        return len(data)


def _add_file(tar: tarfile.TarFile, name: str, path: Path) -> FileRecord:
    with path.open("rb") as source:
        status = os.fstat(source.fileno())
        info = tarfile.TarInfo(name)
        info.size = status.st_size
        info.mtime = int(status.st_mtime)
        info.mode = 0o600
        reader = _HashingReader(source, info.size)
        tar.addfile(info, reader)
        if source.read(1) or os.fstat(source.fileno()).st_size != info.size:
            raise BackupError(Failure.SOURCE_CHANGED)
    return FileRecord(name, info.size, reader.digest.hexdigest())


def _folder_info(name: str) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = tarfile.DIRTYPE
    info.mode = 0o700
    return info


def _add_manifest(tar: tarfile.TarFile, manifest: Manifest) -> None:
    data = json.dumps(asdict(manifest)).encode("ascii")
    info = tarfile.TarInfo(MANIFEST_ENTRY)
    info.size = len(data)
    info.mode = 0o600
    tar.addfile(info, io.BytesIO(data))
