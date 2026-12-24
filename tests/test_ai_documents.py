"""The system document loader and splitter.

Every document here is invented and written under ``tmp_path``.
"""

import ast
import builtins
import os
import re
import sys
import time
from pathlib import Path

import pytest

from miles import config, privatefiles
from miles.ai import documents
from miles.ai.documents import (
    DOCUMENT_NAME,
    DocumentPart,
    DocumentState,
    SystemDocument,
    load_system_document,
    split_document,
)
from miles.config import Settings

SOURCE = Path(documents.__file__)

_watching: list[tuple[str, object]] | None = None


def _audit(event: str, args: tuple[object, ...]) -> None:
    if _watching is not None and event in ("open", "os.listdir", "os.scandir"):
        _watching.append((event, args[0] if args else None))


# An audit hook can't be removed, so it is added once and switched on per test.
sys.addaudithook(_audit)


def _write(private: Path, data: bytes) -> Path:
    path = private / "systems" / "active-system.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _load(settings: Settings, data: bytes) -> SystemDocument:
    _write(settings.private_dir, data)
    return load_system_document(settings)


def _paths(document: SystemDocument) -> list[tuple[str, ...]]:
    return [part.heading_path for part in document.parts]


SAMPLE = b"Intro line.\n# Example area\n## Sample rule\nRule text.\n# Other area\n"


@pytest.fixture
def made_up_root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.setattr(documents, "find_repo_root", lambda: root)
    return root


def _settings_at(private: Path) -> Settings:
    return Settings(private_dir=private)


# Loader states


def test_loaded(settings: Settings) -> None:
    document = _load(settings, SAMPLE)
    assert document.state is DocumentState.LOADED
    assert document.parts == (
        DocumentPart((DOCUMENT_NAME,), "Intro line."),
        DocumentPart(("Example area",), ""),
        DocumentPart(("Example area", "Sample rule"), "Rule text."),
        DocumentPart(("Other area",), ""),
    )


def test_missing_file(settings: Settings) -> None:
    (settings.private_dir / "systems").mkdir(parents=True)
    assert load_system_document(settings) == SystemDocument(DocumentState.MISSING)


def test_missing_folder(settings: Settings) -> None:
    assert load_system_document(settings) == SystemDocument(DocumentState.MISSING)


def test_systems_is_a_file(settings: Settings) -> None:
    settings.private_dir.mkdir()
    (settings.private_dir / "systems").write_bytes(b"not a folder")
    assert load_system_document(settings).state is DocumentState.MISSING


@pytest.mark.parametrize("data", [b"", b"\xef\xbb\xbf", b"  \n\t\r\n\n  "])
def test_empty(settings: Settings, data: bytes) -> None:
    assert _load(settings, data) == SystemDocument(DocumentState.EMPTY)


def test_document_is_a_folder(settings: Settings) -> None:
    (settings.private_dir / "systems" / "active-system.md").mkdir(parents=True)
    assert load_system_document(settings) == SystemDocument(DocumentState.UNREADABLE)


def test_open_fails(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    path = _write(settings.private_dir, SAMPLE)
    real_open = builtins.open

    def refuse(file: object, *args: object, **kwargs: object) -> object:
        if Path(str(file)) == path:
            raise PermissionError(13, f"Permission denied: {path}")
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", refuse)
    assert load_system_document(settings) == SystemDocument(DocumentState.UNREADABLE)


def test_too_large(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(documents, "MAX_DOCUMENT_BYTES", 10)
    assert _load(settings, b"# A\n1234567") == SystemDocument(DocumentState.TOO_LARGE)


def test_exactly_the_limit_loads(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(documents, "MAX_DOCUMENT_BYTES", 10)
    document = _load(settings, b"# A\n123456")
    assert document.state is DocumentState.LOADED
    assert document.parts == (DocumentPart(("A",), "123456"),)


def test_default_limit_is_one_megabyte() -> None:
    assert documents.MAX_DOCUMENT_BYTES == 1024 * 1024


def test_unignored_folder_in_repo_is_unsafe(made_up_root: Path) -> None:
    settings = _settings_at(made_up_root / "data")
    assert _load(settings, SAMPLE) == SystemDocument(DocumentState.UNSAFE_LOCATION)


def test_ignored_folder_in_repo_is_loaded(made_up_root: Path) -> None:
    settings = _settings_at(made_up_root / "private")
    assert _load(settings, SAMPLE).state is DocumentState.LOADED


def _link_folder(link: Path, target: Path) -> None:
    """Make ``link`` lead to ``target``. A junction needs no rights on Windows."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def test_systems_folder_linked_out_of_private_is_unsafe(made_up_root: Path) -> None:
    target = made_up_root / "data" / "systems"
    _write(made_up_root / "data", SAMPLE)
    private = made_up_root / "private"
    private.mkdir()
    _link_folder(private / "systems", target)
    document = load_system_document(_settings_at(private))
    assert document == SystemDocument(DocumentState.UNSAFE_LOCATION)


def test_document_linked_out_of_private_is_unsafe(made_up_root: Path) -> None:
    target = _write(made_up_root / "data", SAMPLE)
    private = made_up_root / "private"
    link = private / "systems" / "active-system.md"
    link.parent.mkdir(parents=True)
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("file links can't be made here")
    document = load_system_document(_settings_at(private))
    assert document == SystemDocument(DocumentState.UNSAFE_LOCATION)


def test_no_repo_root_is_unsafe(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(settings.private_dir, SAMPLE)

    def no_root() -> Path:
        raise RuntimeError(f"no pyproject.toml above {settings.private_dir}")

    monkeypatch.setattr(documents, "find_repo_root", no_root)
    assert load_system_document(settings) == SystemDocument(
        DocumentState.UNSAFE_LOCATION
    )


def test_failed_comparison_is_unsafe(
    made_up_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings_at(made_up_root / "private")
    _write(settings.private_dir, SAMPLE)

    def fail(*args: object) -> bool:
        raise OSError(f"cannot compare {settings.private_dir}")

    monkeypatch.setattr(privatefiles.os.path, "samefile", fail)
    assert load_system_document(settings) == SystemDocument(
        DocumentState.UNSAFE_LOCATION
    )


def test_missing_repo_root_is_unsafe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(documents, "find_repo_root", lambda: tmp_path / "gone")
    settings = _settings_at(tmp_path / "private")
    assert _load(settings, SAMPLE).state is DocumentState.UNSAFE_LOCATION


def test_unsafe_location_is_never_opened(made_up_root: Path) -> None:
    global _watching
    settings = _settings_at(made_up_root / "data")
    _write(settings.private_dir, SAMPLE)
    _watching = []
    try:
        load_system_document(settings)
    finally:
        seen, _watching = _watching, None
    assert not [args for event, args in seen if "active-system" in str(args)]


# No paths in any value


def _every_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[object]:
    results: list[object] = []
    private = tmp_path / "private"
    settings = _settings_at(private)
    results.append(load_system_document(settings))  # missing
    _write(private, b"")
    results.append(load_system_document(settings))  # empty
    _write(private, SAMPLE)
    results.append(load_system_document(settings))  # loaded
    with monkeypatch.context() as patch:
        patch.setattr(documents, "MAX_DOCUMENT_BYTES", 4)
        results.append(load_system_document(settings))  # too large
    folder_private = tmp_path / "other" / "private"
    (folder_private / "systems" / "active-system.md").mkdir(parents=True)
    results.append(load_system_document(_settings_at(folder_private)))  # unreadable
    root = tmp_path / "repo"
    root.mkdir()
    with monkeypatch.context() as patch:
        patch.setattr(documents, "find_repo_root", lambda: root)
        results.append(load_system_document(_settings_at(root / "data")))  # unsafe
    return results


def test_no_value_holds_a_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    results = _every_state(tmp_path, monkeypatch)
    assert {result.state for result in results} == set(DocumentState)
    for result in results:
        values = [repr(result), str(result.state)]
        for part in result.parts:
            values += [part.heading, part.text, *part.heading_path, repr(part)]
        for value in values:
            for banned in (str(tmp_path), tmp_path.name, "active-system", "systems"):
                assert banned not in value


# Only one file is read, fresh each time


def test_only_the_document_is_opened(settings: Settings) -> None:
    global _watching
    private = settings.private_dir
    path = _write(private, SAMPLE)
    (private / "systems" / "other.md").write_bytes(b"# Other\n")
    (private / "systems" / "sub").mkdir()
    (private / "notes.md").write_bytes(b"# Note\n")
    _watching = []
    try:
        load_system_document(settings)
    finally:
        seen, _watching = _watching, None
    under_private = [
        (event, os.fspath(arg))
        for event, arg in seen
        if isinstance(arg, str | bytes | os.PathLike)
        and str(os.fspath(arg)).startswith(str(private))
    ]
    assert under_private == [("open", str(path))]


def test_an_edit_is_seen(settings: Settings) -> None:
    first = _load(settings, b"# Example area\nFirst text.\n")
    second = _load(settings, b"# Example area\nSecond text.\n")
    assert first.parts[0].text == "First text."
    assert second.parts[0].text == "Second text."


def test_never_loads_settings(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: object) -> None:
        raise AssertionError("load_settings was called")

    monkeypatch.setattr(config, "load_settings", refuse)
    assert not hasattr(documents, "load_settings")
    assert _load(settings, SAMPLE).state is DocumentState.LOADED


# Decoding


def test_bom_before_a_heading(settings: Settings) -> None:
    document = _load(settings, b"\xef\xbb\xbf# Example area\nText.\n")
    assert document.parts == (DocumentPart(("Example area",), "Text."),)


@pytest.mark.parametrize(
    "bad", [b"\xff", b"\xe2\x82"], ids=["invalid byte", "cut-off sequence"]
)
def test_bad_bytes_are_replaced(settings: Settings, bad: bytes) -> None:
    document = _load(settings, b"# Example area\nbefore " + bad + b" after\n")
    assert document.state is DocumentState.LOADED
    assert document.parts == (DocumentPart(("Example area",), "before \ufffd after"),)


def test_crlf_gives_the_same_parts(settings: Settings) -> None:
    lf = _load(settings, SAMPLE)
    crlf = _load(settings, SAMPLE.replace(b"\n", b"\r\n"))
    lone_cr = _load(settings, SAMPLE.replace(b"\n", b"\r"))
    assert lf == crlf == lone_cr


# Splitting


def test_nested_headings() -> None:
    text = "# Work\n## Gears\n### Low\n## Breaks\n# Rest\n"
    assert [part.heading for part in split_document(text)] == [
        "Work",
        "Work > Gears",
        "Work > Gears > Low",
        "Work > Breaks",
        "Rest",
    ]


def test_skipped_level_closing_run_and_leading_spaces() -> None:
    text = "# Top\n### Deep ###\n   ## Indented\nText.\n"
    assert split_document(text) == (
        DocumentPart(("Top",), ""),
        DocumentPart(("Top", "Deep"), ""),
        DocumentPart(("Top", "Indented"), "Text."),
    )


def test_text_before_the_first_heading() -> None:
    assert split_document("\nIntro.\n\n# Example area\nBody.") == (
        DocumentPart((DOCUMENT_NAME,), "Intro."),
        DocumentPart(("Example area",), "Body."),
    )


def test_whitespace_before_the_first_heading_gives_no_part() -> None:
    assert split_document("  \n\t\n# Example area\n") == (
        DocumentPart(("Example area",), ""),
    )


def test_no_headings() -> None:
    text = "First line.\n\nSecond line."
    assert split_document(text) == (DocumentPart((DOCUMENT_NAME,), text),)


def test_part_text_keeps_inner_blank_lines_and_drops_outer_ones() -> None:
    assert split_document("# A\n\n\nOne.\n\n  Two.\n\n") == (
        DocumentPart(("A",), "One.\n\n  Two."),
    )


def test_repeated_headings_are_separate_parts() -> None:
    assert split_document("# A\nOne.\n# A\nTwo.") == (
        DocumentPart(("A",), "One."),
        DocumentPart(("A",), "Two."),
    )


def test_heading_keeps_inline_markdown() -> None:
    assert split_document("## **Bold** and `code`\n")[0].heading_path == (
        "**Bold** and `code`",
    )


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\u0085", "\x0c"])
def test_unicode_line_breaks_stay_inside_the_line(separator: str) -> None:
    text = f"# Example area\nbefore{separator}# Not a heading\n{separator}# Nor this"
    assert split_document(text) == (
        DocumentPart(
            ("Example area",),
            f"before{separator}# Not a heading\n{separator}# Nor this",
        ),
    )


@pytest.mark.parametrize("line", ["#", "#hashtag", "    # Indented code", "# #"])
def test_not_headings(line: str) -> None:
    text = f"# Example area\n{line}\nAfter."
    assert split_document(text) == (DocumentPart(("Example area",), f"{line}\nAfter."),)


@pytest.mark.parametrize("fence", ["```", "~~~", "````python"])
def test_headings_inside_a_fence_dont_split(fence: str) -> None:
    close = fence.rstrip("python")
    text = f"# A\n{fence}\n# Inside\n{close}\n# B\n"
    assert split_document(text) == (
        DocumentPart(("A",), f"{fence}\n# Inside\n{close}"),
        DocumentPart(("B",), ""),
    )


def test_shorter_fence_does_not_close_a_longer_one() -> None:
    text = "# A\n````\n```\n# Inside\n````\n# B"
    assert [part.heading for part in split_document(text)] == ["A", "B"]


def test_other_fence_character_does_not_close() -> None:
    text = "# A\n```\n~~~\n# Inside\n```\n# B"
    assert [part.heading for part in split_document(text)] == ["A", "B"]


def test_unclosed_fence_runs_to_the_end() -> None:
    text = "# A\n```\n# Inside\n## Also inside"
    assert split_document(text) == (
        DocumentPart(("A",), "```\n# Inside\n## Also inside"),
    )


@pytest.mark.parametrize(
    ("opener", "closer"),
    [
        ("- ```", "  ```"),
        ("* ~~~", "  ~~~"),
        ("+ ```python", "     ```"),
        ("1. ```", "   ```"),
        ("10) ~~~", "       ~~~"),
        ("  -   ```", "      ```"),
        ("-\t```", "    ```"),
        ("-\t```", "\t```"),
        ("- ```", "```"),
    ],
)
def test_list_item_fence_closes(opener: str, closer: str) -> None:
    text = f"# A\n{opener}\n# Inside\n{closer}\n# B\n# C"
    assert split_document(text) == (
        DocumentPart(("A",), f"{opener}\n# Inside\n{closer}"),
        DocumentPart(("B",), ""),
        DocumentPart(("C",), ""),
    )


@pytest.mark.parametrize(
    ("opener", "closer"),
    [
        ("   - ```", "        ```"),
        ("-    ```", "```"),
        ("123456789. ```", "```"),
        ("-\t```", "       ```"),
        ("- ```", "`````"),
        ("- ````", "````"),
        ("- ```", "``` \t"),
        ("- ~~~ `x`", "~~~"),
    ],
)
def test_list_item_fence_at_the_edge_of_a_rule_closes(opener: str, closer: str) -> None:
    text = f"# A\n{opener}\n# Inside\n{closer}\n# B"
    assert [part.heading for part in split_document(text)] == ["A", "B"]


@pytest.mark.parametrize(
    ("opener", "line"),
    [
        ("-\t```", "        ```"),
        ("- ````", "```"),
        ("- ~~~~", "~~~"),
        ("- ```", "```python"),
        ("- ```", "```\u00a0"),
        ("- ```", "\u00a0```"),
    ],
)
def test_line_that_does_not_close_a_list_item_fence(opener: str, line: str) -> None:
    text = f"# A\n{opener}\n{line}\n# Inside"
    assert [part.heading for part in split_document(text)] == ["A"]


@pytest.mark.parametrize(
    "line",
    [
        "    - ```",
        "\t- ```",
        "-     ```",
        "-```",
        "1234567890. ```",
        ". ```",
        "\u0661. ```",
        "- ``",
        "- ~~",
    ],
)
def test_line_that_does_not_open_a_list_item_fence(line: str) -> None:
    text = f"# A\n{line}\n# B"
    assert [part.heading for part in split_document(text)] == ["A", "B"]


def test_list_item_fence_does_not_loosen_a_later_ordinary_fence() -> None:
    text = "# A\n- ```\n  ```\n```\n    ```\n# Inside\n```\n# B"
    assert [part.heading for part in split_document(text)] == ["A", "B"]


def test_fence_indented_past_the_list_item_does_not_close() -> None:
    text = "# A\n- ```\n      ```\n# Inside\n  ```\n# B"
    assert [part.heading for part in split_document(text)] == ["A", "B"]


def test_unclosed_list_item_fence_runs_to_the_end() -> None:
    text = "# A\n- ```\n# Inside\n## Also inside"
    assert split_document(text) == (
        DocumentPart(("A",), "- ```\n# Inside\n## Also inside"),
    )


def test_inline_code_in_a_list_item_is_not_a_fence() -> None:
    text = "# A\n- ```code``` after\n# B"
    assert [part.heading for part in split_document(text)] == ["A", "B"]


def test_ordinary_fence_is_not_closed_by_a_line_indented_four_spaces() -> None:
    text = "# A\n```\n    ```\n# Inside\n```\n# B"
    assert [part.heading for part in split_document(text)] == ["A", "B"]


def test_ordinary_fence_is_not_closed_by_a_line_indented_with_a_tab() -> None:
    text = "# A\n```\n\t```\n# Inside\n```\n# B"
    assert [part.heading for part in split_document(text)] == ["A", "B"]


def test_only_headings() -> None:
    parts = split_document("# A\n## B\n")
    assert [part.text for part in parts] == ["", ""]


def test_same_text_gives_the_same_parts() -> None:
    text = SAMPLE.decode()
    assert split_document(text) == split_document(text)


def test_source_never_uses_splitlines() -> None:
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    assert not [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr == "splitlines"
    ]


# Closing # runs


# The pattern the splitter used before. Right, but quadratic on long runs.
_OLD_CLOSING_RUN = re.compile(r"(?:^|[ \t]+)#+[ \t]*$")


@pytest.mark.parametrize(
    ("content", "title"),
    [
        ("Title", "Title"),
        ("Title #", "Title"),
        ("Title ###   ", "Title"),
        ("Title   ##", "Title"),
        ("Title\t##\t", "Title"),
        ("Title \t ## \t ", "Title"),
        ("Title#", "Title#"),
        ("Title## ", "Title##"),
        ("Title # two", "Title # two"),
        ("Title # #", "Title #"),
        ("Title #\\#", "Title #\\#"),
        ("Title \\#", "Title \\#"),
        ("Title\u00a0#", "Title\u00a0#"),
        ("Title\u2028#", "Title\u2028#"),
        ("#", ""),
        ("### ", ""),
        ("## ##", "##"),
        ("#a", "#a"),
    ],
)
def test_closing_run_gives_the_same_title_as_before(content: str, title: str) -> None:
    assert _OLD_CLOSING_RUN.sub("", content).strip(" \t") == title
    (part,) = split_document(f"# {content}")
    if title:
        assert part == DocumentPart((title,), "")
    else:  # Nothing but # characters is an ordinary line, not a heading.
        assert part == DocumentPart((DOCUMENT_NAME,), f"# {content}")


def test_long_runs_in_a_heading_split_quickly() -> None:
    size = 1_000_000
    spaces, tabs, hashes = " " * size, "\t" * size, "#" * size
    cases = [
        (f"# a{spaces}#", "a"),
        (f"# a{tabs}#b", f"a{tabs}#b"),
        (f"# a{spaces}b", f"a{spaces}b"),
        (f"# {hashes}a", f"{hashes}a"),
    ]
    started = time.perf_counter()
    titles = [split_document(line)[0].heading_path for line, _ in cases]
    # The old pattern needed hours here, so this bound isn't a tight one.
    assert time.perf_counter() - started < 20
    # Compared outside the assert: a failure would print the whole titles.
    same = [got == (title,) for got, (_, title) in zip(titles, cases, strict=True)]
    assert same == [True] * len(cases)
