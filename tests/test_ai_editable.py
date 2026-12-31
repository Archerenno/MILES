"""The lossless document model and the line-range edit.

Every document here is invented.
"""

import ast
import hashlib
import traceback
from pathlib import Path

import pytest

from miles.ai import editable
from miles.ai.documents import split_document
from miles.ai.editable import (
    EditError,
    Line,
    Section,
    lines_to_text,
    read_document,
    replace_lines,
    sections,
    text_to_lines,
)

BOM = b"\xef\xbb\xbf"
TITLE = "Example document"


def _lines(data: bytes) -> list[tuple[str, str]]:
    return [(line.text, line.ending) for line in read_document(data).lines]


def _ranges(data: bytes) -> list[tuple[tuple[str, ...], str, int, int]]:
    return [
        (s.heading_path, s.title, s.first_line, s.last_line)
        for s in sections(read_document(data), TITLE)
    ]


# The model


def test_bytes_hash_bom_and_endings_are_kept() -> None:
    data = BOM + b"one\r\ntwo\nthree\rfour"
    document = read_document(data)
    assert document.data == data
    assert document.sha256 == hashlib.sha256(data).hexdigest()
    assert document.has_bom
    assert document.editable
    assert _lines(data) == [
        ("one", "\r\n"),
        ("two", "\n"),
        ("three", "\r"),
        ("four", ""),
    ]


@pytest.mark.parametrize(
    ("data", "lines"),
    [
        (b"", []),
        (BOM, []),
        (b"\n", [("", "\n")]),
        (b"a\n\n", [("a", "\n"), ("", "\n")]),
        (b"a\r\n", [("a", "\r\n")]),
        ("a\u2028b\x0cc\n".encode(), [("a\u2028b\x0cc", "\n")]),
    ],
)
def test_lines(data: bytes, lines: list[tuple[str, str]]) -> None:
    assert _lines(data) == lines


def test_no_bom() -> None:
    assert not read_document(b"a\n").has_bom


@pytest.mark.parametrize("data", [b"# A\nbad \xff byte\n", BOM + b"cut \xe2\x82"])
def test_invalid_utf8_is_not_editable(data: bytes) -> None:
    document = read_document(data)
    assert not document.editable
    assert document.data == data
    assert document.sha256 == hashlib.sha256(data).hexdigest()
    assert document.has_bom == data.startswith(BOM)
    assert document.lines == ()
    assert sections(document, TITLE) == ()
    with pytest.raises(EditError):
        replace_lines(data, 1, 1, ["new"])


# Sections


def test_sections_with_a_preamble_and_nesting() -> None:
    data = BOM + b"Intro.\r\n\r\n# Work\r\ntext\r\n## Gears ##\r\nlow\r\n\r\n# Rest"
    assert _ranges(data) == [
        ((TITLE,), TITLE, 1, 2),
        (("Work",), "Work", 3, 4),
        (("Work", "Gears"), "Gears", 5, 7),
        (("Rest",), "Rest", 8, 8),
    ]


def test_heading_on_the_first_line_after_a_bom() -> None:
    assert _ranges(BOM + b"# A\nx\n") == [(("A",), "A", 1, 2)]


def test_blank_text_before_the_first_heading_is_no_section() -> None:
    assert _ranges(b"\n  \n# A\n") == [(("A",), "A", 3, 3)]


def test_no_headings() -> None:
    assert _ranges(b"one\n\ntwo\n") == [((TITLE,), TITLE, 1, 3)]


@pytest.mark.parametrize("data", [b"", b"\n \n"])
def test_blank_document_has_no_sections(data: bytes) -> None:
    assert _ranges(data) == []


def test_repeated_headings_stay_separate() -> None:
    assert _ranges(b"# A\none\n# A\ntwo\n") == [
        (("A",), "A", 1, 2),
        (("A",), "A", 3, 4),
    ]


@pytest.mark.parametrize(
    ("opener", "closer"), [("```", "```"), ("~~~", "~~~"), ("- ```", "  ```")]
)
def test_headings_in_code_fences_dont_split(opener: str, closer: str) -> None:
    data = f"# A\r\n{opener}\r\n# Inside\r\n{closer}\r\n# B\r\n".encode()
    assert _ranges(data) == [(("A",), "A", 1, 4), (("B",), "B", 5, 5)]


@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"])
def test_sections_match_split_document(ending: str) -> None:
    text = "Intro\n# A\n```\n# no\n```\n## B\n\n# A\nlast"
    found = sections(
        read_document(text.replace("\n", ending).encode()), "Active system"
    )
    assert [s.heading_path for s in found] == [
        part.heading_path for part in split_document(text)
    ]


# The edit

SAMPLE = BOM + b"# A\r\none\r\ntwo\r\n\r\n# B\r\nthree\r\n"


def test_replacing_changes_only_the_range() -> None:
    assert replace_lines(SAMPLE, 3, 1, ["2", "2b"]) == (
        BOM + b"# A\r\none\r\n2\r\n2b\r\n\r\n# B\r\nthree\r\n"
    )


def test_an_empty_range_inserts() -> None:
    assert replace_lines(SAMPLE, 3, 0, ["new"]) == (
        BOM + b"# A\r\none\r\nnew\r\ntwo\r\n\r\n# B\r\nthree\r\n"
    )


def test_an_empty_replacement_removes() -> None:
    assert replace_lines(SAMPLE, 2, 2, []) == BOM + b"# A\r\n\r\n# B\r\nthree\r\n"


def test_nothing_to_change() -> None:
    for data in (SAMPLE, b"a\nb", b""):
        assert replace_lines(data, 1, 0, []) == data


def test_replacing_lines_with_themselves_gives_the_same_bytes() -> None:
    data = BOM + b"a\r\nb\nc"
    assert replace_lines(data, 3, 1, ["c"]) == data
    assert replace_lines(data, 2, 1, ["b"]) == BOM + b"a\r\nb\r\nc"


@pytest.mark.parametrize(
    ("data", "start", "count", "expected"),
    [
        # The line just before the edit wins over the file's first ending.
        (b"a\nb\r\nc\n", 3, 1, b"a\nb\r\nX\r\n"),
        (b"a\r\nb\nc\r\n", 3, 1, b"a\r\nb\nX\n"),
        (b"a\rb\n", 2, 1, b"a\rX\r"),
        # At the start there is no line before, so the file's first ending.
        (b"a\r\nb\n", 1, 1, b"X\r\nb\n"),
        (b"a\r\nb\n", 1, 0, b"X\r\na\r\nb\n"),
    ],
)
def test_ending_of_new_lines(
    data: bytes, start: int, count: int, expected: bytes
) -> None:
    assert replace_lines(data, start, count, ["X"]) == expected


def test_a_file_with_no_ending_gets_lf() -> None:
    assert replace_lines(b"a", 1, 0, ["X"]) == b"X\na"
    assert replace_lines(b"a", 2, 0, ["X"]) == b"a\nX"
    assert replace_lines(b"", 1, 0, ["X", "Y"]) == b"X\nY"


@pytest.mark.parametrize(
    ("start", "count", "new", "expected"),
    [
        (1, 1, ["X"], b"X\r\nb\r\nc\r\n"),
        (1, 0, ["X"], b"X\r\na\r\nb\r\nc\r\n"),
        (1, 1, [], b"b\r\nc\r\n"),
        (3, 1, ["X"], b"a\r\nb\r\nX\r\n"),
        (4, 0, ["X"], b"a\r\nb\r\nc\r\nX\r\n"),
        (3, 1, [], b"a\r\nb\r\n"),
        (1, 3, [], b""),
    ],
)
def test_start_and_end_with_a_final_newline(
    start: int, count: int, new: list[str], expected: bytes
) -> None:
    assert replace_lines(b"a\r\nb\r\nc\r\n", start, count, new) == expected


@pytest.mark.parametrize(
    ("start", "count", "new", "expected"),
    [
        (1, 1, ["X"], b"X\r\nb\r\nc"),
        (1, 1, [], b"b\r\nc"),
        (3, 1, ["X"], b"a\r\nb\r\nX"),
        (3, 1, ["X", "Y"], b"a\r\nb\r\nX\r\nY"),
        (4, 0, ["X"], b"a\r\nb\r\nc\r\nX"),
        (3, 1, [], b"a\r\nb"),
        (2, 2, [], b"a"),
        (1, 3, [], b""),
    ],
)
def test_start_and_end_without_a_final_newline(
    start: int, count: int, new: list[str], expected: bytes
) -> None:
    assert replace_lines(b"a\r\nb\r\nc", start, count, new) == expected


@pytest.mark.parametrize(
    ("data", "start", "count", "new", "expected"),
    [
        (b"a\nb", 2, 1, [""], b"a\n\n"),
        (b"a\nb", 3, 0, [""], b"a\nb\n\n"),
        (b"a\n\nb", 3, 1, [], b"a\n\n"),
    ],
)
def test_a_blank_last_line_keeps_its_ending(
    data: bytes, start: int, count: int, new: list[str], expected: bytes
) -> None:
    assert replace_lines(data, start, count, new) == expected


@pytest.mark.parametrize(
    ("start", "count"), [(0, 1), (-1, 0), (1, -1), (1, 3), (3, 1), (4, 0)]
)
def test_range_outside_the_document(start: int, count: int) -> None:
    with pytest.raises(EditError, match="outside"):
        replace_lines(b"a\nb\n", start, count, ["X"])


@pytest.mark.parametrize(
    ("data", "start", "count", "new"),
    [
        (b"a\n", 1, 1, ["ZQsecret\nmore"]),
        (b"a\n", 1, 1, ["ZQsecret\r"]),
        (b"a\n", 1, 1, ["ZQsecret \udcff"]),
        # A BOM would appear from nowhere.
        (b"a\n", 1, 1, ["\ufeffZQsecret"]),
        # The lone CR and the blank LF line would read as one CRLF.
        (b"ZQsecret\rb\n\n", 2, 1, []),
        (b"ZQsecret\r\n\r\xff", 1, 1, ["x"]),
    ],
)
def test_refused_edits_hold_no_text(
    data: bytes, start: int, count: int, new: list[str]
) -> None:
    with pytest.raises(EditError) as caught:
        replace_lines(data, start, count, new)
    shown = "".join(traceback.format_exception(caught.value))
    message = f"{caught.value!r} {caught.value.args}"
    assert "ZQsecret" not in message
    assert "UnicodeEncodeError" not in shown
    assert caught.value.__context__ is None


def test_no_repr_holds_text() -> None:
    document = read_document(b"# ZQhead\nZQbody\n")
    found = sections(document, "ZQtitle")
    shown = repr((document, document.lines, found, read_document(b"ZQbad\xff")))
    assert "ZQ" not in shown
    assert isinstance(document.lines[0], Line)
    assert isinstance(found[0], Section)


# Lines and stored text


@pytest.mark.parametrize(
    ("lines", "text"),
    [
        ((), ""),
        (("",), "\n"),
        (("a",), "a\n"),
        (("a", ""), "a\n\n"),
        (("", ""), "\n\n"),
        (("a", "b"), "a\nb\n"),
    ],
)
def test_lines_and_text_round_trip(lines: tuple[str, ...], text: str) -> None:
    assert lines_to_text(lines) == text
    assert text_to_lines(text) == lines


@pytest.mark.parametrize(
    ("text", "lines"),
    [
        ("a", ("a",)),
        ("a\nb", ("a", "b")),
        ("a\r\nb\r\n", ("a", "b")),
        ("a\rb", ("a", "b")),
        ("\r\n", ("",)),
        ("a\u2028b", ("a\u2028b",)),
    ],
)
def test_an_owners_text(text: str, lines: tuple[str, ...]) -> None:
    assert text_to_lines(text) == lines


def test_source_never_uses_splitlines() -> None:
    tree = ast.parse(Path(editable.__file__).read_text(encoding="utf-8"))
    assert not [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr == "splitlines"
    ]
