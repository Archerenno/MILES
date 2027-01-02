"""Tests for ``miles.privatefiles``: the private folder check and atomic write."""

import os
from pathlib import Path

import pytest

import miles.extract.__main__ as command
from miles import privatefiles
from miles.extract import staging
from miles.privatefiles import (
    check_private_dir,
    create_bytes_atomic,
    write_bytes_atomic,
)


def _fail(*_args: object, **_kwargs: object) -> None:
    raise OSError("made-up failure")


def test_first_write_creates_the_folder(tmp_path: Path) -> None:
    target = tmp_path / "new" / "example.bin"
    assert write_bytes_atomic(target, b"example one\n") == "written"
    assert target.read_bytes() == b"example one\n"
    assert list(target.parent.iterdir()) == [target]


def test_identical_write_is_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "example.bin"
    write_bytes_atomic(target, b"example one\n")
    before = target.stat().st_mtime_ns
    monkeypatch.setattr(os, "replace", _fail)
    assert write_bytes_atomic(target, b"example one\n") == "unchanged"
    assert target.stat().st_mtime_ns == before
    assert list(tmp_path.iterdir()) == [target]


def test_changed_write_replaces_the_content(tmp_path: Path) -> None:
    target = tmp_path / "example.bin"
    write_bytes_atomic(target, b"example one\n")
    assert write_bytes_atomic(target, b"example two\n") == "written"
    assert target.read_bytes() == b"example two\n"
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("name", ["replace", "fsync"])
def test_failed_write_keeps_the_old_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    target = tmp_path / "example.bin"
    write_bytes_atomic(target, b"example one\n")
    monkeypatch.setattr(os, name, _fail)
    with pytest.raises(OSError, match="made-up failure"):
        write_bytes_atomic(target, b"example two\n")
    assert target.read_bytes() == b"example one\n"
    assert list(tmp_path.iterdir()) == [target]


def test_failed_first_write_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "replace", _fail)
    with pytest.raises(OSError):
        write_bytes_atomic(tmp_path / "example.bin", b"example one\n")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("data", [b"a\r\nb\n", "caf\u00e9 \u2192 ok\n".encode()])
def test_bytes_are_written_exactly(tmp_path: Path, data: bytes) -> None:
    target = tmp_path / "example.bin"
    write_bytes_atomic(target, data)
    assert target.read_bytes() == data


@pytest.mark.parametrize(
    ("folder", "accepted"),
    [
        ("repo", False),
        ("repo/data/exports", False),
        ("repo/privateer/x", False),
        ("repo/private", True),
        ("repo/private/2031-01-example", True),
        ("repo/sub/private/x", True),
        ("elsewhere", True),
    ],
)
def test_check_private_dir(tmp_path: Path, folder: str, accepted: bool) -> None:
    (tmp_path / "repo").mkdir()
    reason = check_private_dir(tmp_path / folder, tmp_path / "repo")
    if accepted:
        assert reason is None
    else:
        assert reason == (
            f"private folder {tmp_path / folder} is inside the repository but not "
            'under a folder named "private"; nothing was read or written'
        )


def test_a_private_folder_above_the_repo_does_not_count(tmp_path: Path) -> None:
    root = tmp_path / "private" / "repo"
    root.mkdir(parents=True)
    assert check_private_dir(root / "data", root) is not None


def test_check_private_dir_walks_past_a_path_under_a_file(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "private").write_bytes(b"not a folder")
    (repo / "data").write_bytes(b"not a folder")
    assert check_private_dir(repo / "private" / "systems" / "x.md", repo) is None
    assert check_private_dir(repo / "data" / "systems" / "x.md", repo) is not None


def test_missing_repo_root_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        check_private_dir(tmp_path / "repo" / "data", tmp_path / "repo")


def test_failed_comparison_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os.path, "samefile", _fail)
    with pytest.raises(OSError, match="made-up failure"):
        check_private_dir(tmp_path / "data", tmp_path)


def test_extract_names_are_the_same_objects() -> None:
    assert command.check_private_dir is privatefiles.check_private_dir
    assert command.IGNORED_FOLDER is privatefiles.IGNORED_FOLDER
    assert staging.WriteResult is privatefiles.WriteResult


def test_a_new_file_is_never_an_existing_one(tmp_path: Path) -> None:
    path = tmp_path / "example.bin"
    create_bytes_atomic(path, b"first")

    with pytest.raises(FileExistsError):
        create_bytes_atomic(path, b"second")

    assert path.read_bytes() == b"first"
    assert [child.name for child in tmp_path.iterdir()] == ["example.bin"]
