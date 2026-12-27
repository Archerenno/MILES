"""Tests for the database snapshot and the archive writer (synthetic data)."""

import builtins
import hashlib
import io
import json
import os
import random
import sqlite3
import tarfile
import tracemalloc
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import SecretStr

from conftest import head_revision
from miles.backup.archive import Manifest, write_archive
from miles.backup.encryption import DecryptingReader, EncryptingWriter, ScryptParams
from miles.backup.errors import BackupError, Failure
from miles.backup.snapshot import Snapshot, take_snapshot
from miles.config import Settings
from miles.db import base, upgrade_copy
from miles.db.migrate import migrate_to_head

SET_ID = "0a1b2c3d"
STAMP = "20310603T000000000000Z"


def put(folder: Path, name: str, data: bytes = b"made up") -> Path:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def make_database(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("CREATE TABLE note (body TEXT)")
        connection.execute("INSERT INTO note VALUES ('alpha'), ('beta')")
    return path


class Install:
    """A private folder and a database, in ``tmp_path``."""

    def __init__(self, tmp_path: Path, db_path: str = "private/miles.db") -> None:
        self.private = tmp_path / "private"
        self.private.mkdir()
        self.db = make_database(tmp_path / db_path)
        self.work = tmp_path / "work"
        self.work.mkdir()
        self.repo = tmp_path / "repo"
        self.repo.mkdir()

    def snapshot(self) -> Snapshot:
        return take_snapshot(self.db, self.work / "snapshot.db")

    def write(self, target, snapshot: Snapshot | None = None) -> Manifest:
        return write_archive(
            target,
            snapshot=snapshot or self.snapshot(),
            private_dir=self.private,
            db_path=self.db,
            repo_root=self.repo,
            set_id=SET_ID,
        )

    def archive(
        self, snapshot: Snapshot | None = None
    ) -> tuple[dict[str, bytes | None], dict]:
        """Every entry in order (folders as ``None``), and the manifest."""
        target = io.BytesIO()
        returned = self.write(target, snapshot)
        entries = read_tar(target.getvalue())
        manifest = json.loads(entries["manifest.json"])
        assert manifest["skipped"] == returned.skipped
        return entries, manifest

    def private_names(self, snapshot: Snapshot | None = None) -> list[str]:
        entries, _ = self.archive(snapshot)
        return [name[8:] for name in entries if name.startswith("private/")]


def read_tar(data: bytes) -> dict[str, bytes | None]:
    entries: dict[str, bytes | None] = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar:
            assert member.isfile() or member.isdir()
            assert member.name not in entries
            assert (member.uname, member.gname) == ("", "")
            content = tar.extractfile(member).read() if member.isfile() else None
            entries[member.name] = content
    return entries


@pytest.fixture
def install(tmp_path: Path) -> Install:
    return Install(tmp_path)


def failure(call) -> Failure:
    with pytest.raises(BackupError) as error:
        call()
    return error.value.code


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# Snapshot


def test_the_snapshot_is_a_copy_with_its_size_hash_and_revision(
    settings: Settings, tmp_path: Path
) -> None:
    migrate_to_head(settings)
    before = settings.db_path.read_bytes()
    target = tmp_path / "snapshot.db"
    snapshot = take_snapshot(settings.db_path, target)
    data = target.read_bytes()
    assert (snapshot.path, snapshot.size) == (target, len(data))
    assert snapshot.sha256 == sha(data)
    assert snapshot.revision == head_revision(settings)
    assert settings.db_path.read_bytes() == before


def test_the_snapshot_holds_the_rows_and_an_unstamped_revision(
    install: Install,
) -> None:
    snapshot = install.snapshot()
    with closing(sqlite3.connect(snapshot.path)) as connection:
        assert connection.execute("SELECT count(*) FROM note").fetchone() == (2,)
    assert snapshot.revision is None


def test_a_missing_database_creates_no_file(tmp_path: Path) -> None:
    source, target = tmp_path / "gone.db", tmp_path / "snapshot.db"
    assert failure(lambda: take_snapshot(source, target)) == Failure.DATABASE_MISSING
    assert list(tmp_path.glob("*.db")) == []


def test_a_locked_database_is_busy_and_leaves_no_copy(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(upgrade_copy, "MAX_BUSY_STEPS", 2)
    with closing(sqlite3.connect(install.db, isolation_level=None)) as other:
        other.execute("BEGIN EXCLUSIVE")
        assert failure(install.snapshot) == Failure.DATABASE_BUSY
    assert list(install.work.iterdir()) == []


def test_a_file_that_is_no_database_is_unreadable(install: Install) -> None:
    install.db.write_bytes(b"not a database, made up " * 100)
    assert failure(install.snapshot) == Failure.SOURCE_UNREADABLE
    assert list(install.work.iterdir()) == []


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (sqlite3.SQLITE_FULL, Failure.WRITE_FAILED),
        (sqlite3.SQLITE_READONLY, Failure.WRITE_FAILED),
        (sqlite3.SQLITE_BUSY_SNAPSHOT, Failure.DATABASE_BUSY),
    ],
)
def test_sqlite_errors_have_codes(
    install: Install, monkeypatch: pytest.MonkeyPatch, code: int, expected: Failure
) -> None:
    def fail(source: Path, target: Path) -> None:
        target.write_bytes(b"half")
        error = sqlite3.OperationalError("made up")
        error.sqlite_errorcode = code
        raise error

    monkeypatch.setattr("miles.backup.snapshot.back_up", fail)
    assert failure(install.snapshot) == expected
    assert list(install.work.iterdir()) == []


# Archive


def test_entries_and_manifest(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime(2031, 6, 3, 4, 5, 6, tzinfo=UTC)
    monkeypatch.setattr(base, "utc_now", lambda: now)
    files = {
        "goals.txt": b"made-up goals",
        "secrets/google_token.json": b"{}",
        "systems/active-system.md": b"# made up",
        "systems/empty.md": b"",
        "backup-set-id": SET_ID.encode(),
        "notes/n\u00f6t " + "x" * 150 + ".txt": b"long",
    }
    for name, data in files.items():
        put(install.private, name, data)
    (install.private / "staging").mkdir()

    snapshot = install.snapshot()
    target = io.BytesIO()
    install.write(target, snapshot)
    entries = read_tar(target.getvalue())

    names = list(entries)
    assert names[0] == "database/miles.db"
    assert names[-1] == "manifest.json"
    folders = ["notes", "secrets", "staging", "systems"]
    assert set(names[1:-1]) == {f"private/{name}" for name in [*files, *folders]}
    assert all(entries[f"private/{name}"] is None for name in folders)
    assert all(entries[f"private/{name}"] == data for name, data in files.items())
    database = entries["database/miles.db"]
    assert database == snapshot.path.read_bytes()
    manifest = json.loads(entries["manifest.json"])
    assert sorted(manifest.pop("files"), key=lambda f: f["path"]) == [
        {"path": name, "size": len(data), "sha256": sha(data)}
        for name, data in sorted(files.items())
    ]
    assert manifest == {
        "format_version": 1,
        "created_at": "2031-06-03T04:05:06+00:00",
        "set_id": SET_ID,
        "database_revision": None,
        "database_size": len(database),
        "database_sha256": sha(database),
        "skipped": 0,
    }


def test_everything_on_the_left_out_list_is_absent(install: Install) -> None:
    copy = f"miles.db.before-upgrade-{STAMP}"
    # Taken first: SQLite deletes made-up working files when it opens the source.
    snapshot = install.snapshot()
    for name in (
        "miles.db-journal",
        "miles.db-wal",
        "miles.db-shm",
        f"{copy}.db",
        f"{copy}.partial.db",
        f"old/{copy}.db",
        "webview/EBWebView/lock",
        "backup-work/backup.partial",
        "goals.txt.abc123.tmp",
        "systems/x.tmp",
    ):
        put(install.private, name)
    kept = [
        "miles.db.before-upgrade-mine.db",
        "old/miles.db",
        "old/webview/a",
        "old/backup-work/a",
        "tmp",
    ]
    for name in kept:
        put(install.private, name)
    entries, manifest = install.archive(snapshot)
    assert sorted(f["path"] for f in manifest["files"]) == sorted(kept)
    assert "private/webview" not in entries
    assert "private/backup-work" not in entries
    assert manifest["skipped"] == 0


def test_files_named_like_the_left_out_folders_are_kept(install: Install) -> None:
    put(install.private, "webview")
    put(install.private, "backup-work")
    assert install.private_names() == ["backup-work", "webview"]


@pytest.mark.parametrize(
    "db_path", ["private/data/other.sqlite", "elsewhere/other.sqlite"]
)
def test_a_database_elsewhere_or_renamed_is_left_out(
    tmp_path: Path, db_path: str
) -> None:
    install = Install(tmp_path, db_path)
    snapshot = install.snapshot()
    for suffix in ("-journal", "-wal", "-shm"):
        put(install.db.parent, install.db.name + suffix)
    put(install.db.parent, f"other.sqlite.before-upgrade-{STAMP}.db")
    put(install.private, "miles.db", b"an ordinary file under this setting")
    names = install.private_names(snapshot)
    assert [name for name in names if "other" in name] == []
    assert "miles.db" in names


def test_a_hard_link_to_the_database_is_never_opened(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    os.link(install.db, install.private / "second-name")
    snapshot = install.snapshot()
    opened = []
    real = Path.open

    def spy(self: Path, *args, **kwargs):
        opened.append(self.name)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", spy)
    install.write(io.BytesIO(), snapshot)
    assert opened == ["snapshot.db"]


def symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("can't make links here")


def test_links_are_counted_and_not_followed(install: Install, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    put(outside, "secret.txt", b"must not be archived")
    put(install.private, "real/file")
    symlink(install.private / "to-folder", outside)
    symlink(install.private / "to-file", outside / "secret.txt")
    symlink(install.private / "loop", install.private)
    symlink(install.private / "inside", install.private / "real")
    symlink(install.private / "broken", tmp_path / "nothing")
    entries, manifest = install.archive()
    assert [name for name in entries if name.startswith("private/")] == [
        "private/real",
        "private/real/file",
    ]
    assert manifest["skipped"] == 5


def test_a_junction_is_counted_and_not_followed(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(install.private, "junction/file")
    monkeypatch.setattr(
        os.path, "isjunction", lambda path: Path(path).name == "junction"
    )
    entries, manifest = install.archive()
    assert [name for name in entries if name.startswith("private/")] == []
    assert manifest["skipped"] == 1


def test_an_entry_that_resolves_outside_is_counted_and_not_read(
    install: Install, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(install.private, "stray")
    real = Path.resolve

    def resolve(self: Path, strict: bool = False) -> Path:
        if self.name == "stray":
            return tmp_path / "stray"
        return real(self, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve)
    entries, manifest = install.archive()
    assert "private/stray" not in entries
    assert manifest["skipped"] == 1


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs named pipes")
def test_an_odd_entry_is_counted(install: Install) -> None:
    os.mkfifo(install.private / "pipe")
    entries, manifest = install.archive()
    assert "private/pipe" not in entries
    assert manifest["skipped"] == 1


def test_an_unsafe_private_folder_is_not_read(tmp_path: Path) -> None:
    install = Install(tmp_path)
    put(install.private, "file")
    snapshot = install.snapshot()
    install.repo = tmp_path  # "private" is inside it, which is fine
    install.write(io.BytesIO(), snapshot)
    install.private = tmp_path / "work"  # inside it, and not ignored
    target = io.BytesIO()
    code = failure(lambda: install.write(target, snapshot))
    assert code == Failure.PRIVATE_DIR_UNSAFE
    assert target.getvalue() == b""


def test_a_missing_private_folder_fails(install: Install) -> None:
    install.private = install.private / "gone"
    assert failure(lambda: install.write(io.BytesIO())) == Failure.SOURCE_UNREADABLE


def test_a_database_path_that_cannot_be_looked_at_fails(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot = install.snapshot()
    real = os.stat

    def refuse(path, *args, **kwargs):
        if path == install.db:
            raise NotADirectoryError("made up")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", refuse)
    code = failure(lambda: install.write(io.BytesIO(), snapshot))
    assert code == Failure.SOURCE_UNREADABLE


def test_a_file_that_cannot_be_opened_fails(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(install.private, "locked")
    real = Path.open

    def refuse(self: Path, *args, **kwargs):
        if self.name == "locked":
            raise PermissionError("in use")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", refuse)
    assert failure(lambda: install.write(io.BytesIO())) == Failure.SOURCE_UNREADABLE


def test_a_folder_that_cannot_be_listed_fails(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(install.private, "closed/file")
    real = os.scandir

    def refuse(path):
        if Path(path).name == "closed":
            raise PermissionError("no access")
        return real(path)

    monkeypatch.setattr(os, "scandir", refuse)
    assert failure(lambda: install.write(io.BytesIO())) == Failure.SOURCE_UNREADABLE


class Changing(io.BufferedReader):
    """A file that another program resizes just after it is first read."""

    def __init__(self, path: Path, size: int) -> None:
        super().__init__(io.FileIO(path, "rb"))
        self.path, self.size = path, size

    def read(self, size: int = -1) -> bytes:
        if self.size is not None:
            os.truncate(self.path, self.size)
            self.size = None
        return super().read(size)


@pytest.mark.parametrize("new_size", [0, 99_999, 100_001, 300_000])
def test_a_file_that_changes_size_while_read_fails(
    install: Install, monkeypatch: pytest.MonkeyPatch, new_size: int
) -> None:
    put(install.private, "growing", b"a" * 100_000)
    real = Path.open

    def open_changing(self: Path, *args, **kwargs):
        if self.name == "growing":
            return Changing(self, new_size)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_changing)
    assert failure(lambda: install.write(io.BytesIO())) == Failure.SOURCE_CHANGED


def test_each_file_is_opened_once(
    install: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(install.private, "a")
    put(install.private, "b/c")
    snapshot = install.snapshot()
    opened = []
    real_open, real_builtin = Path.open, builtins.open

    def spy(self: Path, *args, **kwargs):
        opened.append(self.name)
        return real_open(self, *args, **kwargs)

    def no_builtin_open(file, *args, **kwargs):
        assert not str(file).startswith(str(install.private))
        return real_builtin(file, *args, **kwargs)

    monkeypatch.setattr(Path, "open", spy)
    monkeypatch.setattr(builtins, "open", no_builtin_open)
    install.write(io.BytesIO(), snapshot)
    assert sorted(opened) == ["a", "c", "snapshot.db"]


class Failing(io.RawIOBase):
    def write(self, data) -> int:
        raise OSError("disk full")


def test_a_target_that_cannot_be_written_is_write_failed(install: Install) -> None:
    put(install.private, "big", random.Random(1).randbytes(1_000_000))
    assert failure(lambda: install.write(Failing())) == Failure.WRITE_FAILED


class Trickle(io.BytesIO):
    """A stream that takes only a little at a time."""

    def write(self, data) -> int:
        return super().write(data[:1000])


def test_short_writes_lose_nothing(install: Install) -> None:
    data = random.Random(2).randbytes(100_000)
    put(install.private, "file", data)
    target = Trickle()
    install.write(target)
    assert read_tar(target.getvalue())["private/file"] == data


class Discard(io.RawIOBase):
    size = 0

    def write(self, data) -> int:
        self.size += len(data)
        return len(data)


def test_nothing_is_held_whole_in_memory(install: Install) -> None:
    size = 32 * 1024 * 1024
    with (install.private / "big").open("wb") as handle:
        source = random.Random(3)
        for _ in range(32):
            handle.write(source.randbytes(1024 * 1024))
    target = Discard()
    tracemalloc.start()
    try:
        install.write(target)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert target.size > size
    assert peak < size // 4


def test_the_archive_goes_through_encryption(install: Install) -> None:
    put(install.private, "goals.txt", b"planted marker")
    passphrase, cheap = SecretStr("made-up passphrase"), ScryptParams(log2_n=4)
    sealed = io.BytesIO()
    with EncryptingWriter(sealed, passphrase, cheap) as writer:
        install.write(writer)
    assert b"planted marker" not in sealed.getvalue()
    sealed.seek(0)
    reader = DecryptingReader(sealed, passphrase)
    data = b"".join(iter(lambda: reader.read(65536), b""))
    assert read_tar(data)["private/goals.txt"] == b"planted marker"
