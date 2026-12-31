"""Open a backup file into a staging folder, and prove that it is whole.

The one routine that reads a backup: the check after each run, ``miles backup
verify`` and ``miles backup restore`` all use it. What it refuses is described
in ``docs/backup-format.md``.

Entry names come from a file, so they are checked here by the same rules on
every system, Windows rules included.
"""

import contextlib
import gzip
import hashlib
import json
import re
import sqlite3
import tarfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from alembic.script import ScriptDirectory
from pydantic import SecretStr

from miles.backup.archive import (
    ARCHIVE_VERSION,
    DATABASE_ENTRY,
    MANIFEST_ENTRY,
    PRIVATE_PREFIX,
    FileRecord,
    Manifest,
)
from miles.backup.encryption import DecryptingReader
from miles.backup.errors import BackupError, Failure
from miles.backup.workfolder import long_path
from miles.config import Settings
from miles.db.migrate import alembic_config

_COPY_SIZE = 1024 * 1024
_TOP_FOLDERS = ("database", PRIVATE_PREFIX.rstrip("/"))
_CONTROL = re.compile(r"[\x00-\x1f]")
# Device names, with any ending: "nul", "Con.txt", "com1 .tar.gz".
_RESERVED = re.compile(
    r"(con|prn|aux|nul|conin\$|conout\$|(com|lpt)[0-9¹²³]) *(\..*)?", re.IGNORECASE
)


@dataclass(frozen=True)
class Unpacked:
    """A backup that passed every check, as it lies in the staging folder."""

    manifest: Manifest
    database: Path
    database_sha256: str
    private: Path


def unpack_backup(
    backup: Path, passphrase: SecretStr, staging: Path, settings: Settings
) -> Unpacked:
    """Unpack ``backup`` into ``staging`` and check all of it.

    ``staging`` must be an empty folder. The caller makes it in a safe place,
    because it receives plain copies of everything, and removes it, also after a
    failure. Nothing is written outside it. Raises
    :class:`~miles.backup.errors.BackupError`.
    """
    # Anything already there, such as a link, could lead a write elsewhere.
    try:
        empty = next(staging.iterdir(), None) is None
    except OSError:
        raise BackupError(Failure.WRITE_FAILED) from None
    if not empty:
        raise ValueError("the staging folder is not empty")
    unpacking = _Unpacking(staging)
    try:
        source = backup.open("rb")
    except OSError:
        raise BackupError(Failure.DESTINATION_UNREADABLE) from None
    with source:
        # Outside the next block: an empty passphrase is the caller's ValueError.
        reader = DecryptingReader(_Source(source), passphrase)
        unpacking.make_folders(staging / name for name in _TOP_FOLDERS)
        try:
            unpacking.run(reader)
        except (
            tarfile.TarError,
            gzip.BadGzipFile,
            zlib.error,
            EOFError,
            ValueError,
            OverflowError,
        ):
            raise BackupError(Failure.DAMAGED) from None
    manifest, database_sha256 = unpacking.check()
    database = staging / DATABASE_ENTRY
    revisions = _check_database(database)
    if revisions - _known_revisions(settings):
        raise BackupError(Failure.NEWER_THAN_CODE)
    return Unpacked(manifest, database, database_sha256, staging / "private")


class _Source:
    """The backup file, with its read errors told apart from all others."""

    def __init__(self, source: BinaryIO) -> None:
        self._source = source

    def read(self, size: int) -> bytes:
        try:
            return self._source.read(size)
        except OSError:
            raise BackupError(Failure.DESTINATION_UNREADABLE) from None


class _StrictTarInfo(tarfile.TarInfo):
    """A header that must be sound, or be the block that ends the archive.

    ``tarfile`` would otherwise take a broken or missing header for the end.
    """

    @classmethod
    def fromtarfile(cls, tar: tarfile.TarFile) -> tarfile.TarInfo:
        try:
            return super().fromtarfile(tar)
        except tarfile.EOFHeaderError:
            raise
        except tarfile.HeaderError:
            raise BackupError(Failure.DAMAGED) from None


class _Unpacking:
    def __init__(self, staging: Path) -> None:
        self._staging = staging
        # Case key -> (name, is it a folder) of every file and folder so far.
        self._names: dict[str, tuple[str, bool]] = {}
        self._files: dict[str, FileRecord] = {}  # by entry name
        self._manifest: bytes | None = None
        self._mismatch = False

    def run(self, reader: DecryptingReader) -> None:
        with gzip.GzipFile(fileobj=reader, mode="rb") as plain:
            with tarfile.open(fileobj=plain, mode="r|", tarinfo=_StrictTarInfo) as tar:
                for member in tar:
                    self._take(tar, member)
            # To the very end, which checks gzip's sum and the last chunk.
            while plain.read(_COPY_SIZE):
                pass

    def make_folders(self, folders) -> None:
        try:
            for folder in folders:
                folder.mkdir(parents=True, exist_ok=True)
        except ValueError:  # A name this system can't hold.
            raise BackupError(Failure.ARCHIVE_UNSAFE) from None
        except OSError:
            raise BackupError(Failure.WRITE_FAILED) from None

    def _take(self, tar: tarfile.TarFile, member: tarfile.TarInfo) -> None:
        if not (member.isreg() or member.isdir()) or member.issparse():
            raise BackupError(Failure.ARCHIVE_UNSAFE)
        if self._manifest is not None:
            self._mismatch = True  # The manifest is last.
        if member.name == MANIFEST_ENTRY and member.isreg():
            self._manifest = tar.extractfile(member).read()
            return
        parts = _safe_parts(member.name)
        if not self._claim(parts, member.isdir()):
            self._mismatch = True  # The same file twice.
            return
        # Staging adds to a path's length. The names are checked, so the
        # form that Windows takes literally is safe.
        target = long_path(self._staging).joinpath(*parts)
        if member.isdir():
            self.make_folders([target])
        else:
            self.make_folders([target.parent])
            self._files[member.name] = self._write(
                tar.extractfile(member), target, member.name
            )

    def _claim(self, parts: list[str], is_folder: bool) -> bool:
        """Note the name and its folders. False if this file is already there."""
        for end in range(1, len(parts) + 1):
            name = "/".join(parts[:end])
            folder = is_folder or end < len(parts)
            key = _case_key(name)
            earlier = self._names.get(key)
            if earlier is None:
                self._names[key] = (name, folder)
            elif earlier != (name, folder):
                # Windows would take the two for one.
                raise BackupError(Failure.ARCHIVE_UNSAFE)
            elif not folder:
                return False
        return True

    def _write(self, source: BinaryIO, target: Path, name: str) -> FileRecord:
        digest, size = hashlib.sha256(), 0
        try:
            # Exclusive, so names this system takes for one can't overwrite.
            output = target.open("xb")
        except FileExistsError, ValueError:
            raise BackupError(Failure.ARCHIVE_UNSAFE) from None
        except OSError:
            raise BackupError(Failure.WRITE_FAILED) from None
        try:
            while data := source.read(_COPY_SIZE):
                digest.update(data)
                size += len(data)
                try:
                    output.write(data)
                except OSError:
                    raise BackupError(Failure.WRITE_FAILED) from None
        except BaseException:
            with contextlib.suppress(OSError):
                output.close()
            raise
        try:
            output.close()  # Writes what is still buffered.
        except OSError:
            raise BackupError(Failure.WRITE_FAILED) from None
        return FileRecord(name, size, digest.hexdigest())

    def check(self) -> tuple[Manifest, str]:
        """The manifest and the database's hash, if the files match it."""
        if self._manifest is None or self._mismatch:
            raise BackupError(Failure.CONTENTS_MISMATCH)
        manifest = _parse_manifest(self._manifest)
        expected = {
            PRIVATE_PREFIX + record.path: (record.size, record.sha256)
            for record in manifest.files
        }
        if len(expected) != len(manifest.files):
            raise BackupError(Failure.CONTENTS_MISMATCH)
        expected[DATABASE_ENTRY] = (manifest.database_size, manifest.database_sha256)
        found = {
            name: (record.size, record.sha256) for name, record in self._files.items()
        }
        if found != expected:
            raise BackupError(Failure.CONTENTS_MISMATCH)
        return manifest, self._files[DATABASE_ENTRY].sha256


def _safe_parts(name: str) -> list[str]:
    """The folders and file of an entry name, if it is safe on every system."""
    parts = name.split("/")
    if (
        len(parts) < 2
        or parts[0] not in _TOP_FOLDERS
        # A drive letter or a file's hidden stream, a Windows separator.
        or ":" in name
        or "\\" in name
        or _CONTROL.search(name)
        # Empty (also an absolute name), ".", "..", and endings Windows drops.
        or any(not part or part.endswith((".", " ")) for part in parts)
        or any(_RESERVED.fullmatch(part) for part in parts)
    ):
        raise BackupError(Failure.ARCHIVE_UNSAFE)
    return parts


def _case_key(name: str) -> str:
    """The name with its case removed, one character at a time, as Windows does.

    Each character is lowered and then upper-cased, either step only if it gives
    one character: ``upper`` alone leaves ``ß`` apart from ``ẞ``. Mapping the
    whole name would not do: ``lower`` depends on where a Greek sigma is in a
    word, and ``upper`` and ``casefold`` turn ``ß`` into ``ss``.
    """
    key = []
    for char in name:
        if len(lower := char.lower()) == 1:
            char = lower
        if len(upper := char.upper()) == 1:
            char = upper
        key.append(char)
    return "".join(key)


def _parse_manifest(data: bytes) -> Manifest:
    try:
        fields = json.loads(data)
        version = fields["format_version"]
        if type(version) is not int:
            raise BackupError(Failure.CONTENTS_MISMATCH)
        if version != ARCHIVE_VERSION:
            raise BackupError(Failure.UNSUPPORTED_VERSION)
        files = tuple(FileRecord(**record) for record in fields.pop("files"))
        manifest = Manifest(**fields, files=files)
        # A path that is no text would fail later with another error.
        if not all(isinstance(record.path, str) for record in files):
            raise BackupError(Failure.CONTENTS_MISMATCH)
    except ValueError, TypeError, KeyError, AttributeError, RecursionError:
        raise BackupError(Failure.CONTENTS_MISMATCH) from None
    return manifest


def _check_database(database: Path) -> set[str]:
    """Run SQLite's checks on the staged database, and return its revisions.

    Opened for writing, with writes refused: on a read-only connection SQLite
    passes over broken ``CHECK`` constraints. Closing leaves the bytes as they
    were and no file beside them. The file exists, so none is created.
    """
    try:
        with contextlib.closing(sqlite3.connect(database)) as connection:
            connection.execute("PRAGMA query_only=ON")
            integrity = connection.execute("PRAGMA integrity_check(1)").fetchall()
            orphan = connection.execute("PRAGMA foreign_key_check").fetchone()
            if integrity != [("ok",)] or orphan is not None:
                raise BackupError(Failure.CONTENTS_MISMATCH)
            stamped = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE name = 'alembic_version'"
            ).fetchone()
            if stamped is None:
                return set()
            rows = connection.execute("SELECT version_num FROM alembic_version")
            return {revision for (revision,) in rows}
    except sqlite3.Error:
        raise BackupError(Failure.CONTENTS_MISMATCH) from None


def _known_revisions(settings: Settings) -> set[str]:
    scripts = ScriptDirectory.from_config(alembic_config(settings))
    return {script.revision for script in scripts.walk_revisions()}
