"""Tests for ``miles.extract.checklist``. All values are invented."""

import csv
import json
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pytest

from miles.extract import checklist, staging
from miles.extract.checklist import (
    ChecklistCourse,
    ChecklistDocument,
    ChecklistItem,
    ChecklistMark,
    _assign_dates,
    import_checklist,
)
from miles.extract.staging import SourceFailed, StagingWarning, to_json_bytes
from synthetic_exports import NBSP, write_export
from synthetic_exports.checklist import (
    DUPLICATE_WEEK,
    WRONG_WEEK,
    checklist_csv,
    checklist_name,
    example_rows,
    suspect_rows,
    write_checklists,
)

NAME = checklist_name("31S2")


def _import_bytes(folder: Path, data: bytes, code: str = "31S2") -> ChecklistDocument:
    write_export(folder, checklist_name(code), data)
    return import_checklist(folder)


def _import_rows(
    folder: Path, rows: Sequence[Sequence[str]], code: str = "31S2"
) -> ChecklistDocument:
    return _import_bytes(folder, checklist_csv(rows), code)


def _failure(folder: Path) -> str:
    with pytest.raises(SourceFailed) as caught:
        import_checklist(folder)
    return caught.value.reason


def _codes(document: ChecklistDocument) -> list[str | None]:
    return [course.code for course in document.courses]


def _sections(course: ChecklistCourse) -> list[tuple[str, str | None]]:
    return [(item.label, item.section) for item in course.items]


def _warning(code: str, detail: str = "", file: str = NAME) -> StagingWarning:
    return StagingWarning(code=code, file=file, detail=detail)


def _invalid_csv() -> bytes:
    return b"x" * (csv.field_size_limit() + 1)


# File choice


def test_only_the_latest_file_is_read_or_mentioned(tmp_path: Path) -> None:
    for code, title in (("30S2", "Older"), ("31S1", "Earlier")):
        write_export(tmp_path, checklist_name(code, title=title), _invalid_csv())
    document = _import_rows(tmp_path, example_rows())
    assert document.source_file == NAME
    assert (document.semester, document.year) == ("31S2", 2031)
    assert document.warnings == []
    dumped = to_json_bytes(document).decode()
    for absent in ("Older", "Earlier", "30S2", "31S1"):
        assert absent not in dumped


@pytest.mark.parametrize(("lower", "higher"), [("29S2", "30S1"), ("30S1", "30S2")])
def test_codes_compare_by_year_then_semester(
    tmp_path: Path, lower: str, higher: str
) -> None:
    write_export(tmp_path, checklist_name(lower, title="Zebra"), _invalid_csv())
    assert _import_rows(tmp_path, example_rows(), higher).semester == higher


@pytest.mark.parametrize(
    "stem",
    [
        "Example",
        "Example - 32s1",
        "Example - 32S3",
        "Example - 132S1",
        "Example -  32S1",
        "Example - 32S1 draft",
        "Example-32S1",
        "Example - ٣٢S1",
    ],
)
def test_a_file_without_a_code_is_ignored_with_a_warning(
    tmp_path: Path, stem: str
) -> None:
    write_export(tmp_path, f"{stem}.csv", _invalid_csv())
    document = _import_rows(tmp_path, example_rows())
    assert document.semester == "31S2"
    assert document.warnings == [
        _warning(checklist.WARN_NO_SEMESTER_CODE, file=f"{stem}.csv")
    ]


@pytest.mark.parametrize(
    "name", ["31S2.csv", "31S2 - Example.csv", "Example - 31S2 - 30S1.CSV"]
)
def test_the_first_part_that_is_a_code_counts(tmp_path: Path, name: str) -> None:
    write_export(tmp_path, name, checklist_csv(example_rows()))
    document = import_checklist(tmp_path)
    assert (document.source_file, document.semester) == (name, "31S2")


def test_missing_folder_and_no_csv_fail(tmp_path: Path) -> None:
    assert _failure(tmp_path / "missing") == staging.REASON_FOLDER_MISSING
    write_export(tmp_path, "Example - 31S2.txt", b"")
    assert _failure(tmp_path) == staging.REASON_NO_FILES


def test_no_coded_file_fails(tmp_path: Path) -> None:
    write_export(tmp_path, "Example.csv", checklist_csv(example_rows()))
    assert _failure(tmp_path) == "no file with a semester code"


def test_a_tie_fails_only_on_the_latest_code(tmp_path: Path) -> None:
    data = checklist_csv(example_rows())
    for tab in ("One", "Two"):
        write_export(tmp_path, checklist_name("30S1", tab=tab), data)
    assert _failure(tmp_path) == "two files share the latest semester code"
    assert _import_bytes(tmp_path, data).semester == "31S2"


# Reading


def test_newlines_and_bom_make_no_difference(tmp_path: Path) -> None:
    rows = example_rows()
    expected = _import_rows(tmp_path, rows)
    assert len(expected.courses) == 3
    for data in (
        checklist_csv(rows, final_newline=True),
        checklist_csv(rows, newline="\n"),
        b"\xef\xbb\xbf" + checklist_csv(rows),
    ):
        assert _import_bytes(tmp_path, data) == expected


def test_short_rows_are_padded(tmp_path: Path) -> None:
    data = b" ,4/8\r\nGeneral item,TRUE,FALSE\r\n\r\nABCD123\r\nExample reading"
    document = _import_bytes(tmp_path, data)
    assert _codes(document) == [None, "ABCD123"]
    assert [(c.col, c.heading) for c in document.columns] == [(1, "4/8"), (2, "")]
    assert document.courses[1].items[0].marks == []


def test_empty_file_fails(tmp_path: Path) -> None:
    write_export(tmp_path, NAME, b"")
    assert _failure(tmp_path) == "checklist file is empty"


def test_invalid_csv_fails(tmp_path: Path) -> None:
    write_export(tmp_path, NAME, _invalid_csv())
    assert _failure(tmp_path) == "checklist file is not valid CSV"


def test_invalid_bytes_are_repaired_with_a_warning(tmp_path: Path) -> None:
    document = _import_bytes(tmp_path, b" ,4/8\r\nExample\x92s item,TRUE")
    assert document.courses[0].items[0].label == "Example’s item"
    assert document.warnings == [_warning(staging.WARN_ENCODING_REPAIRED, "1")]


# A1


def test_blank_a1_puts_general_items_in_a_course_without_a_code(
    tmp_path: Path,
) -> None:
    document = _import_rows(tmp_path, example_rows())
    assert _codes(document) == [None, "ABCD123", "EFGH456"]
    assert _sections(document.courses[0]) == [
        ("General item", None),
        ("Another general item", None),
    ]


def test_coded_a1_is_the_first_course(tmp_path: Path) -> None:
    document = _import_rows(tmp_path, example_rows(a1=" WXYZ789 "))
    assert _codes(document) == ["WXYZ789", "EFGH456"]
    first = document.courses[0].items[0]
    assert (first.row, first.label, first.section) == (
        3,
        "Example reading",
        "Pre lecture",
    )


def test_blank_a1_then_a_spacer_gives_no_general_course(tmp_path: Path) -> None:
    rows = [["", "4/8"], ["", ""], ["ABCD123", ""], ["Example reading", "TRUE"]]
    assert _codes(_import_rows(tmp_path, rows)) == ["ABCD123"]


# Sections and course-level items


def _block(tmp_path: Path, labels: Sequence[str]) -> ChecklistCourse:
    """Import one course block with the given labels and no ticks."""
    rows = [["", "4/8"], ["", ""], ["ABCD123", ""], *([label, ""] for label in labels)]
    document = _import_rows(tmp_path, rows)
    assert _codes(document) == ["ABCD123"]
    assert document.warnings == []
    return document.courses[0]


def test_example_sections(tmp_path: Path) -> None:
    course = _import_rows(tmp_path, example_rows()).courses[1]
    assert _sections(course) == [
        ("Example reading", "Pre lecture"),
        ("Optional reading", "Pre lecture"),
        ("Example lecture", "Lecture"),
        ("Example review", "Post lecture"),
        ("Tutorial", None),
        ("Assignment 1", None),
        ("Test", None),
    ]
    assert course.items[-1].marks == []


@pytest.mark.parametrize(
    "label", ["Pre-Lecture", "POST  LECTURE", "lecture", f"Pre{NBSP}lecture"]
)
def test_section_names_are_matched_loosely_and_kept_as_written(
    tmp_path: Path, label: str
) -> None:
    course = _block(tmp_path, [f" {label} ", "Example reading"])
    assert _sections(course) == [("Example reading", label)]


@pytest.mark.parametrize(
    "label", ["Tutorial", "Assignment 2", "Test", "test2", "TEST  12", "Assignment-3"]
)
def test_course_level_item_ends_the_section_for_the_block(
    tmp_path: Path, label: str
) -> None:
    course = _block(
        tmp_path,
        ["Post lecture", "Example review", label, "Later item", "Lecture", "Last item"],
    )
    assert _sections(course) == [
        ("Example review", "Post lecture"),
        (label, None),
        ("Later item", None),
        ("Last item", None),
    ]
    assert course.items[1].marks == []


@pytest.mark.parametrize("label", ["Quiz", "Assignment 1 (draft)", "Testing", "Pre"])
def test_other_unticked_labels_are_items_of_the_section(
    tmp_path: Path, label: str
) -> None:
    course = _block(tmp_path, ["Lecture", label, "Example reading"])
    assert _sections(course) == [(label, "Lecture"), ("Example reading", "Lecture")]


def test_first_labelled_row_after_a_spacer_is_a_course(tmp_path: Path) -> None:
    rows = [["", "4/8"], ["", ""], ["Lecture", ""], ["Example reading", ""]]
    document = _import_rows(tmp_path, rows)
    assert _codes(document) == ["Lecture"]
    assert _sections(document.courses[0]) == [("Example reading", None)]


def test_a_new_course_starts_afresh(tmp_path: Path) -> None:
    labels = ["Lecture", "Example lecture", "", "EFGH456", "Early item", "Test"]
    labels += ["", "IJKL789", "Lecture", "Example lecture"]
    rows = [["ABCD123", "4/8"], *([label, ""] for label in labels)]
    document = _import_rows(tmp_path, rows)
    assert [_sections(course) for course in document.courses] == [
        [("Example lecture", "Lecture")],
        [("Early item", None), ("Test", None)],
        [("Example lecture", "Lecture")],
    ]


def test_course_without_items_is_listed(tmp_path: Path) -> None:
    assert _block(tmp_path, []).items == []
    assert _block(tmp_path, ["Pre lecture", "Lecture"]).items == []


# Cells


def test_true_false_and_blank_stay_distinct(tmp_path: Path) -> None:
    rows = [["", "4/8", "5/8", "6/8"], ["General item", "TRUE", "", "FALSE"]]
    document = _import_rows(tmp_path, rows)
    assert document.courses[0].items[0].marks == [
        ChecklistMark(col=1, done=True),
        ChecklistMark(col=3, done=False),
    ]


def test_cell_case_and_padding_are_ignored(tmp_path: Path) -> None:
    rows = [["", "4/8", "5/8", "6/8"], ["General item", " true ", "False", "  "]]
    document = _import_rows(tmp_path, rows)
    marks = document.courses[0].items[0].marks
    assert [(mark.col, mark.done) for mark in marks] == [(1, True), (2, False)]
    assert document.warnings == []


def test_other_text_gives_a_warning_and_no_mark(tmp_path: Path) -> None:
    rows = [["", "4/8", "5/8"], ["General item", "TRUE", "Secret remark"]]
    document = _import_rows(tmp_path, rows)
    assert document.courses[0].items[0].marks == [ChecklistMark(col=1, done=True)]
    assert document.warnings == [
        _warning(checklist.WARN_UNEXPECTED_CELL, "row 2 col 2")
    ]
    assert b"Secret" not in to_json_bytes(document)


def test_marks_on_heading_rows_are_reported_not_stored(tmp_path: Path) -> None:
    rows = [
        ["", "4/8", ""],
        ["", "", ""],
        ["ABCD123", "TRUE", "FALSE"],
        ["Lecture", "", "TRUE"],
        ["Example lecture", "TRUE", ""],
    ]
    document = _import_rows(tmp_path, rows)
    assert document.courses == [
        ChecklistCourse(
            code="ABCD123",
            items=[
                ChecklistItem(
                    row=5,
                    label="Example lecture",
                    section="Lecture",
                    optional=False,
                    marks=[ChecklistMark(col=1, done=True)],
                )
            ],
        )
    ]
    assert document.warnings == [
        _warning(checklist.WARN_MARKS_ON_HEADING_ROW, "row 3"),
        _warning(checklist.WARN_MARKS_ON_HEADING_ROW, "row 4"),
    ]
    # Column 2 has no heading and only heading-row ticks, so it isn't listed.
    assert [column.col for column in document.columns] == [1]


# Columns and dates


def _columns(document: ChecklistDocument) -> list[tuple[int, str, str | None, bool]]:
    return [(c.col, c.heading, c.date, c.suspect) for c in document.columns]


def test_heading_and_code_give_the_date(tmp_path: Path) -> None:
    document = _import_rows(tmp_path, [["", " 4/8 ", "05/08"]])
    assert _columns(document) == [
        (1, "4/8", "2031-08-04", False),
        (2, "05/08", "2031-08-05", False),
    ]


def test_duplicate_headings_stay_separate(tmp_path: Path) -> None:
    rows = [["", "4/8", "4/8"], ["General item", "TRUE", "FALSE"]]
    document = _import_rows(tmp_path, rows)
    assert _columns(document) == [
        (1, "4/8", None, True),
        (2, "4/8", "2031-08-04", False),
    ]
    assert document.courses[0].items[0].marks == [
        ChecklistMark(col=1, done=True),
        ChecklistMark(col=2, done=False),
    ]


def test_column_without_a_heading_is_listed_only_if_marked(tmp_path: Path) -> None:
    rows = [["", "4/8", "", " "], ["General item", "", "", "FALSE"]]
    assert _columns(_import_rows(tmp_path, rows)) == [
        (1, "4/8", "2031-08-04", False),
        (3, "", None, True),
    ]


@pytest.mark.parametrize(
    "heading", ["Week 1", "31/2", "4/13", "4/8/31", "0/5", "4-8", "٤/8", "TRUE"]
)
def test_heading_that_is_not_a_date_is_suspect(tmp_path: Path, heading: str) -> None:
    document = _import_rows(tmp_path, [["", heading]])
    assert _columns(document) == [(1, heading, None, True)]
    assert document.warnings == []


def test_leap_day_depends_on_the_year(tmp_path: Path) -> None:
    rows = [["", "29/2"]]
    # In 2028 it is a Tuesday. In 2032 it is a Sunday, so it would be suspect.
    leap = _import_rows(tmp_path / "leap", rows, "28S1")
    assert _columns(leap) == [(1, "29/2", "2028-02-29", False)]
    common = _import_rows(tmp_path / "common", rows, "31S1")
    assert _columns(common) == [(1, "29/2", None, True)]


def test_out_of_order_and_weekend_headings_lose_their_dates() -> None:
    # The last date is a Saturday, so there is no trusted run.
    assert _assign_dates(["6/8", "4/8", "9/8"], 2031) == [None, None, None]


def test_assign_dates_gives_one_result_per_heading() -> None:
    assert _assign_dates([], 2031) == []
    assert _assign_dates(["", "4/8", "Notes"], 2031) == [None, date(2031, 8, 4), None]


# Suspect leading columns


def _suspect_warning(count: int) -> list[StagingWarning]:
    """Return the expected warnings of a sheet with ``count`` suspect dates."""
    if not count:
        return []
    return [_warning("suspect_date_columns", str(count))]


@pytest.mark.parametrize("leading", [WRONG_WEEK, DUPLICATE_WEEK])
def test_wrong_leading_week_is_suspect_and_keeps_its_marks(
    tmp_path: Path, leading: Sequence[str]
) -> None:
    rows = suspect_rows(leading)
    document = _import_rows(tmp_path, rows)
    assert _columns(document) == [
        *((col, heading, None, True) for col, heading in enumerate(leading, start=1)),
        (6, "4/8", "2031-08-04", False),
        (7, "5/8", "2031-08-05", False),
        (8, "6/8", "2031-08-06", False),
        (9, "7/8", "2031-08-07", False),
        (10, "8/8", "2031-08-08", False),
    ]
    items = [item for course in document.courses for item in course.items]
    assert [item.label for item in items] == [
        "General item",
        "Example lecture",
        "Example notes",
    ]
    for item in items:
        cells = rows[item.row - 1]
        assert item.marks == [
            ChecklistMark(col=col, done=cell == "TRUE")
            for col, cell in enumerate(cells)
            if col > 0 and cell
        ]
    assert document.warnings == _suspect_warning(5)


def test_marks_under_equal_headings_stay_separate(tmp_path: Path) -> None:
    document = _import_rows(tmp_path, suspect_rows(DUPLICATE_WEEK))
    headings = {column.col: column.heading for column in document.columns}
    assert headings[1] == headings[6] == "4/8"
    marks = {mark.col: mark.done for mark in document.courses[0].items[0].marks}
    assert (marks[1], marks[6]) == (True, False)


def test_headings_in_order_on_weekdays_are_all_trusted(tmp_path: Path) -> None:
    document = _import_rows(tmp_path, example_rows())
    assert _columns(document) == [
        (1, "4/8", "2031-08-04", False),
        (2, "5/8", "2031-08-05", False),
        (3, "6/8", "2031-08-06", False),
        (4, "7/8", "2031-08-07", False),
    ]
    assert document.warnings == []


@pytest.mark.parametrize(
    ("headings", "suspect"),
    [
        pytest.param(["9/8", "11/8"], 1, id="leading Saturday"),
        pytest.param(["10/8", "11/8"], 1, id="leading Sunday"),
        pytest.param(["7/8", "9/8", "11/8"], 2, id="weekend in the middle"),
        pytest.param(["9/8"], 1, id="only a weekend"),
        pytest.param(["7/8", "8/8", "9/8"], 3, id="last on a weekend"),
        pytest.param(["8/8", "11/8"], 0, id="over a weekend"),
        pytest.param(["4/8", "25/8"], 0, id="21 days"),
        pytest.param(["28/7", "4/8", "26/8"], 2, id="22 days"),
        pytest.param(["6/8", "4/8", "5/8"], 1, id="later than the next"),
        pytest.param(["4/8", "4/8"], 1, id="equal"),
    ],
)
def test_only_the_trusted_run_keeps_its_dates(
    tmp_path: Path, headings: list[str], suspect: int
) -> None:
    document = _import_rows(tmp_path, [["", *headings]])
    assert [column.heading for column in document.columns] == headings
    flags = [column.suspect for column in document.columns]
    assert flags == [True] * suspect + [False] * (len(headings) - suspect)
    assert [column.date is None for column in document.columns] == flags
    assert document.warnings == _suspect_warning(suspect)


def test_headings_that_are_not_dates_are_skipped_and_not_counted(
    tmp_path: Path,
) -> None:
    rows = [
        ["", "3/3", "Notes", "4/8", "", "5/8"],
        ["General item", "", "", "", "TRUE", ""],
    ]
    document = _import_rows(tmp_path, rows)
    assert _columns(document) == [
        (1, "3/3", None, True),
        (2, "Notes", None, True),
        (3, "4/8", "2031-08-04", False),
        (4, "", None, True),
        (5, "5/8", "2031-08-05", False),
    ]
    assert document.warnings == _suspect_warning(1)


def test_the_longest_step_is_three_weeks() -> None:
    assert checklist.MAX_STEP_DAYS == 21


# Legend, spacers and optional items


def test_legend_rows_give_no_items_and_no_warnings(tmp_path: Path) -> None:
    rows = [
        ["ABCD123", "4/8"],
        ["Example reading", "TRUE"],
        ["", "Key, with text"],
        ["", "TRUE"],
        ["EFGH456", ""],
        ["Example notes", ""],
        [" ", " "],
    ]
    document = _import_rows(tmp_path, rows)
    assert [(c.code, [i.label for i in c.items]) for c in document.courses] == [
        ("ABCD123", ["Example reading"]),
        ("EFGH456", ["Example notes"]),
    ]
    assert document.warnings == []


@pytest.mark.parametrize(
    ("label", "optional"),
    [
        ("Optional reading", True),
        ("Reading (optional)", True),
        ("Reading - OPTIONAL", True),
        ("Optionally read", False),
        ("Example reading", False),
    ],
)
def test_optional_follows_the_whole_word(
    tmp_path: Path, label: str, optional: bool
) -> None:
    item = _block(tmp_path, [label]).items[0]
    assert (item.label, item.optional) == (label, optional)


# Document


def test_document_matches_the_documented_example(tmp_path: Path) -> None:
    rows = [
        ["  ", "4/8", "5/8", "Notes"],
        ["General item", "TRUE", "", ""],
        ["", "", "", ""],
        ["ABCD123", "", "", ""],
        ["Pre lecture", "", "", ""],
        ["Optional reading", "TRUE", "FALSE", ""],
        ["Tutorial", "", "TRUE", ""],
        ["Test", "", "", ""],
        ["", "", "", ""],
        ["", "Key", "", ""],
    ]

    def item(
        row: int,
        label: str,
        section: str | None,
        optional: bool,
        marks: list[tuple[int, bool]],
    ) -> dict[str, object]:
        return {
            "row": row,
            "label": label,
            "section": section,
            "optional": optional,
            "marks": [{"col": col, "done": done} for col, done in marks],
        }

    reading = item(6, "Optional reading", "Pre lecture", True, [(1, True), (2, False)])
    expected = {
        "schema_version": 1,
        "source": "course_checklist",
        "source_file": "Example checklist - 31S2 - Example.csv",
        "semester": "31S2",
        "year": 2031,
        "columns": [
            {"col": 1, "heading": "4/8", "date": "2031-08-04", "suspect": False},
            {"col": 2, "heading": "5/8", "date": "2031-08-05", "suspect": False},
            {"col": 3, "heading": "Notes", "date": None, "suspect": True},
        ],
        "courses": [
            {
                "code": None,
                "items": [item(2, "General item", None, False, [(1, True)])],
            },
            {
                "code": "ABCD123",
                "items": [
                    reading,
                    item(7, "Tutorial", None, False, [(2, True)]),
                    item(8, "Test", None, False, []),
                ],
            },
        ],
        "skipped": [],
        "warnings": [],
    }
    # Compared as text, so the key order counts too.
    expected_bytes = (json.dumps(expected, indent=2) + "\n").encode()
    assert to_json_bytes(_import_rows(tmp_path, rows)) == expected_bytes


def test_importing_twice_gives_the_same_bytes_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_checklists(tmp_path)
    before = {path: path.read_bytes() for path in tmp_path.iterdir()}
    first = to_json_bytes(import_checklist(tmp_path))
    assert to_json_bytes(import_checklist(tmp_path)) == first
    assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before
    assert capsys.readouterr() == ("", "")


def test_warning_order(tmp_path: Path) -> None:
    for name in ("Example-10.csv", "Example-2.csv"):
        write_export(tmp_path, name, b"")
    data = (
        b" ,9/8,11/8,12/8\r\nGeneral\x92s item,x,,y\r\n,,,\r\n"
        b"ABCD123,TRUE,x,y\r\nExample reading,z,,"
    )
    assert _import_bytes(tmp_path, data).warnings == [
        _warning(checklist.WARN_NO_SEMESTER_CODE, file="Example-2.csv"),
        _warning(checklist.WARN_NO_SEMESTER_CODE, file="Example-10.csv"),
        _warning(staging.WARN_ENCODING_REPAIRED, "1"),
        _warning(checklist.WARN_UNEXPECTED_CELL, "row 2 col 1"),
        _warning(checklist.WARN_UNEXPECTED_CELL, "row 2 col 3"),
        _warning(checklist.WARN_UNEXPECTED_CELL, "row 4 col 2"),
        _warning(checklist.WARN_UNEXPECTED_CELL, "row 4 col 3"),
        _warning(checklist.WARN_MARKS_ON_HEADING_ROW, "row 4"),
        _warning(checklist.WARN_UNEXPECTED_CELL, "row 5 col 1"),
        _warning(checklist.WARN_SUSPECT_DATE_COLUMNS, "1"),
    ]


def test_date_row_only(tmp_path: Path) -> None:
    document = _import_rows(tmp_path, [["", "4/8"]])
    assert len(document.columns) == 1
    assert document.courses == []


# Builder


def test_builder_defaults_to_the_real_export_format() -> None:
    rows = [["", "4/8"], ["Example, item", "TRUE"]]
    assert checklist_csv(rows) == b',4/8\r\n"Example, item",TRUE'
    assert checklist_csv(rows, newline="\n", final_newline=True) == (
        b',4/8\n"Example, item",TRUE\n'
    )


def test_write_checklists_is_importable(tmp_path: Path) -> None:
    latest = write_checklists(tmp_path)
    assert len(list(tmp_path.iterdir())) == 2
    document = import_checklist(tmp_path)
    assert document.source_file == latest.name
    assert document.warnings == []
    assert not any(column.suspect for column in document.columns)
    # The older-layout file is importable too.
    latest.unlink()
    assert _codes(import_checklist(tmp_path)) == ["WXYZ789", "EFGH456"]
