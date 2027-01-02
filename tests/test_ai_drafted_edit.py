"""Parsing and checking a drafted edit. Every document and reply is invented."""

import ast
from pathlib import Path

import pytest

from miles.ai import drafted_edit
from miles.ai.drafted_edit import (
    Conflict,
    DraftedEdit,
    DraftFailure,
    SentSection,
    parse_drafted_edit,
)
from miles.ai.editable import read_document, replace_lines, sections, text_to_lines

DOC = (
    b"# Study\n"  # 1
    b"\n"  # 2
    b"Read ten pages.\n"  # 3
    b"Write notes.\n"  # 4
    b"\n"  # 5
    b"# Sleep\n"  # 6
    b"Lights out at ten.\n"  # 7
    b"No phone in bed.\n"  # 8
)


def _sent(*documents: bytes) -> dict[int, SentSection]:
    """Every section of every document, numbered from 1."""
    found = [
        SentSection(f"doc{n}.md", f"Document {n}", document, section)
        for n, document in enumerate(map(read_document, documents or (DOC,)), 1)
        for section in sections(document, f"Document {n}")
    ]
    return dict(enumerate(found, 1))


def _reply(number: int, find: list[str], replace: list[str], *more: str) -> str:
    return "\n".join(
        [f"SECTION: {number}", "FIND:", *find, "REPLACE:", *replace, *more]
    )


def _draft(reply: str, sent: dict[int, SentSection] | None = None) -> DraftedEdit:
    result = parse_drafted_edit(reply, sent or _sent())
    assert isinstance(result, DraftedEdit)
    return result


def _applied(data: bytes, draft: DraftedEdit) -> bytes:
    return replace_lines(
        data,
        draft.start_line,
        draft.before_line_count,
        text_to_lines(draft.after_text),
    )


def _unusable(reply: str, sent: dict[int, SentSection] | None = None) -> None:
    assert parse_drafted_edit(reply, sent or _sent()) is DraftFailure.UNUSABLE


# A usable edit


def test_a_change_of_one_line() -> None:
    draft = _draft(_reply(1, ["Read ten pages."], ["Read twenty pages."]))
    assert draft == DraftedEdit(
        document_key="doc1.md",
        base_sha256=read_document(DOC).sha256,
        document_title="Document 1",
        heading_path=("Study",),
        start_line=3,
        before_line_count=1,
        before_text="Read ten pages.\n",
        after_text="Read twenty pages.\n",
        conflicts=(),
    )
    assert _applied(DOC, draft) == DOC.replace(b"ten pages", b"twenty pages")


def test_the_draft_is_of_the_named_section_of_its_own_document() -> None:
    other = b"# Food\nEat slowly.\n"
    sent = _sent(DOC, other)
    draft = _draft(_reply(3, ["Eat slowly."], ["Eat at the table."]), sent)
    assert (draft.document_key, draft.document_title) == ("doc2.md", "Document 2")
    assert draft.heading_path == ("Food",)
    assert draft.base_sha256 == read_document(other).sha256
    assert _applied(other, draft) == b"# Food\nEat at the table.\n"


def test_bom_and_crlf_are_kept_and_only_the_range_changes() -> None:
    data = b"\xef\xbb\xbf# A\r\none\r\ntwo\r\nthree"
    draft = _draft(_reply(1, ["two"], ["2", "2b"]), _sent(data))
    assert draft.start_line == 3
    assert _applied(data, draft) == b"\xef\xbb\xbf# A\r\none\r\n2\r\n2b\r\nthree"


@pytest.mark.parametrize("ending", ["\r\n", "\r", "\n"])
def test_the_replys_line_endings_are_ignored(ending: str) -> None:
    reply = _reply(1, ["Write notes."], ["Write a summary."]) + "\n"
    draft = _draft(reply.replace("\n", ending))
    assert draft.after_text == "Write a summary.\n"
    assert draft.start_line == 4


def test_equal_lines_at_both_ends_are_trimmed() -> None:
    find = ["", "Read ten pages.", "Write notes."]
    draft = _draft(_reply(1, find, ["", "Read two pages.", "Write notes."]))
    assert (draft.start_line, draft.before_line_count) == (3, 1)
    assert draft.before_text == "Read ten pages.\n"
    assert draft.after_text == "Read two pages.\n"


@pytest.mark.parametrize(
    ("find", "replace", "start", "added", "expected"),
    [
        # After a line in the middle, before one, and at both edges of a section.
        (["Read ten pages."], ["Read ten pages.", "New."], 4, "New.\n", 3),
        (["Write notes."], ["New.", "Write notes."], 4, "New.\n", 3),
        (["# Study"], ["# Study", "New."], 2, "New.\n", 1),
        (["No phone in bed."], ["No phone in bed.", "New."], 9, "New.\n", 8),
    ],
)
def test_an_addition_has_an_empty_before_and_a_position(
    find: list[str], replace: list[str], start: int, added: str, expected: int
) -> None:
    number = 2 if expected == 8 else 1
    draft = _draft(_reply(number, find, replace))
    assert (draft.start_line, draft.before_line_count) == (start, 0)
    assert (draft.before_text, draft.after_text) == ("", added)
    lines = DOC.splitlines(keepends=True)
    lines.insert(expected, b"New.\n")
    assert _applied(DOC, draft) == b"".join(lines)


def test_repeating_a_line_is_an_addition_of_one() -> None:
    draft = _draft(_reply(1, ["Write notes."], ["Write notes.", "Write notes."]))
    assert (draft.start_line, draft.before_line_count) == (5, 0)
    assert draft.after_text == "Write notes.\n"


@pytest.mark.parametrize(
    ("number", "find", "replace", "start", "removed"),
    [
        (1, ["Read ten pages.", "Write notes."], ["Write notes."], 3, 3),
        (1, ["# Study"], [], 1, 1),
        (2, ["No phone in bed."], [], 8, 8),
    ],
)
def test_a_removal(
    number: int, find: list[str], replace: list[str], start: int, removed: int
) -> None:
    draft = _draft(_reply(number, find, replace))
    assert (draft.start_line, draft.before_line_count) == (start, 1)
    assert draft.after_text == ""
    lines = DOC.splitlines(keepends=True)
    del lines[removed - 1]
    assert _applied(DOC, draft) == b"".join(lines)


def test_a_blank_line_is_a_line() -> None:
    draft = _draft(_reply(1, ["Write notes.", ""], ["Write notes."]))
    assert (draft.start_line, draft.before_text, draft.after_text) == (5, "\n", "")


def test_a_heading_can_be_changed() -> None:
    draft = _draft(_reply(2, ["# Sleep"], ["# Rest"]))
    assert draft.start_line == 6
    assert draft.heading_path == ("Sleep",)


def test_repeated_headings_are_told_apart_by_number() -> None:
    data = b"# Day\nRule.\n# Day\nRule.\n"
    sent = _sent(data)
    assert _draft(_reply(1, ["Rule."], ["One."]), sent).start_line == 2
    second = _draft(_reply(2, ["Rule."], ["Two."]), sent)
    assert second.start_line == 4
    assert _applied(data, second) == b"# Day\nRule.\n# Day\nTwo.\n"


# FIND


@pytest.mark.parametrize(
    "find",
    [
        ["Read 10 pages."],  # Paraphrased.
        ["Read ten pages. "],  # A trailing space.
        ["read ten pages."],
        ["- Read ten pages."],  # A list marker that isn't there.
        ["Read ten"],  # Part of a line.
        ["Write notes.", "Read ten pages."],  # The wrong order.
        ["Read ten pages.", "", "Write notes."],
        ["Lights out at ten."],  # Another section's line.
        ["Write notes.", "", "# Sleep"],  # Runs past the section.
    ],
)
def test_find_that_matches_nothing(find: list[str]) -> None:
    _unusable(_reply(1, find, ["New."]))


@pytest.mark.parametrize(
    ("data", "find"),
    [
        (b"# A\nsame\nother\nsame\n", ["same"]),
        (b"# A\nx\nx\nx\n", ["x", "x"]),  # The two matches overlap.
    ],
)
def test_find_that_matches_twice(data: bytes, find: list[str]) -> None:
    _unusable(_reply(1, find, ["New."]), _sent(data))


def test_a_duplicated_line_is_usable_with_enough_context() -> None:
    data = b"# A\nsame\nother\nsame\n"
    draft = _draft(_reply(1, ["other", "same"], ["other", "new"]), _sent(data))
    assert draft.start_line == 4


def test_no_difference() -> None:
    _unusable(_reply(1, ["Write notes."], ["Write notes."]))


def test_a_change_that_cannot_be_written() -> None:
    _unusable(_reply(1, ["Write notes."], ["bad \ud800"]))
    # Removing the line would merge the CR and the blank LF line into one ending.
    _unusable(_reply(1, ["x"], []), _sent(b"# A\rx\n\ny\n"))


# Shapes


@pytest.mark.parametrize("reply", ["NONE", "NONE\n", " NONE \r\n", "\nNONE\n"])
def test_none_means_no_section_fits(reply: str) -> None:
    assert parse_drafted_edit(reply, _sent()) is DraftFailure.NO_SECTION


GOOD = "SECTION: 1\nFIND:\nWrite notes.\nREPLACE:\nWrite more."


def test_the_good_reply_that_the_malformed_ones_vary() -> None:
    assert _draft(GOOD).after_text == "Write more.\n"


@pytest.mark.parametrize(
    "reply",
    [
        "",
        "\n",
        "none",
        "NONE.",
        "NONE\nCONFLICT: 1 | Write notes.",
        "Sorry, I can't help with that.",
        "Here is the edit.\n" + GOOD,
        "```\n" + GOOD + "\n```",
        GOOD.replace("SECTION: 1\n", ""),
        GOOD.replace("SECTION: 1", "SECTION:"),
        GOOD.replace("SECTION: 1", "SECTION: one"),
        GOOD.replace("SECTION: 1", "SECTION: 1 and 2"),
        GOOD.replace("SECTION: 1", "SECTION: -1"),
        GOOD.replace("SECTION: 1", "SECTION: 0"),
        GOOD.replace("SECTION: 1", "SECTION: 9"),
        GOOD.replace("SECTION: 1", "SECTION: " + "9" * 5000),
        GOOD.replace("FIND:\n", ""),
        GOOD.replace("FIND:", "FIND: Write notes."),
        GOOD.replace("Write notes.\n", ""),  # Nothing to find.
        "SECTION: 1\nFIND:\nWrite notes.",  # No REPLACE.
        "SECTION: 1\nFIND:",
        GOOD.replace("REPLACE:", "REPLACE: Write more."),
        GOOD + "\nREPLACE:\nWrite less.",
        GOOD + "\nFIND:\nRead ten pages.\nREPLACE:\nRead.",
        GOOD + "\nFIND:",
        GOOD + "\nSECTION: 2",
        GOOD + "\nCONFLICT:",
        GOOD + "\nCONFLICT: 2",
        GOOD + "\nCONFLICT: 2 |",
        GOOD + "\nCONFLICT: 2 |  ",
        GOOD + "\n  CONFLICT: 2 | Lights out at ten.",
        GOOD + "\nCONFLICT: two | Lights out at ten.",
        GOOD + "\nCONFLICT: 2 | Lights out at ten.\nThat is all.",
        GOOD + "\nCONFLICT: " + "9" * 5000 + " | x",
    ],
)
def test_a_malformed_reply(reply: str) -> None:
    _unusable(reply)


# Document lines that look like the format


@pytest.mark.parametrize(
    "line",
    [
        "REPLACE:",
        "REPLACE: ",
        "  REPLACE:",
        "FIND:",
        "SECTION: 2",
        "CONFLICT: 1 | x",
        " CONFLICT:",
    ],
)
@pytest.mark.parametrize(
    ("find", "replace"),
    [
        (["keep", "{line}", "old"], ["keep", "{line}", "new"]),
        # The reply lost its own REPLACE, so the document's would split it.
        (["keep", "{line}", "old"], None),
        # The line is nowhere in the reply's blocks.
        (["old"], ["new"]),
    ],
)
def test_a_section_with_a_keyword_line_is_never_edited(
    line: str, find: list[str], replace: list[str] | None
) -> None:
    sent = _sent(f"# A\nkeep\n{line}\nold\n".encode())
    text = "\n".join(
        ["SECTION: 1", "FIND:", *find]
        + ([] if replace is None else ["REPLACE:", *replace])
    ).replace("{line}", line)
    _unusable(text, sent)


def test_keywords_inside_a_line_are_ordinary_text() -> None:
    data = b"# A\nREPLACE: the mat.\nsay FIND: it\n"
    sent = _sent(data)
    draft = _draft(_reply(1, ["say FIND: it"], ["say it"]), sent)
    assert draft.start_line == 3


def test_a_keyword_line_elsewhere_does_not_block_a_section() -> None:
    sent = _sent(b"# A\nREPLACE:\n# B\nold\n")
    assert _draft(_reply(2, ["old"], ["new"]), sent).start_line == 4


# Conflicts


def test_conflicts_keep_their_section_and_whether_the_line_was_found() -> None:
    sent = _sent(DOC, b"# Food\nEat slowly.\n")
    draft = _draft(
        _reply(
            1,
            ["Write notes."],
            ["Write more."],
            "CONFLICT: 2 | Lights out at ten.",
            "",
            "CONFLICT: 3 | Eat quickly.",
            "CONFLICT: 9 | Lights out at ten.",
            "CONFLICT: 1 | Lights out at ten.",
            "",
        ),
        sent,
    )
    assert draft.after_text == "Write more.\n"
    assert draft.conflicts == (
        Conflict("Document 1", ("Sleep",), "Lights out at ten.", True),
        Conflict("Document 2", ("Food",), "Eat quickly.", False),
        Conflict("Document 1", ("Study",), "Lights out at ten.", False),
    )


def test_a_quoted_line_keeps_its_own_spacing_and_bars() -> None:
    data = b"# A\nold\n  - a | b\n"
    draft = _draft(_reply(1, ["old"], ["new"], "CONFLICT: 1 |   - a | b"), _sent(data))
    assert draft.conflicts == (Conflict("Document 1", ("A",), "  - a | b", True),)


def test_a_blank_line_before_a_conflict_belongs_to_the_replacement() -> None:
    reply = _reply(1, ["Write notes."], ["Write more.", ""], "CONFLICT: 2 | x")
    assert _draft(reply).after_text == "Write more.\n\n"


# Privacy


def test_no_repr_holds_reply_or_document_text() -> None:
    sent = _sent(b"# Secretheading\nsecretold\n")
    reply = _reply(1, ["secretold"], ["secretnew"], "CONFLICT: 1 | secretrule")
    draft = _draft(reply, sent)
    shown = repr((draft, draft.conflicts, sent))
    for word in ("Secret", "secret", "doc1.md", "Document 1"):
        assert word not in shown


def test_the_module_is_pure() -> None:
    source = Path(drafted_edit.__file__).read_text(encoding="utf-8")
    imported = {
        name
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Import | ast.ImportFrom)
        for name in (
            [node.module]
            if isinstance(node, ast.ImportFrom)
            else [alias.name for alias in node.names]
        )
    }
    assert imported == {
        "re",
        "collections.abc",
        "dataclasses",
        "enum",
        "miles.ai.editable",
    }
