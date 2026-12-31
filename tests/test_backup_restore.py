"""Tests for opening, unpacking and checking a backup (synthetic data)."""

import gzip
import hashlib
import io
import json
import logging
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import traceback
import tracemalloc
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from pydantic import SecretStr

from miles.backup.archive import write_archive
from miles.backup.encryption import EncryptingWriter, ScryptParams
from miles.backup.errors import BackupError, Failure
from miles.backup.restore import Unpacked, _case_key, unpack_backup
from miles.backup.snapshot import take_snapshot
from miles.config import Settings
from miles.db.migrate import alembic_config, migrate_to_head
from test_backup_archive import Install, put

PASSPHRASE = SecretStr("PASSMARKER-77aa made-up")
FAST = ScryptParams(log2_n=4)
FORMAT_DOC = Path(__file__).resolve().parent.parent / "docs" / "backup-format.md"


class Staged:
    """A backup file and an empty staging folder, both in ``tmp_path``."""

    def __init__(self, tmp_path: Path, settings: Settings) -> None:
        self.settings = settings
        self.root = tmp_path / "restore"
        self.root.mkdir()
        self.backup = self.root / "made-up.milesbackup"
        # Deep, so a name that climbs out still lands inside ``self.root``.
        self.staging = self.root / "a" / "b" / "staging"
        self.staging.mkdir(parents=True)

    def seal(self, content: bytes) -> None:
        with (
            self.backup.open("wb") as target,
            EncryptingWriter(target, PASSPHRASE, FAST) as writer,
        ):
            writer.write(content)

    def unpack(self, passphrase: SecretStr = PASSPHRASE) -> Unpacked:
        return unpack_backup(self.backup, passphrase, self.staging, self.settings)

    def failure(self, passphrase: SecretStr = PASSPHRASE) -> Failure:
        with pytest.raises(BackupError) as error:
            self.unpack(passphrase)
        assert error.value.__cause__ is None
        assert error.value.__suppress_context__ or error.value.__context__ is None
        return error.value.code

    def written(self) -> list[str]:
        """Every file anywhere under the test's folder but the backup."""
        return sorted(
            path.relative_to(self.root).as_posix()
            for path in self.root.rglob("*")
            if path.is_file() and path != self.backup
        )


@pytest.fixture
def staged(tmp_path: Path, settings: Settings) -> Staged:
    return Staged(tmp_path, settings)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def database(path: Path, *statements: str) -> bytes:
    """The bytes of a small made-up database."""
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("CREATE TABLE note (body TEXT)")
        for statement in statements:
            connection.execute(statement)
    return path.read_bytes()


def stamped(path: Path, *revisions: str) -> bytes:
    values = [f"INSERT INTO alembic_version VALUES ('{r}')" for r in revisions]
    return database(path, "CREATE TABLE alembic_version (version_num TEXT)", *values)


@pytest.fixture
def db(tmp_path: Path) -> bytes:
    return database(tmp_path / "made-up.db")


def manifest_for(db: bytes, contents: dict[str, bytes], **changes: object) -> bytes:
    fields = {
        "format_version": 1,
        "created_at": "2031-06-03T04:05:06+00:00",
        "set_id": "0a1b2c3d",
        "database_revision": None,
        "database_size": len(db),
        "database_sha256": sha(db),
        "skipped": 0,
        "files": [
            {"path": name, "size": len(data), "sha256": sha(data)}
            for name, data in contents.items()
        ],
    }
    return json.dumps(fields | changes).encode()


def entry(name: str, data: bytes = b"made up", type: bytes = tarfile.REGTYPE):
    info = tarfile.TarInfo(name)
    info.type = type
    info.size = len(data) if type == tarfile.REGTYPE else 0
    if type in (tarfile.SYMTYPE, tarfile.LNKTYPE):
        info.linkname = "database/miles.db"
    return info, data


def tar_bytes(entries: list) -> bytes:
    target = io.BytesIO()
    with tarfile.open(fileobj=target, mode="w") as tar:
        for info, data in entries:
            tar.addfile(info, io.BytesIO(data) if info.size else None)
    return target.getvalue()


def archive(entries: list) -> bytes:
    return gzip.compress(tar_bytes(entries))


def good(db: bytes, files: dict[str, bytes] | None = None) -> list:
    files = {"goals.txt": b"made-up goals"} if files is None else files
    return [
        entry("database/miles.db", db),
        *[entry(f"private/{name}", data) for name, data in files.items()],
        entry("manifest.json", manifest_for(db, files)),
    ]


# A real backup


def real_backup(staged: Staged, install: Install, tmp_path: Path):
    snapshot = take_snapshot(install.db, install.work / "snapshot.db")
    with (
        staged.backup.open("wb") as target,
        EncryptingWriter(target, PASSPHRASE, FAST) as writer,
    ):
        manifest = write_archive(
            writer,
            snapshot=snapshot,
            private_dir=install.private,
            db_path=install.db,
            repo_root=install.repo,
            set_id="0a1b2c3d",
        )
    return snapshot, manifest


def test_a_real_backup_unpacks_to_the_same_files_and_database(
    staged: Staged, tmp_path: Path
) -> None:
    install = Install(tmp_path)
    migrate_to_head(staged.settings)
    install.db.unlink()
    install.db = staged.settings.db_path
    # Over 100 characters, so tar needs an extended header for it, in any format.
    # Not much over: with long paths off, Windows stops at 259 characters, and
    # pytest's folder and the staging folders take most of them.
    long_name = "notes/" + "x" * 106 + ".txt"
    files = {
        "goals.txt": b"made-up goals",
        "systems/active-system.md": b"# made up",
        "systems/empty.md": b"",
        "notes/n\u00f6t ascii.txt": b"not ascii",
        long_name: b"long",
        "big.bin": bytes(range(256)) * 10_000,
    }
    for name, data in files.items():
        put(install.private, name, data)
    (install.private / "staging" / "inner").mkdir(parents=True)
    snapshot, written = real_backup(staged, install, tmp_path)

    result = staged.unpack()

    # The staged copy is the longest path of the test. Keep it short enough.
    assert len(str(result.private / long_name)) - len(str(tmp_path)) <= 150
    assert result.manifest == written
    assert result.database == staged.staging / "database" / "miles.db"
    assert result.private == staged.staging / "private"
    assert result.database.read_bytes() == snapshot.path.read_bytes()
    assert result.database_sha256 == snapshot.sha256
    found = {
        path.relative_to(result.private).as_posix(): path
        for path in result.private.rglob("*")
    }
    assert {n: p.read_bytes() for n, p in found.items() if p.is_file()} == files
    assert sorted(n for n, p in found.items() if p.is_dir()) == [
        "notes",
        "staging",
        "staging/inner",
        "systems",
    ]
    # No journal or other file beside the database.
    assert [p.name for p in result.database.parent.iterdir()] == ["miles.db"]


def test_an_empty_private_folder_still_gives_a_private_folder(
    staged: Staged, db: bytes
) -> None:
    staged.seal(archive(good(db, {})))
    assert list(staged.unpack().private.iterdir()) == []


def test_a_wal_database_is_checked_without_new_files_or_changed_bytes(
    staged: Staged, tmp_path: Path
) -> None:
    path = tmp_path / "wal.db"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
    content = database(path)
    staged.seal(archive(good(content, {})))
    result = staged.unpack()
    assert result.database.read_bytes() == content
    assert [p.name for p in result.database.parent.iterdir()] == ["miles.db"]


def test_a_staging_path_with_odd_characters_works(staged: Staged, db: bytes) -> None:
    staged.staging = staged.root / "100% made #up & more"
    staged.staging.mkdir()
    staged.seal(archive(good(db)))
    staged.unpack()


def test_nothing_is_held_whole_in_memory(staged: Staged, db: bytes) -> None:
    size = 32 * 1024 * 1024
    staged.seal(archive(good(db, {"big": bytes(size)})))
    tracemalloc.start()
    try:
        staged.unpack()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < size // 4


# The codes of the container


def test_each_container_failure_keeps_its_code(staged: Staged, db: bytes) -> None:
    staged.seal(archive(good(db)))
    blob = staged.backup.read_bytes()
    assert staged.failure(SecretStr("another")) == Failure.WRONG_PASSPHRASE
    assert list(staged.staging.iterdir()) == []
    for changed, code in [
        (b"nothing like a backup " * 9, Failure.NOT_A_BACKUP),
        (blob[:8] + b"\x09" + blob[9:], Failure.UNSUPPORTED_VERSION),
        (blob[:-1], Failure.DAMAGED),
        (blob[:-1] + bytes([blob[-1] ^ 1]), Failure.DAMAGED),
    ]:
        staged.backup.write_bytes(changed)
        shutil.rmtree(staged.staging)
        staged.staging.mkdir()
        assert staged.failure() == code
    assert staged.written() == []


def test_a_late_damaged_chunk_is_found_after_the_tar_has_ended(
    staged: Staged, db: bytes
) -> None:
    # Zeros after the tar's end, over several chunks that barely compress.
    noise = b"".join(hashlib.sha256(i.to_bytes(4)).digest() for i in range(100_000))
    content = archive(good(db)) + gzip.compress(noise)
    staged.seal(content)
    blob = staged.backup.read_bytes()
    staged.backup.write_bytes(blob[:-1] + bytes([blob[-1] ^ 1]))
    assert staged.failure() == Failure.DAMAGED


def broken_archives(db: bytes) -> dict[str, bytes]:
    tar = tar_bytes(good(db))
    whole = gzip.compress(tar)
    database_end = 512 + (len(db) + 511) // 512 * 512
    bad_header = bytearray(tar)
    bad_header[database_end : database_end + 512] = b"x" * 512
    bad_sum = bytearray(whole)
    bad_sum[-8] ^= 1
    return {
        "not gzip": tar,
        "nothing": b"",
        "empty tar": gzip.compress(b""),
        "cut gzip": whole[:-20],
        "wrong gzip sum": bytes(bad_sum),
        "junk after gzip": whole + b"junk",
        "cut in a file": gzip.compress(tar[:700]),
        "no end block": gzip.compress(tar[:database_end]),
        "half a header": gzip.compress(tar[: database_end + 100]),
        "bad later header": gzip.compress(bytes(bad_header)),
        "bad first header": gzip.compress(b"x" * 1024),
    }


@pytest.mark.parametrize("case", list(broken_archives(b"x" * 8192)))
def test_a_broken_tar_or_gzip_layer_is_damaged(
    staged: Staged, db: bytes, case: str
) -> None:
    staged.seal(broken_archives(db)[case])
    assert staged.failure() == Failure.DAMAGED


# Unsafe entries

UNSAFE_NAMES = [
    "/private/x",
    "/etc/x",
    "C:/x",
    "private/C:/x",
    "private/C:x",
    "private/file:stream",
    "private\\x",
    "private/..\\..\\x",
    "private/a\\b",
    "../x",
    "private/../x",
    "private/../../x",
    "private/a/../../../x",
    "private/./x",
    "private//x",
    "private/.. /x",
    "private/.../x",
    "private/x.",
    "private/x ",
    "private/x\n",
    "private/x\x00y",
    "private/CON",
    "private/nul.txt",
    "private/Com1.tar.gz",
    "private/lpt9",
    "private/com\u00b9",
    "private/aux .md",
    "private/conin$",
    "private/prn/x",
    "x",
    "private",
    "database",
    "other/x",
    "Private/x",
    "manifest.json/x",
]


def pax_entry(name: str, data: bytes = b"made up"):
    """An entry whose name is kept exactly, in a pax header."""
    info, data = entry("private/placeholder", data)
    info.pax_headers = {"path": name}
    return info, data


@pytest.mark.parametrize("name", UNSAFE_NAMES)
def test_an_unsafe_name_is_refused_before_anything_is_written_for_it(
    staged: Staged, db: bytes, name: str
) -> None:
    entries = good(db, {})
    entries.insert(1, pax_entry(name))
    staged.seal(archive(entries))
    assert staged.failure() == Failure.ARCHIVE_UNSAFE
    assert staged.written() == ["a/b/staging/database/miles.db"]
    assert list((staged.staging / "private").iterdir()) == []


@pytest.mark.parametrize(
    "name", ["private/console", "private/com10", "private/.env", "private/a b.c"]
)
def test_names_that_only_look_unsafe_pass(staged: Staged, db: bytes, name: str) -> None:
    staged.seal(archive(good(db, {name.removeprefix("private/"): b"made up"})))
    staged.unpack()


@pytest.mark.parametrize(
    "type",
    [
        tarfile.SYMTYPE,
        tarfile.LNKTYPE,
        tarfile.FIFOTYPE,
        tarfile.CHRTYPE,
        tarfile.BLKTYPE,
        tarfile.GNUTYPE_SPARSE,
        b"Z",
    ],
)
def test_links_and_odd_entries_are_refused(
    staged: Staged, db: bytes, type: bytes
) -> None:
    entries = good(db, {})
    entries.insert(1, entry("private/link", b"", type))
    staged.seal(archive(entries))
    assert staged.failure() == Failure.ARCHIVE_UNSAFE
    assert list((staged.staging / "private").iterdir()) == []


@pytest.mark.parametrize("name", ["manifest.json"])
def test_a_manifest_that_is_a_link_is_refused(
    staged: Staged, db: bytes, name: str
) -> None:
    entries = good(db, {})[:-1] + [entry(name, b"", tarfile.SYMTYPE)]
    staged.seal(archive(entries))
    assert staged.failure() == Failure.ARCHIVE_UNSAFE


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (("private/A", tarfile.REGTYPE), ("private/a", tarfile.REGTYPE)),
        (("private/D/x", tarfile.REGTYPE), ("private/d/y", tarfile.REGTYPE)),
        (("private/D", tarfile.DIRTYPE), ("private/d", tarfile.DIRTYPE)),
        (("private/a", tarfile.REGTYPE), ("private/a/b", tarfile.REGTYPE)),
        (("private/a/b", tarfile.REGTYPE), ("private/a", tarfile.REGTYPE)),
        (("private/a", tarfile.REGTYPE), ("private/a", tarfile.DIRTYPE)),
        (("private/x", tarfile.REGTYPE), ("Database/x", tarfile.REGTYPE)),
        # A sigma that lower() writes differently at the end of a word.
        (("private/ΑΣ", tarfile.REGTYPE), ("private/ασ", tarfile.REGTYPE)),
        (("private/ς", tarfile.REGTYPE), ("private/Σ", tarfile.REGTYPE)),
        (("private/ΑΣ/x", tarfile.REGTYPE), ("private/ασ/y", tarfile.REGTYPE)),
        (("private/ς", tarfile.DIRTYPE), ("private/Σ", tarfile.DIRTYPE)),
        # Pairs whose upper() is two characters on one side.
        (("private/ᾳ", tarfile.REGTYPE), ("private/ᾼ", tarfile.REGTYPE)),
        (("private/ᾳ", tarfile.DIRTYPE), ("private/ᾼ", tarfile.DIRTYPE)),
        (("private/ẞ", tarfile.REGTYPE), ("private/ß", tarfile.REGTYPE)),
        (("private/ẞ", tarfile.DIRTYPE), ("private/ß", tarfile.DIRTYPE)),
    ],
)
def test_names_that_would_collide_are_refused(
    staged: Staged, db: bytes, first: tuple, second: tuple
) -> None:
    entries = good(db, {})
    for name, type in (first, second):
        entries.insert(-1, entry(name, b"made up", type))
    staged.seal(archive(entries))
    assert staged.failure() == Failure.ARCHIVE_UNSAFE


def test_every_character_shares_a_key_with_its_other_cases() -> None:
    missed = [
        (char, other)
        for code in range(sys.maxunicode + 1)
        if not 0xD800 <= code <= 0xDFFF
        for char in [chr(code)]
        for other in (char.lower(), char.upper(), char.title())
        if len(other) == 1 and _case_key(other) != _case_key(char)
    ]
    assert missed == []


def test_names_that_only_full_case_mapping_joins_are_both_kept(
    staged: Staged, db: bytes
) -> None:
    private = {"straße": b"made up", "strasse": b"also made up"}
    staged.seal(archive(good(db, private)))
    unpacked = staged.unpack()
    assert {p.name: p.read_bytes() for p in unpacked.private.iterdir()} == private


def test_a_file_the_system_already_has_is_not_overwritten(
    staged: Staged, db: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    # As when two names are one to the file system but not to the name check.
    real = Path.mkdir

    def mkdir(self: Path, *args, **kwargs) -> None:
        real(self, *args, **kwargs)
        if self.name == "private":
            (self / "goals.txt").write_bytes(b"already there")

    monkeypatch.setattr(Path, "mkdir", mkdir)
    staged.seal(archive(good(db)))
    assert staged.failure() == Failure.ARCHIVE_UNSAFE


# Contents


def mismatches(db: bytes) -> dict[str, list]:
    files = {"goals.txt": b"made-up goals"}
    database_entry, goals, manifest = good(db, files)

    def with_manifest(**changes: object) -> list:
        data = manifest_for(db, files, **changes)
        return [database_entry, goals, entry("manifest.json", data)]

    record = {"path": "goals.txt", "size": 13, "sha256": sha(b"made-up goals")}
    return {
        "missing file": [database_entry, manifest],
        "missing database": [goals, manifest],
        "extra file": [database_entry, goals, entry("private/more"), manifest],
        "extra database file": [
            database_entry,
            entry("database/miles.db-journal"),
            goals,
            manifest,
        ],
        "same file twice": [database_entry, goals, goals, manifest],
        "resized": [database_entry, entry("private/goals.txt", b"made-up"), manifest],
        "altered": [
            database_entry,
            entry("private/goals.txt", b"made-up gaols"),
            manifest,
        ],
        "wrong size only": with_manifest(files=[record | {"size": 12}]),
        "altered database": [entry("database/miles.db", db + b"x"), goals, manifest],
        "database hash": with_manifest(database_sha256=sha(b"other")),
        "no manifest": [database_entry, goals],
        "manifest not last": [database_entry, manifest, goals],
        "two manifests": [database_entry, goals, manifest, manifest],
        "listed twice": with_manifest(files=[record, record]),
        "not json": [database_entry, goals, entry("manifest.json", b"{")],
        "not an object": [database_entry, goals, entry("manifest.json", b"[]")],
        "deeply nested": [
            database_entry,
            goals,
            entry("manifest.json", b"[" * 100_000),
        ],
        "a field missing": [database_entry, goals, entry("manifest.json", b"{}")],
        "an unknown field": with_manifest(more=1),
        "version as text": with_manifest(format_version="1"),
        "files not a list": with_manifest(files=3),
        "path not text": with_manifest(files=[record | {"path": 3}]),
    }


@pytest.mark.parametrize("case", list(mismatches(b"x")))
def test_contents_that_differ_from_the_manifest(
    staged: Staged, db: bytes, case: str
) -> None:
    staged.seal(archive(mismatches(db)[case]))
    assert staged.failure() == Failure.CONTENTS_MISMATCH


def test_a_newer_manifest_version_is_unsupported(staged: Staged, db: bytes) -> None:
    entries = good(db, {})
    entries[-1] = entry("manifest.json", manifest_for(db, {}, format_version=2))
    staged.seal(archive(entries))
    assert staged.failure() == Failure.UNSUPPORTED_VERSION


def not_a_database(tmp_path: Path) -> bytes:
    return b"not a database, made up " * 100


def broken_index(tmp_path: Path) -> bytes:
    """Sound enough to open, but an index that lacks a row."""
    path = tmp_path / "broken.db"
    database(path, "CREATE INDEX i ON note (body)", "INSERT INTO note VALUES ('a')")
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA writable_schema=ON")
        connection.execute(
            "UPDATE sqlite_master SET sql = NULL, type = 'gone' WHERE name = 'i'"
        )
        connection.commit()
    return path.read_bytes()


def failing_check(tmp_path: Path) -> bytes:
    """A row that breaks its table's constraint, which only the check sees."""
    return database(
        tmp_path / "check.db",
        "CREATE TABLE t (n INTEGER CHECK (n > 0))",
        "PRAGMA ignore_check_constraints=ON",
        "INSERT INTO t VALUES (-1)",
    )


def orphan_row(tmp_path: Path) -> bytes:
    return database(
        tmp_path / "orphan.db",
        "CREATE TABLE parent (id INTEGER PRIMARY KEY)",
        "CREATE TABLE child (parent INTEGER REFERENCES parent (id))",
        "INSERT INTO child VALUES (7)",
    )


@pytest.mark.parametrize(
    "make", [not_a_database, broken_index, failing_check, orphan_row]
)
def test_a_database_that_fails_its_checks(staged: Staged, tmp_path: Path, make) -> None:
    staged.seal(archive(good(make(tmp_path))))
    assert staged.failure() == Failure.CONTENTS_MISMATCH


# Revisions


def test_an_older_known_revision_passes(staged: Staged, tmp_path: Path) -> None:
    config = alembic_config(staged.settings)
    scripts = ScriptDirectory.from_config(config)
    oldest = scripts.get_base()
    assert oldest != scripts.get_current_head()
    command.upgrade(config, oldest)
    staged.seal(archive(good(staged.settings.db_path.read_bytes())))
    staged.unpack()


@pytest.mark.parametrize("revisions", [["ffffffffffff"], ["head"], ["base"]])
def test_an_unknown_revision_is_newer_than_the_code(
    staged: Staged, tmp_path: Path, revisions: list[str]
) -> None:
    content = stamped(tmp_path / "new.db", *revisions)
    staged.seal(archive(good(content)))
    assert staged.failure() == Failure.NEWER_THAN_CODE


def test_one_unknown_stamp_among_known_ones_is_refused(
    staged: Staged, tmp_path: Path
) -> None:
    oldest = ScriptDirectory.from_config(alembic_config(staged.settings)).get_base()
    content = stamped(tmp_path / "two.db", oldest, "ffffffffffff")
    staged.seal(archive(good(content)))
    assert staged.failure() == Failure.NEWER_THAN_CODE


# Files and folders around it


def test_a_backup_that_cannot_be_opened(staged: Staged) -> None:
    assert staged.failure() == Failure.DESTINATION_UNREADABLE


def test_a_backup_that_cannot_be_read(
    staged: Staged, db: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Offline(io.BytesIO):
        def read(self, size: int = -1) -> bytes:
            raise OSError("made up")

    staged.seal(archive(good(db)))
    real = Path.open

    def offline(self: Path, *args, **kwargs):
        if self == staged.backup:
            return Offline()
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", offline)
    assert staged.failure() == Failure.DESTINATION_UNREADABLE


class Full(io.BytesIO):
    """A file on a full disk, which fails on writing or only on closing."""

    def __init__(self, on: str) -> None:
        super().__init__()
        self.on = on

    def write(self, data) -> int:
        if self.on == "write":
            raise OSError("disk full")
        return super().write(data)

    def close(self) -> None:
        if self.on == "close":
            self.on = ""
            raise OSError("disk full")
        super().close()


@pytest.mark.parametrize("on", ["open", "write", "close"])
def test_a_staged_file_that_cannot_be_written(
    staged: Staged, db: bytes, monkeypatch: pytest.MonkeyPatch, on: str
) -> None:
    staged.seal(archive(good(db)))
    real = Path.open

    def full(self: Path, *args, **kwargs):
        if self.name != "goals.txt":
            return real(self, *args, **kwargs)
        if on == "open":
            raise PermissionError("made up")
        return Full(on)

    monkeypatch.setattr(Path, "open", full)
    assert staged.failure() == Failure.WRITE_FAILED


def test_a_missing_staging_folder_is_not_made(staged: Staged, db: bytes) -> None:
    staged.seal(archive(good(db)))
    staged.staging = staged.root / "gone"
    assert staged.failure() == Failure.WRITE_FAILED
    assert not staged.staging.exists()


def test_a_staging_folder_that_is_not_empty_is_left_alone(
    staged: Staged, db: bytes
) -> None:
    staged.seal(archive(good(db)))
    put(staged.staging, "private/goals.txt", b"already there")
    with pytest.raises(ValueError, match="not empty"):
        staged.unpack()
    assert staged.written() == ["a/b/staging/private/goals.txt"]


def test_an_empty_passphrase_is_not_reported_as_damage(
    staged: Staged, db: bytes
) -> None:
    staged.seal(archive(good(db)))
    with pytest.raises(ValueError, match="passphrase"):
        staged.unpack(SecretStr(""))


def test_failures_hold_no_path_name_or_passphrase(
    staged: Staged, db: bytes, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    entries = good(db, {})
    entries.insert(1, entry("private/NAMEMARKER/.."))
    staged.seal(archive(entries))
    with pytest.raises(BackupError) as error:
        staged.unpack()
    shown = "".join(traceback.format_exception(error.value)) + caplog.text
    for secret in ("NAMEMARKER", "PASSMARKER", "made-up.milesbackup"):
        assert secret not in shown


# The format document


def unpack_script(tmp_path: Path, content: bytes) -> subprocess.CompletedProcess:
    """Run the format document's second script, as a reader without MILES would."""
    scripts = re.findall(
        r"```python\n(.*?)```", FORMAT_DOC.read_text(encoding="utf-8"), re.DOTALL
    )
    (tmp_path / "content.bin").write_bytes(content)
    return subprocess.run(
        [sys.executable, "-I", "-c", scripts[1], "content.bin", "restored"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )


def test_the_script_in_the_format_document_unpacks_an_archive(
    tmp_path: Path, db: bytes
) -> None:
    result = unpack_script(tmp_path, archive(good(db)))
    assert result.returncode == 0, result.stderr
    restored = tmp_path / "restored"
    assert (restored / "database" / "miles.db").read_bytes() == db
    assert (restored / "private" / "goals.txt").read_bytes() == b"made-up goals"


def test_the_script_in_the_format_document_notices_an_altered_file(
    tmp_path: Path, db: bytes
) -> None:
    result = unpack_script(tmp_path, archive(mismatches(db)["altered"]))
    assert result.returncode != 0
    assert "private/goals.txt" in result.stderr
