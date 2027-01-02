"""Tests for one full backup run (synthetic data, everything in ``tmp_path``)."""

import logging
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import SecretStr

from miles.backup import run, workfolder
from miles.backup.encryption import ScryptParams
from miles.backup.errors import BackupError, Failure
from miles.backup.names import backup_name, parse_name
from miles.backup.restore import unpack_backup
from miles.config import Settings
from miles.db import base
from test_backup_archive import make_database, put

PASSPHRASE = "PASSMARKER-77aa made-up"
MARKER = "CONTENTMARKER-91bb"
FILE_MARKER = "NAMEMARKER-33cc.txt"
FAST = ScryptParams(log2_n=4)
NOW = datetime(2031, 6, 3, 4, 5, 6, tzinfo=UTC)
SET = "0a1b2c3d"


class Setup:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp = tmp_path
        self.repo = tmp_path / "repo"
        self.private = tmp_path / "data" / "private"
        self.destination = tmp_path / "cloud"
        self.work = self.private / "backup-work"
        for folder in (self.repo, self.private, self.destination):
            folder.mkdir(parents=True)
        self.db = make_database(self.private / "miles.db")
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.execute("INSERT INTO note VALUES (?)", (MARKER,))
        put(self.private, f"exports/{FILE_MARKER}", MARKER.encode())
        put(self.private, "backup-set-id", SET.encode())

    def settings(self, **changes: object) -> Settings:
        values = {
            "db_path": self.db,
            "private_dir": self.private,
            "backup_dir": self.destination,
            "backup_passphrase": SecretStr(PASSPHRASE),
        }
        return Settings(**values | changes)

    def run(self, settings: Settings | None = None, **options) -> run.BackupResult:
        return run.run_backup(
            settings or self.settings(), self.repo, params=FAST, **options
        )

    def names(self) -> list[str]:
        return sorted(path.name for path in self.destination.iterdir())

    def old(self, day: int, set_id: str = SET, suffix: str = "") -> str:
        name = backup_name(set_id, datetime(2030, 5, day, tzinfo=UTC)) + suffix
        put(self.destination, name)
        return name

    def work_files(self) -> list[str]:
        return sorted(p.relative_to(self.work).as_posix() for p in self.work.rglob("*"))

    def everything(self) -> dict[str, bytes | None]:
        return {
            path.relative_to(self.tmp).as_posix(): (
                path.read_bytes() if path.is_file() else None
            )
            for path in self.tmp.rglob("*")
        }


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Setup:
    monkeypatch.setattr(base, "utc_now", lambda: NOW)
    return Setup(tmp_path)


def link(at: Path, to: Path) -> None:
    try:
        at.symlink_to(to, target_is_directory=to.is_dir())
    except OSError:  # Windows needs a privilege for this.
        pytest.skip("links need a privilege here")


def raising(error: BaseException):
    def fail(*args: object, **kwargs: object):
        raise error

    return fail


def test_a_run_makes_one_verified_and_encrypted_backup(
    setup: Setup, tmp_path: Path
) -> None:
    result = setup.run()
    assert result == run.BackupResult(name=backup_name(SET, NOW))
    assert setup.names() == [result.name]
    data = (setup.destination / result.name).read_bytes()
    for secret in (MARKER, FILE_MARKER, "miles.db", PASSPHRASE):
        assert secret.encode() not in data
    staging = tmp_path / "staging"
    staging.mkdir()
    unpacked = unpack_backup(
        setup.destination / result.name,
        SecretStr(PASSPHRASE),
        staging,
        setup.settings(),
    )
    assert (unpacked.private / "exports" / FILE_MARKER).read_bytes() == MARKER.encode()
    assert setup.work_files() == []


def test_a_first_run_makes_the_set_id(setup: Setup) -> None:
    (setup.private / "backup-set-id").unlink()
    name = setup.run().name
    assert parse_name(name).set_id == (setup.private / "backup-set-id").read_text()


def test_the_plain_copies_stay_in_the_run_folder(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = {}

    def spy(backup, passphrase, staging, settings):
        unpacked = unpack_backup(backup, passphrase, staging, settings)
        seen["backup"] = backup
        # On disk, because Windows gets the staging folder in its long form.
        seen["in_run"] = os.path.samefile(staging.parent, setup.work / "run")
        seen["staging"] = staging.name
        seen["work"] = setup.work_files()
        seen["destination"] = setup.names()
        return unpacked

    monkeypatch.setattr(run, "unpack_backup", spy)
    name = setup.run().name
    assert seen["backup"] == setup.destination / f"{name}.partial"
    assert seen["destination"] == [f"{name}.partial"]
    assert seen["in_run"]
    assert seen["staging"] == "verify"
    assert {"run/snapshot.db", "run/verify/database/miles.db"} <= set(seen["work"])
    assert all(path == "run" or path.startswith("run/") for path in seen["work"])


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"backup_passphrase": None}, Failure.INCOMPLETE_SETTINGS),
        ({"backup_dir": None}, Failure.INCOMPLETE_SETTINGS),
        ({"backup_dir": None, "backup_passphrase": None}, Failure.INCOMPLETE_SETTINGS),
        ({"private_dir": "repo/data"}, Failure.PRIVATE_DIR_UNSAFE),
        ({"private_dir": "nowhere/private"}, Failure.SOURCE_UNREADABLE),
        ({"db_path": "data/private/absent.db"}, Failure.DATABASE_MISSING),
        ({"db_path": "data/private"}, Failure.DATABASE_MISSING),
        ({"backup_dir": "absent"}, Failure.DESTINATION_MISSING),
        ({"backup_dir": "data/private/miles.db"}, Failure.DESTINATION_MISSING),
        ({"backup_dir": "data/private/miles.db/x"}, Failure.DESTINATION_MISSING),
        ({"backup_dir": "repo"}, Failure.DESTINATION_UNSAFE),
        ({"backup_dir": "repo/private/out"}, Failure.DESTINATION_UNSAFE),
        ({"backup_dir": "data/private"}, Failure.DESTINATION_UNSAFE),
        ({"backup_dir": "data/private/exports"}, Failure.DESTINATION_UNSAFE),
        ({"backup_dir": "data"}, Failure.DESTINATION_UNSAFE),
    ],
)
def test_a_failed_check_changes_nothing(
    setup: Setup, changes: dict, code: Failure
) -> None:
    (setup.repo / "private" / "out").mkdir(parents=True)
    put(setup.work, "run/left-by-a-killed-run")
    setup.old(1, suffix=".partial")
    changes = {
        key: setup.tmp / value if isinstance(value, str) else value
        for key, value in changes.items()
    }
    before = setup.everything()
    assert setup.run(setup.settings(**changes)) == run.BackupResult(code=code)
    assert setup.everything() == before


def test_a_database_outside_the_private_folder_in_the_destination_is_unsafe(
    setup: Setup,
) -> None:
    db = make_database(setup.destination / "deep" / "miles.db")
    assert setup.run(setup.settings(db_path=db)).code is Failure.DESTINATION_UNSAFE


@pytest.mark.parametrize("destination", ["data", "."], ids=["parent", "higher"])
def test_a_destination_holding_the_private_folder_is_unsafe(
    setup: Setup, destination: str
) -> None:
    # Beside tmp_path, so the database is outside even the higher destination.
    db = make_database(setup.tmp.parent / f"{setup.tmp.name}-db" / "miles.db")
    settings = setup.settings(db_path=db, backup_dir=setup.tmp / destination)
    before = setup.everything()
    assert setup.run(settings) == run.BackupResult(code=Failure.DESTINATION_UNSAFE)
    assert setup.everything() == before


def test_an_error_while_looking_for_the_private_folder_is_unsafe(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = os.path.samefile

    def samefile(first, second):
        if Path(first) == setup.private and Path(second) == setup.destination:
            raise PermissionError("made up")
        return real(first, second)

    monkeypatch.setattr(os.path, "samefile", samefile)
    assert setup.run().code is Failure.DESTINATION_UNSAFE
    assert setup.names() == []


def test_a_relative_destination_is_unsafe_even_if_it_exists(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(setup.tmp)
    settings = setup.settings(backup_dir=Path("cloud"))
    assert setup.run(settings).code is Failure.DESTINATION_UNSAFE
    assert setup.names() == []


def test_a_link_into_the_private_folder_is_unsafe(setup: Setup) -> None:
    link(setup.tmp / "shortcut", setup.private / "exports")
    settings = setup.settings(backup_dir=setup.tmp / "shortcut")
    assert setup.run(settings).code is Failure.DESTINATION_UNSAFE


def test_an_error_while_comparing_paths_never_counts_as_safe(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = os.path.samefile

    def samefile(first, second):
        if Path(second) == setup.private:
            raise PermissionError("made up")
        return real(first, second)

    monkeypatch.setattr(os.path, "samefile", samefile)
    assert setup.run().code is Failure.DESTINATION_UNSAFE
    assert setup.names() == []


def test_a_linked_work_folder_is_refused_and_left(setup: Setup) -> None:
    elsewhere = setup.tmp / "elsewhere"
    put(elsewhere, "run/keep.txt")
    link(setup.work, elsewhere)
    assert setup.run().code is Failure.PRIVATE_DIR_UNSAFE
    assert not workfolder.clear_work_folder(setup.private, setup.repo)
    assert (elsewhere / "run" / "keep.txt").is_file()


def test_clearing_follows_no_link_and_keeps_other_folders(setup: Setup) -> None:
    outside = setup.tmp / "outside"
    put(outside, "keep.txt")
    put(setup.work, "run/verify/database/miles.db")
    put(setup.work, "loose.db")
    put(setup.work, "another-process/in-use.db")
    put(setup.private, "beside.txt")
    link(setup.work / "shortcut", outside)
    link(setup.work / "run" / "shortcut", outside)
    assert workfolder.clear_work_folder(setup.private, setup.repo)
    assert setup.work_files() == ["another-process", "another-process/in-use.db"]
    assert (outside / "keep.txt").is_file()
    assert (setup.private / "beside.txt").is_file()


def test_clearing_an_unsafe_private_folder_touches_nothing(setup: Setup) -> None:
    private = setup.repo / "data"
    put(private, "backup-work/run/file")
    assert not workfolder.clear_work_folder(private, setup.repo)
    assert (private / "backup-work" / "run" / "file").is_file()


def test_clearing_a_missing_work_folder_creates_nothing(setup: Setup) -> None:
    assert workfolder.clear_work_folder(setup.private, setup.repo)
    assert not setup.work.exists()


def test_leftovers_of_a_killed_run_go_at_the_next_run(setup: Setup) -> None:
    put(setup.work, "run/snapshot.db")
    put(setup.work, "run/verify/database/miles.db")
    mine = setup.old(1, suffix=".partial")
    theirs = setup.old(2, set_id="ffffffff", suffix=".partial")
    other = "notes.partial"
    put(setup.destination, other)
    name = setup.run().name
    assert name is not None
    assert setup.names() == sorted([name, theirs, other])
    assert mine not in setup.names()
    assert setup.work_files() == []


def fail_copy(setup: Setup, monkeypatch) -> None:
    monkeypatch.setattr(run.os, "fsync", raising(OSError("made up /secret/path")))


def fail_damaged(setup: Setup, monkeypatch) -> None:
    real = run._copy

    def damaged(source: Path, target: Path) -> None:
        real(source, target)
        data = bytearray(target.read_bytes())
        data[-1] ^= 1
        target.write_bytes(data)

    monkeypatch.setattr(run, "_copy", damaged)


def fail_differs(setup: Setup, monkeypatch) -> None:
    real = run.take_snapshot

    def other(db_path: Path, target: Path):
        snapshot = real(db_path, target)
        return type(snapshot)(snapshot.path, snapshot.size, "0" * 64, None)

    monkeypatch.setattr(run, "take_snapshot", other)


def fail_snapshot(setup: Setup, monkeypatch) -> None:
    monkeypatch.setattr(
        run, "take_snapshot", raising(BackupError(Failure.DATABASE_BUSY))
    )


def fail_archive(setup: Setup, monkeypatch) -> None:
    monkeypatch.setattr(
        run, "write_archive", raising(BackupError(Failure.SOURCE_CHANGED))
    )


def fail_encrypting(setup: Setup, monkeypatch) -> None:
    monkeypatch.setattr(run, "EncryptingWriter", raising(OSError("made up")))


def fail_unpacking(setup: Setup, monkeypatch) -> None:
    monkeypatch.setattr(run, "unpack_backup", raising(RuntimeError(PASSPHRASE)))


def fail_name(setup: Setup, monkeypatch) -> None:
    monkeypatch.setattr(run, "give_final_name", raising(OSError("made up")))


def fail_taken(setup: Setup, monkeypatch) -> None:
    put(setup.destination, backup_name(SET, NOW))


def fail_set_id(setup: Setup, monkeypatch) -> None:
    put(setup.private, "backup-set-id", b"not an id")


def fail_listing(setup: Setup, monkeypatch) -> None:
    monkeypatch.setattr(
        run,
        "remove_partials",
        raising(BackupError(Failure.DESTINATION_UNREADABLE)),
    )


@pytest.mark.parametrize(
    ("inject", "code", "logged"),
    [
        (fail_set_id, Failure.SET_ID_INVALID, "BackupError"),
        (fail_listing, Failure.DESTINATION_UNREADABLE, "BackupError"),
        (fail_snapshot, Failure.DATABASE_BUSY, "BackupError"),
        (fail_archive, Failure.SOURCE_CHANGED, "BackupError"),
        (fail_encrypting, Failure.WRITE_FAILED, "OSError"),
        (fail_copy, Failure.WRITE_FAILED, "OSError"),
        (fail_damaged, Failure.DAMAGED, "InvalidTag"),
        (fail_differs, Failure.VERIFY_FAILED, "BackupError"),
        (fail_unpacking, Failure.UNEXPECTED, "RuntimeError"),
        (fail_name, Failure.WRITE_FAILED, "OSError"),
        (fail_taken, Failure.NAME_TAKEN, "BackupError"),
    ],
)
def test_a_failure_at_any_step_leaves_no_file_and_prunes_nothing(
    setup: Setup,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    inject,
    code: Failure,
    logged: str,
) -> None:
    for day in range(1, 11):
        setup.old(day)
    inject(setup, monkeypatch)
    before = {p.name: p.read_bytes() for p in setup.destination.iterdir()}
    with caplog.at_level(logging.DEBUG, logger="miles"):
        assert setup.run() == run.BackupResult(code=code)
    assert {p.name: p.read_bytes() for p in setup.destination.iterdir()} == before
    assert not setup.work.exists() or setup.work_files() == []
    records = [r for r in caplog.records if r.name.startswith("miles.backup")]
    assert [r.getMessage() for r in records] == [f"backup: {code} ({logged})"]
    assert records[0].exc_info is None


def test_a_full_disk_in_the_work_folder_is_write_failed(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run, "make_run_folder", raising(OSError("made up")))
    assert setup.run().code is Failure.WRITE_FAILED


def test_a_work_folder_that_cannot_be_emptied_stops_the_run(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(setup.work, "run/snapshot.db")
    monkeypatch.setattr(workfolder.shutil, "rmtree", raising(OSError("made up")))
    assert setup.run().code is Failure.WRITE_FAILED
    assert setup.names() == []


def test_pruning_keeps_what_the_settings_say(setup: Setup) -> None:
    old = [setup.old(day) for day in (1, 2, 3)]
    theirs = setup.old(1, set_id="ffffffff")
    settings = setup.settings(
        backup_keep_daily=2, backup_keep_weekly=0, backup_keep_monthly=0
    )
    name = setup.run(settings).name
    assert setup.names() == sorted([name, old[2], theirs])


@pytest.mark.parametrize(
    "target", [(Path, "unlink"), (run, "prune_backups")], ids=["delete", "prune"]
)
def test_a_failed_delete_does_not_fail_the_backup(
    setup: Setup, monkeypatch: pytest.MonkeyPatch, target
) -> None:
    old = setup.old(1)
    real = Path.unlink

    def unlink(path: Path, *args, **kwargs):
        if path.name == old:
            raise PermissionError("made up")
        return real(path, *args, **kwargs)

    replacement = unlink if target[1] == "unlink" else raising(OSError("made up"))
    monkeypatch.setattr(*target, replacement)
    settings = setup.settings(
        backup_keep_daily=1, backup_keep_weekly=0, backup_keep_monthly=0
    )
    result = setup.run(settings)
    assert result.code is None
    assert setup.names() == sorted([result.name, old])


@pytest.mark.parametrize("asked", range(1, 7))
def test_a_stop_request_before_acceptance_leaves_nothing(
    setup: Setup, asked: int
) -> None:
    old = setup.old(1)
    calls = iter(range(1, 100))
    result = setup.run(stop=lambda: next(calls) >= asked)
    assert result == run.BackupResult(code=Failure.STOPPED)
    assert setup.names() == [old]
    assert not setup.work.exists() or setup.work_files() == []


def test_a_stop_request_after_acceptance_only_skips_pruning(setup: Setup) -> None:
    old = setup.old(1)
    calls = iter(range(1, 100))
    settings = setup.settings(
        backup_keep_daily=1, backup_keep_weekly=0, backup_keep_monthly=0
    )
    result = setup.run(settings, stop=lambda: next(calls) >= 7)
    assert result.name is not None
    assert setup.names() == sorted([result.name, old])


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("C:\\made\\up", "\\\\?\\C:\\made\\up"),
        ("\\\\server\\share\\up", "\\\\?\\UNC\\server\\share\\up"),
        ("\\\\?\\C:\\made", "\\\\?\\C:\\made"),
    ],
)
def test_the_long_form_of_a_windows_path(path: str, expected: str) -> None:
    assert workfolder._extended(path) == expected
