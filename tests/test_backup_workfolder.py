"""Tests for sharing the work folder between processes (synthetic data)."""

import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from miles.backup import restore, workfolder
from miles.backup.errors import BackupError, Failure
from miles.backup.workfolder import (
    clear_work_folder,
    command_folder,
    extended_length,
)
from test_backup_archive import put

_HOLDER = """
import sys
from pathlib import Path
from miles.backup.workfolder import command_folder

with command_folder(Path(sys.argv[1]), Path(sys.argv[2])) as folder:
    (folder.path / "plain.txt").write_text("made up")
    print(folder.path.name, flush=True)
    sys.stdin.readline()
"""


class Dirs:
    def __init__(self, tmp_path: Path) -> None:
        self.private = tmp_path / "private"
        self.repo = tmp_path / "repo"
        self.work = self.private / "backup-work"
        self.repo.mkdir()

    def held(self):
        return command_folder(self.private, self.repo)

    def clear(self) -> None:
        clear_work_folder(self.private, self.repo)

    def names(self) -> list[str]:
        return sorted(path.name for path in self.work.iterdir())

    @contextmanager
    def other_process(self) -> Iterator[tuple[subprocess.Popen, str]]:
        """A command running in a process of its own, and its folder's name."""
        process = subprocess.Popen(
            [sys.executable, "-c", _HOLDER, str(self.private), str(self.repo)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        with process:
            try:
                name = process.stdout.readline().strip()
                assert name.startswith("command-")
                yield process, name
            finally:
                process.kill()


@pytest.fixture
def dirs(tmp_path: Path) -> Dirs:
    return Dirs(tmp_path)


def test_a_command_gets_an_empty_folder_that_goes_away(dirs: Dirs) -> None:
    with dirs.held() as folder:
        assert folder.path.parent == dirs.work
        assert list(folder.path.iterdir()) == []
        put(folder.path, "a/b.txt")

    assert not folder.left_behind
    assert dirs.names() == ["commands.lock"]


def test_a_clean_up_keeps_a_running_commands_folder(dirs: Dirs) -> None:
    with dirs.other_process() as (process, name):
        put(dirs.work, "verify/plain.txt")
        put(dirs.work, "snapshot.db")

        dirs.clear()

        assert dirs.names() == sorted([name, "commands.lock"])
        assert (dirs.work / name / "plain.txt").is_file()
        process.stdin.write("\n")
        process.stdin.flush()
        assert process.wait(timeout=30) == 0
    assert dirs.names() == ["commands.lock"]


def test_a_second_command_leaves_the_first_and_the_run_alone(dirs: Dirs) -> None:
    put(dirs.work, "verify/plain.txt")  # A backup run's own folder.
    with dirs.other_process() as (_, name):
        with dirs.held():
            pass

        assert dirs.names() == sorted([name, "commands.lock", "verify"])
        assert (dirs.work / name / "plain.txt").is_file()


@pytest.mark.parametrize("next_one", ["clean-up", "command"])
def test_a_killed_commands_folder_is_removed(dirs: Dirs, next_one: str) -> None:
    with dirs.other_process() as (process, name):
        process.kill()
        process.wait(timeout=30)
    assert (dirs.work / name / "plain.txt").is_file()

    if next_one == "clean-up":
        dirs.clear()
    else:
        with dirs.held():
            pass

    assert dirs.names() == ["commands.lock"]


def test_a_clean_up_without_a_work_folder_makes_none(dirs: Dirs) -> None:
    dirs.clear()

    assert not dirs.private.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="links need rights there")
def test_a_clean_up_removes_links_without_following_them(
    dirs: Dirs, tmp_path: Path
) -> None:
    kept = put(tmp_path / "elsewhere", "kept.txt")
    dirs.work.mkdir(parents=True)
    (dirs.work / "folder-link").symlink_to(kept.parent, target_is_directory=True)
    (dirs.work / "command-link").symlink_to(kept.parent, target_is_directory=True)
    (dirs.work / "file-link").symlink_to(kept)

    dirs.clear()

    assert kept.is_file()
    assert dirs.names() == ["commands.lock"]


def test_an_unsafe_private_folder_is_not_cleared(tmp_path: Path) -> None:
    plain = put(tmp_path / "data" / "backup-work", "kept.txt")

    with pytest.raises(BackupError) as error:
        clear_work_folder(tmp_path / "data", tmp_path)

    assert error.value.code is Failure.PRIVATE_DIR_UNSAFE
    assert plain.is_file()


def test_a_second_ctrl_c_still_removes_the_folder(
    dirs: Dirs, monkeypatch: pytest.MonkeyPatch
) -> None:
    remove = workfolder._remove_tree
    calls = []

    def interrupted(folder: Path) -> None:
        calls.append(folder)
        if len(calls) == 1:
            raise KeyboardInterrupt
        remove(folder)

    monkeypatch.setattr(workfolder, "_remove_tree", interrupted)

    with pytest.raises(KeyboardInterrupt), dirs.held() as folder:
        put(folder.path, "plain.txt")

    assert not folder.path.exists()


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("C:\\made\\up", "\\\\?\\C:\\made\\up"),
        ("\\\\server\\share\\up", "\\\\?\\UNC\\server\\share\\up"),
        ("\\\\?\\C:\\made", "\\\\?\\C:\\made"),
    ],
)
def test_extended_length(path: str, expected: str) -> None:
    assert extended_length(path) == expected


def test_unpacking_writes_through_the_long_form(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    long = tmp_path / "long-form"
    long.mkdir()
    monkeypatch.setattr(restore, "long_path", lambda path: long)
    unpacking = restore._Unpacking(tmp_path / "staging")
    member = restore.tarfile.TarInfo("private/a")
    member.type = restore.tarfile.DIRTYPE

    unpacking._take(None, member)

    assert (long / "private" / "a").is_dir()
