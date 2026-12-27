"""The set id, listing and pruning, on invented files in ``tmp_path``."""

import builtins
import io
import os
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from miles.backup import files
from miles.backup.errors import BackupError, Failure
from miles.backup.names import backup_name

SET = "0a1b2c3d"
OTHER_SET = "ffffffff"


def make(folder: Path, day: int, set_id: str = SET, suffix: str = "") -> Path:
    path = folder / (backup_name(set_id, datetime(2030, 5, day, tzinfo=UTC)) + suffix)
    path.write_bytes(b"synthetic")
    return path


def link_to(link: Path, target: Path) -> bool:
    try:
        link.symlink_to(target)
    except OSError:  # Windows needs a privilege for this.
        return False
    return True


def prune(newest: Path, daily: int = 2) -> None:
    files.prune_backups(newest, SET, keep_daily=daily, keep_weekly=0, keep_monthly=0)


def test_reading_the_set_id_never_makes_one(tmp_path: Path) -> None:
    private = tmp_path / "private"
    assert files.read_set_id(private) is None
    assert not private.exists()


def test_the_set_id_is_made_once_and_reused(tmp_path: Path) -> None:
    private = tmp_path / "private"
    set_id = files.ensure_set_id(private)
    assert re.fullmatch(r"[0-9a-f]{8}", set_id)
    assert (private / "backup-set-id").read_bytes() == set_id.encode()
    assert files.ensure_set_id(private) == set_id
    assert files.read_set_id(private) == set_id
    assert files.ensure_set_id(tmp_path / "second") != set_id


def test_a_newline_added_by_an_editor_is_ignored(tmp_path: Path) -> None:
    (tmp_path / "backup-set-id").write_bytes(b"0a1b2c3d\r\n")
    assert files.ensure_set_id(tmp_path) == SET


@pytest.mark.parametrize(
    "content",
    [b"", b"0a1b2c3", b"0a1b2c3d4", b"0A1B2C3D", b"not an id", b"\xff" * 8,
     b"0a1b2c3d\nffffffff"],
)  # fmt: skip
@pytest.mark.parametrize("ask", [files.read_set_id, files.ensure_set_id])
def test_a_malformed_set_id_fails_and_is_left(tmp_path: Path, content, ask) -> None:
    (tmp_path / "backup-set-id").write_bytes(content)
    with pytest.raises(BackupError) as caught:
        ask(tmp_path)
    assert caught.value.code is Failure.SET_ID_INVALID
    assert (tmp_path / "backup-set-id").read_bytes() == content


def test_a_set_id_that_cannot_be_read_fails(tmp_path: Path) -> None:
    (tmp_path / "backup-set-id").mkdir()
    with pytest.raises(BackupError) as caught:
        files.ensure_set_id(tmp_path)
    assert caught.value.code is Failure.SET_ID_INVALID


def test_a_set_id_that_cannot_be_written_fails(tmp_path: Path, monkeypatch) -> None:
    def refuse(path: Path, data: bytes) -> None:
        raise PermissionError

    monkeypatch.setattr(files, "write_bytes_atomic", refuse)
    with pytest.raises(BackupError) as caught:
        files.ensure_set_id(tmp_path)
    assert caught.value.code is Failure.SET_ID_INVALID


def test_listing_is_this_sets_backups_newest_first(tmp_path: Path) -> None:
    middle, newest, oldest = make(tmp_path, 2), make(tmp_path, 3), make(tmp_path, 1)
    make(tmp_path, 4, OTHER_SET)
    make(tmp_path, 5, suffix=".partial")
    (tmp_path / "notes.txt").write_text("synthetic")
    (tmp_path / backup_name(SET, datetime(2030, 5, 6, tzinfo=UTC))).mkdir()
    link = tmp_path / backup_name(SET, datetime(2030, 5, 7, tzinfo=UTC))
    link_to(link, oldest)
    assert files.list_backups(tmp_path, SET) == [newest, middle, oldest]


def test_listing_and_pruning_open_no_file(tmp_path: Path, monkeypatch) -> None:
    make(tmp_path, 1)
    newest = make(tmp_path, 2)

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("a file was opened")

    for module in (builtins, io, os):
        monkeypatch.setattr(module, "open", refuse)
    assert len(files.list_backups(tmp_path, SET)) == 2
    prune(newest, daily=1)


def test_an_empty_folder_is_not_an_unlistable_one(tmp_path: Path) -> None:
    assert files.list_backups(tmp_path, SET) == []
    (tmp_path / "file").write_text("synthetic")
    for folder in (tmp_path / "missing", tmp_path / "file"):
        with pytest.raises(BackupError) as caught:
            files.list_backups(folder, SET)
        assert caught.value.code is Failure.DESTINATION_UNREADABLE
    assert not (tmp_path / "missing").exists()


def test_pruning_deletes_only_this_sets_old_backups(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.write_text("synthetic")
    folder = tmp_path / "destination"
    folder.mkdir()
    old, kept, newest = make(folder, 2), make(folder, 3), make(folder, 4)
    link = folder / backup_name(SET, datetime(2030, 5, 1, tzinfo=UTC))
    survivors = [
        kept,
        newest,
        *([link] if link_to(link, outside) else []),
        make(folder, 1, OTHER_SET),
        make(folder, 2, suffix=".partial"),
        make(folder, 2, suffix=".bak"),
    ]
    prune(newest)
    assert not old.exists()
    assert sorted(folder.iterdir()) == sorted(survivors)
    assert outside.exists()


def test_pruning_keeps_the_newest_when_the_clock_went_back(tmp_path: Path) -> None:
    written, older, later = make(tmp_path, 1), make(tmp_path, 8), make(tmp_path, 9)
    prune(written, daily=1)
    assert written.exists() and later.exists() and not older.exists()


def test_pruning_passes_on_each_count(tmp_path: Path) -> None:
    def old_backup(month: int, day: int) -> Path:
        name = backup_name(SET, datetime(2030, month, day, tzinfo=UTC))
        (tmp_path / name).write_bytes(b"synthetic")
        return tmp_path / name

    by_month, dropped = old_backup(3, 30), old_backup(4, 1)
    by_week = old_backup(4, 26)
    newest = make(tmp_path, 8)
    files.prune_backups(newest, SET, keep_daily=1, keep_weekly=2, keep_monthly=3)
    assert by_month.exists() and by_week.exists() and newest.exists()
    assert not dropped.exists()  # April already has a newer one.
    files.prune_backups(newest, SET, keep_daily=1, keep_weekly=2, keep_monthly=0)
    assert by_week.exists() and not by_month.exists()


def test_pruning_carries_on_past_a_file_it_cannot_delete(
    tmp_path: Path, monkeypatch
) -> None:
    oldest, stuck = make(tmp_path, 1), make(tmp_path, 2)
    newest = make(tmp_path, 3)
    unlink = Path.unlink

    def refuse_one(path: Path, missing_ok: bool = False) -> None:
        if path == stuck:
            raise PermissionError
        unlink(path, missing_ok)

    monkeypatch.setattr(Path, "unlink", refuse_one)
    prune(newest, daily=1)
    assert stuck.exists() and newest.exists() and not oldest.exists()


def test_pruning_an_unlistable_folder_does_nothing(tmp_path: Path) -> None:
    prune(make(tmp_path, 1).parent / "missing" / "name")


def test_the_final_name_is_given(tmp_path: Path) -> None:
    final = make(tmp_path, 1)
    final.unlink()
    partial = make(tmp_path, 1, suffix=".partial")
    files.give_final_name(partial, final)
    assert final.exists() and not partial.exists()


def test_a_backup_of_the_same_second_is_not_overwritten(tmp_path: Path) -> None:
    final = make(tmp_path, 1)
    final.write_bytes(b"first")
    partial = make(tmp_path, 1, suffix=".partial")
    with pytest.raises(BackupError) as caught:
        files.give_final_name(partial, final)
    assert caught.value.code is Failure.NAME_TAKEN
    assert final.read_bytes() == b"first"
    assert partial.exists()


def test_a_rename_that_finds_the_name_taken_fails_the_same_way(
    tmp_path: Path, monkeypatch
) -> None:
    def taken(source: Path, target: Path) -> None:
        raise FileExistsError  # What Windows raises.

    monkeypatch.setattr(os, "rename", taken)
    with pytest.raises(BackupError) as caught:
        files.give_final_name(tmp_path / "a", tmp_path / "b")
    assert caught.value.code is Failure.NAME_TAKEN
