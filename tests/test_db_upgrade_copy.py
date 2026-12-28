"""Tests for the copy made before an upgrade (temporary, synthetic databases)."""

import shutil
import sqlite3
import subprocess
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from conftest import head_revision, write_revision
from miles import desktop
from miles.cli import main
from miles.config import Settings
from miles.db import base, migrate, upgrade_copy
from miles.db.migrate import DatabaseSetupError, migrate_to_head

REPO_ROOT = Path(__file__).resolve().parent.parent


def query(path: Path, sql: str) -> list[tuple]:
    with closing(sqlite3.connect(path)) as connection, connection:
        return connection.execute(sql).fetchall()


def copies(settings: Settings) -> list[Path]:
    """Every file beside the database that is named like a copy, oldest first."""
    return sorted(settings.db_path.parent.glob("*before-upgrade*"))


class Upgrades:
    """Adds synthetic revisions, one on top of the last."""

    def __init__(self, settings: Settings, migrations: Path) -> None:
        self.migrations = migrations
        self.head = head_revision(settings)
        self.count = 0

    def add(self, body: str = "op.execute('DELETE FROM note')") -> None:
        self.count += 1
        revision = f"synthetic{self.count}"
        write_revision(self.migrations, revision, self.head, body)
        self.head = revision


@pytest.fixture
def upgrades(settings: Settings, migrations_copy: Path) -> Upgrades:
    """A database at head holding two made-up rows."""
    migrate_to_head(settings)
    query(settings.db_path, "CREATE TABLE note (body TEXT)")
    query(settings.db_path, "INSERT INTO note VALUES ('alpha'), ('beta')")
    return Upgrades(settings, migrations_copy)


def rows(path: Path) -> list[tuple]:
    return query(path, "SELECT body FROM note ORDER BY body")


def stamp(path: Path) -> list[tuple]:
    return query(path, "SELECT version_num FROM alembic_version")


def test_a_pending_upgrade_copies_the_database_first(
    settings: Settings, upgrades: Upgrades
) -> None:
    before = stamp(settings.db_path)
    upgrades.add()
    migrate_to_head(settings)

    (copy,) = copies(settings)
    assert copy.parent == settings.db_path.parent
    assert copy.name.startswith("miles.db.before-upgrade-")
    assert copy.suffix == ".db"
    assert rows(copy) == [("alpha",), ("beta",)]
    assert stamp(copy) == before
    assert query(copy, "PRAGMA integrity_check") == [("ok",)]
    assert rows(settings.db_path) == []


def test_miles_start_makes_the_copy(
    settings: Settings,
    upgrades: Upgrades,
    monkeypatch: pytest.MonkeyPatch,
    free_port: int,
) -> None:
    monkeypatch.setattr(desktop, "open_window", lambda *args, **kwargs: None)
    monkeypatch.setenv("MILES_PORT", str(free_port))
    upgrades.add()
    assert main([]) == 0
    (copy,) = copies(settings)
    assert rows(copy) == [("alpha",), ("beta",)]


def test_nothing_pending_makes_no_copy(settings: Settings, upgrades: Upgrades) -> None:
    migrate_to_head(settings)
    assert copies(settings) == []


@pytest.mark.parametrize("empty_file", [False, True])
def test_first_start_makes_no_copy(settings: Settings, empty_file: bool) -> None:
    if empty_file:
        settings.db_path.touch()
    migrate_to_head(settings)
    assert copies(settings) == []


def test_an_unstamped_database_with_data_is_copied(settings: Settings) -> None:
    query(settings.db_path, "CREATE TABLE note (body TEXT)")
    migrate_to_head(settings)
    assert len(copies(settings)) == 1


def test_an_unknown_revision_makes_no_copy(
    settings: Settings, upgrades: Upgrades
) -> None:
    query(settings.db_path, "UPDATE alembic_version SET version_num = 'newer'")
    with pytest.raises(DatabaseSetupError, match="newer"):
        migrate_to_head(settings)
    assert copies(settings) == []


def disk_full(source: Path, target: Path) -> None:
    target.write_bytes(b"half a copy")
    raise sqlite3.OperationalError("made-up reason")


def no_access(source: Path, target: Path) -> None:
    raise PermissionError("made-up reason")


@pytest.mark.parametrize("failure", [disk_full, no_access])
def test_a_failed_copy_stops_the_upgrade_and_says_why(
    settings: Settings,
    upgrades: Upgrades,
    monkeypatch: pytest.MonkeyPatch,
    failure,
) -> None:
    before = settings.db_path.read_bytes()
    upgrades.add()
    monkeypatch.setattr(upgrade_copy, "_back_up", failure)
    with pytest.raises(DatabaseSetupError) as error:
        migrate_to_head(settings)
    assert "before upgrading it, so it was not upgraded: made-up reason" in str(
        error.value
    )
    assert settings.db_path.read_bytes() == before
    assert list(settings.db_path.parent.glob("*before-upgrade*")) == []


def test_a_locked_database_fails_instead_of_hanging(
    settings: Settings, upgrades: Upgrades, monkeypatch: pytest.MonkeyPatch
) -> None:
    upgrades.add()
    monkeypatch.setattr(migrate, "_upgrade_is_pending", lambda settings: True)
    monkeypatch.setattr(upgrade_copy, "MAX_BUSY_STEPS", 2)
    with closing(sqlite3.connect(settings.db_path, isolation_level=None)) as other:
        other.execute("BEGIN EXCLUSIVE")
        with pytest.raises(DatabaseSetupError, match="close the other program"):
            migrate_to_head(settings)
    assert rows(settings.db_path) == [("alpha",), ("beta",)]
    assert copies(settings) == []


def test_only_the_last_three_copies_are_kept(
    settings: Settings, upgrades: Upgrades
) -> None:
    made = []
    for number in range(5):
        upgrades.add(f"op.execute(\"INSERT INTO note VALUES ('n{number}')\")")
        migrate_to_head(settings)
        made.append(copies(settings)[-1])
    assert copies(settings) == made[-3:]


def test_pruning_deletes_only_miles_own_copies(
    settings: Settings, upgrades: Upgrades
) -> None:
    folder = settings.db_path.parent
    others = [
        folder / "miles.db.before-upgrade-mine.db",
        folder / "miles.db.before-upgrade-20000101T000000000000Z.db.keep",
        folder / "old-miles.db.before-upgrade-20000101T000000000000Z.db",
        folder / "miles_db.before-upgrade-20000101T000000000000Z.db",
    ]
    for other in others:
        other.write_text("made up")
    for _ in range(5):
        upgrades.add("pass")
        migrate_to_head(settings)
    assert all(other.read_text() == "made up" for other in others)
    assert len(copies(settings)) == 3 + len(others)


def test_the_newest_copy_survives_a_clock_that_went_back(
    settings: Settings, upgrades: Upgrades, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(3):
        upgrades.add(f"op.execute(\"INSERT INTO note VALUES ('n{number}')\")")
        migrate_to_head(settings)
    monkeypatch.setattr(base, "utc_now", lambda: datetime(2000, 1, 1, tzinfo=UTC))
    upgrades.add("pass")
    migrate_to_head(settings)
    assert len(copies(settings)) == 3
    assert "20000101T" in copies(settings)[0].name


def test_repeated_failed_upgrades_keep_the_older_copies(
    settings: Settings, upgrades: Upgrades
) -> None:
    upgrades.add()
    migrate_to_head(settings)  # A wrong upgrade: it empties the table.
    (good,) = copies(settings)
    upgrades.add("raise RuntimeError('broken')")
    for _ in range(4):
        with pytest.raises(RuntimeError):
            migrate_to_head(settings)
    assert len(copies(settings)) == 2
    assert rows(good) == [("alpha",), ("beta",)]


def test_failed_upgrades_prune_nothing(settings: Settings, upgrades: Upgrades) -> None:
    for number in range(3):
        upgrades.add(f"op.execute(\"INSERT INTO note VALUES ('n{number}')\")")
        migrate_to_head(settings)
    kept = copies(settings)
    upgrades.add("raise RuntimeError('broken')")
    with pytest.raises(RuntimeError):
        migrate_to_head(settings)
    assert copies(settings)[:3] == kept
    assert len(copies(settings)) == 4


def test_a_copy_that_cannot_be_deleted_does_not_stop_the_start(
    settings: Settings, upgrades: Upgrades, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(2):
        upgrades.add(f"op.execute(\"INSERT INTO note VALUES ('n{number}')\")")
        migrate_to_head(settings)
    older, stuck = [
        settings.db_path.with_name(f"miles.db.before-upgrade-{year}0101T{'0' * 12}Z.db")
        for year in (2000, 2001)
    ]
    older.write_text("made up 1")
    stuck.write_text("made up 2")
    unlink = Path.unlink

    def unlink_unless_stuck(self: Path, missing_ok: bool = False) -> None:
        if self == stuck:
            raise PermissionError("in use")
        unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink_unless_stuck)
    upgrades.add("pass")
    migrate_to_head(settings)
    assert stuck.exists()
    assert not older.exists()
    assert stamp(settings.db_path) == [(upgrades.head,)]


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
@pytest.mark.parametrize("suffix", [".db", ".partial.db"])
def test_copies_cannot_be_committed(suffix: str) -> None:
    for name in ("miles.db", "data/other.name"):
        copy = f"{name}.before-upgrade-20000101T000000000000Z{suffix}"
        result = subprocess.run(
            ["git", "check-ignore", "-q", "--no-index", copy], cwd=REPO_ROOT
        )
        assert result.returncode == 0, copy
