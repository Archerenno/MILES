"""Tests for the Apple Notes importer. Every value is invented."""

from datetime import datetime
from pathlib import Path

import pytest

from miles.extract import staging
from miles.extract.notes import (
    SKIP_MISSING_HEADER,
    NoteRecord,
    NotesDocument,
    import_notes,
    parse_line,
)
from synthetic_exports import LINE_SEP, NBSP, NNBSP, write_export
from synthetic_exports.notes import LAYOUTS, MARKERS, note_bytes, write_sample_notes

CREATED = datetime(2031, 6, 3, 19, 2)
MODIFIED = datetime(2031, 11, 14, 10, 15)

KINDS = {
    "⁃": "bullet",
    "•": "bullet",
    "–": "bullet",
    "-": "bullet",
    "✓": "check",
    "◦": "check",
    "1.": "numbered",
}


def import_files(folder: Path, files: dict[str, bytes]) -> NotesDocument:
    for name, data in files.items():
        write_export(folder, name, data)
    return import_notes(folder)


def import_one(folder: Path, data: bytes) -> NoteRecord:
    """Import ``data`` as the only file and expect a record and no warning."""
    document = import_files(folder, {"NotesExport.txt": data})
    assert document.skipped == []
    assert document.warnings == []
    (record,) = document.records
    return record


def entry(line: str) -> dict[str, object]:
    return parse_line(line).model_dump()


# --- Header ---


@pytest.mark.parametrize("space", [NNBSP, " "])
def test_header_fields_are_read(tmp_path: Path, space: str) -> None:
    data = note_bytes(
        "Example note", created=CREATED, modified=MODIFIED, body="Text", space=space
    )
    assert f"7:02{space}PM".encode() in data
    record = import_one(tmp_path, data)
    assert record.id == "NotesExport.txt"
    assert record.title == "Example note"
    assert record.folder == "Notes"
    assert record.created == "2031-06-03T19:02"
    assert record.modified == "2031-11-14T10:15"
    assert record.extra_headers == {}
    assert record.body == "Text"
    assert record.encoding_repaired is False


def test_other_headers_without_dates(tmp_path: Path) -> None:
    data = note_bytes(
        "Example", extra_headers={"Source": "a page", "created": "x"}, body="Text"
    )
    record = import_one(tmp_path, data)
    assert record.folder == "Notes"
    assert record.created is None
    assert record.modified is None
    # In file order, and labels match with their exact case.
    assert list(record.extra_headers.items()) == [
        ("Source", "a page"),
        ("created", "x"),
    ]
    assert record.body == "Text"


@pytest.mark.parametrize(
    "data",
    [
        b"# Example",
        b"# Example\n",
        b"# Example\n\n",
        b"# Example\nFolder: Notes",
        b"# Example\nFolder: Notes\n",
        b"# Example\nFolder: Notes\n\n",
    ],
)
def test_title_only_note_has_an_empty_body(tmp_path: Path, data: bytes) -> None:
    record = import_one(tmp_path, data)
    assert record.title == "Example"
    assert record.folder == ("Notes" if b"Folder" in data else None)
    assert record.body == ""
    assert record.lines == []


def test_same_title_gives_two_records(tmp_path: Path) -> None:
    document = import_files(
        tmp_path,
        {
            "NotesExport.txt": note_bytes("Example", body="One"),
            "NotesExport-2.txt": note_bytes("Example", body="Two"),
        },
    )
    assert [(r.id, r.title, r.body) for r in document.records] == [
        ("NotesExport.txt", "Example", "One"),
        ("NotesExport-2.txt", "Example", "Two"),
    ]


@pytest.mark.parametrize(
    "title", ["Example cut-off ti…", "", " Example  ", "# Example"]
)
def test_title_is_kept_as_written(tmp_path: Path, title: str) -> None:
    assert import_one(tmp_path, note_bytes(title)).title == title


def test_header_values_are_stripped(tmp_path: Path) -> None:
    record = import_one(tmp_path, b"# Example\nFolder:  Notes \nSource:\n\nText")
    assert record.folder == "Notes"
    assert record.extra_headers == {"Source": ""}


def test_blank_folder_is_not_null(tmp_path: Path) -> None:
    assert import_one(tmp_path, b"# Example\nFolder:\n\nText").folder == ""


@pytest.mark.parametrize("line", ["Created:", "Created: ", "Created:  "])
def test_blank_date_is_null_without_a_warning(tmp_path: Path, line: str) -> None:
    record = import_one(tmp_path, f"# Example\n{line}\n\nText".encode())
    assert record.created is None
    assert record.body == "Text"


def test_unparsed_dates_are_null_with_a_warning(tmp_path: Path) -> None:
    data = b"# Example\nModified: later\nCreated: tomorrow\n\nText"
    document = import_files(tmp_path, {"NotesExport.txt": data})
    (record,) = document.records
    assert (record.created, record.modified) == (None, None)
    assert record.extra_headers == {}
    assert [(w.code, w.file, w.detail) for w in document.warnings] == [
        (staging.WARN_DATE_UNPARSED, "NotesExport.txt", "Modified"),
        (staging.WARN_DATE_UNPARSED, "NotesExport.txt", "Created"),
    ]


def test_repeated_label_starts_the_body(tmp_path: Path) -> None:
    data = b"# Example\nFolder: Notes\nSource: a\nSource: b\nText"
    record = import_one(tmp_path, data)
    assert record.extra_headers == {"Source": "a"}
    assert record.body == "Source: b\nText"


def test_word_and_value_after_the_title_is_read_as_a_header(tmp_path: Path) -> None:
    # Hazard 31: without a blank line this can't be told apart from a header.
    record = import_one(tmp_path, b"# Example\nReminder: example text\nText")
    assert record.extra_headers == {"Reminder": "example text"}
    assert record.body == "Text"


@pytest.mark.parametrize("line", ["Folder:Notes", "Two words: x", "Item1: x", "Plain"])
def test_a_line_that_is_not_a_header_starts_the_body(tmp_path: Path, line: str) -> None:
    record = import_one(tmp_path, f"# Example\n{line}\nText".encode())
    assert record.folder is None
    assert record.extra_headers == {}
    assert record.body == f"{line}\nText"


# --- Body ---


@pytest.mark.parametrize(
    "body",
    [
        "Trailing spaces  \n  Leading spaces",
        f"Soft{LINE_SEP}break\nFixed{NBSP}space{NBSP}",
        "\nSpacer first\n\n\nSpacers between\n\t\nText",
        " \nWhitespace-only line first",
        "Folder: after the blank line",
        "# Looks like a title",
    ],
)
def test_body_is_verbatim(tmp_path: Path, body: str) -> None:
    record = import_one(tmp_path, note_bytes("Example", body=body))
    assert record.body == body
    assert len(record.lines) == body.count("\n") + 1


def test_one_final_newline_is_removed(tmp_path: Path) -> None:
    record = import_one(tmp_path, b"# Example\n\nText\n\n")
    assert record.body == "Text\n"
    assert [line.kind for line in record.lines] == ["text", "blank"]


def test_whitespace_only_line_after_the_header_is_kept(tmp_path: Path) -> None:
    record = import_one(tmp_path, b"# Example\nFolder: Notes\n \n\nText")
    assert record.body == " \n\nText"


# --- Lines view ---


@pytest.mark.parametrize(("leading", "gap"), LAYOUTS)
@pytest.mark.parametrize("marker", MARKERS)
def test_marker_in_each_layout(
    tmp_path: Path, marker: str, leading: str, gap: str
) -> None:
    line = f"{leading}{marker}{gap}Example item"
    record = import_one(tmp_path, note_bytes("Example", body=line))
    expected = {"kind": KINDS[marker], "marker": marker, "text": "Example item"}
    if KINDS[marker] == "check":
        expected["checked"] = marker == "✓"
    assert [item.model_dump() for item in record.lines] == [expected]
    assert record.body == line


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("   • Item ", {"kind": "bullet", "marker": "•", "text": "Item"}),
        ("•\t", {"kind": "bullet", "marker": "•", "text": ""}),
        ("\t12.\tItem", {"kind": "numbered", "marker": "12.", "text": "Item"}),
        (
            f"\t•\tSoft{LINE_SEP}break",
            {"kind": "bullet", "marker": "•", "text": f"Soft{LINE_SEP}break"},
        ),
    ],
)
def test_list_line_edge_cases(line: str, expected: dict[str, object]) -> None:
    assert entry(line) == expected


@pytest.mark.parametrize(
    "line",
    [
        "\t\t•\tItem",
        "\t •\tItem",
        "•",
        "•Item",
        f"•{NBSP}Item",
        "-5 degrees",
        "3.5 hours",
        "1) Item",
        "٣. Item",
        "Item • Item",
        f"Soft{LINE_SEP}• break",
    ],
)
def test_text_lines(line: str) -> None:
    assert entry(line) == {"kind": "text", "text": line.strip()}


def test_text_line_is_stripped() -> None:
    assert entry(f"  Text{NBSP}{LINE_SEP}") == {"kind": "text", "text": "Text"}


@pytest.mark.parametrize("line", ["", "   ", "\t", NBSP, LINE_SEP])
def test_blank_lines(line: str) -> None:
    assert entry(line) == {"kind": "blank", "text": ""}


# --- Encoding ---


def test_invalid_byte_is_repaired_and_flagged(tmp_path: Path) -> None:
    data = note_bytes(
        "Example", created=CREATED, body="\t⁃\tIt@s here\n\t✓\tDone"
    ).replace(b"@", b"\x92")
    document = import_files(tmp_path, {"NotesExport.txt": data})
    (record,) = document.records
    assert record.encoding_repaired is True
    assert record.created == "2031-06-03T19:02"
    assert [line.model_dump() for line in record.lines] == [
        {"kind": "bullet", "marker": "⁃", "text": "It\u2019s here"},
        {"kind": "check", "marker": "✓", "text": "Done", "checked": True},
    ]
    assert [(w.code, w.file, w.detail) for w in document.warnings] == [
        (staging.WARN_ENCODING_REPAIRED, "NotesExport.txt", "1")
    ]


def test_bom_and_crlf_make_no_difference(tmp_path: Path) -> None:
    def data(newline: str) -> bytes:
        return note_bytes(
            "Example", created=CREATED, body="Text \n\n\t•\tItem", newline=newline
        )

    plain = import_one(tmp_path / "plain", data("\n"))
    windows = import_one(tmp_path / "windows", b"\xef\xbb\xbf" + data("\r\n"))
    assert windows == plain


def test_encoding_warning_comes_before_date_warnings(tmp_path: Path) -> None:
    data = b"# Example\nCreated: \x92\n\nText"
    document = import_files(tmp_path, {"NotesExport.txt": data})
    assert [w.code for w in document.warnings] == [
        staging.WARN_ENCODING_REPAIRED,
        staging.WARN_DATE_UNPARSED,
    ]


# --- Files ---


def test_records_are_in_numeric_file_order(tmp_path: Path) -> None:
    names = [
        "NotesExport.txt",
        "NotesExport-2.txt",
        "NotesExport-3.txt",
        "NotesExport-10.txt",
        "NotesExport-11.txt",
    ]
    document = import_files(
        tmp_path, {name: note_bytes("Example") for name in sorted(names)}
    )
    assert [record.id for record in document.records] == names


def test_files_without_a_title_line_are_skipped(tmp_path: Path) -> None:
    document = import_files(
        tmp_path,
        {
            "NotesExport.txt": b"Folder: Notes\n\nText",
            "NotesExport-2.txt": b"",
            "NotesExport-3.txt": note_bytes("Example"),
            "NotesExport-4.txt": b"#Title\n",
            "NotesExport-5.txt": b"\n# Title \x92\n",
        },
    )
    assert [record.id for record in document.records] == ["NotesExport-3.txt"]
    assert [(s.file, s.reason) for s in document.skipped] == [
        (f"NotesExport{n}.txt", SKIP_MISSING_HEADER) for n in ("", "-2", "-4", "-5")
    ]
    assert SKIP_MISSING_HEADER == "missing_header"
    # A repair may be why the title line is missing, so it is still reported.
    assert [(w.code, w.file, w.detail) for w in document.warnings] == [
        (staging.WARN_ENCODING_REPAIRED, "NotesExport-5.txt", "1")
    ]


def test_missing_folder_fails_the_source(tmp_path: Path) -> None:
    with pytest.raises(staging.SourceFailed) as caught:
        import_notes(tmp_path / "absent")
    assert caught.value.reason == staging.REASON_FOLDER_MISSING


def test_folder_without_text_files_fails_the_source(tmp_path: Path) -> None:
    write_export(tmp_path, "Example.csv", b"a,b\n")
    with pytest.raises(staging.SourceFailed) as caught:
        import_notes(tmp_path)
    assert caught.value.reason == staging.REASON_NO_FILES


# --- Staging output ---

EXPECTED_JSON = """\
{
  "schema_version": 1,
  "source": "apple_notes",
  "records": [
    {
      "id": "NotesExport-2.txt",
      "title": "Example note",
      "folder": "Notes",
      "created": "2031-06-03T19:02",
      "modified": "2031-11-14T10:15",
      "extra_headers": {},
      "body": "Intro line\\n\\t⁃\\tFirst point\\n\\t✓\\tDone thing",
      "lines": [
        {
          "kind": "text",
          "text": "Intro line"
        },
        {
          "kind": "bullet",
          "marker": "⁃",
          "text": "First point"
        },
        {
          "kind": "check",
          "marker": "✓",
          "text": "Done thing",
          "checked": true
        }
      ],
      "encoding_repaired": false
    }
  ],
  "skipped": [],
  "warnings": []
}
"""


def test_staging_json_is_exact(tmp_path: Path) -> None:
    data = note_bytes(
        "Example note",
        created=CREATED,
        modified=MODIFIED,
        body="Intro line\n\t⁃\tFirst point\n\t✓\tDone thing",
    )
    document = import_files(tmp_path, {"NotesExport-2.txt": data})
    assert staging.to_json_bytes(document) == EXPECTED_JSON.encode("utf-8")


def test_import_is_repeatable_and_changes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "notes"
    write_sample_notes(folder)
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    first = staging.to_json_bytes(import_notes(folder))
    second = staging.to_json_bytes(import_notes(folder))
    assert first == second
    assert {path.name: path.read_bytes() for path in folder.iterdir()} == before
    assert [path.name for path in tmp_path.iterdir()] == ["notes"]
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", "")


def test_sample_notes_import_cleanly(tmp_path: Path) -> None:
    paths = write_sample_notes(tmp_path / "notes")
    assert all(path.parent == tmp_path / "notes" for path in paths)
    document = import_notes(tmp_path / "notes")
    assert document.skipped == []
    assert [w.code for w in document.warnings] == [staging.WARN_ENCODING_REPAIRED]
    numbers = ["", *(f"-{n}" for n in (2, 3, 4, 5, 7, 8, 9, 10))]
    assert [record.id for record in document.records] == [
        "Example sheet.txt",
        *(f"NotesExport{number}.txt" for number in numbers),
    ]
    kinds = {line.kind for record in document.records for line in record.lines}
    assert kinds == {"text", "bullet", "check", "numbered", "blank"}
