"""The reader of the system documents that may be changed.

Every document here is invented.
"""

import logging
import os
import sys
from pathlib import Path

import pytest

from miles.ai import editable_files
from miles.ai.documents import MAX_DOCUMENT_BYTES
from miles.ai.editable_files import (
    EditableDocument,
    load_editable_document,
    load_editable_documents,
)
from miles.ai.files import load_owner_files
from miles.config import Settings


@pytest.fixture
def systems(settings: Settings) -> Path:
    folder = settings.private_dir / "systems"
    folder.mkdir(parents=True)
    return folder


@pytest.fixture
def made_up_root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.setattr(editable_files, "find_repo_root", lambda: root)
    return root


def _write(folder: Path, name: str, data: bytes = b"Invented rule.\n") -> Path:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _keys(settings: Settings) -> list[str]:
    return [document.key for document in load_editable_documents(settings)]


def _link_folder(link: Path, target: Path) -> None:
    """Make ``link`` lead to ``target``. A junction needs no rights on Windows."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def _link_file(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("file links can't be made here")


# Which files


def test_lists_both_folders_and_nothing_else(settings: Settings, systems: Path) -> None:
    for name in (
        "zebra.md",
        "Aardvark.TXT",
        "active-system.md",
        "designed/walrus.md",
        "designed/lamps.txt",
        "designed/active-system.md",
        # None of these:
        ".hidden.md",
        "designed/.hidden.md",
        "picture.png",
        "zebra.md.bak",
        "old/ferns.md",
        "designed/old/ferns.md",
    ):
        _write(systems, name)
    _write(settings.private_dir, "goals.txt")
    _write(settings.private_dir, "notes/one.txt")

    assert _keys(settings) == [
        "active-system.md",
        "Aardvark.TXT",
        "zebra.md",
        "designed/active-system.md",
        "designed/lamps.txt",
        "designed/walrus.md",
    ]


def test_no_systems_folder_gives_nothing(settings: Settings) -> None:
    assert load_editable_documents(settings) == []
    assert load_editable_document(settings, "active-system.md") is None


def test_designed_is_optional(settings: Settings, systems: Path) -> None:
    _write(systems, "one.md")
    assert _keys(settings) == ["one.md"]


def test_a_blank_file_is_listed(settings: Settings, systems: Path) -> None:
    _write(systems, "blank.md", b"")
    assert _keys(settings) == ["blank.md"]


def test_another_case_of_the_active_name(settings: Settings, systems: Path) -> None:
    _write(systems, "Active-System.md")
    # Where case is ignored it is the active document; otherwise chat reads it
    # neither as that nor as another one.
    ignores_case = os.path.normcase("A") == "a"
    assert _keys(settings) == (["active-system.md"] if ignores_case else [])


@pytest.mark.skipif(os.name != "posix", reason="needs a name that isn't valid text")
def test_a_name_that_isnt_text_is_left_out(settings: Settings, systems: Path) -> None:
    try:
        _write(systems, os.fsdecode(b"bad\xff.md"))
    except OSError:
        pytest.skip("this file system refuses the name")
    _write(systems, "good.md")
    assert _keys(settings) == ["good.md"]


# Titles and content


def test_titles(settings: Settings, systems: Path) -> None:
    _write(systems, "active-system.md", b"# Something else\n")
    _write(systems, "tea-rules.md", b"\xef\xbb\xbfIntro\r\n## Kettle ##\r\n")
    _write(systems, "plain_old-list.txt", b"No heading here.\r")
    _write(systems, "empty-heading.md", b"#  \n# Later\n")
    _write(systems, "designed/sleep.md", b"# Sleep\n")

    titles = {d.key: d.title for d in load_editable_documents(settings)}

    assert titles == {
        "active-system.md": "Active system",
        "tea-rules.md": "Kettle",
        "plain_old-list.txt": "plain old list",
        "empty-heading.md": "empty heading",
        "designed/sleep.md": "Sleep",
    }
    chat = {file.title for file in load_owner_files(settings)}
    assert {"Kettle", "plain old list", "empty heading"} <= chat


def test_the_bytes_are_kept_and_nothing_is_written(
    settings: Settings, systems: Path
) -> None:
    data = b"\xef\xbb\xbf# Tea\r\nBoil.\nPour.\r"
    path = _write(systems, "tea.md", data)
    before = sorted(systems.rglob("*"))
    stamp = path.stat().st_mtime_ns

    (found,) = load_editable_documents(settings)

    assert found.document.data == data
    assert found.document.has_bom
    assert [line.ending for line in found.document.lines] == ["\r\n", "\n", "\r"]
    assert found.path == path.resolve()
    assert sorted(systems.rglob("*")) == before
    assert path.stat().st_mtime_ns == stamp


# Left out


@pytest.mark.parametrize(
    "data", [b"caf\xe9\n", b"\xff\xfeR\x00", b"R\x00u\x00l\x00e\x00"]
)
def test_a_file_that_isnt_utf8_text_is_left_out(
    settings: Settings, systems: Path, data: bytes
) -> None:
    _write(systems, "bad.md", data)
    _write(systems, "active-system.md", data)
    _write(systems, "good.md")
    assert _keys(settings) == ["good.md"]
    assert load_editable_document(settings, "bad.md") is None


def test_the_size_limit(settings: Settings, systems: Path) -> None:
    _write(systems, "exact.md", b"a" * MAX_DOCUMENT_BYTES)
    _write(systems, "over.md", b"a" * (MAX_DOCUMENT_BYTES + 1))
    assert _keys(settings) == ["exact.md"]
    assert load_editable_document(settings, "over.md") is None


def test_what_isnt_a_regular_file_is_left_out(
    settings: Settings, systems: Path
) -> None:
    (systems / "folder.md").mkdir()
    if hasattr(os, "mkfifo"):  # Opening a pipe would block for ever.
        os.mkfifo(systems / "pipe.md")
    assert load_editable_documents(settings) == []
    assert load_editable_document(settings, "pipe.md") is None


def test_a_file_that_cant_be_opened_is_left_out(
    settings: Settings, systems: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(systems, "locked.md")
    _write(systems, "good.md")

    def refuse(path: Path, mode: str) -> object:
        if path.name == "locked.md":
            raise PermissionError("locked")
        return open(path, mode)

    monkeypatch.setattr(editable_files, "open", refuse, raising=False)
    assert _keys(settings) == ["good.md"]


@pytest.mark.parametrize("target", ["inside", "outside"])
@pytest.mark.parametrize("name", ["active-system.md", "designed/link.md"])
def test_a_linked_file_is_left_out(
    settings: Settings, systems: Path, tmp_path: Path, name: str, target: str
) -> None:
    real = (
        _write(settings.private_dir, "elsewhere.md")
        if target == "inside"
        else _write(tmp_path, "outside.md")
    )
    link = systems / name
    link.parent.mkdir(exist_ok=True)
    _link_file(link, real)
    assert load_editable_documents(settings) == []
    assert load_editable_document(settings, name) is None


@pytest.mark.parametrize("folder", ["systems", "systems/designed"])
def test_a_linked_folder_is_not_entered(settings: Settings, folder: str) -> None:
    hidden = settings.private_dir / "hidden"
    _write(hidden, "one.md")
    link = settings.private_dir / folder
    link.parent.mkdir(parents=True, exist_ok=True)
    _link_folder(link, hidden)
    assert load_editable_documents(settings) == []


@pytest.mark.parametrize(
    ("junction", "left"),
    [
        ("systems", []),
        ("designed", ["one.md"]),
        ("one.md", ["designed/two.md"]),
    ],
)
def test_a_junction_is_left_out(
    settings: Settings,
    systems: Path,
    monkeypatch: pytest.MonkeyPatch,
    junction: str,
    left: list[str],
) -> None:
    # A junction can only be made on Windows, so the check is faked.
    _write(systems, "one.md")
    _write(systems, "designed/two.md")
    monkeypatch.setattr(os.path, "isjunction", lambda path: Path(path).name == junction)
    assert _keys(settings) == left


def test_a_name_that_resolves_elsewhere_is_left_out(
    settings: Settings, systems: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Such as a kind of redirect that is reported as neither link nor junction.
    _write(systems, "one.md")
    other = _write(systems, "two.md").resolve()
    resolve = Path.resolve

    def redirect(path: Path, strict: bool = False) -> Path:
        return other if path.name == "one.md" else resolve(path, strict)

    monkeypatch.setattr(Path, "resolve", redirect)
    assert _keys(settings) == ["two.md"]


def test_a_private_folder_that_is_a_link_still_works(
    settings: Settings, tmp_path: Path
) -> None:
    real = tmp_path / "elsewhere"
    _write(real, "systems/one.md")
    _link_folder(settings.private_dir, real)
    assert _keys(settings) == ["one.md"]


# The private folder


def _refuse_every_read(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> object:
        raise AssertionError("read before the folder was found safe")

    monkeypatch.setattr(os, "scandir", fail)
    monkeypatch.setattr(editable_files, "open", fail, raising=False)


def test_an_unsafe_private_folder_gives_nothing(
    made_up_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(private_dir=made_up_root / "data")
    _write(settings.private_dir, "systems/active-system.md")
    _refuse_every_read(monkeypatch)
    assert load_editable_documents(settings) == []
    assert load_editable_document(settings, "active-system.md") is None


def test_an_ignored_folder_in_the_repo_is_read(made_up_root: Path) -> None:
    settings = Settings(private_dir=made_up_root / "private")
    _write(settings.private_dir, "systems/one.md")
    assert _keys(settings) == ["one.md"]


@pytest.mark.parametrize("error", [OSError, RuntimeError])
@pytest.mark.parametrize("step", ["find_repo_root", "check_private_dir"])
def test_a_check_that_cant_be_made_reads_nothing(
    settings: Settings,
    systems: Path,
    monkeypatch: pytest.MonkeyPatch,
    step: str,
    error: type[Exception],
) -> None:
    _write(systems, "one.md")

    def fail(*args: object) -> None:
        raise error("no")

    monkeypatch.setattr(editable_files, step, fail)
    _refuse_every_read(monkeypatch)
    assert load_editable_documents(settings) == []
    assert load_editable_document(settings, "one.md") is None


@pytest.mark.parametrize(
    ("unsafe", "left"),
    [
        ("private", []),
        ("systems", []),
        ("designed", ["one.md"]),
        ("one.md", ["designed/two.md"]),
    ],
)
def test_the_private_folder_check_covers_every_path(
    settings: Settings,
    systems: Path,
    monkeypatch: pytest.MonkeyPatch,
    unsafe: str,
    left: list[str],
) -> None:
    _write(systems, "one.md")
    _write(systems, "designed/two.md")

    def check(path: Path, repo_root: Path) -> str | None:
        return "no" if path.name == unsafe else None

    monkeypatch.setattr(editable_files, "check_private_dir", check)
    assert _keys(settings) == left


# By key


def test_one_document_by_key_is_read_fresh(settings: Settings, systems: Path) -> None:
    _write(systems, "active-system.md", b"One.\n")
    path = _write(systems, "designed/sleep.md", b"# Sleep\nEight.\n")
    first = load_editable_document(settings, "designed/sleep.md")
    path.write_bytes(b"# Sleep\nNine.\n")
    second = load_editable_document(settings, "designed/sleep.md")

    assert first is not None and second is not None
    assert first.document.data == b"# Sleep\nEight.\n"
    assert second.document.data == b"# Sleep\nNine.\n"
    assert second == EditableDocument(
        "designed/sleep.md", "Sleep", path.resolve(), second.document
    )
    active = load_editable_document(settings, "active-system.md")
    assert active is not None and active.title == "Active system"


@pytest.mark.parametrize(
    "key",
    [
        "",
        ".",
        "..",
        "../goals.txt",
        "designed/../../goals.txt",
        "designed/../one.md",
        "./one.md",
        "designed",
        "designed\\two.md",
        "designed//two.md",
        "systems/one.md",
        "old/three.md",
        ".hidden.md",
        "picture.png",
        "missing.md",
        "one.md\0",
        "ABSOLUTE",
    ],
)
def test_a_key_that_names_no_listed_file_is_refused(
    settings: Settings, systems: Path, key: str
) -> None:
    for name in ("one.md", "designed/two.md", "old/three.md", ".hidden.md"):
        _write(systems, name)
    _write(systems, "picture.png")
    _write(settings.private_dir, "goals.txt")
    if key == "ABSOLUTE":
        key = str(systems.resolve() / "one.md")
    assert load_editable_document(settings, key) is None


# Privacy


def test_no_repr_or_log_holds_anything_private(
    settings: Settings, systems: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _write(systems, "zeppelin.md", b"# Walrus\nVelvet anchor.\n")
    _write(systems, "bad-zeppelin.md", b"\xff")
    with caplog.at_level(logging.DEBUG):
        found = load_editable_documents(settings)
    text = repr(found)
    for secret in ("zeppelin", "Walrus", "Velvet", settings.private_dir.name):
        assert secret not in text
    assert caplog.records == []
