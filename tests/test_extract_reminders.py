"""Tests for ``miles.extract.reminders`` and its builder. All values are invented."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from miles.extract import staging
from miles.extract.reminders import (
    ReminderRecord,
    RemindersDocument,
    import_reminders,
)
from miles.extract.staging import SourceFailed, to_json_bytes
from synthetic_exports import LINE_SEP, NNBSP, export_date, write_export
from synthetic_exports.reminders import (
    reminder_export,
    reminder_file_name,
    write_reminders,
)

MIDNIGHT = export_date(datetime(2032, 1, 20))


def run(folder: Path, *exports: bytes) -> RemindersDocument:
    write_reminders(folder, exports)
    return import_reminders(folder)


def run_one(folder: Path, export: bytes) -> ReminderRecord:
    (record,) = run(folder, export).records
    return record


def warnings_of(document: RemindersDocument) -> list[tuple[str, str, str]]:
    return [(w.code, w.file, w.detail) for w in document.warnings]


# Builder


def test_builder_writes_the_real_layout() -> None:
    expected = (
        "=== REMINDER\n"
        "List: Example list\n"
        "Title: Example task\n"
        "Due: \n"
        f"Created: 5 Dec 2031 at 8:41{NNBSP}PM\n"
        "Tags: \n"
        "Parent: \n"
        "Notes: "
    )
    assert reminder_export() == expected.encode("utf-8")


def test_builder_names_files_as_the_export_does(tmp_path: Path) -> None:
    paths = write_reminders(tmp_path, [reminder_export()] * 3)
    assert [path.name for path in paths] == [
        "RemindersExport.txt",
        "RemindersExport-2.txt",
        "RemindersExport-3.txt",
    ]


# Values


def test_full_record_json_is_exact(tmp_path: Path) -> None:
    document = run(
        tmp_path,
        reminder_export(title="Example category"),
        reminder_export(
            due=MIDNIGHT,
            tags=["exampletag", "secondtag"],
            parent="Example category",
            notes="First line of notes\nsecond line of notes",
        ),
    )
    data = json.loads(to_json_bytes(document))
    assert list(data) == ["schema_version", "source", "records", "skipped", "warnings"]
    assert data["source"] == "apple_reminders"
    assert data["skipped"] == data["warnings"] == []
    # Compared as items, so the key order counts.
    assert list(data["records"][1].items()) == [
        ("id", "RemindersExport-2.txt"),
        ("position", 2),
        ("list", "Example list"),
        ("list_position", 2),
        ("title", "Example task"),
        ("due_date", "2032-01-20"),
        ("due_time", None),
        ("created", "2031-12-05T20:41"),
        ("tags", ["exampletag", "secondtag"]),
        ("parent_title", "Example category"),
        ("parent_id", "RemindersExport.txt"),
        ("notes", "First line of notes\nsecond line of notes"),
        ("completed", False),
        ("repeat", None),
        ("repeat_unknown", False),
        ("encoding_repaired", False),
    ]


def test_blank_values(tmp_path: Path) -> None:
    document = run(tmp_path, reminder_export(list_name=" ", title="", created=""))
    (record,) = document.records
    assert record.list is None
    assert record.title is None
    assert record.due_date is None
    assert record.due_time is None
    assert record.created is None
    assert record.tags == []
    assert record.parent_title is None
    assert record.parent_id is None
    assert record.notes == ""
    assert record.repeat_unknown is False
    assert document.warnings == []


def test_labels_without_a_space_are_blank(tmp_path: Path) -> None:
    export = reminder_export(created="").replace(b": \n", b":\n")
    assert b"Due:\n" in export
    document = run(tmp_path, export)
    assert document.records[0].due_date is None
    assert document.warnings == []


@pytest.mark.parametrize("notes", ["", "One line", "First\nsecond"])
def test_final_newline_crlf_and_bom_change_nothing(tmp_path: Path, notes: str) -> None:
    export = reminder_export(due=MIDNIGHT, tags=["one", "two"], notes=notes)
    plain = run_one(tmp_path / "plain", export)
    assert plain.notes == notes
    variants = {
        "newline": export + b"\n",
        "crlf": export.replace(b"\n", b"\r\n"),
        "crlf-newline": export.replace(b"\n", b"\r\n") + b"\r\n",
        "bom": b"\xef\xbb\xbf" + export,
    }
    for name, variant in variants.items():
        assert run_one(tmp_path / name, variant) == plain, name


def test_only_one_final_newline_is_dropped(tmp_path: Path) -> None:
    assert run_one(tmp_path, reminder_export(notes="Text\n\n")).notes == "Text\n"


def test_only_one_space_after_a_label_is_dropped(tmp_path: Path) -> None:
    record = run_one(
        tmp_path,
        reminder_export(
            list_name=" A ", title="  Example: task ", parent=" B ", notes=" C "
        ),
    )
    assert record.list == " A "
    assert record.title == "  Example: task "
    assert record.parent_title == " B "
    assert record.notes == " C "


def test_notes_keep_every_line_as_written(tmp_path: Path) -> None:
    notes = f"\nParent: Example\nNotes: again\n\nsoft{LINE_SEP}break\n=== REMINDER"
    record = run_one(tmp_path, reminder_export(notes=notes))
    assert record.notes == notes
    assert record.parent_title is None


def test_tags_are_one_a_line(tmp_path: Path) -> None:
    tags = ["one", " two ", "", "Notes: three"]
    record = run_one(tmp_path, reminder_export(tags=tags))
    assert record.tags == ["one", "two", "Notes: three"]


def test_first_parent_line_ends_the_tags(tmp_path: Path) -> None:
    export = reminder_export(tags=["one", "Parent: early"], parent="late")
    document = run(tmp_path, export)
    # The line after the first "Parent:" isn't "Notes:", so the layout is bad.
    assert document.records == []
    assert [skipped.reason for skipped in document.skipped] == ["bad_layout"]


# Dates


def test_midnight_means_no_due_time(tmp_path: Path) -> None:
    due = f"20 Jan 2032 at 12:00{NNBSP}AM"
    record = run_one(tmp_path, reminder_export(due=due))
    assert (record.due_date, record.due_time) == ("2032-01-20", None)


@pytest.mark.parametrize(
    ("hour", "minute", "expected"),
    [(14, 30, "14:30"), (12, 0, "12:00"), (0, 5, "00:05"), (9, 0, "09:00")],
)
def test_other_times_are_kept(
    tmp_path: Path, hour: int, minute: int, expected: str
) -> None:
    due = export_date(datetime(2032, 1, 20, hour, minute))
    record = run_one(tmp_path, reminder_export(due=due))
    assert (record.due_date, record.due_time) == ("2032-01-20", expected)


def test_unparseable_dates_are_null_with_a_warning(tmp_path: Path) -> None:
    document = run(tmp_path, reminder_export(due="someday", created="2031-12-05"))
    (record,) = document.records
    assert (record.due_date, record.due_time, record.created) == (None, None, None)
    assert warnings_of(document) == [
        ("date_unparsed", "RemindersExport.txt", "Due"),
        ("date_unparsed", "RemindersExport.txt", "Created"),
    ]


# Order


def test_records_are_in_numeric_file_order(tmp_path: Path) -> None:
    for number in (11, 2, 1, 10):
        write_export(
            tmp_path, reminder_file_name(number), reminder_export(title=f"T{number}")
        )
    records = import_reminders(tmp_path).records
    assert [(r.id, r.position, r.title) for r in records] == [
        ("RemindersExport.txt", 1, "T1"),
        ("RemindersExport-2.txt", 2, "T2"),
        ("RemindersExport-10.txt", 3, "T10"),
        ("RemindersExport-11.txt", 4, "T11"),
    ]


def test_list_position_counts_within_each_list(tmp_path: Path) -> None:
    exports = [reminder_export(list_name=name) for name in "ABABA"]
    records = run(tmp_path, *exports).records
    assert [r.list_position for r in records] == [1, 1, 2, 2, 3]


# Parents


def test_parent_is_found_by_title_in_the_same_list(tmp_path: Path) -> None:
    document = run(
        tmp_path,
        reminder_export(list_name="A", title="Group"),
        reminder_export(list_name="B", title="Group"),
        reminder_export(list_name="A", title="Other"),
        reminder_export(list_name="A", title="Child", parent="Group"),
    )
    assert [r.parent_id for r in document.records] == [
        None,
        None,
        None,
        "RemindersExport.txt",
    ]
    assert document.warnings == []


def test_only_match_is_taken_when_it_comes_later(tmp_path: Path) -> None:
    document = run(
        tmp_path,
        reminder_export(title="Child", parent="Group"),
        reminder_export(title="Group"),
    )
    assert document.records[0].parent_id == "RemindersExport-2.txt"
    assert document.warnings == []


def test_nearest_earlier_of_several_parents_is_taken(tmp_path: Path) -> None:
    document = run(
        tmp_path,
        reminder_export(title="Group"),
        reminder_export(title="Group"),
        reminder_export(title="Other"),
        reminder_export(title="Child", parent="Group"),
        reminder_export(title="Group"),
    )
    assert document.records[3].parent_id == "RemindersExport-2.txt"
    assert warnings_of(document) == [("parent_ambiguous", "RemindersExport-4.txt", "3")]


def test_nearest_later_parent_is_taken_if_none_is_earlier(tmp_path: Path) -> None:
    document = run(
        tmp_path,
        reminder_export(title="Child", parent="Group"),
        reminder_export(title="Group"),
        reminder_export(title="Group"),
    )
    assert document.records[0].parent_id == "RemindersExport-2.txt"
    assert warnings_of(document) == [("parent_ambiguous", "RemindersExport.txt", "2")]


@pytest.mark.parametrize("parent", ["Missing", "group", "Group ", "Elsewhere"])
def test_unknown_parent_keeps_its_title(tmp_path: Path, parent: str) -> None:
    document = run(
        tmp_path,
        reminder_export(title="Group"),
        reminder_export(list_name="Another list", title="Elsewhere"),
        reminder_export(title="Child", parent=parent),
    )
    record = document.records[2]
    assert (record.parent_id, record.parent_title) == (None, parent)
    assert warnings_of(document) == [("parent_not_found", "RemindersExport-3.txt", "")]


def test_a_record_is_not_its_own_parent(tmp_path: Path) -> None:
    document = run(tmp_path, reminder_export(title="Same", parent="Same"))
    assert document.records[0].parent_id is None
    assert warnings_of(document) == [("parent_not_found", "RemindersExport.txt", "")]


# Repeat


@pytest.mark.parametrize("due", ["", MIDNIGHT])
@pytest.mark.parametrize(
    ("list_name", "expected"),
    [
        ("recurring", True),
        ("Recurring", True),
        (" RECURRING ", True),
        ("recurring items", False),
        ("Example list", False),
    ],
)
def test_repeat_unknown_depends_on_the_list_only(
    tmp_path: Path, list_name: str, expected: bool, due: str
) -> None:
    exports = [reminder_export(list_name=list_name, due=due)] * 2
    for record in run(tmp_path, *exports).records:
        assert record.repeat_unknown is expected
        assert record.repeat is None
        assert record.completed is False


# Skipped files, repairs and failures


def test_bad_layouts_are_skipped_and_the_rest_imported(tmp_path: Path) -> None:
    good = reminder_export()
    bad = [
        good.replace(b"=== REMINDER", b"=== REMINDER "),
        good.replace(b"List:", b"X:").replace(b"Title:", b"List:"),
        good.replace(b"Due:", b"Tmp:")
        .replace(b"Created:", b"Due:")
        .replace(b"Tmp:", b"Created:"),
        good.replace(b"\nParent: ", b""),
        good.replace(b"Parent: \n", b"Parent: \nextra\n"),
        good.partition(b"\nNotes:")[0],
        good.partition(b"\nTags:")[0],
        b"",
    ]
    document = run(tmp_path, good, *bad, good)
    last = len(bad) + 2
    assert [(s.file, s.reason) for s in document.skipped] == [
        (reminder_file_name(number), "bad_layout") for number in range(2, last)
    ]
    assert [(r.id, r.position, r.list_position) for r in document.records] == [
        ("RemindersExport.txt", 1, 1),
        (reminder_file_name(last), 2, 2),
    ]


def test_invalid_bytes_are_repaired_with_a_warning(tmp_path: Path) -> None:
    export = reminder_export(title="caf?", notes="na?ve").replace(b"caf?", b"caf\xe9")
    document = run(tmp_path, export.replace(b"na?ve", b"na\xefve"))
    (record,) = document.records
    assert (record.title, record.notes) == ("caf\u00e9", "na\u00efve")
    assert record.encoding_repaired is True
    assert warnings_of(document) == [("encoding_repaired", "RemindersExport.txt", "2")]


def test_warnings_are_per_file_first_then_parents(tmp_path: Path) -> None:
    broken = reminder_export(title="?", due="x", created="x", parent="Missing")
    document = run(
        tmp_path, broken.replace(b"?", b"\xe9"), broken.replace(b"?", b"\xe9")
    )
    first, second = "RemindersExport.txt", "RemindersExport-2.txt"
    assert warnings_of(document) == [
        ("encoding_repaired", first, "1"),
        ("date_unparsed", first, "Due"),
        ("date_unparsed", first, "Created"),
        ("encoding_repaired", second, "1"),
        ("date_unparsed", second, "Due"),
        ("date_unparsed", second, "Created"),
        ("parent_not_found", first, ""),
        ("parent_not_found", second, ""),
    ]


def test_missing_folder_fails_the_source(tmp_path: Path) -> None:
    with pytest.raises(SourceFailed) as info:
        import_reminders(tmp_path / "missing")
    assert info.value.reason == staging.REASON_FOLDER_MISSING


def test_folder_without_text_files_fails_the_source(tmp_path: Path) -> None:
    write_export(tmp_path, "Example.csv", reminder_export())
    with pytest.raises(SourceFailed) as info:
        import_reminders(tmp_path)
    assert info.value.reason == staging.REASON_NO_FILES


def test_runs_are_identical_and_write_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_reminders(tmp_path, [reminder_export(parent="Missing"), b""])
    before = {path: path.read_bytes() for path in tmp_path.rglob("*")}
    first = to_json_bytes(import_reminders(tmp_path))
    assert to_json_bytes(import_reminders(tmp_path)) == first
    assert {path: path.read_bytes() for path in tmp_path.rglob("*")} == before
    assert capsys.readouterr() == ("", "")
