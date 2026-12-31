"""Tests for ``miles backup verify``, through ``main`` (synthetic data)."""

import getpass
import io
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import SecretStr

from miles import cli
from miles.backup import restore
from miles.backup.archive import write_archive
from miles.backup.encryption import EncryptingWriter, ScryptParams
from miles.backup.errors import Failure
from miles.backup.names import backup_name
from miles.backup.snapshot import take_snapshot
from miles.cli import main
from miles.config import Settings, load_settings
from miles.db.migrate import migrate_to_head
from test_backup_archive import make_database, put

PASSPHRASE = "PASSMARKER-9c1d made-up"
WRONG = "WRONGMARKER-4b2e made-up"
SET_ID = "0a1b2c3d"
FAST = ScryptParams(log2_n=4)
TYPED = "PASSMARKER-typed"
PREFIX = "MILES could not check the backup: "
OLD = datetime(2031, 6, 1, 3, 0, tzinfo=UTC)
NEW = datetime(2031, 6, 3, 3, 0, tzinfo=UTC)


class Made:
    """A migrated install with a set id and an empty destination folder."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp_path = tmp_path
        self.destination = tmp_path / "cloud-DESTMARKER"
        self.destination.mkdir()
        monkeypatch.setenv("MILES_BACKUP_DIR", str(self.destination))
        monkeypatch.setenv("MILES_BACKUP_PASSPHRASE", PASSPHRASE)
        self.settings: Settings = load_settings()
        self.private = self.settings.private_dir
        self.work = self.private / "backup-work"
        put(self.private, "backup-set-id", SET_ID.encode())
        put(self.private, "notes/made-up.txt", b"PLAINMARKER")
        migrate_to_head(self.settings)

    def backup(
        self,
        made_at: datetime = NEW,
        *,
        set_id: str = SET_ID,
        passphrase: str = PASSPHRASE,
        database: Path | None = None,
    ) -> Path:
        path = self.destination / backup_name(set_id, made_at)
        snapshot_path = self.tmp_path / "snapshot.db"
        snapshot = take_snapshot(database or self.settings.db_path, snapshot_path)
        with (
            path.open("wb") as target,
            EncryptingWriter(target, SecretStr(passphrase), FAST) as writer,
        ):
            write_archive(
                writer,
                snapshot=snapshot,
                private_dir=self.private,
                db_path=self.settings.db_path,
                repo_root=cli.find_repo_root(),
                set_id=set_id,
            )
        snapshot_path.unlink()
        return path

    def staged(self) -> list[str]:
        """What the work folder holds."""
        if not self.work.exists():
            return []
        return sorted(path.name for path in self.work.iterdir())


@pytest.fixture
def made(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Made:
    return Made(tmp_path, monkeypatch)


@pytest.fixture
def prompts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The prompts shown. The typed answer is the passphrase."""
    shown: list[str] = []

    def typed(prompt: str) -> str:
        shown.append(prompt)
        return PASSPHRASE

    monkeypatch.setattr(getpass, "getpass", typed)
    return shown


@pytest.fixture(autouse=True)
def _no_real_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(getpass, "getpass", lambda prompt: pytest.fail("asked"))


def verify(capsys, *args: str) -> tuple[int, str, str]:
    code = main(["backup", "verify", *args])
    out, err = capsys.readouterr()
    for marker in (PASSPHRASE, WRONG, "PLAINMARKER", "DESTMARKER"):
        assert marker not in out + err
    return code, out, err


def failed(capsys, *args: str) -> str:
    """The message of a verify that failed."""
    code, out, err = verify(capsys, *args)
    assert code == 1
    assert "good" not in out
    assert err.startswith(PREFIX)
    assert "could not start" not in out + err
    assert "Traceback" not in err
    return err.removeprefix(PREFIX).rstrip("\n")


def damage(path: Path) -> None:
    data = bytearray(path.read_bytes())
    data[-5] ^= 1
    path.write_bytes(bytes(data))


# Which file


def test_it_checks_the_newest_backup_of_this_set(made: Made, capsys) -> None:
    damage(made.backup(OLD))
    newest = made.backup(NEW)
    # Newer, but of another install, half written or unrelated.
    later = datetime(2031, 6, 9, tzinfo=UTC)
    damage(made.backup(later, set_id="ffffffff"))
    put(made.destination, backup_name(SET_ID, later) + ".partial", b"half")
    before = sorted(made.destination.iterdir())

    code, out, err = verify(capsys)

    assert (code, err) == (0, "")
    assert f"The backup is good: {newest.name}, made 2031-06-03 03:00 UTC." in out
    assert "private files (2)" in out
    assert sorted(made.destination.iterdir()) == before
    assert made.staged() == ["commands.lock"]


def test_a_damaged_newest_backup_fails(made: Made, capsys) -> None:
    made.backup(OLD)
    damage(made.backup(NEW))

    assert failed(capsys) == cli.BACKUP_FAILURES[Failure.DAMAGED]
    assert made.staged() == ["commands.lock"]


def test_it_checks_the_file_it_is_given(made: Made, capsys) -> None:
    given = made.backup(OLD, set_id="ffffffff")
    damage(made.backup(NEW))

    code, out, _ = verify(capsys, str(given))

    assert code == 0
    assert given.name in out


def test_a_given_name_of_another_shape_is_not_repeated(made: Made, capsys) -> None:
    given = made.backup().rename(made.tmp_path / "TYPEDMARKER")

    code, out, err = verify(capsys, str(given))

    assert code == 0
    assert "The backup is good.\n" in out
    assert "TYPEDMARKER" not in out + err


def test_a_fresh_install_checks_a_file_and_creates_nothing_else(
    made: Made, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    given = made.backup().rename(made.tmp_path / "carried.milesbackup")
    fresh = made.tmp_path / "fresh"
    monkeypatch.setenv("MILES_PRIVATE_DIR", str(fresh / "private"))
    monkeypatch.setenv("MILES_DB_PATH", str(fresh / "private" / "miles.db"))
    monkeypatch.setenv("MILES_BACKUP_DIR", str(fresh / "cloud"))

    code, _, _ = verify(capsys, str(given))

    assert code == 0
    kept = sorted(p.relative_to(fresh).as_posix() for p in fresh.rglob("*"))
    assert kept == [
        "private",
        "private/backup-work",
        "private/backup-work/commands.lock",
    ]


# The passphrase


def test_the_setting_is_used_without_asking(made: Made, capsys) -> None:
    made.backup()

    code, out, _ = verify(capsys)

    assert code == 0
    assert cli.NOT_PROVED_HINT in out


def test_without_the_setting_it_asks(
    made: Made, prompts: list[str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    made.backup()
    monkeypatch.delenv("MILES_BACKUP_PASSPHRASE")

    code, out, _ = verify(capsys)

    assert code == 0
    assert prompts == ["Backup passphrase: "]
    assert cli.NOT_PROVED_HINT not in out


def test_ask_passphrase_asks_although_the_setting_is_there(
    made: Made, prompts: list[str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    made.backup()
    monkeypatch.setenv("MILES_BACKUP_PASSPHRASE", WRONG)

    code, out, _ = verify(capsys, "--ask-passphrase")

    assert code == 0
    assert prompts == ["Backup passphrase: "]
    assert cli.NOT_PROVED_HINT not in out


def test_a_wrong_setting_says_how_to_type_it_instead(made: Made, capsys) -> None:
    made.backup(passphrase=WRONG)

    message = failed(capsys)

    assert message == (
        f"{cli.BACKUP_FAILURES[Failure.WRONG_PASSPHRASE]}\n"
        f"{cli.SETTINGS_PASSPHRASE_HINT}"
    )


def test_a_wrong_typed_passphrase(made: Made, prompts: list[str], capsys) -> None:
    made.backup(passphrase=WRONG)

    message = failed(capsys, "--ask-passphrase")

    assert message == cli.BACKUP_FAILURES[Failure.WRONG_PASSPHRASE]


@pytest.mark.parametrize("answer", ["", "   ", EOFError])
def test_no_typed_passphrase(
    made: Made, monkeypatch: pytest.MonkeyPatch, capsys, answer
) -> None:
    made.backup()

    def typed(prompt: str) -> str:
        if answer is EOFError:
            raise EOFError
        return answer

    monkeypatch.setattr(getpass, "getpass", typed)

    assert failed(capsys, "--ask-passphrase") == "no passphrase was typed."


def test_it_never_reads_a_passphrase_that_would_show(
    made: Made, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    made.backup()
    # The fallback that getpass uses when it can't turn the echo off.
    monkeypatch.setattr(getpass, "getpass", getpass.fallback_getpass)
    typed = io.StringIO(PASSPHRASE + "\n")
    monkeypatch.setattr(sys, "stdin", typed)

    message = failed(capsys, "--ask-passphrase")

    assert "without showing it" in message
    assert typed.tell() == 0


def test_it_does_not_ask_when_there_is_no_backup(made: Made, capsys) -> None:
    assert "holds no backup" in failed(capsys, "--ask-passphrase")
    assert "missing or can't be read" not in failed(capsys, "--ask-passphrase")


@pytest.mark.parametrize(
    "argv",
    [
        ["verify", "file", TYPED],
        ["verify", f"--passphrase={TYPED}"],
        ["verify", "--passphrase", TYPED],
        ["verify", f"--ask-passphrase={TYPED}"],
        [TYPED],
        [f"--{TYPED}", "verify"],
        [],
    ],
)
def test_a_typed_passphrase_is_never_echoed(argv: list[str], capsys) -> None:
    with pytest.raises(SystemExit) as caught:
        main(["backup", *argv])
    assert caught.value.code == 2
    out, err = capsys.readouterr()
    assert cli.BAD_BACKUP_ARGUMENTS in err
    assert "PASSMARKER" not in out + err


def test_a_passphrase_taken_for_the_file_is_not_echoed(made: Made, capsys) -> None:
    # argparse takes an unknown option with a space in it for the file's name.
    failed(capsys, f"--passphrase={PASSPHRASE}")


def test_other_commands_still_name_a_bad_argument(capsys) -> None:
    with pytest.raises(SystemExit) as caught:
        main(["serve", "extra"])
    assert caught.value.code == 2
    assert "unrecognized arguments: extra" in capsys.readouterr().err


# Failures


def test_every_failure_has_its_own_wording() -> None:
    assert set(cli.BACKUP_FAILURES) == set(Failure)
    assert len(set(cli.BACKUP_FAILURES.values())) == len(Failure)


def test_a_file_that_is_no_backup(made: Made, capsys) -> None:
    other = put(made.tmp_path, "other.milesbackup", b"made up, and long enough" * 9)

    assert failed(capsys, str(other)) == cli.BACKUP_FAILURES[Failure.NOT_A_BACKUP]


def test_a_backup_from_newer_code(made: Made, capsys) -> None:
    newer = make_database(made.tmp_path / "newer.db")
    with closing(sqlite3.connect(newer)) as connection, connection:
        connection.execute("CREATE TABLE alembic_version (version_num TEXT)")
        connection.execute("INSERT INTO alembic_version VALUES ('ffffffffffff')")
    made.backup(database=newer)

    assert failed(capsys) == cli.BACKUP_FAILURES[Failure.NEWER_THAN_CODE]
    assert made.staged() == ["commands.lock"]


@pytest.mark.parametrize("name", ["absent.milesbackup", "."])
def test_a_given_file_that_cannot_be_read(made: Made, capsys, name: str) -> None:
    message = failed(capsys, str(made.tmp_path / name), "--ask-passphrase")

    assert message == cli.BACKUP_FAILURES[Failure.DESTINATION_UNREADABLE]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "MILES_BACKUP_DIR isn't set"),
        ("relative-DESTMARKER", cli.BACKUP_FAILURES[Failure.DESTINATION_UNSAFE]),
        ("absent", cli.BACKUP_FAILURES[Failure.DESTINATION_UNREADABLE]),
    ],
)
def test_an_unusable_backup_folder(
    made: Made, monkeypatch: pytest.MonkeyPatch, capsys, value, expected: str
) -> None:
    absent = made.tmp_path / "DESTMARKER-absent"
    if value is None:
        monkeypatch.delenv("MILES_BACKUP_DIR")
    else:
        monkeypatch.setenv(
            "MILES_BACKUP_DIR", str(absent) if value == "absent" else value
        )

    assert failed(capsys).startswith(expected)
    assert not absent.exists()


def test_no_set_id_is_not_made(made: Made, capsys) -> None:
    made.backup()
    (made.private / "backup-set-id").unlink()

    assert "has made no backup yet" in failed(capsys)
    assert not (made.private / "backup-set-id").exists()


def test_a_malformed_set_id(made: Made, capsys) -> None:
    (made.private / "backup-set-id").write_bytes(b"PLAINMARKER")

    assert failed(capsys) == cli.BACKUP_FAILURES[Failure.SET_ID_INVALID]


def test_a_missing_database_is_not_made(made: Made, capsys) -> None:
    made.backup()
    made.settings.db_path.unlink()

    code, _, _ = verify(capsys)

    assert code == 0
    assert not made.settings.db_path.exists()


def test_a_bad_setting_is_named_without_its_value(
    made: Made, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.setenv("MILES_BACKUP_KEEP_DAILY", "DESTMARKER")

    assert failed(capsys).startswith("MILES_BACKUP_KEEP_DAILY")


def test_an_unexpected_error_shows_only_its_type(
    made: Made, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    made.backup()

    def broken(database: Path) -> set[str]:
        raise RuntimeError("PLAINMARKER")

    monkeypatch.setattr(restore, "_check_database", broken)

    assert "(RuntimeError)" in failed(capsys)
    assert made.staged() == ["commands.lock"]


def test_an_unsafe_private_folder_is_not_touched(
    made: Made, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    given = made.backup()
    data = made.tmp_path / "data"
    monkeypatch.setenv("MILES_PRIVATE_DIR", str(data))
    monkeypatch.setattr(cli, "find_repo_root", lambda: made.tmp_path)

    message = failed(capsys, str(given))

    assert message == cli.BACKUP_FAILURES[Failure.PRIVATE_DIR_UNSAFE]
    assert not data.exists()


def test_an_unsafe_private_folder_is_refused_before_its_set_id_is_read(
    made: Made, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.setenv("MILES_PRIVATE_DIR", str(made.tmp_path / "data"))
    monkeypatch.setattr(cli, "find_repo_root", lambda: made.tmp_path)
    monkeypatch.setattr(cli, "read_set_id", lambda folder: pytest.fail("read"))

    assert failed(capsys) == cli.BACKUP_FAILURES[Failure.PRIVATE_DIR_UNSAFE]


@pytest.mark.skipif(sys.platform == "win32", reason="links need rights there")
def test_a_work_folder_that_leads_elsewhere_is_refused(made: Made, capsys) -> None:
    made.backup()
    elsewhere = made.tmp_path / "elsewhere"
    elsewhere.mkdir()
    made.work.symlink_to(elsewhere, target_is_directory=True)

    assert failed(capsys) == cli.BACKUP_FAILURES[Failure.PRIVATE_DIR_UNSAFE]
    assert list(elsewhere.iterdir()) == []


# Plain data


def test_ctrl_c_leaves_nothing_plain(
    made: Made, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    made.backup()
    staged = []

    def interrupted(database: Path) -> set[str]:
        staged.extend(made.work.rglob("made-up.txt"))
        raise KeyboardInterrupt

    monkeypatch.setattr(restore, "_check_database", interrupted)

    assert failed(capsys) == "it was stopped, so nothing is proved."
    assert len(staged) == 1
    assert made.staged() == ["commands.lock"]


@pytest.mark.parametrize("good", [True, False])
def test_plain_files_that_stay_are_reported(
    made: Made, monkeypatch: pytest.MonkeyPatch, capsys, good: bool
) -> None:
    backup = made.backup()
    if not good:
        damage(backup)
    monkeypatch.setattr("miles.backup.workfolder._remove_tree", lambda folder: None)

    code, _, err = verify(capsys)

    assert code == 1
    assert cli.PLAIN_FILES_LEFT in err


def test_nothing_of_the_live_data_is_needed_or_changed(made: Made, capsys) -> None:
    made.backup()
    live = made.settings.db_path.read_bytes()
    with closing(sqlite3.connect(made.settings.db_path)) as running:
        running.execute("BEGIN EXCLUSIVE")  # MILES in the middle of a save.
        code, _, _ = verify(capsys)

    assert code == 0
    assert made.settings.db_path.read_bytes() == live
